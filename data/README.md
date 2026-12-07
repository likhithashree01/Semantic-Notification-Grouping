# Data

Fictional phone-notification histories with labeled topics. Every file is built by one script from readable text sources.

```text
v1/source/train_histories.txt       ┐
v1/source/validation_histories.txt  ├─→ python -m data.generate → v1/histories/*.json
v1/source/test_histories.txt        ┘                             v1/histories.json
                                                                  v1/notifications.jsonl
                                                                  v1/STATS.md
```

Run `python -m data.generate` from the project root. It needs only Python, and the fixed seed (518) means every run builds the same data.

## Splits

| Split | People | Notifications | Used for |
| --- | ---: | ---: | --- |
| Train | 35 | 1,236 | Fitting TF-IDF and keyword weights |
| Validation | 13 | 261 | Choosing grouping settings |
| Test | 8 | 198 | Final evaluation, run once |

Each person belongs to exactly one split. `person-43` to `person-48` were the original test set. They were looked at during development, so they were moved to validation. The current test set, `person-49` to `person-56`, was written on December 6, 2026, after the engine was frozen. It was written by a separate AI agent that had only the format and labeling rules below.

## Source format

```text
@history person-41 2026-12-07 train
@persona Mira Das: fictional student
@noise 0.5

# worksheet-a | Calculus worksheet A
09:00 | Canvas | MAT 220 | Worksheet A | Integration worksheet due Tuesday. |
+1/09:00 | Todoist | | Worksheet A | Submit the integration worksheet. | A
```

- `@history`: person ID, start date, and split. A history can span several days, and `+1/09:00` means 9 AM the next day.
- `@noise`: the target share of unrelated notifications. Background filler (promotions, news, one-time codes) is added to reach it.
- `# topic-id | description`: starts a topic. All messages under it belong together.
- `# none`: unrelated messages; each one is its own group.
- `# ambiguous`: messages that can't be assigned from their text. They aren't scored.
- Message fields: `time | app | sender | title | body | A`. A final `A` means the message asks the user to do something.

A topic is one specific event, purchase, bill, appointment, assignment, or task. The same app, sender, or employer alone doesn't make two messages one topic.

## Generated fields

| Field | Meaning |
| --- | --- |
| `id`, `history_id` | Notification ID and person |
| `timestamp` | Arrival time (America/New_York) |
| `app`, `app_type`, `sender`, `title`, `body` | What the phone shows |
| `gold_group` | Topic label: `"none"` for unrelated, `null` for ambiguous |
| `needs_action` | Whether the message asks for an action |
| `kind` | Authored topic, unrelated message, ambiguous message, or background filler |

The prototype data in `prototype/data/` leaves out the labels.

## Review

`source/label_review.csv` lists 94 label corrections made while reviewing the train and validation data, and `source/review_summary.csv` records the review of those 48 people. The new test set has not had a separate human label review.

## Limitations

The messages are AI-assisted and mostly in English. Labels were reviewed but not checked by independent annotators. The test set is small and is not a sample of real users' notifications.
