"""Export grouped histories for the web prototype (no server needed during the study).

For every notification, in arrival order, we save which group it joined at that moment,
the group's title after it joined, and a "why grouped?" explanation.

Run (after engine.evaluate):  .venv/bin/python -m engine.export
Output: prototype/data/index.json and prototype/data/<history>.json
"""

import hashlib
import json
import re
from collections import Counter

import numpy as np

from . import features as F
from . import grouping as G

OUT = F.ROOT / "prototype" / "data"


def surface_words(r):
    """Map stemmed word -> how it was written, for nice titles ('capstone' -> 'Capstone')."""
    out = {}
    for w in re.findall(r"[A-Za-z0-9][A-Za-z0-9'\-]*", r["title"] + " " + r["body"]):
        out.setdefault(F.stem(w.lower()), w)
    return out


def group_title(history, members, idf):
    """Title from the group's own words: the 1–2 most informative keywords shared by 2+ items."""
    count = Counter(w for j in members for w in history.kw[j])
    shared = [w for w, c in count.items() if c >= 2]
    if not shared:  # no shared words: use the first notification's title
        return history.records[members[0]]["title"]
    names = {s for j in members for s in history.ppl[j][0]}  # sender names
    topical = [w for w in shared if w not in names]  # prefer topic words over people's names
    top = sorted(topical or shared, key=lambda w: (-count[w] * idf(w), w))[:2]
    first = F.text_of(history.records[members[0]])
    top.sort(key=lambda w: first.find(w) if w in first else 999)  # keep natural word order
    words = {}
    for j in members:
        for k, v in surface_words(history.records[j]).items():
            words.setdefault(k, v)
    title = " ".join(words.get(w, w) for w in top)
    return title[:1].upper() + title[1:]


def why(history, i, members, params):
    """Explain a join: shared keywords, shared people, similarity to the group."""
    terms = sorted(history.kw[i] & set().union(*(history.kw[j] for j in members)))
    si, mi = history.ppl[i]
    names = set()
    for j in members:
        sj, mj = history.ppl[j]
        names |= (si & sj) | (si & mj) | (mi & sj)
    people = sorted(n.removeprefix("chat:") for n in names)
    v = history.X[members].sum(0)
    sim = float(history.X[i] @ v / (np.linalg.norm(v) or 1))
    gap = float(history.t[i] - history.t[members[-1]])
    refs_i = history.references[i]
    shared_refs = sorted(
        {
            value
            for j in members
            for kind in refs_i.keys() & history.references[j].keys()
            for value in refs_i[kind] & history.references[j][kind]
        }
    )
    return {
        "terms": terms,
        "people": people,
        "similarity": round(sim, 6),
        "previous_ids": [history.records[j]["id"] for j in members],
        "score": round(G.score_members(history, i, members, params), 6),
        "threshold": params.tau,
        "gap_hours": round(gap, 6),
        "references": shared_refs if params.safeguards else [],
    }


def export_history(d, idf, p):
    """Group decisions for one history. Answer labels are left out of the browser data."""
    labels = G.online(d, p)
    members, items = {}, []
    for i, r in enumerate(d.records):
        g = int(labels[i])
        before = members.get(g, [])
        explain = why(d, i, before, p) if before else None
        members[g] = before + [i]
        items.append(
            {
                **{k: r[k] for k in ("id", "timestamp", "app", "app_type", "sender", "title", "body")},
                "semantic": {
                    "group": f"g{g}",
                    "group_title": group_title(d, members[g], idf) if len(members[g]) > 1 else None,
                    "why": explain,
                },
            }
        )
    return {
        "history_id": d.meta["history_id"],
        "date": d.meta["date"],
        "split": d.meta["split"],
        "persona": d.meta["persona"],
        "items": items,
    }


def main():
    cfg = json.loads((F.ROOT / "results" / "config.json").read_text())
    if cfg.get("dataset_sha256") != hashlib.sha256((F.DATA / "notifications.jsonl").read_bytes()).hexdigest():
        raise ValueError("Dataset changed since parameter selection; rerun engine.evaluate")
    p = G.Params(**cfg["params"])
    histories, idf = F.build()
    for d, x in zip(histories, F.embed_all([d.meta for d in histories], cfg["method"])):
        d.set_embedding(x)
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for d in histories:
        exported = export_history(d, idf, p)
        (OUT / f"{d.meta['history_id']}.json").write_text(
            json.dumps(exported, indent=1, ensure_ascii=False) + "\n"
        )
        index.append(
            {
                "history_id": d.meta["history_id"],
                "date": d.meta["date"],
                "split": d.meta["split"],
                "persona": d.meta["persona"].split(":")[0],
                "n": d.n,
                "groups": len({r["semantic"]["group"] for r in exported["items"]}),
            }
        )
    (OUT / "index.json").write_text(
        json.dumps(
            {
                "schema_version": 2,
                "dataset_sha256": cfg["dataset_sha256"],
                "configuration_sha256": hashlib.sha256(
                    (F.ROOT / "results/config.json").read_bytes()
                ).hexdigest(),
                "method": cfg["method"],
                "params": cfg["params"],
                "histories": index,
            },
            indent=1,
        )
        + "\n"
    )
    print(f"wrote {len(histories)} histories to {OUT}")


if __name__ == "__main__":
    main()
