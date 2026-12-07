# Grouping engine

The engine reads one person's notifications in arrival order. It puts each one into an existing group or starts a new group.

## How a notification is grouped

1. If the text is empty or hidden ("Preview unavailable"), keep it on its own.
2. Skip groups that have been inactive for longer than `close_h` hours, and groups whose reference number conflicts with this one (for example, order R731 vs. order P732).
3. Score each remaining group:

```text
score = alpha × text similarity + beta × keyword overlap + gamma × shared person
        − delta × time gap (0 to 1, full after 6 hours)
        + reference_bonus if a reference number matches
```

4. Join the best group if its score is at least `tau`. Otherwise, start a new group.

Text similarity comes from MiniLM sentence embeddings (MPNet and TF-IDF are compared). With `link="max"`, a notification is compared with its best-matching group member; with `link="avg"`, it is compared with the group average.

## Choosing settings

`evaluate.py` tries every combination in a small grid on the **validation** people only. It keeps the combination with the highest recall among those with at least 85% precision. TF-IDF and keyword weights are fitted on the **training** people only. The test set is loaded only after the settings are saved.

## Files

| File | Contents |
| --- | --- |
| `features.py` | Text cleanup, embeddings (cached in `.cache/`), keywords, people, reference numbers |
| `grouping.py` | `online()` grouping, `flat` and `by_app` baselines |
| `metrics.py` | Pairwise precision/recall/F1, ARI, clutter reduction, cross-app rate, noise isolation |
| `evaluate.py` | Settings search, test table, threshold sweep, ablation, error list, latency |
| `export.py` | Prototype data, with group titles and "why grouped?" explanations |
| `verify.py` | Recomputes test scores and checks the prototype data matches the engine |

## Metrics

- **Precision**: of the pairs we grouped together, the share that belong together. Low precision means wrong merges.
- **Recall**: of the pairs that belong together, the share we grouped. Low recall means wrong splits.
- **Clutter reduction**: 1 − cards shown / notifications.
- **Cross-app rate**: share of multi-item groups that contain two or more apps.
- **Noise isolation**: share of unrelated notifications left on their own.

Notifications labeled ambiguous are grouped like the rest but not scored.
