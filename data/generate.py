"""Build the notification dataset.

Simple flow:
  1. Read the handwritten notifications from data/source/*.txt
  2. Add random junk (OTP codes, ads, news, system alerts) so ~30% of each day is junk
  3. Sort by time, give each notification an ID, label it
  4. Check for mistakes
  5. Save the files below

Outputs:

  data/notifications.jsonl   all records, one JSON object per line (plan schema + extras)
  data/days/<day>.json       one file per day, time-ordered (what the prototype replays)
  data/days.json             per-day metadata: persona, split, thread labels
  data/STATS.md              counts per day / app type / split

Run:  python3 data/generate.py          (stdlib only, deterministic)
"""
import csv
import json
import random
import re
from collections import Counter
from datetime import datetime, timedelta
from pathlib import Path

# ---- Settings ----
ROOT = Path(__file__).resolve().parent  # the data/ folder
SRC = ROOT / "source"  # where the handwritten text files live
CSV_PATH = ROOT.parent / "ao-news-push-index-2025-2026.csv"  # existing file; we only use its "news alerts per hour" data
SEED = 518  # fixed random seed, so every run gives the same data
NOISE_SHARE = 0.30  # 30% of each day should be junk (gold_group = "none")

# Every app must be listed here with its type (email, chat, ...).
# If you use a new app in the text files, add it here or the script will stop.
APP_TYPE = {
    # email
    "Gmail": "email", "Outlook": "email",
    # chat / messaging
    "Slack": "chat", "WhatsApp": "chat", "Discord": "chat", "Teams": "chat",
    "GroupMe": "chat", "Messenger": "chat",
    "Messages": "sms",
    # calendar / tasks / productivity
    "Calendar": "calendar", "Calendly": "calendar", "Partiful": "calendar",
    "Todoist": "task", "Jira": "task", "Canvas": "task",
    "GitHub": "work", "PagerDuty": "work", "Figma": "work", "Overleaf": "work",
    "Confluence": "work", "Dovetail": "work", "Greenhouse": "work", "Workday": "work",
    "Kronos": "work", "Google Forms": "work", "Google Sheets": "work", "QuickBooks": "work",
    "ClassDojo": "school", "TeamSnap": "school", "Remind": "school", "PowerSchool": "school",
    "Zoom": "work", "DocuSign": "work", "Google Docs": "work", "Homebase": "work",
    "Square": "finance", "Instacart": "shopping", "OpenTable": "food", "Evite": "calendar",
    "Eventbrite": "calendar", "Life360": "system",
    "Toast": "work", "Yelp": "social", "ShowingTime": "work", "Zillow": "work",
    "Quizlet": "school", "Brightwheel": "school", "Restaurant Depot": "shopping",
    "USCIS": "system", "FaceTime": "sms",
    "Clio": "work", "Benchling": "work", "KakaoTalk": "chat", "Shutterfly": "shopping",
    "Blick": "shopping", "Garmin": "health", "Opera PMS": "work", "StreetEasy": "work",
    "CapCut": "media", "SoundCloud": "media", "Transit Ops": "work",
    "ESPN Fantasy": "media", "Google Classroom": "school", "LINE": "chat", "Procore": "work",
    "athenaOne": "work", "ClassPass": "health", "Frame.io": "work", "Zara": "shopping",
    # money
    "Venmo": "finance", "Chase": "finance", "Zelle": "finance", "Splitwise": "finance",
    "Wallet": "finance", "Apple Pay": "finance", "Stripe": "finance",
    # shopping / delivery / travel / services
    "Amazon": "shopping", "Etsy": "shopping", "Zappos": "shopping", "Best Buy": "shopping",
    "Chewy": "shopping", "Ticketmaster": "shopping", "Target": "shopping", "Sephora": "shopping",
    "Old Navy": "shopping",
    "UPS": "delivery", "FedEx": "delivery", "USPS": "delivery",
    "DoorDash": "food", "Uber Eats": "food", "Starbucks": "food",
    "United": "travel", "Airbnb": "travel", "Uber": "travel",
    "CVS": "health", "MyChart": "health", "Mindbody": "health", "Strava": "health",
    "Optimum": "utility", "Common Desk": "utility",
    # social / media / news / system
    "Instagram": "social", "LinkedIn": "social", "Facebook": "social", "TikTok": "social",
    "Reddit": "social", "YouTube": "social",
    "Spotify": "media", "Netflix": "media", "Duolingo": "media",
    "News": "news",
    "Settings": "system", "Battery": "system", "Photos": "system", "Screen Time": "system",
    "iCloud": "system", "Find My": "system", "Weather": "system", "Google": "system",
    "Microsoft": "system",
}

# ---- Junk notification templates ----
# Each row: (category, app, title, message, needs_action)
# {otp}, {handle}, {n}, {amt} get filled with random values.
NOISE = [
    ("otp", "Chase", "Chase", "Your one-time code is {otp}. Don't share it with anyone.", False),
    ("otp", "Google", "Google", "G-{otp} is your Google verification code.", False),
    ("otp", "Microsoft", "Microsoft", "Use {otp} to verify your Microsoft account.", False),
    ("otp", "Instagram", "Instagram", "{otp} is your Instagram code.", False),
    ("otp", "Venmo", "Venmo", "Venmo code: {otp}. Never share this code.", False),
    ("otp", "DoorDash", "DoorDash", "Your DoorDash verification code is {otp}", False),
    ("promo", "Target", "Target", "Circle Week starts now: up to 40% off home essentials", False),
    ("promo", "Sephora", "Sephora", "Your Beauty Insider points expire soon ✨", False),
    ("promo", "DoorDash", "DoorDash", "$0 delivery fee on orders over $15 tonight", False),
    ("promo", "Starbucks", "Starbucks", "Double Star Day! Earn 2x Stars until 2 PM", False),
    ("promo", "Old Navy", "Old Navy", "Cozy season sale: 50% off sweaters", False),
    ("promo", "Uber", "Uber", "Save 20% on your next 3 rides this weekend", False),
    ("promo", "Uber Eats", "Uber Eats", "Hungry? Get $10 off your next order", False),
    ("promo", "Amazon", "Amazon", "Deal of the day: Echo Dot for $22.99", False),
    ("promo", "Duolingo", "Duolingo", "🦉 Time for your Spanish lesson! Keep your {n}-day streak", False),
    ("promo", "Spotify", "Spotify", "Try Premium Family free for 1 month", False),
    ("news", "News", "AP News", "Storm system brings heavy rain to the Northeast through Friday", False),
    ("news", "News", "CNN", "Supreme Court agrees to hear major data privacy case", False),
    ("news", "News", "Reuters", "Oil prices dip as supply concerns ease", False),
    ("news", "News", "NYT", "Opinion: The case for a four-day school week", False),
    ("news", "News", "ESPN", "Knicks win in overtime behind 41-point night", False),
    ("news", "News", "BBC News", "Scientists report record low sea ice for November", False),
    ("news", "News", "The Verge", "Apple announces new accessibility features", False),
    ("news", "News", "NPR", "Measles cases rise in three states, health officials say", False),
    ("news", "News", "WSJ", "Stocks close mixed as investors weigh jobs data", False),
    ("news", "News", "Newsday", "LIRR delays expected this weekend for track work", False),
    ("news", "News", "Guardian", "Museum returns looted artifacts after decades-long dispute", False),
    ("news", "News", "Bloomberg", "Chipmaker shares jump on strong earnings forecast", False),
    ("system", "Settings", "Software Update", "iOS 27.1 is available. Install tonight?", False),
    ("system", "Battery", "Low Battery", "20% battery remaining", False),
    ("system", "Photos", "Photos", "You have a new memory: \"Fall Weekends\"", False),
    ("system", "Screen Time", "Screen Time", "Your screen time was down {n}% last week, averaging 4h 12m a day.", False),
    ("system", "iCloud", "iCloud", "iCloud storage is almost full", False),
    ("system", "Find My", "Find My", "AirPods Pro left behind", False),
    ("system", "Weather", "Weather", "Rain starting around 4 PM", False),
    ("system", "Weather", "Weather", "Wind advisory in effect until 8 PM", False),
    ("social", "Instagram", "Instagram", "{handle} liked your photo", False),
    ("social", "Instagram", "Instagram", "{handle} and {n} others liked your story", False),
    ("social", "LinkedIn", "LinkedIn", "{handle} viewed your profile", False),
    ("social", "TikTok", "TikTok", "{handle} posted a new video", False),
    ("social", "Reddit", "Reddit", "Trending in r/AskNYC: Best bagel in Queens?", False),
    ("social", "YouTube", "YouTube", "New from a channel you follow: \"I tried every pizza in NYC\"", False),
    ("fraud", "Chase", "Chase Fraud Alert", "Did you make a ${amt} purchase at SHELL OIL? Reply YES or NO.", True),
]
# How often each junk type is picked (news most, fraud alerts rarely)
CATEGORY_WEIGHTS = {"news": 0.28, "promo": 0.24, "system": 0.18, "otp": 0.14, "social": 0.13, "fraud": 0.03}
# Fake usernames for "X liked your photo" style junk
HANDLES = ["sana.k", "jdev_22", "mila.paints", "the.real.tony", "nyc.eats", "kev_runs", "lucy_in_bk", "omg.its.ari"]


def us_hour_weights():
    """Read from the CSV how common news alerts are at each hour (US).
    Used to pick realistic times for junk. If the CSV is missing, all hours are equal."""
    w = [1.0] * 24  # one weight per hour, 0–23
    if CSV_PATH.exists():
        with open(CSV_PATH, newline="") as f:
            for row in csv.reader(f):
                # rows look like: local_hour_share_pct,US,<timezone>,<hour>,<percent>
                if row[0] == "local_hour_share_pct" and row[1] == "US":
                    w[int(row[3])] = float(row[4])
    return w


# ---- Step 1: read the text files ----
# A notification line starts with a time, like "08:30 | Gmail | ..."
LINE = re.compile(r"^(\d{2}:\d{2})\s*\|(.*)$")


def parse(path):
    """Turn one text file into a list of days, each with its notifications."""
    days, day, group = [], None, None  # day = current day, group = current topic
    for ln, raw in enumerate(path.read_text().splitlines(), 1):
        line = raw.strip()
        if not line or (line.startswith("#") and not re.match(r"^# [a-z0-9-]+ \|", line)):
            continue  # skip empty lines and comments
        where = f"{path.name}:{ln}"
        if line.startswith("@day"):  # start of a new day
            _, did, date, split = line.split()
            day = {"day": did, "date": date, "split": split, "persona": "", "threads": {}, "items": []}
            days.append(day)
        elif line.startswith("@persona"):  # who this day is about
            day["persona"] = line[len("@persona"):].strip()
        elif line.startswith("#"):  # start of a new topic, e.g. "# taco-night | Taco night"
            slug, label = [p.strip() for p in line[1:].split("|", 1)]
            group = slug
            if slug != "none":
                day["threads"][f"{day['day']}-{slug}"] = label
        else:  # a notification line: time | app | sender | title | message | A
            m = LINE.match(line)
            assert m, f"{where}: unparseable line: {raw}"
            parts = [p.strip() for p in line.split("|")]
            assert len(parts) == 6, f"{where}: expected 6 fields, got {len(parts)}"
            t, app, sender, title, body, flag = parts
            assert app in APP_TYPE, f"{where}: unknown app {app!r} (add it to APP_TYPE)"
            assert flag in ("", "A"), f"{where}: last field must be empty or A"
            # Topic "none" = trap (looks related but is not). Others belong to a topic.
            day["items"].append({
                "time": t, "app": app, "sender": sender, "title": title, "body": body,
                "gold_group": "none" if group == "none" else f"{day['day']}-{group}",
                "needs_action": flag == "A", "kind": "trap" if group == "none" else "thread",
            })
    return days


# ---- Step 2: make junk notifications ----
def make_noise(day, n, rng, hour_w):
    """Make n random junk notifications for one day."""
    by_cat = {}  # group templates by category
    for entry in NOISE:
        by_cat.setdefault(entry[0], []).append(entry)
    cats, weights = zip(*CATEGORY_WEIGHTS.items())
    used, out = set(), []  # used = templates already picked today (no repeats)
    while len(out) < n:
        cat = rng.choices(cats, weights)[0]  # pick a category, e.g. "news"
        pool = [e for e in by_cat[cat] if (e[1], e[3]) not in used]
        if not pool:
            continue
        _, app, title, body, act = rng.choice(pool)
        used.add((app, body))
        # fill in random OTP code, username, numbers
        body = body.format(otp=f"{rng.randint(0, 999999):06d}", handle=rng.choice(HANDLES),
                           n=rng.randint(3, 60), amt=f"{rng.randint(12, 95)}.{rng.randint(0, 99):02d}")
        hour = rng.choices(range(7, 24), hour_w[7:24])[0]  # pick a time 7am–11pm, busy hours more likely
        out.append({"time": f"{hour:02d}:{rng.randint(0, 59):02d}", "app": app, "sender": "",
                    "title": title, "body": body, "gold_group": "none",
                    "needs_action": act, "kind": "noise"})
    return out


# ---- Steps 3–5: build, check, save ----
def main():
    hour_w = us_hour_weights()
    days = parse(SRC / "train_days.txt") + parse(SRC / "heldout_days.txt")

    records, meta, nid = [], [], 0  # all notifications, day info, ID counter
    day_outputs = {}
    for d in days:
        # How much junk to add so junk is ~30% of the day (traps count as junk)
        thread_items = [i for i in d["items"] if i["kind"] == "thread"]
        traps = [i for i in d["items"] if i["kind"] == "trap"]
        target_none = round(len(thread_items) * NOISE_SHARE / (1 - NOISE_SHARE))
        rng = random.Random(f"{SEED}-{d['day']}")  # per-day seed: adding days never changes other days
        items = d["items"] + make_noise(d, max(0, target_none - len(traps)), rng, hour_w)
        items.sort(key=lambda i: i["time"])  # put the day in time order
        base = datetime.fromisoformat(d["date"])
        day_records = []  # final records for this day
        for it in items:
            nid += 1
            hh, mm = map(int, it["time"].split(":"))
            day_records.append({
                "id": f"n{nid:04d}", "day": d["day"], "split": d["split"],
                "timestamp": (base + timedelta(hours=hh, minutes=mm)).isoformat(timespec="seconds"),
                "app": it["app"], "app_type": APP_TYPE[it["app"]], "sender": it["sender"],
                "title": it["title"], "body": it["body"],
                "gold_group": it["gold_group"], "needs_action": it["needs_action"], "kind": it["kind"],
            })
        records += day_records
        meta.append({"day": d["day"], "date": d["date"], "split": d["split"], "persona": d["persona"],
                     "threads": d["threads"], "n": len(day_records)})
        day_outputs[d["day"]] = day_records

    validate(records, meta)  # stop here if anything is wrong
    # Validate the complete dataset before changing existing output files.
    (ROOT / "days").mkdir(exist_ok=True)
    for day_id, day_records in day_outputs.items():
        (ROOT / "days" / f"{day_id}.json").write_text(json.dumps(day_records, indent=1, ensure_ascii=False))
    with open(ROOT / "notifications.jsonl", "w") as f:
        for r in records:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    (ROOT / "days.json").write_text(json.dumps(meta, indent=1, ensure_ascii=False))
    write_stats(records, meta)


def validate(records, meta):
    """Check for mistakes. If a check fails, the script stops with a message."""
    ids = [r["id"] for r in records]
    assert len(ids) == len(set(ids)), "duplicate ids"
    for m in meta:
        rs = [r for r in records if r["day"] == m["day"]]
        ts = [r["timestamp"] for r in rs]
        assert ts == sorted(ts), f"{m['day']}: not time-ordered"  # times must be in order
        sizes = Counter(r["gold_group"] for r in rs if r["gold_group"] != "none")
        for g, c in sizes.items():
            # each topic must have 3–10 notifications
            assert 3 <= c <= 10, f"{g}: {c} items (plan says 3–10 per thread)"
        assert set(sizes) == set(m["threads"]), f"{m['day']}: thread label mismatch"
        none_share = sum(r["gold_group"] == "none" for r in rs) / len(rs)
        # junk should be roughly 30% of the day
        assert 0.22 <= none_share <= 0.40, f"{m['day']}: noise share {none_share:.2f}"
    for r in records:
        assert r["body"] and "|" not in r["body"], f"{r['id']}: bad body"


def write_stats(records, meta):
    """Write STATS.md: counts per day and totals."""
    lines = ["# Dataset stats (generated by data/generate.py, do not edit)", "",
             "| day | split | persona | threads | notifications | standalone | needs_action | cross-app threads |",
             "|---|---|---|---|---|---|---|---|"]
    for m in meta:
        rs = [r for r in records if r["day"] == m["day"]]
        apps = {}
        for r in rs:
            if r["gold_group"] != "none":
                apps.setdefault(r["gold_group"], set()).add(r["app"])
        cross = sum(len(a) >= 2 for a in apps.values())
        lines.append(f"| {m['day']} | {m['split']} | {m['persona'].split(':')[0]} | {len(m['threads'])} | {len(rs)} | "
                     f"{sum(r['gold_group'] == 'none' for r in rs)} | {sum(r['needs_action'] for r in rs)} | {cross}/{len(apps)} |")
    tot = len(records)
    lines += ["", f"**Total:** {tot} notifications, {sum(len(m['threads']) for m in meta)} threads, "
              f"{sum(r['gold_group'] == 'none' for r in records)} standalone "
              f"({sum(r['gold_group'] == 'none' for r in records) / tot:.0%}), "
              f"{sum(r['needs_action'] for r in records)} needs_action.", "",
              "| kind | count |", "|---|---|"]
    for k, c in Counter(r["kind"] for r in records).most_common():
        lines.append(f"| {k} | {c} |")
    lines += ["", "| app_type | count |", "|---|---|"]
    for k, c in Counter(r["app_type"] for r in records).most_common():
        lines.append(f"| {k} | {c} |")
    (ROOT / "STATS.md").write_text("\n".join(lines) + "\n")
    print("\n".join(lines[:len(meta) + 6]))


if __name__ == "__main__":
    main()
