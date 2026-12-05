# Grouping engine

The Python engine processes notifications in arrival order and assigns each to an existing group or creates a new one. The static browser app consumes the exported decisions.

## Commands

From the project root, use a Python 3.11+ virtual environment with `requirements.txt` installed:

```bash
python data/generate.py
python -m engine.export
python -m engine.verify
```

These commands rebuild the data, export the checked-in operating point, and verify metrics. To repeat the full training-only parameter search and ablations, run `python -m engine.evaluate` before export. Models download on first use and embeddings are cached locally.

## Method

For each notification and open group:

```text
score = alpha × cosine(text embedding, normalized group centroid)
      + beta  × strongest rarity-weighted keyword overlap with a member
      + gamma × strongest shared sender/mention/channel cue with a member
      − delta × min(hours since newest member / 6, 1)
```

Join the highest-scoring open group when its score is at least `tau`. Otherwise start a singleton. Groups stop accepting items after `close_h` hours without an arrival. The alternative `max` link uses the strongest combined member score. The chosen MiniLM parameters are in `results/config.json`.

TF-IDF and keyword rarity use training records only. The sentence encoders are pretrained and are not fine-tuned on these records. Gold topic labels and `needs_action` labels are used for evaluation, never for grouping. Pairwise matrices are precomputed for efficiency, but future members are masked out of every grouping decision; tests check prefix invariance.

## Files

| File | Responsibility |
| --- | --- |
| `features.py` | Preprocessing, embeddings and cache, keywords, sender cues, timestamp validation |
| `grouping.py` | Incremental grouping, flat and app baselines, whole-day clustering helper |
| `metrics.py` | Pairwise counts and clustering/display metrics; validates prediction alignment |
| `evaluate.py` | Grid search on training days, held-out comparison, threshold sweep, ablations, errors |
| `export.py` | Original text, causal group titles, recorded join signals and previous-member IDs |
| `verify.py` | Recompute saved settings and verify all browser exports; write JSON/CSV evidence |

The main whole-day agglomerative comparison is `evaluate.oracle_day`; its legacy function name is retained for compatibility. It normalizes the combined pair-similarity matrix using the day's maximum similarity, then applies average-link clustering. It is not a guaranteed upper bound. Gold grouping is the ideal reference.

## Interpretation

Pairwise metrics pool within-day counts; no pair spans days. `cross_app` is the fraction of **multi-item** predicted groups containing at least two apps. `noise_iso` is the fraction of gold standalone items left as singletons. `clutter` is `1 − groups / notifications`, relative to an ungrouped list. It does not measure subjective workload.

`results/verified.json` contains exact counts, per-day scores, input hashes, and runtime versions. The checked-in full tuning report includes historical latency measurements that exclude feature precomputation; they are not end-to-end mobile latency claims. See the root README for the verified main comparison and research limitations.
