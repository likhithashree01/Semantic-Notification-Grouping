# Offline evaluation

Settings tuned on 34 train days; scores below are on 6 held-out days (202 notifications). Rule for picking settings: most clutter reduction with train precision >= 0.85.

The saved main-table operating points have been recomputed in `verified.json`, with exact pair counts and per-day scores in `per_day.csv`. The ablation table and latency below are retained from the original full evaluation. MiniLM reduces the flat list by 25.7%, below the proposed 40% target; app grouping yields fewer cards (103 versus MiniLM's 150). Zero observed incorrect MiniLM pairs on six synthetic test days is not a guarantee for real notifications.

## Main comparison (held-out)

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| Flat list (no grouping) | 1.000 | 0.000 | 0.000 | 0.000 | 0.000 | 0.000 | 1.000 |
| By app (simplified baseline) | 0.286 | 0.233 | 0.257 | 0.249 | 0.490 | 0.000 | 0.492 |
| tfidf + signals (online) | 0.871 | 0.241 | 0.378 | 0.374 | 0.223 | 0.500 | 0.967 |
| minilm + signals (online) | 1.000 | 0.328 | 0.494 | 0.491 | 0.257 | 0.484 | 1.000 |
| mpnet + signals (online) | 0.986 | 0.289 | 0.446 | 0.443 | 0.228 | 0.357 | 0.984 |
| Agglomerative: MiniLM, whole day | 0.986 | 0.281 | 0.437 | 0.434 | 0.252 | 0.412 | 0.984 |
| Gold (perfect grouping) | 1.000 | 1.000 | 1.000 | 1.000 | 0.530 | 0.971 | 1.000 |

## Train scores of the chosen settings

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| tfidf | 0.856 | 0.222 | 0.352 | 0.351 | 0.227 | 0.505 | 0.939 |
| minilm | 0.853 | 0.261 | 0.400 | 0.399 | 0.245 | 0.404 | 0.981 |
| mpnet | 0.856 | 0.238 | 0.373 | 0.372 | 0.240 | 0.357 | 0.972 |

## Ablation, MiniLM (held-out)

| method | precision | recall | f1 | ari | clutter | cross_app | noise_iso |
|---|---|---|---|---|---|---|---|
| text only | 1.000 | 0.051 | 0.098 | 0.097 | 0.050 | 0.375 | 1.000 |
| + keywords | 0.915 | 0.257 | 0.401 | 0.398 | 0.218 | 0.370 | 0.967 |
| + keywords + people | 1.000 | 0.304 | 0.467 | 0.464 | 0.238 | 0.448 | 1.000 |
| + keywords + people + time | 1.000 | 0.328 | 0.494 | 0.491 | 0.257 | 0.484 | 1.000 |
| all signals, best-member link | 1.000 | 0.300 | 0.462 | 0.459 | 0.233 | 0.500 | 1.000 |

## Chosen settings

```json
{
 "tfidf": {
  "tau": 0.85,
  "alpha": 1.0,
  "beta": 0.6,
  "gamma": 0.2,
  "delta": 0,
  "close_h": 24,
  "link": "avg"
 },
 "minilm": {
  "tau": 0.95,
  "alpha": 1.0,
  "beta": 0.4,
  "gamma": 0.4,
  "delta": 0.1,
  "close_h": 24,
  "link": "avg"
 },
 "mpnet": {
  "tau": 0.8,
  "alpha": 1.0,
  "beta": 0.2,
  "gamma": 0.2,
  "delta": 0,
  "close_h": 24,
  "link": "avg"
 }
}
```

## Latency (laptop CPU)

Historical component timings: feature extraction and pairwise-matrix construction are excluded. These measurements are not end-to-end mobile latency. Whole-day agglomerative clustering is a comparison baseline, not a theoretical upper bound.

- Embedding (MiniLM, one notification at a time): 9.5 ms
- Grouping decision: 0.025 ms
- Total: about 9.5 ms per notification

Figure: `sweep.png`. Raw sweep: `sweep.csv`. Wrong merges and splits: `errors.md`.
