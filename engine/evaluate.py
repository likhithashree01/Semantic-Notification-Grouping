"""Run the full offline evaluation (RQ1, RQ2) and write everything to results/.

  1. Tune settings on TRAIN days only (grid search)
  2. Main table: all methods on HELD-OUT days
  3. Threshold sweep: precision vs. clutter as tau changes (the key figure)
  4. Ablation: MiniLM text only, then + keywords, + people, + time
  5. Error list: wrong merges and wrong splits on held-out days
  6. Latency: milliseconds per notification
  7. Save the chosen MiniLM settings to results/config.json (used by export.py)

Run:  .venv/bin/python -m engine.evaluate            (about 5 minutes; models download on first run)
      .venv/bin/python -m engine.evaluate --min-precision 0.8
"""
import argparse
import itertools
import json
import time
from collections import Counter
from pathlib import Path

import numpy as np

from . import features as F
from . import grouping as G
from . import metrics as M

OUT = F.ROOT / "results"
TAUS = [round(x, 3) for x in np.arange(0.2, 1.5, 0.05)]
GRID = {"beta": [0, .2, .4, .6], "gamma": [0, .2, .4], "delta": [0, .1, .2], "close_h": [3, 6, 24]}
SHOW = ["precision", "recall", "f1", "ari", "clutter", "cross_app", "noise_iso"]


def run(days, p):
    return M.score(days, [G.online(d, p) for d in days])


def tune(train, min_p, fixed=None, grid=GRID):
    """Try every combination on the train days; keep the best by metrics.pick_key."""
    fixed = fixed or {}
    keys = [k for k in grid if k not in fixed]
    best = None
    for combo in itertools.product(*[grid[k] for k in keys]):
        for tau in TAUS:
            p = G.Params(tau=tau, **dict(zip(keys, combo)), **fixed)
            m = run(train, p)
            k = M.pick_key(m, min_p)
            if best is None or k > best[0]:
                best = (k, p, m)
    return best[1], best[2]


def tune_oracle(train, p, min_p):
    """Tune the whole-day agglomerative comparison (not an upper bound)."""
    best = None
    for dist in np.arange(0.1, 1.6, 0.05):
        m = M.score(train, [oracle_day(d, p, dist) for d in train])
        k = M.pick_key(m, min_p)
        if best is None or k > best[0]:
            best = (k, dist, m)
    return best[1], best[2]


def oracle_day(d, p, dist):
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


def use(days, method):
    for d, x in zip(days, F.embed_all([d.meta for d in days], method)):
        d.set_embedding(x)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--min-precision", type=float, default=0.85)
    args = ap.parse_args()
    min_p = args.min_precision
    OUT.mkdir(exist_ok=True)

    days, idf = F.build()
    train = [d for d in days if d.meta["split"] == "train"]
    held = [d for d in days if d.meta["split"] == "heldout"]
    print(f"{len(train)} train days ({sum(d.n for d in train)} items), "
          f"{len(held)} held-out days ({sum(d.n for d in held)} items)")

    # ---- 1 + 2: tune each embedding on train, score on held-out ----
    tuned, rows_held, rows_train = {}, [], []
    rows_held.append(("Flat list (no grouping)", M.score(held, [G.flat(d) for d in held])))
    rows_held.append(("By app (simplified baseline)", M.score(held, [G.by_app(d) for d in held])))
    for method in ["tfidf", "minilm", "mpnet"]:
        print(f"tuning {method} ...")
        use(days, method)
        p, m_train = tune(train, min_p)
        tuned[method] = p
        rows_train.append((method, m_train))
        rows_held.append((f"{method} + signals (online)", run(held, p)))
    use(days, "minilm")
    dist, _ = tune_oracle(train, tuned["minilm"], min_p)
    rows_held.append(("Agglomerative: MiniLM, whole day", M.score(held, [oracle_day(d, tuned["minilm"], dist) for d in held])))
    rows_held.append(("Gold (perfect grouping)", M.score(held, [d.gold for d in held])))

    # ---- 3: threshold sweep on held-out ----
    sweep = []
    for method in ["tfidf", "minilm", "mpnet"]:
        use(days, method)
        for tau in TAUS:
            p = G.Params(**{**tuned[method].as_dict(), "tau": tau})
            m = run(held, p)
            sweep.append({"method": method, "tau": tau, **{k: round(m[k], 4) for k in SHOW}})
    with open(OUT / "sweep.csv", "w") as f:
        f.write(",".join(sweep[0]) + "\n")
        for r in sweep:
            f.write(",".join(str(v) for v in r.values()) + "\n")
    plot_sweep(sweep, rows_held, min_p)

    # ---- 4: ablation (MiniLM) ----
    use(days, "minilm")
    steps = [
        ("text only", {"beta": 0, "gamma": 0, "delta": 0}),
        ("+ keywords", {"gamma": 0, "delta": 0}),
        ("+ keywords + people", {"delta": 0}),
        ("+ keywords + people + time", {}),
    ]
    rows_abl = []
    for name, fixed in steps:
        p, _ = tune(train, min_p, fixed)
        rows_abl.append((name, run(held, p)))
    p_max, _ = tune(train, min_p, {"link": "max"})
    rows_abl.append(("all signals, best-member link", run(held, p_max)))

    # ---- 5: errors ----
    write_errors(held, tuned["minilm"])

    # ---- 6: latency ----
    lat = latency(days, tuned["minilm"])

    # ---- 7: save ----
    cfg = {"method": "minilm", "params": tuned["minilm"].as_dict(), "min_precision": min_p,
           "tuned": {k: v.as_dict() for k, v in tuned.items()}, "oracle_distance": round(float(dist), 3)}
    (OUT / "config.json").write_text(json.dumps(cfg, indent=1))
    report = (
        f"# Offline evaluation\n\nSettings tuned on {len(train)} train days; scores below are on "
        f"{len(held)} held-out days ({sum(d.n for d in held)} notifications). "
        f"Rule for picking settings: most clutter reduction with train precision >= {min_p}.\n\n"
        f"## Main comparison (held-out)\n\n{table(rows_held)}\n"
        f"## Train scores of the chosen settings\n\n{table(rows_train)}\n"
        f"## Ablation, MiniLM (held-out)\n\n{table(rows_abl)}\n"
        f"## Chosen settings\n\n```json\n{json.dumps(cfg['tuned'], indent=1)}\n```\n\n"
        f"## Latency (laptop CPU)\n\n{lat}\n\n"
        f"Figure: `sweep.png`. Raw sweep: `sweep.csv`. Wrong merges and splits: `errors.md`.\n"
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
    ax.set_title("Threshold sweep on held-out days")
    ax.set_xlim(0, 0.7)
    ax.set_ylim(0, 1.03)
    ax.grid(alpha=0.25)
    ax.legend(frameon=False)
    fig.tight_layout()
    fig.savefig(OUT / "sweep.png", dpi=160)


def write_errors(held, p):
    """List wrong merges (mixed groups) and wrong splits (one topic in several groups)."""
    lines = ["# Errors on held-out days (MiniLM, chosen settings)", "",
             "Sort these into types for the report, e.g. shared generic word, terse calendar text, "
             "same person but different topic.", ""]
    merges, splits = [], []
    for d in held:
        pred = G.online(d, p)
        groups = {}
        for i, g in enumerate(pred):
            groups.setdefault(g, []).append(i)
        for mem in groups.values():
            golds = Counter(d.records[i]["gold_group"] for i in mem)
            if len(mem) > 1 and (len(golds) > 1 or "none" in golds):
                merges.append((d, mem))
        topics = {}
        for i, r in enumerate(d.records):
            if r["gold_group"] != "none":
                topics.setdefault(r["gold_group"], set()).add(pred[i])
        for topic, gs in topics.items():
            if len(gs) > 1:
                splits.append((d, topic, [groups[g] for g in gs]))

    def line(d, i):
        r = d.records[i]
        return f"- `{r['gold_group']}` · {r['kind']} · **{r['app']}** {r['title']}: {r['body']}"

    lines += [f"## Wrong merges ({len(merges)} groups)", ""]
    for d, mem in merges:
        lines += [f"### {d.meta['day']}"] + [line(d, i) for i in mem] + [""]
    lines += [f"## Wrong splits ({len(splits)} topics)", ""]
    for d, topic, parts in splits:
        lines += [f"### {topic}"]
        for k, part in enumerate(parts, 1):
            lines += [f"Part {k}:"] + [line(d, i) for i in part if d.records[i]["gold_group"] == topic]
        lines += [""]
    (OUT / "errors.md").write_text("\n".join(lines))


def latency(days, p):
    from sentence_transformers import SentenceTransformer
    model = SentenceTransformer(F.MODELS["minilm"], device="cpu")
    recs = [r for d in days for r in d.records][:200]
    model.encode([F.text_of(recs[0])])  # warm up
    t = time.perf_counter()
    for r in recs:
        model.encode([F.text_of(r)], normalize_embeddings=True)
    emb_ms = (time.perf_counter() - t) / len(recs) * 1000
    n = sum(d.n for d in days)
    t = time.perf_counter()
    for d in days:
        G.online(d, p)
    grp_ms = (time.perf_counter() - t) / n * 1000
    return (f"- Embedding (MiniLM, one notification at a time): {emb_ms:.1f} ms\n"
            f"- Grouping decision: {grp_ms:.3f} ms\n- Total: about {emb_ms + grp_ms:.1f} ms per notification")


if __name__ == "__main__":
    main()
