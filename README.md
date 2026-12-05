# Semantic Notification Grouping

**Thread** is a research prototype that groups related notifications across applications while preserving each original message. It includes a reproducible fictional dataset, a Python grouping engine, an offline evaluation, and a browser demo with app-based and topic-based views.

## Version 2 data pipeline

The new generator uses explicit scenario contracts, split-specific template families, variable workloads, ambiguity annotations, and immutable releases. It covers temporal edge cases, competing activities, missing content, duplicate arrivals, Unicode, and malformed input. See [data documentation](data/README.md), [coverage and limits](data/README.md#coverage-and-limits), and [annotation rules](data/README.md#annotation-guide).

```bash
python -m data.generate
python -m data.generate --check
python -m engine.benchmark_v2 --method tfidf
```

Version 2 is a synthetic development challenge dataset that still requires independent human review. The browser and original results below remain on the published version 1 baseline. New data does not imply improved model performance.

## Run the demo

Python 3 is enough to view the checked-in demo; no model downloads or JavaScript build tools are needed.

```bash
python3 -m http.server 8000 --bind 127.0.0.1 -d prototype
```

Open **http://localhost:8000**. The default view shows the complete held-out day `d9`. Choose **See a cross-app example** for an expanded comparison, or **Replay day** to watch notifications arrive. Each view has independent flags, dismissals, and undo. Topic groups also support explanations, moving items out, moving to another group, and restoring original assignments.

The browser replays Python-exported decisions. It does not run an embedding model or read notifications from your device. It loads no third-party fonts, analytics, or APIs.

## Code structure

| Path | Purpose |
| --- | --- |
| `data/v1/source/` | Authored training and held-out scenarios; the source of the fictional records |
| `data/generate.py`, `data/pipeline/`, `data/catalog/` | Version 2 generation, validation, overlap audits, release integrity, and review tooling |
| `data/legacy.py` | Reproduce the frozen version 1 dataset |
| `data/v1/notifications.jsonl`, `data/v1/days/` | Labeled records for evaluation |
| `engine/features.py` | Text preprocessing, train-fitted TF-IDF / pretrained sentence embeddings, keyword and sender cues |
| `engine/grouping.py` | Incremental grouping and flat/app/whole-day baselines |
| `engine/metrics.py` | Pairwise precision/recall/F1, ARI, card reduction, cross-app rate, noise isolation |
| `engine/evaluate.py` | Training-only parameter search, held-out comparison, threshold sweep, ablations, error listing |
| `engine/export.py` | Causal browser exports with original messages and join explanations; omits answer labels |
| `engine/verify.py` | Recompute saved operating points, compare browser exports, record provenance |
| `prototype/` | Accessible static HTML/CSS/JavaScript demo and study interface |
| `results/verified.json` | Recomputed metrics, pair counts, dataset/config hashes, environment, and per-day results |
| `results/per_day.csv` | Per-day metrics for inspecting variation |
| `results/report.md`, `results/sweep.*`, `results/errors.md` | Original full evaluation, threshold trade-off, and error cases |
| `engine/tests/` | Engine behavior, metrics, data pipeline, dataset reproducibility, and export-contract checks |
| `prototype/tests/browser_smoke.py` | Real-browser interaction, recovery, loading, and responsive-layout checks |

Submission materials are organized in [`submission/`](submission/README.md), with earlier standalone demos in `submission/archive/`. Example papers from other projects are in [`sample_projects/`](sample_projects/README.md). These existing drafts and reference files remain local and Git-ignored; the folder guides are tracked. `prototype/` is the maintained application.

## Reproduce the computation

Use Python 3.11 or newer. A fresh environment needs network access once to install packages and download pretrained models; embeddings are then cached in `engine/.cache/`.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Rebuild the same dataset from its source scenarios.
python -m data.legacy

# Regenerate browser data using the checked-in operating point.
python -m engine.export

# Recompute main-table metrics and verify all exported records.
python -m engine.verify

# Optional: repeat the full training-only search and ablations.
# This is substantially slower than verification.
python -m engine.evaluate
python -m engine.export
python -m engine.verify
```

`requirements.txt` is the single dependency file for model computation, evaluation, browser tests, and linting. Viewing the static demo and generating data require only Python; installing these packages is unnecessary for those two tasks. Verification records the actual installed versions and input hashes. TF-IDF vocabulary and keyword rarity are fitted only on training records. Held-out days are used for reporting, not parameter selection. The existing configuration is retained; this correctness pass does not optimize against the held-out results.

## Verified version 1 results

The dataset has **1,400 notifications across 40 fictional days**: 1,198 notifications in 34 training days and 202 in six held-out days. It includes 238 labeled topics and 420 standalone notifications.

| Held-out method | Pairwise precision | Recall | F1 | Cards | Reduction from flat list |
| --- | ---: | ---: | ---: | ---: | ---: |
| Flat list | 1.000* | 0.000 | 0.000 | 202 | 0.0% |
| By app | 0.286 | 0.233 | 0.257 | 103 | 49.0% |
| TF-IDF + signals | 0.871 | 0.241 | 0.378 | 157 | 22.3% |
| MiniLM + signals | 1.000 | 0.328 | 0.494 | 150 | 25.7% |
| MPNet + signals | 0.986 | 0.289 | 0.446 | 156 | 22.8% |
| Whole-day agglomerative | 0.986 | 0.281 | 0.437 | 151 | 25.2% |
| Gold grouping | 1.000 | 1.000 | 1.000 | 95 | 53.0% |

\* Flat-list precision is defined as 1 when no pairs are grouped; it does not indicate useful grouping.

MiniLM correctly groups 83 related pairs, introduces zero incorrect pairs in this test set, and misses 170 related pairs. This is a conservative operating point. It produces **more cards than app grouping**, and the proposed 40% card-reduction target is **not met**. Semantic grouping improves topic coherence on this dataset; it has not demonstrated faster task completion, reduced workload, or greater trust in people.

The app baseline places every same-app notification together for a day. It is a simplified comparison, not an exact implementation of every mobile operating system. The whole-day agglomerative method is another baseline, not an upper bound; the gold labels provide the ideal reference.

## Checks

```bash
source .venv/bin/activate
python -m unittest discover -s engine/tests -v

# Optional browser integration checks:
python -m playwright install chromium  # omit if using installed Chrome on macOS
python prototype/tests/browser_smoke.py

# Lint the version 2 pipeline and its tests:
ruff check --select E4,E7,E9,F,I data/pipeline data/generate.py engine/benchmark_v2.py engine/tests/test_data_pipeline.py
```

The browser runner starts and stops its own temporary local server and isolated browser profile. On macOS it uses installed Google Chrome; otherwise it uses Playwright Chromium. Set `BROWSER_EXECUTABLE` to choose another Chromium executable. Screenshots and test-only logs are written to `prototype/tests/artifacts/`.

## Study interface

See [prototype/README.md](prototype/README.md) for URL parameters, logs, recovery, and counterbalancing. Task timing and flags are logged, but no participant results are included. A reload resumes the same participant/condition/day session, paused. Use pseudonymous participant IDs and download each session log.

## Research limitations

The scenario threads were LLM-assisted according to the dataset's existing documentation. An independent human labeling audit and independently authored held-out scenarios are not established. Different held-out writing styles do not constitute independent authorship. The data are English-only and synthetic; the reported precision is not a guarantee for real notifications. Sender cues are simple token heuristics, not verified identities. Browser user corrections affect the display only and do not retrain the model.

The evaluation precomputes pairwise matrices for each day, although each incremental decision uses only past group members. This establishes causal grouping behavior, not a production mobile implementation or measured on-device performance. The previously recorded latency excludes feature precomputation; it should not be presented as end-to-end mobile latency.
