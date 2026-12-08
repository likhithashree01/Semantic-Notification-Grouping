# Semantic Notification Grouping

CSE 518 (HCI) project, Stony Brook University, Fall 2026.

Code: https://github.com/likhithashree01/Semantic-Notification-Grouping

Phones group notifications by app, so one activity (for example, a dinner booking) ends up split across Gmail, Calendar, and Messages. This project groups notifications by **topic** instead, across apps, while keeping every original message visible.

The repo has three parts:

- **Data**: fictional notification histories for 56 people, with labeled topics
- **Engine**: a Python grouping algorithm (sentence embeddings plus keyword, sender, time, and reference-number cues) and its evaluation
- **Prototype**: a browser demo that shows the same notifications grouped by app and by topic, side by side

## Run the demo

Only Python 3 is needed:

```bash
python3 -m http.server 8000 --bind 127.0.0.1 -d prototype
```

Open http://localhost:8000. The browser replays groupings that were computed ahead of time by the engine; no model runs in the browser. See [prototype/README.md](prototype/README.md) for the controls.

## Code structure

| Path | Purpose |
| --- | --- |
| `data/generate.py` | Builds the dataset from the readable source files in `data/v1/source/` |
| `data/v1/` | Generated dataset: one JSON file per person, plus `notifications.jsonl` |
| `engine/features.py` | Text cleanup, embeddings, keywords, people, reference numbers |
| `engine/grouping.py` | The online grouping algorithm and the flat / by-app baselines |
| `engine/metrics.py` | Pairwise precision, recall, F1, clutter reduction, cross-app rate |
| `engine/evaluate.py` | Picks settings on validation data, then scores every method on the test set |
| `engine/export.py` | Writes grouped histories and "why grouped?" explanations for the prototype |
| `engine/verify.py` | Recomputes the scores and checks the prototype data is up to date |
| `engine/tests/` | Unit tests |
| `prototype/` | Static HTML/CSS/JS demo and its browser tests |
| `results/` | Evaluation outputs (see below) |

## Reproduce the results

Python 3.11 or newer. The first run downloads the MiniLM and MPNet models.

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

python -m data.generate      # build the dataset
python -m engine.evaluate    # pick settings on validation, score on test (a few minutes)
python -m engine.export      # write prototype data
python -m engine.verify      # recompute scores and check the prototype data
```

## Data

1,695 notifications from 56 fictional people, split by person:

| Split | People | Notifications | Used for |
| --- | ---: | ---: | --- |
| Train | 35 | 1,236 | Fitting TF-IDF and keyword weights |
| Validation | 13 | 261 | Choosing the grouping settings |
| Test | 8 | 198 | Final evaluation, run once |

The test set was written after the engine and its settings were frozen (`results/freeze.json`). It was written by a separate AI agent that saw only the file format and labeling rules, not the engine, results, or other data. See [data/README.md](data/README.md) for the source format.

## Results (test set)

| Method | Precision | Recall | F1 | Cards shown |
| --- | ---: | ---: | ---: | ---: |
| Flat list (no grouping) | 1.000 | 0.000 | 0.000 | 198 |
| Grouped by app | 0.310 | 0.281 | 0.295 | 101 |
| TF-IDF + cues | 0.641 | 0.272 | 0.382 | 140 |
| **MiniLM + cues (ours)** | 0.642 | 0.594 | 0.617 | 101 |
| MPNet + cues | 0.597 | 0.553 | 0.574 | 103 |
| Agglomerative clustering (whole history) | 0.763 | 0.415 | 0.537 | 125 |

The full list has 198 notifications; perfect grouping would show 93 cards for the 195 scorable ones.

- MiniLM roughly doubles the F1 of grouping by app (0.617 vs. 0.295), and 73% of its multi-item groups combine two or more apps.
- Precision on the test set (0.64) is lower than on validation (0.85), so the engine merges some unrelated notifications on new data.
- Flat-list precision is 1 by definition because nothing is grouped.

Details are in [results/report.md](results/report.md).

| Results file | Contents |
| --- | --- |
| `report.md` | Main table, validation scores, ablation, chosen settings, latency |
| `config.json` | Settings chosen on validation |
| `freeze.json` | Hashes of the engine, settings, and train/validation data, taken before the test set existed |
| `verified.json`, `per_history.csv` | Recomputed scores, overall and per person |
| `sweep.png`, `sweep.csv` | Precision vs. clutter reduction as the join threshold changes (validation) |
| `errors.md` | Wrong merges and wrong splits on the test set |

## Tests

```bash
python -m unittest discover -s engine/tests
python prototype/tests/browser_smoke.py   # needs Chrome or: python -m playwright install chromium
```

## Limitations

- All notifications are synthetic and AI-assisted. Labels were reviewed but not checked by independent annotators.
- The test set is small (8 people, 198 notifications).
- Sender and reference cues are simple text rules.
- The latency numbers come from a laptop CPU, not a phone.
- Corrections in the prototype change only the display; they don't retrain the engine.
