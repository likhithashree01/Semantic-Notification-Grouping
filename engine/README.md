# Grouping engine

The Python engine processes notifications in arrival order and assigns each to an existing group or creates a new one. The static browser app consumes the exported decisions.

## Commands

From the project root, use a Python 3.11+ virtual environment with `requirements.txt` installed:

```bash
python -m data.generate
python -m engine.evaluate
python -m engine.export
python -m engine.verify
```

These commands rebuild data, fit training features, select settings on validation, evaluate test streams, export predictions, and verify metrics. Parameter selection rejects training/test streams. The selected configuration records the dataset hash. Models download on first use and embeddings are cached locally.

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
| `grouping.py` | Incremental grouping, flat and app baselines, whole-history clustering helper |
| `metrics.py` | Pairwise counts and clustering/display metrics; validates prediction alignment |
| `evaluate.py` | Grid search on validation streams, test comparison, threshold sweep, ablations, errors |
| `export.py` | Original text, causal group titles, recorded join signals and previous-member IDs |
| `verify.py` | Recompute saved settings and verify all browser exports; write JSON/CSV evidence |

The main whole-history agglomerative comparison is `evaluate.oracle_history`. It normalizes the combined pair-similarity matrix using the history's maximum similarity, then applies average-link clustering. It is not a guaranteed upper bound. Gold grouping is the ideal reference.

## Interpretation

Pairwise metrics pool within-person-stream counts; they can span midnight but never different people. Ambiguous records stay in prediction and are excluded only at scoring, with exclusion counts reported. `cross_app` is the fraction of **multi-item** predicted groups containing at least two apps. `noise_iso` is the fraction of gold standalone items left as singletons. `clutter` is `1 − groups / notifications` over scorable records; `full_stream_clutter` and `display_cards` retain ambiguous arrivals. Both reductions are relative to an ungrouped list. It does not measure subjective workload.

`results/verified.json` contains exact counts, per-history scores, input hashes, and runtime versions. The checked-in full tuning report includes component latency measurements that exclude feature precomputation; they are not end-to-end mobile latency claims. See the root README for the verified main comparison and research limitations.
