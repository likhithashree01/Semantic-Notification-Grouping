# Notification prototype

This static browser app replays decisions from `engine/export.py`. It preserves original notification text and compares a simplified app-grouping baseline with semantic topic grouping. No model or external service runs in the browser.

## Start

From the project root:

```bash
python3 -m http.server 8000 --bind 127.0.0.1 -d prototype
```

Open http://localhost:8000. For a phone on the same trusted Wi-Fi, omit `--bind 127.0.0.1` and use the computer's LAN address. The application works over ordinary local HTTP, including session ID generation.

## Demo controls

The default demo loads day `d9` with all notifications visible. **See a cross-app example** expands one shared activity in both views. **Replay day** restarts a completed day, **Show all** reveals the complete day, and **Reset day** clears flags, corrections, and dismissals and resets the clock.

Open a card to read original titles, senders, bodies, and timestamps. Both grouped views show two preview lines when collapsed. Each pane has independent flags and dismissals. Topic items support **Not related**, **Move to…**, and **Restore original group**. Dismissals and corrections provide a ten-second Undo action. Reset restores the complete original state.

**Why grouped?** shows shared words and sender/channel cues recorded at the original join. These are historical model signals, not a guarantee that the current group is correct. A manually edited group says so. Corrections do not retrain the model.

## URL options

| URL | Behavior |
| --- | --- |
| `/` | Two-view demo; complete day `d9` |
| `/?day=d10` | Demo with the second study scenario |
| `/?mode=study&cond=topic&day=d9&pid=P01` | One topic view; starts before the first arrival |
| `/?mode=study&cond=app&day=d10&pid=P01` | One app view |
| `/?mode=study&cond=topic&day=d9&pid=P01&show=all` | New study session with the complete day visible |

`speed` is real seconds per simulated hour, clamped to 1–60 (default 10). Invalid days fall back to `d9`. A restored study session keeps its saved progress, even if `show=all` is in the URL.

## Session logging

On mobile, tap the status-bar clock three times quickly to reveal facilitator controls. They are visible directly on desktop. Enter an optional task label, choose **Start task**, then **End task**. Only one task can be active at a time. Task-end events include duration in milliseconds and the flagged IDs. Restarting or changing days cancels an active task explicitly.

**Download log** saves versioned JSON with participant ID, condition, day, session ID, and timestamped events. Expansions, explanations, flags, dismissals, correction destinations, undo, replay actions, and task boundaries are recorded. The download event is included in the export. Logs and interface state are retained separately for each participant/condition/day. A reload restores progress and an active task, while replay stays paused; task duration includes time spent reloading. A `session_resume` event allows analysts to identify interrupted sessions.

Browser storage is local to that browser and origin (host and port). Changing the server port or using another browser does not carry sessions over. If storage is unavailable, the interface warns you; download logs before leaving. Use a new participant ID for a separate session. Do not place real names in participant IDs.

## Study design notes

Use `d1` for practice and the equal-sized `d9` and `d10` scenarios for the two conditions. They each have 40 notifications but differ in action labels (9 versus 7), so triage should be scored with precision and recall, not raw counts. Content difficulty is not empirically matched.

Counterbalance all four sequences, repeating equally:

| Sequence | First session | Second session |
| --- | --- | --- |
| 1 | App / d9 | Topic / d10 |
| 2 | Topic / d9 | App / d10 |
| 3 | App / d10 | Topic / d9 |
| 4 | Topic / d10 | App / d9 |

Keep device, replay speed, instructions, and task wording consistent. The cross-app example shortcut is hidden in study mode. Gold topics and action answers are omitted from the browser payload; scoring uses `data/v1/days/`. No study participants or outcome claims are supplied by the prototype.
