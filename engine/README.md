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

For each arriving notification, the engine considers only earlier groups belonging to the same person:

1. Leave missing or hidden content separate. Messages naming multiple references of one type also remain separate rather than choosing an activity arbitrarily.
2. Exclude inactive groups and groups with conflicting explicit references. For example, reservation N81 cannot join a group already identified as S82.
3. Score the remaining candidates using text similarity, keyword overlap, sender/channel cues, and elapsed time. A shared explicit reference adds supporting evidence.
4. Join the best candidate only if its score reaches the selected threshold; otherwise create a new group.

For the selected `max` link, the score is:

```text
max over earlier group members (
    alpha × text similarity + beta × keyword overlap + gamma × sender/channel cue
)
− delta × min(hours since newest member / 6, 1)
+ reference_bonus × shared explicit reference
```

The `avg` alternative uses similarity to the normalized group centroid and the strongest keyword/sender cues. Validation compares both links. In both cases the safeguards check the whole group's references, so a matching member cannot override another member's conflicting reference. A sender cue alone cannot join messages below `min_text` similarity unless there is a shared explicit reference. `close_h` still applies even to matching references.

`grouping.candidate_scores` is shared by prediction and exported explanations, preventing the browser's recorded score from diverging from the actual decision. The implementation preserves every original notification, including those it leaves ungrouped.

TF-IDF vocabulary and keyword rarity use training records only. MiniLM and MPNet are pretrained, not fine-tuned. Selection uses validation only: maximize recall among settings meeting the 85% precision target; if none meet it, choose the best F1. The reference bonus (0.5) and minimum text support (0.25) are fixed, not extra grid dimensions. The display method remains MiniLM, with MPNet and TF-IDF as comparisons.

Gold labels, action labels, review status, and persona descriptions never enter grouping decisions. Tests check label independence, prefix invariance, conflicting assignments, shared references, sparse content, and expiration. Feature matrices are precomputed, but future members are excluded from every online decision.

References are conservative text heuristics, not verified identities. Reused IDs, unrecognized reference formats, abbreviated titles, and messages with several legitimate references can still cause errors or missed links. They do not establish production robustness or general multilingual coverage.

## Files

| File | Responsibility |
| --- | --- |
| `features.py` | Preprocessing, embeddings and cache, keywords, sender cues, explicit references, content checks, timestamp validation |
| `grouping.py` | Incremental grouping, flat and app baselines, whole-history clustering helper |
| `metrics.py` | Pairwise counts and clustering/display metrics; validates prediction alignment |
| `evaluate.py` | Grid search on validation streams, test comparison, threshold sweep, ablations, errors |
| `export.py` | Original text, causal group titles, recorded join signals and previous-member IDs |
| `verify.py` | Recompute saved settings and verify all browser exports; write JSON/CSV evidence |

The main whole-history agglomerative comparison is `evaluate.oracle_history`. It normalizes the combined pair-similarity matrix using the history's maximum similarity, then applies average-link clustering. It is not a guaranteed upper bound. Gold grouping is the ideal reference.

## Interpretation

Pairwise metrics pool within-person-stream counts; they can span midnight but never different people. Ambiguous records stay in prediction and are excluded only at scoring, with exclusion counts reported. `cross_app` is the fraction of **multi-item** predicted groups containing at least two apps. `noise_iso` is the fraction of gold standalone items left as singletons. `clutter` is `1 − groups / notifications` over scorable records; `full_stream_clutter` and `display_cards` retain ambiguous arrivals. Both reductions are relative to an ungrouped list. It does not measure subjective workload.

`results/verified.json` contains exact counts, per-history scores, input hashes, and runtime versions. The checked-in full tuning report includes component latency measurements that exclude feature precomputation; they are not end-to-end mobile latency claims. See the root README for the verified main comparison and research limitations.

The previous engine configuration and measured baseline are preserved in `results/engine_baseline.json`. Current verification includes validation and exploratory test scores. Because the existing test was already inspected, improvement on it is exploratory; a new independently authored set is needed for a fresh final evaluation. The comparison also includes a change in selection objective (recall instead of card reduction), so it is not a single-factor causal experiment. The ablation table compares signal combinations under the revised selection procedure.
