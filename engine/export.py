"""Export grouped days for the web prototype (no server needed during the study).

For every notification, in arrival order, we save which group it joined at that moment,
the group's title after it joined, and a "why grouped?" explanation.

Run (after engine.evaluate):  .venv/bin/python -m engine.export
Output: prototype/data/index.json and prototype/data/<day>.json
"""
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


def group_title(day, members, idf):
    """Title from the group's own words: the 1–2 most informative keywords shared by 2+ items."""
    count = Counter(w for j in members for w in day.kw[j])
    shared = [w for w, c in count.items() if c >= 2]
    if not shared:  # fall back to a shared chat name or sender
        chats = Counter(s for j in members for s in day.ppl[j][0] if s.startswith("chat:"))
        if chats and chats.most_common(1)[0][1] >= 2:
            return day.records[members[0]]["title"]
        return day.records[members[0]]["title"]
    names = {s for j in members for s in day.ppl[j][0]}  # sender names
    topical = [w for w in shared if w not in names]  # prefer topic words over people's names
    top = sorted(topical or shared, key=lambda w: (-count[w] * idf(w), w))[:2]
    first = F.text_of(day.records[members[0]])
    top.sort(key=lambda w: first.find(w) if w in first else 999)  # keep natural word order
    words = {}
    for j in members:
        for k, v in surface_words(day.records[j]).items():
            words.setdefault(k, v)
    title = " ".join(words.get(w, w) for w in top)
    return title[:1].upper() + title[1:]


def why(day, i, members, params=None):
    """Explain a join: shared keywords, shared people, similarity to the group."""
    terms = sorted(day.kw[i] & set().union(*(day.kw[j] for j in members)))
    si, mi = day.ppl[i]
    names = set()
    for j in members:
        sj, mj = day.ppl[j]
        names |= (si & sj) | (si & mj) | (mi & sj)
    people = sorted(n.removeprefix("chat:") for n in names)
    v = day.X[members].sum(0)
    sim = float(day.X[i] @ v / (np.linalg.norm(v) or 1))
    explanation = {"terms": terms, "people": people, "similarity": round(sim, 6),
                   "previous_ids": [day.records[j]["id"] for j in members]}
    if params:
        gap = float(day.t[i] - day.t[members[-1]])
        if params.link == "avg":
            raw = (params.alpha * sim + params.beta * day.E[i, members].max()
                   + params.gamma * day.P[i, members].max())
        else:
            raw = (params.alpha * day.S[i, members] + params.beta * day.E[i, members]
                   + params.gamma * day.P[i, members]).max()
        explanation.update(score=round(float(raw - params.delta * min(gap / 6, 1)), 6),
                           threshold=params.tau, gap_hours=round(gap, 6))
    return explanation


def export_day(d, idf, p):
    """Export causal decisions; labels and action answers stay out of browser data."""
    labels = G.online(d, p)
    members, items = {}, []
    for i, r in enumerate(d.records):
        g = int(labels[i])
        before = members.get(g, [])
        explain = why(d, i, before, p) if before else None
        members[g] = before + [i]
        items.append({
            **{k: r[k] for k in ("id", "timestamp", "app", "app_type", "sender", "title", "body")},
            "semantic": {"group": f"g{g}", "group_title": group_title(d, members[g], idf) if len(members[g]) > 1 else None,
                         "why": explain},
        })
    return {"day": d.meta["day"], "date": d.meta["date"], "split": d.meta["split"],
            "persona": d.meta["persona"], "items": items}


def main():
    cfg = json.loads((F.ROOT / "results" / "config.json").read_text())
    p = G.Params(**cfg["params"])
    days, idf = F.build()
    for d, x in zip(days, F.embed_all([d.meta for d in days], cfg["method"])):
        d.set_embedding(x)
    OUT.mkdir(parents=True, exist_ok=True)
    index = []
    for d in days:
        exported = export_day(d, idf, p)
        (OUT / f"{d.meta['day']}.json").write_text(json.dumps(exported, indent=1, ensure_ascii=False) + "\n")
        index.append({"day": d.meta["day"], "date": d.meta["date"], "split": d.meta["split"],
                      "persona": d.meta["persona"].split(":")[0], "n": d.n,
                      "groups": len({r["semantic"]["group"] for r in exported["items"]})})
    (OUT / "index.json").write_text(json.dumps({"schema_version": 2, "method": cfg["method"], "params": cfg["params"], "days": index}, indent=1) + "\n")
    print(f"wrote {len(days)} days to {OUT}")


if __name__ == "__main__":
    main()
