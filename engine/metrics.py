"""Scores: compare predicted groups with gold_group (the answer key).

Pairwise: look at every pair of notifications in a day.
  precision = of pairs we put together, share that truly belong together  (low = wrong merges)
  recall    = of pairs that belong together, share we put together         (low = wrong splits)
clutter reduction = 1 - groups shown / notifications received
cross-app rate    = share of multi-item groups that mix 2+ apps
noise isolation   = share of "none" items left alone
"""
import numpy as np
from sklearn.metrics import adjusted_rand_score


def score(days, preds):
    if not days or len(days) != len(preds):
        raise ValueError("Provide one prediction array per nonempty set of days")
    tp = fp = fn = 0
    shown = total = 0
    multi = cross = 0
    none_total = none_alone = 0
    g_all, p_all = [], []
    for k, (day, pred) in enumerate(zip(days, preds)):
        pred = np.asarray(pred)
        if pred.shape != (day.n,):
            raise ValueError("Prediction count must match the day's notifications")
        if hasattr(day, "scorable") and not day.scorable.all():
            raise ValueError("Ambiguous annotations require explicit masking before scoring; use engine.benchmark_v2")
        gold = day.gold
        iu = np.triu_indices(day.n, 1)
        g = (gold[:, None] == gold[None, :])[iu]
        p = (pred[:, None] == pred[None, :])[iu]
        tp += int((g & p).sum())
        fp += int((~g & p).sum())
        fn += int((g & ~p).sum())
        groups = {}
        for i, lab in enumerate(pred):
            groups.setdefault(lab, []).append(i)
        shown += len(groups)
        total += day.n
        for members in groups.values():
            if len(members) > 1:
                multi += 1
                cross += len({day.apps[i] for i in members}) > 1
        for i in np.where(gold < 0)[0]:
            none_total += 1
            none_alone += len(groups[pred[i]]) == 1
        g_all += [f"{k}:{x}" for x in gold]  # keep days apart
        p_all += [f"{k}:{x}" for x in pred]
    prec = tp / (tp + fp) if tp + fp else 1.0
    rec = tp / (tp + fn) if tp + fn else 1.0
    return {
        "precision": prec,
        "recall": rec,
        "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
        "ari": adjusted_rand_score(g_all, p_all),
        "clutter": 1 - shown / total if total else 0.0,
        "cross_app": cross / multi if multi else 0.0,
        "noise_iso": none_alone / none_total if none_total else 1.0,
        "groups": shown,
        "n": total,
        "tp": tp, "fp": fp, "fn": fn,
    }


def pick_key(m, min_precision=0.85):
    """How we choose settings: most clutter reduction with precision >= 0.85 (the plan's target).
    If nothing reaches 0.85, take the best F1."""
    ok = m["precision"] >= min_precision
    return (ok, m["clutter"] if ok else m["f1"], m["f1"])
