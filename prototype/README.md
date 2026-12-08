# Notification prototype

This static browser app replays decisions from `engine/export.py`. It preserves original notification text and compares a simplified app-grouping baseline with semantic topic grouping. No model or external service runs in the browser.

## Start

From the project root:

```bash
python3 -m http.server 8000 --bind 127.0.0.1 -d prototype
```

Open http://localhost:8000. For a phone on the same trusted Wi-Fi, omit `--bind 127.0.0.1` and use the computer's LAN address. The application works over ordinary local HTTP, including session ID generation.

## Demo controls

The default demo loads history `person-09` with all notifications visible. **See a cross-app example** expands one shared activity in both views. **Replay history** restarts a completed history, **Show all** reveals the complete history, and **Reset history** clears flags, corrections, and dismissals and resets the clock.

Open a card to read original titles, senders, bodies, and timestamps. Both grouped views show two preview lines when collapsed. Each pane has independent flags and dismissals. Topic items support **Not related**, **Move to…**, and **Restore original group**. Dismissals and corrections provide a ten-second Undo action. Reset restores the complete original state.

**Why grouped?** shows shared words and sender/channel cues recorded at the original join. These are historical model signals, not a guarantee that the current group is correct. A manually edited group says so. Corrections do not retrain the model.

Each pane reports visible notifications, grouped cards, single notifications, and dismissals. Card counts describe the current view, not grouping accuracy: a topic view can split unrelated messages from the same app. The date range identifies multi-day histories, and the phone date advances during replay.

## URL options

| URL | Behavior |
| --- | --- |
| `/` | Two-view demo; complete history `person-09` |
| `/?history=person-10` | Demo with the second study scenario |
| `/?mode=study&cond=topic&history=person-09&pid=P01` | One topic view; starts before the first arrival |
| `/?mode=study&cond=app&history=person-10&pid=P01` | One app view |
| `/?mode=study&cond=topic&history=person-09&pid=P01&show=all` | New study session with the complete history visible |

`speed` is real seconds per simulated hour, clamped to 1–60 (default 10). Invalid history IDs fall back to `person-09`. A restored study session keeps its saved progress, even if `show=all` is in the URL.

## Session logging

On mobile, tap the status-bar clock three times quickly to reveal facilitator controls. They are visible directly on desktop. Enter an optional task label, choose **Start task**, then **End task**. Only one task can be active at a time. Task-end events include duration in milliseconds and the flagged IDs. Restarting or changing histories cancels an active task explicitly.

**Download log** saves versioned JSON with participant ID, condition, history ID, session ID, and timestamped events. Expansions, explanations, flags, dismissals, correction destinations, undo, replay actions, and task boundaries are recorded. The download event is included in the export. Logs and interface state are retained separately for each participant/condition/history. A reload restores progress and an active task, while replay stays paused; task duration includes time spent reloading. A `session_resume` event allows analysts to identify interrupted sessions.

Browser storage is local to that browser and origin (host and port). Changing the server port or using another browser does not carry sessions over. If storage is unavailable, the interface warns you; download logs before leaving. Use a new participant ID for a separate session. Do not place real names in participant IDs.

## Study design notes

Use `person-01` for practice. `person-09` and `person-10` are validation examples, not empirically matched study conditions; the revised data have different message counts and provisional action labels. Match task difficulty and independently review labels before a participant study. Do not compare raw task counts as if the conditions were equivalent. Multi-day examples such as `person-46` preserve elapsed time and show Day 2 in the clock.

Counterbalance all four sequences, repeating equally:

| Sequence | First session | Second session |
| --- | --- | --- |
| 1 | App / person-09 | Topic / person-10 |
| 2 | Topic / person-09 | App / person-10 |
| 3 | App / person-10 | Topic / person-09 |
| 4 | Topic / person-10 | App / person-09 |

Keep device, replay speed, instructions, and task wording consistent. The cross-app example shortcut is hidden in study mode. Gold topics and action answers are omitted from the browser payload; scoring uses `data/v1/histories/`. No study participants or outcome claims are supplied by the prototype.

“Why grouped?” includes shared activity references when those supported a join. Saved study state is scoped to both dataset and grouping-configuration fingerprints, so an engine update starts a separate study session instead of restoring obsolete automatic group assignments.
