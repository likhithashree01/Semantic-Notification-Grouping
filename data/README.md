# Notification dataset

Rebuild: `python3 data/generate.py` (stdlib only, seeded, deterministic).

| File | What it is |
|---|---|
| `source/train_days.txt` | Handwritten threads for 34 training days: d1–d8, d11–d29, d34–d40 (tune τ and weights here only) |
| `source/heldout_days.txt` | 6 held-out days (d9, d10, d30–d33), terser writing style; never tune on these. d9 and d10 are matched, so they double as **Day A / Day B** in the user study |
| `generate.py` | Parses the sources, adds ~30% standalone noise, validates, writes outputs |
| `notifications.jsonl` | All records (plan schema + `split`, `kind`) |
| `days/<day>.json` | One time-ordered file per day; this is what the prototype replays |
| `days.json` | Persona, split, and thread labels per day |
| `STATS.md` | Counts per day, app type, and kind |

## Record
```json
{"id": "n0003", "day": "d1", "split": "train", "timestamp": "2026-11-10T08:06:00",
 "app": "Gmail", "app_type": "email", "sender": "Priya Shah",
 "title": "Re: Capstone proposal draft", "body": "Left comments on section 3. ...",
 "gold_group": "d1-capstone-proposal", "needs_action": true, "kind": "thread"}
```
`kind`: `thread` (belongs to a gold group), `trap` (handwritten standalone hard negative), `noise` (generated standalone: OTP, promo, news, system, social, fraud alert).

## Built-in hard cases (for the error analysis)
- **Shared word, different topic:** "budget" (capstone vs. Thanksgiving trip vs. Budget Office workshop, d1; club budget vs. spring break, d3); "lease" (d2); "interview" (hiring loop vs. user-research interviews, d7); two job processes at once (d8); "presentation" and "poster" traps (d9, d10).
- **Terse calendar items** that only join through an event title: "Event in 10 minutes · Capstone review", "In 10 min · 552 grp".
- **Entity look-alikes:** "Lumenly Skincare" vs. "Lumen Labs" (d1), "Orbit Media" vs. "Orbitly" (d8).
- **Same app, different threads:** Venmo, Messages, and Todoist items spread across threads (this is what breaks group-by-app).
- **Standalone item that still needs action:** fraud alerts asking for a YES/NO reply.

## Before using it in the report
1. **Hand-check every record.** The threads were drafted with an LLM (Claude), and the plan says to disclose this in the report.
2. **Held-out authorship:** d9–d10 are only *styled* differently. For a real generalization test, have a classmate write (or rewrite) them.
3. **Size:** 1,400 notifications over 40 days (1,198 train / 202 held-out), 238 threads, 30% standalone.
