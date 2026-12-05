# Notification datasets

The project contains a frozen version 1 benchmark and a new version 2 synthetic challenge pipeline. Version 2 strengthens generation contracts, corner-case coverage, split isolation, temporal handling, and annotation review. It does not claim independent human validation or exhaustive real-world coverage.

Quick links: [folder structure](#start-here) · [generation](#build-version-2) · [annotation guide](#annotation-guide) · [coverage and limits](#coverage-and-limits)

## Start here

This folder contains both the code that creates synthetic notifications and the resulting datasets used for development and evaluation. It is not only training data. Training records fit TF-IDF features and support parameter selection; validation and test records assess grouping behavior. Sentence-embedding models are pretrained, not trained from scratch here.

```text
data/
├── README.md              # Start here
├── generate.py            # Current generator command
├── catalog/               # Authored scenario and background templates
├── pipeline/              # Generation, validation, audits, and review tools
├── v2/                    # Current generated challenge dataset and manifests
├── v1/                    # Original baseline: source text, records, statistics
└── legacy.py              # Rebuild the original baseline
```

To understand how data is authored, start with `catalog/scenarios.json`. To inspect generated records, read the release path in `v2/CURRENT`, then open a file in that release's `days/` folder. Its `inputs/` folder contains the same notifications without proposed answers. See **Release contents** below for the other files. Generated release files should not be edited manually.

`v1/` remains necessary because the current browser demo and published baseline results use it. It is kept separate from `v2/` so the two datasets cannot be mistaken for one another. Human review exports, when created, go into the Git-ignored `reviews/` folder.

## Build version 2

```bash
python -m data.generate
python -m data.generate --check
python -m data.generate --seed 518 --variants 3 --output data/v2
python -m engine.benchmark_v2 --method tfidf
```

Only the Python standard library is needed for generation; the benchmark uses the engine dependencies. `python data/generate.py` is also supported. `--variants` accepts 1–20, and the seed is an unsigned 64-bit integer. No network calls or external time-distribution CSV are needed for version 2. The v1 CSV's provenance was not established, so v2 uses declared synthetic timing assumptions.

Each successful build writes a content-addressed directory under `data/v2/releases/`. `data/v2/CURRENT` is atomically replaced after validation. Existing releases are not overwritten. Invalid input, incomplete writes, and detected corruption leave the previous pointer intact. Regenerating identical inputs with the same generator produces identical bytes and the same release ID. This provides process-failure protection, not a guarantee against hardware failure or malicious edits to both data and hashes.

## Code structure

| Path | Purpose |
| --- | --- |
| `catalog/scenarios.json` | Explicit activity identities, proposed labels, rationales, timestamps, coverage tags, and split/family assignments |
| `catalog/noise.json` | Separate background-template pools for training, validation, and synthetic challenge testing |
| `pipeline/schema.py` | Strict typed source contracts, unknown-field rejection, offset-aware timestamps, and actionable errors |
| `pipeline/build.py` | Per-session deterministic randomness, stable record IDs, original-text preservation, and release publication |
| `pipeline/audit.py` | Structural checks, family split isolation, normalized-text overlap, and coverage summaries |
| `pipeline/review.py` | Blind annotation forms and two-reviewer disagreement reports |
| `generate.py` | Build/check command-line entry point |
| `legacy.py` | Frozen v1 generation implementation for reproducing the original benchmark |

## Release contents

- `notifications.jsonl`: original visible fields plus proposed annotations, provenance, and coverage tags.
- `days.json` and `days/*.json`: engine-compatible session metadata and chronological records. The legacy field `day` names a **session**, which may span midnight or multiple days.
- `inputs/*.json`: model-facing records with labels, rationales, tags, family names, split membership, and action answers removed.
- `review.jsonl`: proposed labels and blank reviewer slots, for adjudication bookkeeping. Use the separate blind export command in the [annotation guide](#annotation-guide) for independent review.
- `audit.json`: counts by split/status, observed coverage, normalized overlap, and review status.
- `manifest.json`: seed, generator version, source/code hashes, file checksums, and record/session counts. No clock-dependent generation timestamps are inserted.

Activity and notification IDs are namespaced by stable scenario/session keys. Adding or reordering other isolated scenarios does not renumber an existing record. Changing the seed changes surface values, not record slot identity; the release ID distinguishes revisions. Mixed workloads deliberately change when their constituent catalog changes.

## Scenarios and workloads

The catalog includes 34 scenario families. The default build contains 1,118 notifications in 111 sessions across 57 session coverage tags (482 train, 257 validation, 379 synthetic test records). Each family produces deterministic variants; these are correlated examples, not additional independent authors. A family belongs to only one split. Mixed streams combine multiple activities within the same split, at quiet, balanced, and noisy background loads. Profile targets are approximately 10%, 35%, and 65% added background traffic, subject to integer rounding. They are not fixed gold-singleton percentages.

Background template pools are split-specific. Repeated identical background alerts within a session are explicitly labeled as redeliveries of one generated event, rather than falsely labeling identical copies as unrelated. Repeated-template workload results should be reported separately from isolated scenario results; high aggregate scores can be dominated by easy duplicate matches.

All chronology uses explicit-offset receipt timestamps normalized to UTC. A separate occurrence timestamp models delayed delivery. New York local timestamps are generated with IANA time-zone rules, including the repeated fall-back hour and skipped spring-forward hour. Exact timestamp ties have a deterministic source-key/ID ordering; arrival sequence is not inferred from message wording.

Overlap checks normalize Unicode, whitespace, case, numeric substitutions, and URLs before comparing title/body text across splits. This catches exact and simple templated overlap; it does not prove semantic independence. No independent author, human agreement score, or real-device observation is claimed.

## Evaluation and review

Follow [the annotation guide below](#annotation-guide) before describing labels as validated. Resolved, standalone, and ambiguous are distinct statuses. Standard metrics reject ambiguous records unless the caller explicitly masks them. `engine.benchmark_v2` keeps ambiguous arrivals in the stream and masks them only for labeled-pair scoring. It also records full-stream card counts and exclusion counts.

The v2 benchmark applies the saved v1 operating point without tuning. It writes `results/v2-benchmark.json`, preserving the original evaluation. It supports TF-IDF, MiniLM, and MPNet; neural models may download on first use. Results are diagnostic, not evidence that the model is newly optimized for version 2.

The browser demo, `results/config.json`, and original reports still use version 1. Replacing them with v2 results requires an explicit model-selection/evaluation step; new data does not retroactively validate old metrics.

## Reproduce version 1

```bash
python -m data.legacy
python -m engine.export
python -m engine.verify
```

The original source text, records, and statistics are grouped under `v1/`; their contents remain unchanged. Version 1 has 1,400 notifications, 40 fictional days, 238 topics, and 420 standalone records. Its 34 training days contain 1,198 records; six held-out days contain 202. Existing source notes disclose Claude-assisted drafting. Human label review and independent held-out authorship are not established. Version 1 includes repeated background text across splits and ambiguous activity boundaries; retain it as the published baseline, not as the final quality standard.

The legacy generator embeds the 24 hourly timing weights previously read from `ao-news-push-index-2025-2026.csv`; the unused remainder of that CSV has been removed. This preserves the original generated records without an external file dependency. The CSV’s provenance was not verified, so these weights should not be presented as validated real-world behavior. Version 2 does not use them.

## Annotation guide

The annotation unit is a received notification. A topic is one identifiable activity instance: one assignment, purchase, appointment, incident, booking, or explicitly continuous project task. App, person, organization, course, shared keyword, and time proximity alone do not establish a topic.

### Decisions

- **Resolved:** visible content or earlier explicit context identifies one activity. Assign a local topic label. Different spellings of the same activity may share a label when the relationship is supported.
- **Standalone:** the content describes a self-contained alert with no related activity in the session. Leave topic null. Two standalone items are not one group.
- **Ambiguous:** content is missing, truncated, generic, or compatible with several activities. Leave topic null and describe the missing evidence. Do not guess from the generator's intent.

Corrections, cancellations, and changed meeting times remain part of the original activity. Distinct dated occurrences of a recurring meeting receive different labels. Homework 2 and homework 3 are distinct, even in the same course. A general promotion is separate from a specific purchase. Literal redeliveries of the same known event belong together and retain distinct notification IDs.

Annotate at the specificity supported by visible evidence. Where two reasonable interpretations remain, mark ambiguity instead of silently choosing a broad topic. The synthetic catalog provides proposed author intent; it is not an independent human answer key.

### Independent review

1. Generate a blind form with `python -m data.pipeline.review --output data/reviews/review-a.jsonl`. Generate a second form for a different reviewer. Each line includes original visible content and a blank `annotation` object; proposed gold labels and generator rationales are omitted.
2. Review whole sessions in timestamp order. Fill every annotation's `reviewer`, `status`, `topic`, and `rationale`. Use pseudonymous reviewer IDs. Keep all record IDs unchanged. Reviewers should work separately before discussion.
3. Compare with `python -m data.pipeline.review --reviewer-a data/reviews/review-a.jsonl --reviewer-b data/reviews/review-b.jsonl --output data/reviews/agreement.json`.
4. Inspect status and pairwise grouping disagreements. Different literal topic names are accepted when partitions agree. The report includes raw pair agreement and Cohen’s kappa on related/unrelated pairs. Raw agreement can be dominated by unrelated pairs; kappa is null when the marginals are degenerate. Pairs within a session are dependent, so neither statistic alone establishes annotation validity.
5. Resolve disagreements with written rationale. Preserve both original annotations. Correct source scenarios only through an explicit reviewed revision; neither the comparison tool nor generator silently promotes a proposal to human-validated truth.

An independent reviewer must also check `needs_action`: it means a request requiring a response or action, not simply an interesting update. Null means the action requirement cannot be determined. The current comparison tool concerns grouping labels; action-label adjudication must be recorded separately.

### Evaluation boundaries

Ambiguous records remain in the model's incoming stream because they can influence grouping. They are removed only when calculating primary labeled-pair metrics. Count and report their exclusion. Report display-card counts over the full stream separately; a complete gold-card count is undefined when activities are ambiguous.

Use training data for fitting feature statistics and validation data for choosing model settings. Keep a final independently authored test set untouched until those choices are frozen. The shipped `test` partition is a synthetic challenge partition with disjoint scenario/template families, not an independently authored final test. We authored and inspected it during development.

## Coverage and limits

Coverage tags identify deliberately authored fixtures. A tag's presence is not a measured model success. The generated audit reports actual session counts per tag; the benchmark reports performance separately by split and tagged session slice. Slices overlap and are not independent statistical samples.

| Category | Included cases | Expected annotation or handling |
| --- | --- | --- |
| Cross-app identity | Email/chat/calendar, payments, delivery, support | Same specific activity can cross applications |
| False similarities | Same sender, app, amount, course, shared word, look-alike company | Different activities remain separate |
| Event changes | Reschedule, cancellation, explicit correction, negation | Changes remain with the original event |
| Repetition | Same-event redelivery, recurring dated appointments | Retain duplicate observations; separate dated occurrences |
| Sparse evidence | Empty title, empty body, missing sender, generic reply, hidden preview, truncation, multiple candidates | Preserve content; explicitly mark unresolvable assignments ambiguous |
| Text robustness | Unicode names, accents, emoji, multiline text, URL, literal HTML | Preserve originals without executing markup or fetching URLs |
| Language | One Spanish/English reservation example | A challenge fixture, not broad multilingual validation |
| Arrival timing | Equal timestamps, burst, delayed occurrence, long gap, midnight, multi-day | Stable receipt order, explicit occurrence/receipt distinction |
| Time zones | Fall-back repeated hour, spring-forward skipped hour | UTC elapsed time with explicit offsets and IANA local display |
| Workload | Empty stream, singleton, isolated activities, interleaved mixed streams, three background loads | No fixed assumption of 3–10 messages or 30% noise |
| Source failures | Unknown fields, missing fields, malformed values, invalid dates/offsets, bad topic references, duplicate keys | Fail before publication with a validation error |
| Integrity failures | Duplicate IDs, inconsistent split, corrupted artifact, traversal in manifest/pointer, interrupted publication | Reject release; preserve the last valid CURRENT pointer |
| Split integrity | Family overlap, normalized title/body overlap | Fail build on cross-split overlap; report assumptions |
| Annotation integrity | Unknown/missing/duplicate IDs, same reviewer twice, invalid status/topic combinations | Reject invalid review input; never fabricate adjudication |

### Limits requiring additional work

- Independent people must review labels and author a new final test set. AI-authored variants and different prose styles do not establish independence.
- Real notification histories, interactions with actual operating systems, contact identity resolution, attachments, encrypted content, and notification permissions are not simulated comprehensively.
- The current source schema allows up to 20,000 characters per text field; malformed or oversized input is rejected. This is a software boundary, not an empirically derived typical length.
- Cross-split semantic paraphrase similarity and near-duplicate entity substitutions require further review beyond the deterministic normalized-text check.
- Single-topic partitions cannot faithfully express a notification about two activities. Such cases should be annotated ambiguous under this schema or modeled explicitly in a future multi-label extension.
- The catalog focuses on English with a small language challenge. It does not establish language coverage, demographic representativeness, or unbiased performance.
- Workload templates repeat within a split. Report duplicate behavior and isolated/mixed workloads separately rather than treating every generated message as an independent observation.
- The pipeline checks timestamp semantics and deterministic ordering. It does not claim to emulate mobile network latency distributions, daylight-saving rules in every location, or operating-system scheduling.

The purpose is to expose failure modes and make assumptions testable. A generator cannot guarantee coverage of every real-world corner case.
