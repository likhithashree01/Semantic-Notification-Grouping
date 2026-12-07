# Semantic Notification Grouping

**Thread** is a research prototype that groups related notifications across applications while preserving each original message. It includes a reproducible fictional dataset, a Python grouping engine, an offline evaluation, and a browser demo with app-based and topic-based views.

## Run the demo

Python 3 is enough to view the checked-in demo; no model downloads or JavaScript build tools are needed.

```bash
python3 -m http.server 8000 --bind 127.0.0.1 -d prototype
```

Open **http://localhost:8000**. The default view shows the complete validation stream `person-09`. Choose **See a cross-app example** for an expanded comparison, or **Replay history** to watch notifications arrive. Each view has independent flags, dismissals, and undo. Topic groups also support explanations, moving items out, moving to another group, and restoring original assignments.

The browser replays Python-exported decisions. It does not run an embedding model or read notifications from your device. It loads no third-party fonts, analytics, or APIs.

## Code structure

| Path | Purpose |
| --- | --- |
| `data/v1/source/` | Readable training, validation, and test histories plus AI label-review records |
| `data/generate.py` | Reproduce the original dataset; see [data documentation](data/README.md) |
| `data/v1/notifications.jsonl`, `data/v1/histories/` | Labeled records for evaluation |
| `engine/features.py` | Text preprocessing, train-fitted TF-IDF / pretrained sentence embeddings, keyword/sender cues, and explicit references |
| `engine/grouping.py` | Incremental grouping and flat/app/whole-history baselines |
| `engine/metrics.py` | Pairwise precision/recall/F1, ARI, card reduction, cross-app rate, noise isolation |
| `engine/evaluate.py` | Validation-only parameter search, test comparison, threshold sweep, ablations, error listing |
| `engine/export.py` | Causal browser exports with original messages and join explanations; omits answer labels |
| `engine/verify.py` | Recompute saved operating points, compare browser exports, record provenance |
| `prototype/` | Accessible static HTML/CSS/JavaScript demo and study interface |
| `results/verified.json` | Recomputed metrics, pair counts, dataset/config hashes, environment, and per-history results |
| `results/per_history.csv` | Per-history metrics for inspecting variation |
| `results/report.md`, `results/sweep.*`, `results/errors.md` | Current evaluation, validation threshold trade-off, and test error cases |
| `engine/tests/` | Engine behavior, metrics, dataset reproducibility, and export-contract checks |
| `prototype/tests/browser_smoke.py` | Real-browser interaction, recovery, loading, and responsive-layout checks |

Submission materials are organized in [`submission/`](submission/README.md), with earlier standalone demos in `submission/archive/`. Example papers from other projects are in [`sample_projects/`](sample_projects/README.md). These existing drafts and reference files remain local and Git-ignored; the folder guides are tracked. `prototype/` is the maintained application.

## Reproduce the computation

Use Python 3.11 or newer. A fresh environment needs network access once to install packages and download pretrained models; embeddings are then cached in `engine/.cache/`.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Rebuild the same dataset from its source scenarios.
python -m data.generate

# Select grouping settings on validation, then evaluate the synthetic test set.
python -m engine.evaluate

# Regenerate browser data using the selected operating point.
python -m engine.export

# Recompute main-table metrics and verify all exported records.
python -m engine.verify

```

`requirements.txt` is the single dependency file for model computation, evaluation, and browser tests. Viewing the static demo and generating data require only Python; installing these packages is unnecessary for those two tasks. Verification records the actual installed versions and input hashes. TF-IDF vocabulary and keyword rarity are fitted only on training records. Grouping parameters are selected on validation streams only, then saved before primary test scoring. Dataset hashes prevent exporting stale settings after data edits.

## Revised dataset and results

The dataset contains **1,695 notifications across 56 fictional people**: 1,236 training records (35 people), 261 validation records (13 people), and 198 test records (8 people). Several histories span multiple dates; grouping continues across midnight within the same person. See [data/README.md](data/README.md) for source format, the review log, and limitations.

**How the held-out test was made.** The earlier test histories had been inspected during engine development, so they were moved to validation. Settings were then re-selected on validation only, and the engine code, settings, and training/validation sources were frozen with hashes in `results/freeze.json`. A separate AI agent, given only the file format and labeling rules and no access to the engine, results, or existing data, then wrote 8 new test histories. They were evaluated once, and the hashes were confirmed unchanged. The test set is still AI-authored synthetic data, not real user notifications. Three ambiguous test messages are excluded from labeled-pair metrics but remain in the incoming stream.

| Held-out test method | Precision | Recall | F1 | Full-stream cards |
| --- | ---: | ---: | ---: | ---: |
| flat | 1.000 | 0.000 | 0.000 | 198 |
| by_app | 0.310 | 0.281 | 0.295 | 101 |
| tfidf | 0.641 | 0.272 | 0.382 | 140 |
| minilm | 0.642 | 0.594 | 0.617 | 101 |
| mpnet | 0.597 | 0.553 | 0.574 | 103 |
| agglomerative | 0.763 | 0.415 | 0.537 | 125 |

Flat-list precision is defined as 1 when no pairs are merged; it does not indicate useful grouping. Gold grouping produces 93 cards for the 195 scorable messages.

MiniLM roughly doubles the by-app F1 (0.617 vs 0.295) and puts 73% of multi-item groups across two or more apps. Held-out precision (0.642) is below the 0.85 validation target, so the engine over-merges on unseen data more than on validation (validation precision 0.853, F1 0.792). These are the reported final numbers; no changes were made after seeing them.

By-app grouping is a simplified baseline; whole-stream agglomerative clustering sees the complete stream and is not a causal mobile implementation. No participant task-time, workload, or trust improvement has been demonstrated.

## Checks

```bash
source .venv/bin/activate
python -m unittest discover -s engine/tests -v

# Optional browser integration checks:
python -m playwright install chromium  # omit if using installed Chrome on macOS
python prototype/tests/browser_smoke.py
```

The browser runner starts and stops its own temporary local server and isolated browser profile. On macOS it uses installed Google Chrome; otherwise it uses Playwright Chromium. Set `BROWSER_EXECUTABLE` to choose another Chromium executable. Screenshots and test-only logs are written to `prototype/tests/artifacts/`.

## Study interface

See [prototype/README.md](prototype/README.md) for URL parameters, logs, recovery, and counterbalancing. Task timing and flags are logged, but no participant results are included. A reload resumes the same participant/condition/history session, paused. Use pseudonymous participant IDs and download each session log.

## Research limitations

The scenarios are AI-assisted. Labels underwent hybrid review, including author acceptance of the review decisions and automated consistency checks; no independent double-annotation study was performed. The data are mainly English with a small multilingual challenge; the reported precision is not a guarantee for real notifications. Sender cues are simple token heuristics, not verified identities. Browser user corrections affect the display only and do not retrain the model.

The evaluation precomputes pairwise matrices for each history, although each incremental decision uses only past group members. This establishes causal grouping behavior, not a production mobile implementation or measured on-device performance. The reported component latency excludes feature precomputation; it should not be presented as end-to-end mobile latency.
