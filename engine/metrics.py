"""Scores: compare predicted groups with gold_group (the answer key).

Pairwise: look at every pair of notifications in a history.
  precision = of pairs we put together, share that truly belong together  (low = wrong merges)
  recall    = of pairs that belong together, share we put together         (low = wrong splits)
clutter reduction = 1 - groups shown / notifications received
cross-app rate    = share of multi-item groups that mix 2+ apps
noise isolation   = share of "none" items left alone
"""

import numpy as np
from sklearn.metrics import adjusted_rand_score


def score(histories, preds):
    if not histories or len(histories) != len(preds):
        raise ValueError("Provide one prediction array per nonempty set of histories")
    tp = fp = fn = 0
    ambiguous = observed = display_cards = 0
    shown = total = 0
    multi = cross = 0
    none_total = none_alone = 0
    g_all, p_all = [], []
    for k, (history, pred) in enumerate(zip(histories, preds)):
        pred = np.asarray(pred)
        if pred.shape != (history.n,):
            raise ValueError("Prediction count must match the history's notifications")
        mask = getattr(history, "scorable", np.ones(history.n, dtype=bool))
        observed += history.n
        ambiguous += int((~mask).sum())
        display_cards += len(set(pred))
        gold, pred = history.gold[mask], pred[mask]
        apps = [app for app, keep in zip(history.apps, mask) if keep]
        n = len(gold)
        iu = np.triu_indices(n, 1)
        g = (gold[:, None] == gold[None, :])[iu]
        p = (pred[:, None] == pred[None, :])[iu]
        tp += int((g & p).sum())
        fp += int((~g & p).sum())
        fn += int((g & ~p).sum())
        groups = {}
        for i, lab in enumerate(pred):
            groups.setdefault(lab, []).append(i)
        shown += len(groups)
        total += n
        for members in groups.values():
            if len(members) > 1:
                multi += 1
                cross += len({apps[i] for i in members}) > 1
        for i in np.where(gold < 0)[0]:
            none_total += 1
            none_alone += len(groups[pred[i]]) == 1
        g_all += [f"{k}:{x}" for x in gold]  # keep histories apart
        p_all += [f"{k}:{x}" for x in pred]
    prec = tp / (tp + fp) if tp + fp else 1.0
    rec = tp / (tp + fn) if tp + fn else 1.0
    return {
        "observed_records": observed,
        "ambiguous_excluded": ambiguous,
        "display_cards": display_cards,
        "full_stream_clutter": 1 - display_cards / observed if observed else 0.0,
        "precision": prec,
        "recall": rec,
        "f1": 2 * prec * rec / (prec + rec) if prec + rec else 0.0,
        "ari": adjusted_rand_score(g_all, p_all),
        "clutter": 1 - shown / total if total else 0.0,
        "cross_app": cross / multi if multi else 0.0,
        "noise_iso": none_alone / none_total if none_total else 1.0,
        "groups": shown,
        "n": total,
        "tp": tp,
        "fp": fp,
        "fn": fn,
    }


def pick_key(m, min_precision=0.85):
    """How we choose settings: highest recall with precision >= 0.85.
    If nothing reaches 0.85, take the best F1."""
    ok = m["precision"] >= min_precision
    return (ok, m["recall"] if ok else m["f1"], m["precision"], m["f1"])
