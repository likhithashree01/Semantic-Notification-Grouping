"""Run the full offline evaluation (RQ1, RQ2) and write everything to results/.

  1. Fit features on TRAIN, tune settings on VALIDATION only (grid search)
  2. Main table: all methods on TEST streams
  3. Threshold sweep: precision vs. clutter as tau changes (the key figure)
  4. Ablation: MiniLM text only, then + keywords, + people, + time
  5. Error list: wrong merges and wrong splits on test streams
  6. Latency: milliseconds per notification
  7. Save the chosen MiniLM settings to results/config.json (used by export.py)

Run:  .venv/bin/python -m engine.evaluate            (about 5 minutes; models download on first run)
      .venv/bin/python -m engine.evaluate --min-precision 0.8
"""
import argparse
import itertools
import hashlib
import json
import time
from collections import Counter

import numpy as np

from . import features as F
from . import grouping as G
from . import metrics as M

OUT = F.ROOT / "results"
TAUS = [round(x, 3) for x in np.arange(0.2, 1.5, 0.05)]
GRID = {"beta": [0, .2, .4, .6], "gamma": [0, .2, .4], "delta": [0, .1, .2], "close_h": [6, 24, 48], "link": ["avg", "max"]}
SHOW = ["precision", "recall", "f1", "ari", "clutter", "cross_app", "noise_iso"]


def run(histories, p):
    return M.score(histories, [G.online(d, p) for d in histories])


def tune(validation, min_p, fixed=None, grid=GRID):
    """Try every combination on validation streams; keep the best by metrics.pick_key."""
    if not validation or any(d.meta["split"] != "validation" for d in validation):
        raise ValueError("Parameter selection requires validation streams only")
    fixed = {"safeguards": True, **(fixed or {})}
    keys = [k for k in grid if k not in fixed]
    best = None
    for combo in itertools.product(*[grid[k] for k in keys]):
        for tau in TAUS:
            p = G.Params(tau=tau, **dict(zip(keys, combo)), **fixed)
            m = run(validation, p)
            k = M.pick_key(m, min_p)
            if best is None or k > best[0]:
                best = (k, p, m)
    return best[1], best[2]


def tune_oracle(validation, p, min_p):
    """Tune the whole-history agglomerative comparison (not an upper bound)."""
    if not validation or any(d.meta["split"] != "validation" for d in validation):
        raise ValueError("Parameter selection requires validation streams only")
    best = None
    for dist in np.arange(0.1, 1.6, 0.05):
        m = M.score(validation, [oracle_history(d, p, dist) for d in validation])
        k = M.pick_key(m, min_p)
        if best is None or k > best[0]:
            best = (k, dist, m)
    return best[1], best[2]


def oracle_history(d, p, dist):
    from sklearn.cluster import AgglomerativeClustering
    if d.n < 2:
        return np.zeros(d.n, dtype=int)
    sim = p.alpha * d.S + p.beta * d.E + p.gamma * d.P
    D = np.maximum(sim.max() - sim, 0)
    np.fill_diagonal(D, 0)
    return AgglomerativeClustering(n_clusters=None, metric="precomputed", linkage="average",
                                   distance_threshold=dist).fit_predict(D)


def table(rows, cols=SHOW):
    head = "| method | " + " | ".join(cols) + " |\n|---|" + "---|" * len(cols) + "\n"
    return head + "".join(f"| {name} | " + " | ".join(f"{m[c]:.3f}" for c in cols) + " |\n" for name, m in rows)


def use(histories, method):
    for d, x in zip(histories, F.embed_all([d.meta for d in histories], method)):
        d.set_embedding(x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-precision", type=float, default=0.85)
    args = ap.parse_args()
    min_p = args.min_precision
    OUT.mkdir(exist_ok=True)

    # Do not load test messages during feature fitting and parameter selection.
    development = F.load_histories(splits={"train", "validation"})
    histories, idf = F.build(development)
    train = [d for d in histories if d.meta["split"] == "train"]
    validation = [d for d in histories if d.meta["split"] == "validation"]
    held = []
    print(f"{len(train)} train histories ({sum(d.n for d in train)} items), "
          f"{len(validation)} validation histories ({sum(d.n for d in validation)} items)")

    if not train or not validation:
        raise ValueError("Training and validation streams are required for selection")
    # The search only receives validation streams. Features use training records.
    tuned, rows_held, rows_train = {}, [], []
    for method in ["tfidf", "minilm", "mpnet"]:
        print(f"tuning {method} on validation ...", flush=True)
        use(histories, method)
        p, m_validation = tune(validation, min_p)
        tuned[method] = p
        rows_train.append((method, m_validation))
    use(histories, "minilm")
    dist, _ = tune_oracle(validation, tuned["minilm"], min_p)
    cfg = {"method": "minilm", "params": tuned["minilm"].as_dict(), "min_precision": min_p,
           "tuned": {k: v.as_dict() for k, v in tuned.items()}, "oracle_distance": round(float(dist), 3),
           "selection_split": "validation", "feature_fit_split": "train",
           "dataset_sha256": hashlib.sha256((F.DATA / "notifications.jsonl").read_bytes()).hexdigest(),
           "test_policy": "Fresh held-out test (person-49..56), authored blind to the engine after this configuration was frozen. Evaluated once; no test scores enter parameter selection. The former test streams are now validation.",
           "engine_protocol": "Reference safeguards and avg/max linking; fixed reference bonus 0.5 and minimum text support 0.25. Validation-only grid search."}
    (OUT / "config.json").write_text(json.dumps(cfg, indent=2) + "\n")
    # All primary settings have now been selected and saved, before test scoring.
    histories, idf = F.build()
    held = [d for d in histories if d.meta["split"] == "test"]
    if not held:
        raise ValueError("Test histories are required for held-out evaluation")
    rows_held.append(("Flat list (no grouping)", M.score(held, [G.flat(d) for d in held])))
    rows_held.append(("By app (simplified baseline)", M.score(held, [G.by_app(d) for d in held])))
    for method, p in tuned.items():
        use(histories, method)
        rows_held.append((f"{method} + signals (online)", run(held, p)))
    use(histories, "minilm")
    rows_held.append(("Agglomerative: MiniLM, whole stream", M.score(held, [oracle_history(d, tuned["minilm"], dist) for d in held])))
    rows_held.append(("Gold (perfect grouping)", M.score(held, [d.gold for d in held])))

    # ---- 3: diagnostic sweep on VALIDATION only ----
    sweep = []
    for method in ["tfidf", "minilm", "mpnet"]:
        use(histories, method)
        for tau in TAUS:
            p = G.Params(**{**tuned[method].as_dict(), "tau": tau})
            m = run(validation, p)
            sweep.append({"method": method, "tau": tau, **{k: round(m[k], 4) for k in SHOW}})
    with open(OUT / "sweep.csv", "w") as f:
        f.write(",".join(sweep[0]) + "\n")
        for r in sweep:
            f.write(",".join(str(v) for v in r.values()) + "\n")
    plot_sweep(sweep, [("By app (simplified baseline)", M.score(validation, [G.by_app(d) for d in validation])), ("Gold (perfect grouping)", M.score(validation, [d.gold for d in validation]))], min_p)

    # ---- 4: ablation (MiniLM) ----
    use(histories, "minilm")
    steps = [
        ("text only", {"beta": 0, "gamma": 0, "delta": 0, "safeguards": False}),
        ("+ keywords", {"gamma": 0, "delta": 0, "safeguards": False}),
        ("+ keywords + people", {"delta": 0, "safeguards": False}),
        ("+ keywords + people + time", {"safeguards": False}),
        ("+ content and reference safeguards", {}),
    ]
    rows_abl = []
    for name, fixed in steps:
        p, _ = tune(validation, min_p, fixed)
        rows_abl.append((name, run(held, p)))

    # ---- 5: errors ----
    write_errors(held, tuned["minilm"])

    # ---- 6: latency ----
    lat = latency(histories, tuned["minilm"])

    # Settings were saved before test scoring.
    report = (
        f"# Offline evaluation\n\nFeatures fitted on {len(train)} training streams; settings selected on {len(validation)} validation streams. Scores below are on "
        f"{len(held)} test histories ({sum(d.n for d in held)} notifications). "
        f"Rule for picking settings: best recall with validation precision >= {min_p}.\n\n"
        f"The test set (person-49 to person-56) was authored by a separate AI agent with no access to the engine, results, or earlier data, after the engine and settings were frozen (results/freeze.json). It was evaluated once. It is still synthetic, not real user data.\n\n## Main comparison (held-out test)\n\n{table(rows_held)}\n"
        f"## Validation scores of the chosen settings\n\n{table(rows_train)}\n"
        f"## Ablation, MiniLM (test)\n\n{table(rows_abl)}\n"
        f"## Chosen settings\n\n```json\n{json.dumps(cfg['tuned'], indent=1)}\n```\n\n"
        f"## Latency (laptop CPU)\n\n{lat}\n\n"
        f"Labels underwent hybrid review: assisted label checking, author acceptance of the review decisions, and automated consistency checks. No independent double-annotation study was performed. Ambiguous records are excluded from labeled metrics but remain in the grouping stream. Clutter in this table uses scored records; full-stream counts are in verified.json.\n\nFigure: `sweep.png`. Raw sweep: `sweep.csv`. Wrong merges and splits: `errors.md`.\n"
    )
    (OUT / "report.md").write_text(report)
    print(report)


def plot_sweep(sweep, rows_held, min_p):
    import matplotlib
    matplotlib.use("Agg")
    import matplotlib.pyplot as plt
    fig, ax = plt.subplots(figsize=(6, 4.2))
    colors = {"tfidf": "#8a8f98", "minilm": "#2f6fd6", "mpnet": "#d9822b"}
    for method, c in colors.items():
        pts = [(r["clutter"], r["precision"]) for r in sweep if r["method"] == method]
        ax.plot(*zip(*pts), marker="o", ms=3, lw=1.6, color=c, label=method)
    named = dict(rows_held)
    for label, key, mk in [("By app", "By app (simplified baseline)", "s"), ("Gold", "Gold (perfect grouping)", "*")]:
        m = named[key]
        ax.scatter(m["clutter"], m["precision"], marker=mk, s=70, color="black", zorder=5)
        ax.annotate(label, (m["clutter"], m["precision"]), textcoords="offset points", xytext=(6, -12), fontsize=9)
    ax.axhline(min_p, ls="--", lw=1, color="#c0392b")
    ax.text(0.01, min_p + 0.01, f"precision target {min_p}", color="#c0392b", fontsize=8)
    ax.set_xlabel("Clutter reduction (1 − items shown / received)")
    ax.set_ylabel("Pairwise precision")
    ax.set_title("Threshold sweep on validation streams")
    ax.set_xlim(0, 0.7)
    ax.set_ylim(0, 1.03)
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "sweep.png", dpi=160)


def write_errors(held, p):
    """List wrong merges (mixed groups) and wrong splits (one topic in several groups)."""
    lines = ["# Errors on validation streams (MiniLM, chosen settings)", "",
             "Sort these into types for the report, e.g. shared generic word, terse calendar text, "
             "same person but different topic.", ""]
    merges, splits = [], []
    for d in held:
        pred = G.online(d, p)
        groups = {}
        for i, g in enumerate(pred):
            groups.setdefault(g, []).append(i)
        for mem in groups.values():
            mem = [i for i in mem if d.records[i]["gold_group"] is not None]
            golds = Counter(d.records[i]["gold_group"] for i in mem)
            if len(mem) > 1 and (len(golds) > 1 or "none" in golds):
                merges.append((d, mem))
        topics = {}
        for i, r in enumerate(d.records):
            if r["gold_group"] not in ("none", None):
                topics.setdefault(r["gold_group"], set()).add(pred[i])
        for topic, gs in topics.items():
            if len(gs) > 1:
                splits.append((d, topic, [groups[g] for g in gs]))

    def line(d, i):
        r = d.records[i]
        return f"- `{r['gold_group']}` · {r['kind']} · **{r['app']}** {r['title']}: {r['body']}"

    lines += [f"## Wrong merges ({len(merges)} groups)", ""]
    for d, mem in merges:
        lines += [f"### {d.meta['history_id']}"] + [line(d, i) for i in mem] + [""]
    lines += [f"## Wrong splits ({len(splits)} topics)", ""]
    for d, topic, parts in splits:
        lines += [f"### {topic}"]
        for k, part in enumerate(parts, 1):
            lines += [f"Part {k}:"] + [line(d, i) for i in part if d.records[i]["gold_group"] == topic]
        lines += [""]
    (OUT / "errors.md").write_text("\n".join(lines))


def latency(histories, p):
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(F.MODELS["minilm"], device="cpu")
    recs = [r for d in histories for r in d.records][:200]
    model.encode([F.text_of(recs[0])])  # warm up
    t = time.perf_counter()
    for r in recs:
        model.encode([F.text_of(r)], normalize_embeddings=True)
    emb_ms = (time.perf_counter() - t) / len(recs) * 1000
    n = sum(d.n for d in histories)
    t = time.perf_counter()
    for d in histories:
        G.online(d, p)
    grp_ms = (time.perf_counter() - t) / n * 1000
    return (f"- Embedding (MiniLM, one notification at a time): {emb_ms:.1f} ms\n"
            f"- Grouping decision: {grp_ms:.3f} ms\n- Sum of embedding and grouping components: about {emb_ms + grp_ms:.1f} ms per notification (excludes feature/pairwise preparation; not end-to-end mobile latency)")


if __name__ == "__main__":
    main()
