# Prototype

A static web page that replays one person's notifications on a simulated phone. The same notifications are shown two ways, side by side: **grouped by app**, like today's phones, and **grouped by topic**, using our engine. The groups come from `engine/export.py`; no model runs in the browser.

## Start

From the project root:

```bash
python3 -m http.server 8000 --bind 127.0.0.1 -d prototype
```

Open http://localhost:8000. It opens on `person-09`'s full history.

## What you can do

- **See a cross-app example**: opens one topic in both views, to show how the app view splits it.
- **Replay history**: watch notifications arrive on a fast clock. **Show all** jumps to the end, and **Reset history** clears everything.
- **Open a card** to read each original message, with its sender and time.
- **Why grouped?** shows the shared words, people, and reference numbers behind a join.
- **Fix a group**: on any topic item, use **Not related**, **Move to…**, or **Restore original group**. Dismissing an item and making corrections can be undone for 10 seconds.
- **Flag** an item, for example to mark it as needing action.

Each view keeps its own flags and dismissals. Corrections change only the display.

## URL options

| Example | Effect |
| --- | --- |
| `/?history=person-10` | Load a different person |
| `/?speed=30` | Real seconds per simulated hour (1–60, default 10) |

## Files

| File | Contents |
| --- | --- |
| `index.html`, `style.css`, `app.js` | The page |
| `data/` | One JSON file per person, written by `engine/export.py` |
| `tests/browser_smoke.py` | Browser tests: `python prototype/tests/browser_smoke.py` |
