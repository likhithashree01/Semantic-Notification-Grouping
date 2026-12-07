# Offline evaluation

Features fitted on 35 training streams; settings selected on 13 validation streams. Scores below are on 8 test histories (198 notifications). Rule for picking settings: best recall with validation precision >= 0.85.

The test set (person-49 to person-56) was written after the engine and settings were frozen (see freeze.json) and was evaluated once.

## Main comparison (held-out test)

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| Flat list (no grouping) | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| By app (simplified baseline) | 0.310 | 0.281 | 0.295 | 0.287 | 0.482 | 0.000 | 0.542 |
| tfidf + signals (online) | 0.641 | 0.272 | 0.382 | 0.378 | 0.292 | 0.559 | 0.881 |
| minilm + signals (online) | 0.642 | 0.594 | 0.617 | 0.613 | 0.487 | 0.730 | 0.814 |
| mpnet + signals (online) | 0.597 | 0.553 | 0.574 | 0.569 | 0.477 | 0.703 | 0.831 |
| Agglomerative: MiniLM, whole stream | 0.763 | 0.415 | 0.537 | 0.534 | 0.364 | 0.575 | 0.881 |
| Gold (perfect grouping) | 1.000 | 1.000 | 1.000 | 1.000 | 0.523 | 0.912 | 1.000 |

## Validation scores of the chosen settings

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| tfidf | 0.859 | 0.500 | 0.632 | 0.630 | 0.344 | 0.694 | 0.889 |
| minilm | 0.853 | 0.739 | 0.792 | 0.790 | 0.419 | 0.750 | 0.877 |
| mpnet | 0.896 | 0.739 | 0.810 | 0.808 | 0.415 | 0.739 | 0.901 |

## Ablation, MiniLM (test)

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| text only | 1.000 | 0.032 | 0.062 | 0.062 | 0.036 | 0.143 | 1.000 |
| + keywords | 1.000 | 0.032 | 0.062 | 0.062 | 0.036 | 0.143 | 1.000 |
| + keywords + people | 0.709 | 0.258 | 0.378 | 0.375 | 0.241 | 0.630 | 0.932 |
| + keywords + people + time | 0.709 | 0.258 | 0.378 | 0.375 | 0.241 | 0.630 | 0.932 |
| + content and reference safeguards | 0.642 | 0.594 | 0.617 | 0.613 | 0.487 | 0.730 | 0.814 |

## Chosen settings

```json
{
 "tfidf": {
  "tau": 0.45,
  "alpha": 1.0,
  "beta": 0.4,
  "gamma": 0.2,
  "delta": 0,
  "close_h": 48,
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
  "delta": 0,
  "close_h": 48,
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
  "close_h": 48,
  "link": "max",
  "safeguards": true,
  "reference_bonus": 0.5,
  "min_text": 0.25
 }
}
```

## Latency (laptop CPU)

- Embedding (MiniLM, one notification at a time): 10.0 ms
- Grouping decision: 0.035 ms
- Total: about 10.1 ms per notification (laptop, not a phone)

Ambiguous notifications are grouped like the others but left out of the scores.

Figure: `sweep.png`. Raw sweep: `sweep.csv`. Wrong merges and splits: `errors.md`.
