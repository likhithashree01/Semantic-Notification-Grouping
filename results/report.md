# Offline evaluation

Features fitted on 35 training streams; settings selected on 7 validation streams. Scores below are on 6 test histories (63 notifications). Rule for picking settings: best recall with validation precision >= 0.85.

The test set was previously inspected during development. These test results are exploratory; a fresh independently authored final set remains necessary.

## Main comparison (exploratory test)

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| Flat list (no grouping) | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| By app (simplified baseline) | 0.244 | 0.244 | 0.244 | 0.225 | 0.458 | 0.000 | 0.577 |
| tfidf + signals (online) | 1.000 | 0.756 | 0.861 | 0.858 | 0.322 | 1.000 | 1.000 |
| minilm + signals (online) | 0.921 | 0.854 | 0.886 | 0.883 | 0.356 | 1.000 | 0.962 |
| mpnet + signals (online) | 0.921 | 0.854 | 0.886 | 0.883 | 0.356 | 1.000 | 0.962 |
| Agglomerative: MiniLM, whole stream | 0.683 | 0.683 | 0.683 | 0.675 | 0.356 | 0.700 | 1.000 |
| Gold (perfect grouping) | 1.000 | 1.000 | 1.000 | 1.000 | 0.390 | 1.000 | 1.000 |

## Validation scores of the chosen settings

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| tfidf | 0.863 | 0.304 | 0.450 | 0.446 | 0.278 | 0.583 | 0.927 |
| minilm | 0.852 | 0.683 | 0.758 | 0.755 | 0.412 | 0.647 | 0.855 |
| mpnet | 0.892 | 0.692 | 0.779 | 0.777 | 0.418 | 0.667 | 0.873 |

## Ablation, MiniLM (test)

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| text only | 0.529 | 0.220 | 0.310 | 0.301 | 0.153 | 0.750 | 1.000 |
| + keywords | 0.500 | 0.317 | 0.388 | 0.376 | 0.220 | 0.857 | 1.000 |
| + keywords + people | 0.390 | 0.390 | 0.390 | 0.375 | 0.305 | 0.750 | 0.962 |
| + keywords + people + time | 0.390 | 0.390 | 0.390 | 0.375 | 0.305 | 0.750 | 0.962 |
| + content and reference safeguards | 0.921 | 0.854 | 0.886 | 0.883 | 0.356 | 1.000 | 0.962 |

## Chosen settings

```json
{
 "tfidf": {
  "tau": 0.75,
  "alpha": 1.0,
  "beta": 0.6,
  "gamma": 0.4,
  "delta": 0,
  "close_h": 24,
  "link": "avg",
  "safeguards": true,
  "reference_bonus": 0.5,
  "min_text": 0.25
 },
 "minilm": {
  "tau": 0.6,
  "alpha": 1.0,
  "beta": 0.2,
  "gamma": 0.4,
  "delta": 0.1,
  "close_h": 24,
  "link": "max",
  "safeguards": true,
  "reference_bonus": 0.5,
  "min_text": 0.25
 },
 "mpnet": {
  "tau": 0.7,
  "alpha": 1.0,
  "beta": 0.2,
  "gamma": 0.4,
  "delta": 0,
  "close_h": 24,
  "link": "max",
  "safeguards": true,
  "reference_bonus": 0.5,
  "min_text": 0.25
 }
}
```

## Latency (laptop CPU)

- Embedding (MiniLM, one notification at a time): 9.8 ms
- Grouping decision: 0.035 ms
- Sum of embedding and grouping components: about 9.9 ms per notification (excludes feature/pairwise preparation; not end-to-end mobile latency)

Labels underwent hybrid review: assisted label checking, author acceptance of the review decisions, and automated consistency checks. No independent double-annotation study was performed. Ambiguous records are excluded from labeled metrics but remain in the grouping stream. Clutter in this table uses scored records; full-stream counts are in verified.json.

Figure: `sweep.png`. Raw sweep: `sweep.csv`. Wrong merges and splits: `errors.md`.
