# Offline evaluation

Features fitted on 35 training streams; settings selected on 7 validation streams. Scores below are on 6 test days (63 notifications). Rule for picking settings: most clutter reduction with validation precision >= 0.85.

## Main comparison (test)

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| Flat list (no grouping) | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| By app (simplified baseline) | 0.244 | 0.244 | 0.244 | 0.225 | 0.458 | 0.000 | 0.577 |
| tfidf + signals (online) | 0.364 | 0.098 | 0.154 | 0.145 | 0.136 | 0.333 | 1.000 |
| minilm + signals (online) | 0.500 | 0.244 | 0.328 | 0.317 | 0.203 | 0.333 | 1.000 |
| mpnet + signals (online) | 0.414 | 0.293 | 0.343 | 0.330 | 0.254 | 0.286 | 0.962 |
| Agglomerative: MiniLM, whole stream | 0.577 | 0.366 | 0.448 | 0.437 | 0.305 | 0.364 | 1.000 |
| Gold (perfect grouping) | 1.000 | 1.000 | 1.000 | 1.000 | 0.390 | 1.000 | 1.000 |

## Validation scores of the chosen settings

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| tfidf | 0.871 | 0.119 | 0.209 | 0.207 | 0.113 | 0.467 | 1.000 |
| minilm | 0.853 | 0.410 | 0.554 | 0.550 | 0.314 | 0.548 | 0.945 |
| mpnet | 0.865 | 0.423 | 0.568 | 0.565 | 0.330 | 0.543 | 0.964 |

## Ablation, MiniLM (test)

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| text only | 0.529 | 0.220 | 0.310 | 0.301 | 0.153 | 0.750 | 1.000 |
| + keywords | 0.500 | 0.317 | 0.388 | 0.376 | 0.220 | 0.857 | 1.000 |
| + keywords + people | 0.500 | 0.244 | 0.328 | 0.317 | 0.203 | 0.333 | 1.000 |
| + keywords + people + time | 0.500 | 0.244 | 0.328 | 0.317 | 0.203 | 0.333 | 1.000 |
| all signals, best-member link | 0.576 | 0.829 | 0.680 | 0.671 | 0.407 | 0.750 | 1.000 |

## Chosen settings

```json
{
 "tfidf": {
  "tau": 1.05,
  "alpha": 1.0,
  "beta": 0.6,
  "gamma": 0.2,
  "delta": 0,
  "close_h": 6,
  "link": "avg"
 },
 "minilm": {
  "tau": 0.7,
  "alpha": 1.0,
  "beta": 0,
  "gamma": 0.4,
  "delta": 0,
  "close_h": 24,
  "link": "avg"
 },
 "mpnet": {
  "tau": 0.7,
  "alpha": 1.0,
  "beta": 0,
  "gamma": 0.4,
  "delta": 0,
  "close_h": 24,
  "link": "avg"
 }
}
```

## Latency (laptop CPU)

- Embedding (MiniLM, one notification at a time): 17.8 ms
- Grouping decision: 0.027 ms
- Sum of measured embedding and grouping components (excludes feature/pairwise preparation; not end-to-end mobile latency): about 17.8 ms per notification

Labels underwent hybrid review: assisted label checking, author acceptance of the review decisions, and automated consistency checks. No independent double-annotation study was performed. Ambiguous records are excluded from labeled metrics but remain in the grouping stream. Clutter in this table uses scored records; full-stream counts are in verified.json.

Figure: `sweep.png`. Raw sweep: `sweep.csv`. Wrong merges and splits: `errors.md`.
