"""Generate the notification dataset from readable source text.

Run python -m data.generate. No model, network, release system or external CSV.
Each source block is one fictional person's stream, possibly spanning multiple calendar days.
"""

import json
import math
import random
import re
from collections import defaultdict
from datetime import datetime, timedelta
from pathlib import Path
from zoneinfo import ZoneInfo

# ---- Settings ----
ROOT = Path(__file__).resolve().parent / "v1"  # dataset inputs and outputs
SRC = ROOT / "source"  # where the handwritten text files live
SEED = 518  # fixed random seed, so every run gives the same data

# Every app must be listed here with its type (email, chat, ...).
# If you use a new app in the text files, add it here or the script will stop.
APP_TYPE = {
    # email
    "Gmail": "email",
    "Outlook": "email",
    # chat / messaging
    "Slack": "chat",
    "WhatsApp": "chat",
    "Discord": "chat",
    "Teams": "chat",
    "GroupMe": "chat",
    "Messenger": "chat",
    "Messages": "sms",
    # calendar / tasks / productivity
    "Calendar": "calendar",
    "Calendly": "calendar",
    "Partiful": "calendar",
    "Todoist": "task",
    "Jira": "task",
    "Canvas": "task",
    "GitHub": "work",
    "PagerDuty": "work",
    "Figma": "work",
    "Overleaf": "work",
    "Confluence": "work",
    "Dovetail": "work",
    "Greenhouse": "work",
    "Workday": "work",
    "Kronos": "work",
    "Google Forms": "work",
    "Google Sheets": "work",
    "QuickBooks": "work",
    "ClassDojo": "school",
    "TeamSnap": "school",
    "Remind": "school",
    "PowerSchool": "school",
    "Zoom": "work",
    "DocuSign": "work",
    "Google Docs": "work",
    "Homebase": "work",
    "Square": "finance",
    "Instacart": "shopping",
    "OpenTable": "food",
    "Evite": "calendar",
    "Eventbrite": "calendar",
    "Life360": "system",
    "Toast": "work",
    "Yelp": "social",
    "ShowingTime": "work",
    "Zillow": "work",
    "Quizlet": "school",
    "Brightwheel": "school",
    "Restaurant Depot": "shopping",
    "USCIS": "system",
    "FaceTime": "sms",
    "Clio": "work",
    "Benchling": "work",
    "KakaoTalk": "chat",
    "Shutterfly": "shopping",
    "Blick": "shopping",
    "Garmin": "health",
    "Opera PMS": "work",
    "StreetEasy": "work",
    "CapCut": "media",
    "SoundCloud": "media",
    "Transit Ops": "work",
    "ESPN Fantasy": "media",
    "Google Classroom": "school",
    "LINE": "chat",
    "Procore": "work",
    "athenaOne": "work",
    "ClassPass": "health",
    "Frame.io": "work",
    "Zara": "shopping",
    # money
    "Venmo": "finance",
    "Chase": "finance",
    "Zelle": "finance",
    "Splitwise": "finance",
    "Wallet": "finance",
    "Apple Pay": "finance",
    "Stripe": "finance",
    # shopping / delivery / travel / services
    "Amazon": "shopping",
    "Etsy": "shopping",
    "Zappos": "shopping",
    "Best Buy": "shopping",
    "Chewy": "shopping",
    "Ticketmaster": "shopping",
    "Target": "shopping",
    "Sephora": "shopping",
    "Old Navy": "shopping",
    "UPS": "delivery",
    "FedEx": "delivery",
    "USPS": "delivery",
    "DoorDash": "food",
    "Uber Eats": "food",
    "Starbucks": "food",
    "United": "travel",
    "Airbnb": "travel",
    "Uber": "travel",
    "CVS": "health",
    "MyChart": "health",
    "Mindbody": "health",
    "Strava": "health",
    "Optimum": "utility",
    "Common Desk": "utility",
    # social / media / news / system
    "Instagram": "social",
    "LinkedIn": "social",
    "Facebook": "social",
    "TikTok": "social",
    "Reddit": "social",
    "YouTube": "social",
    "Spotify": "media",
    "Netflix": "media",
    "Duolingo": "media",
    "News": "news",
    "Settings": "system",
    "Battery": "system",
    "Photos": "system",
    "Screen Time": "system",
    "iCloud": "system",
    "Find My": "system",
    "Weather": "system",
    "Google": "system",
    "Microsoft": "system",
}

# ---- Junk notification templates ----
# Each row: (category, app, title, message, needs_action)
# {otp}, {handle}, {n}, {amt} get filled with random values.
NOISE = [
    (
        "otp",
        "Chase",
        "Chase",
        "Your one-time code is {otp}. Don't share it with anyone.",
        False,
    ),
    ("otp", "Google", "Google", "G-{otp} is your Google verification code.", False),
    (
        "otp",
        "Microsoft",
        "Microsoft",
        "Use {otp} to verify your Microsoft account.",
        False,
    ),
    ("otp", "Instagram", "Instagram", "{otp} is your Instagram code.", False),
    ("otp", "Venmo", "Venmo", "Venmo code: {otp}. Never share this code.", False),
    ("otp", "DoorDash", "DoorDash", "Your DoorDash verification code is {otp}", False),
    (
        "promo",
        "Target",
        "Target",
        "Circle Week starts now: up to 40% off home essentials",
        False,
    ),
    ("promo", "Sephora", "Sephora", "Your Beauty Insider points expire soon ✨", False),
    (
        "promo",
        "DoorDash",
        "DoorDash",
        "$0 delivery fee on orders over $15 tonight",
        False,
    ),
    (
        "promo",
        "Starbucks",
        "Starbucks",
        "Double Star Day! Earn 2x Stars until 2 PM",
        False,
    ),
    ("promo", "Old Navy", "Old Navy", "Cozy season sale: 50% off sweaters", False),
    ("promo", "Uber", "Uber", "Save 20% on your next 3 rides this weekend", False),
    ("promo", "Uber Eats", "Uber Eats", "Hungry? Get $10 off your next order", False),
    ("promo", "Amazon", "Amazon", "Deal of the day: Echo Dot for $22.99", False),
    (
        "promo",
        "Duolingo",
        "Duolingo",
        "🦉 Time for your Spanish lesson! Keep your {n}-day streak",
        False,
    ),
    ("promo", "Spotify", "Spotify", "Try Premium Family free for 1 month", False),
    (
        "news",
        "News",
        "AP News",
        "Storm system brings heavy rain to the Northeast through Friday",
        False,
    ),
    (
        "news",
        "News",
        "CNN",
        "Supreme Court agrees to hear major data privacy case",
        False,
    ),
    ("news", "News", "Reuters", "Oil prices dip as supply concerns ease", False),
    ("news", "News", "NYT", "Opinion: The case for a four-day school week", False),
    ("news", "News", "ESPN", "Knicks win in overtime behind 41-point night", False),
    (
        "news",
        "News",
        "BBC News",
        "Scientists report record low sea ice for November",
        False,
    ),
    ("news", "News", "The Verge", "Apple announces new accessibility features", False),
    (
        "news",
        "News",
        "NPR",
        "Measles cases rise in three states, health officials say",
        False,
    ),
    ("news", "News", "WSJ", "Stocks close mixed as investors weigh jobs data", False),
    (
        "news",
        "News",
        "Newsday",
        "LIRR delays expected this weekend for track work",
        False,
    ),
    (
        "news",
        "News",
        "Guardian",
        "Museum returns looted artifacts after decades-long dispute",
        False,
    ),
    (
        "news",
        "News",
        "Bloomberg",
        "Chipmaker shares jump on strong earnings forecast",
        False,
    ),
    (
        "system",
        "Settings",
        "Software Update",
        "iOS 27.1 is available. Install tonight?",
        False,
    ),
    ("system", "Battery", "Low Battery", "20% battery remaining", False),
    ("system", "Photos", "Photos", 'You have a new memory: "Fall Weekends"', False),
    (
        "system",
        "Screen Time",
        "Screen Time",
        "Your screen time was down {n}% last week, averaging 4h 12m a day.",
        False,
    ),
    ("system", "iCloud", "iCloud", "iCloud storage is almost full", False),
    ("system", "Find My", "Find My", "AirPods Pro left behind", False),
    ("system", "Weather", "Weather", "Rain starting around 4 PM", False),
    ("system", "Weather", "Weather", "Wind advisory in effect until 8 PM", False),
    ("social", "Instagram", "Instagram", "{handle} liked your photo", False),
    (
        "social",
        "Instagram",
        "Instagram",
        "{handle} and {n} others liked your story",
        False,
    ),
    ("social", "LinkedIn", "LinkedIn", "{handle} viewed your profile", False),
    ("social", "TikTok", "TikTok", "{handle} posted a new video", False),
    (
        "social",
        "Reddit",
        "Reddit",
        "Trending in r/AskNYC: Best bagel in Queens?",
        False,
    ),
    (
        "social",
        "YouTube",
        "YouTube",
        'New from a channel you follow: "I tried every pizza in NYC"',
        False,
    ),
    (
        "fraud",
        "Chase",
        "Chase Fraud Alert",
        "Did you make a ${amt} purchase at SHELL OIL? Reply YES or NO.",
        True,
    ),
]

SPLITS = ("train", "validation", "test")
HANDLES = ["sana.k", "jdev_22", "mila.paints", "nyc.eats", "kev_runs"]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def noise_pools():
    """Assign whole templates to one split; never share a template across splits."""
    pools = {split: [] for split in SPLITS}
    categories = defaultdict(list)
    for template in NOISE:
        categories[template[0]].append(template)
    for templates in categories.values():
        for i, template in enumerate(templates):
            pools[SPLITS[i % len(SPLITS)]].append(template)
    return pools


def parse(path):
    """Read @history, @persona, @noise, topic headings, and six-field message lines."""
    histories, history, group = [], None, None
    for number, raw in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        line = raw.strip()
        if not line or (
            line.startswith("#") and not re.match(r"^# [a-z0-9-]+ \|", line)
        ):
            continue
        where = f"{path.name}:{number}"
        if line.startswith("@history "):
            parts = line.split()
            require(len(parts) == 4, f"{where}: expected @history id date split")
            _, did, date, split = parts
            require(re.fullmatch(r"person-[0-9]{2,}", did), f"{where}: invalid stream ID")
            require(split in SPLITS, f"{where}: invalid split")
            datetime.strptime(date, "%Y-%m-%d")
            history = dict(
                history_id=did,
                person_id=did,
                date=date,
                split=split,
                persona="",
                noise_share=0.3,
                threads={},
                items=[],
            )
            histories.append(history)
            group = None
            continue
        require(history is not None, f"{where}: content before @history")
        if line.startswith("@persona "):
            history["persona"] = line[len("@persona ") :].strip()
        elif line.startswith("@noise "):
            history["noise_share"] = float(line.split()[1])
            require(
                math.isfinite(history["noise_share"]) and 0 <= history["noise_share"] <= 0.65,
                f"{where}: noise share must be between 0 and 0.65",
            )
        elif line.startswith("# "):
            slug, label = [part.strip() for part in line[2:].split("|", 1)]
            group = slug if slug in ("none", "ambiguous") else f"{history['history_id']}-{slug}"
            if group not in ("none", "ambiguous"):
                require(group not in history["threads"], f"{where}: repeated topic")
                history["threads"][group] = label
        else:
            require(group is not None, f"{where}: message needs a topic heading")
            parts = [part.strip() for part in line.split("|")]
            require(len(parts) == 6, f"{where}: expected six message fields")
            clock, app, sender, title, body, flag = parts
            match = re.fullmatch(r"(?:\+(\d+)/)?([0-2]\d):([0-5]\d)", clock)
            require(match is not None and int(match[2]) < 24, f"{where}: invalid time")
            require(app in APP_TYPE, f"{where}: unknown app {app}")
            require(flag in ("", "A"), f"{where}: action flag must be A or empty")
            require(
                all(len(x) <= 20000 and "\x00" not in x for x in (sender, title, body)),
                f"{where}: invalid text",
            )
            require(
                body or group == "ambiguous", f"{where}: blank body must be ambiguous"
            )
            history["items"].append(
                dict(
                    time=clock,
                    minute=int(match[1] or 0) * 1440
                    + int(match[2]) * 60
                    + int(match[3]),
                    app=app,
                    sender=sender,
                    title=title,
                    body=body,
                    gold_group=None if group == "ambiguous" else group,
                    label_status="ambiguous"
                    if group == "ambiguous"
                    else "standalone"
                    if group == "none"
                    else "resolved",
                    needs_action=flag == "A",
                    kind="trap"
                    if group == "none"
                    else "ambiguous"
                    if group == "ambiguous"
                    else "thread",
                    source_line=number,
                )
            )
    require(all(d["persona"] for d in histories), f"{path}: every stream needs a persona")
    return histories


def make_noise(history, n, rng):
    """Sample split-specific templates without replacement; never invent duplicate events."""
    pool = noise_pools()[history["split"]]
    out = []
    duration = max((r["minute"] for r in history["items"]), default=23 * 60)
    for category, app, title, template, action in rng.sample(pool, min(n, len(pool))):
        body = template.format(
            otp=f"{rng.randrange(1000000):06d}",
            handle=rng.choice(HANDLES),
            n=rng.randint(3, 60),
            amt=f"{rng.randint(12, 95)}.{rng.randrange(100):02d}",
        )
        out.append(
            dict(
                minute=rng.randint(7 * 60, max(7 * 60, duration)),
                app=app,
                sender="",
                title=title,
                body=body,
                gold_group="none",
                label_status="standalone",
                needs_action=action,
                kind="noise",
                source_line=None,
            )
        )
    return out


def normalized_text(record):
    return re.sub(
        r"\d+",
        "#",
        " ".join((record["title"] + " " + record["body"]).casefold().split()),
    )


def validate(records, meta):
    require(len({m["history_id"] for m in meta}) == len(meta), "Repeated stream ID")
    require(len({r["id"] for r in records}) == len(records), "Repeated notification ID")
    by_history = defaultdict(list)
    for record in records:
        by_history[record["history_id"]].append(record)
    require(set(by_history) <= {m["history_id"] for m in meta}, "Unknown record stream")
    persons, texts = {}, defaultdict(set)
    for m in meta:
        person = m["persona"].split(":", 1)[0].strip().casefold()
        require(
            person not in persons or persons[person] == m["history_id"],
            "Keep each person's continuous history in one stream",
        )
        persons[person] = m["history_id"]
        rs = by_history[m["history_id"]]
        require(len(rs) == m["n"], "Metadata record count mismatch")
        times = [datetime.fromisoformat(r["timestamp"]) for r in rs]
        require(times == sorted(times), f"{m['history_id']}: timestamps out of order")
        topics = {r["gold_group"] for r in rs if r["label_status"] == "resolved"}
        require(topics == set(m["threads"]), f"{m['history_id']}: topic mismatch")
        for r in rs:
            require(
                r["split"] == m["split"] and r["person_id"] == m["person_id"],
                "Split/person mismatch",
            )
            require(
                r["label_status"] in ("resolved", "standalone", "ambiguous"),
                "Unknown label status",
            )
            require(
                (r["gold_group"] is None) == (r["label_status"] == "ambiguous"),
                "Ambiguity mismatch",
            )
            require(
                (r["gold_group"] == "none") == (r["label_status"] == "standalone"),
                "Standalone mismatch",
            )
            text = normalized_text(r)
            if len(text) > 15:
                texts[text].add(m["split"])
    overlaps = [text for text, splits in texts.items() if len(splits) > 1]
    require(not overlaps, f"Cross-split normalized text overlap: {overlaps[:3]}")


def main():
    histories = []
    for split in SPLITS:
        loaded = parse(SRC / f"{split}_histories.txt")
        require(
            all(d["split"] == split for d in loaded), f"Wrong split in {split}_histories.txt"
        )
        histories.extend(loaded)
    records, meta, outputs = [], [], {}
    for d in histories:
        standalone = sum(r["gold_group"] == "none" for r in d["items"])
        other = len(d["items"]) - standalone
        wanted = max(
            0, round(other * d["noise_share"] / (1 - d["noise_share"])) - standalone
        )
        rng = random.Random(f"{SEED}-d{int(d['history_id'].removeprefix('person-'))}")
        items = d["items"] + make_noise(d, wanted, rng)
        items.sort(key=lambda r: r["minute"])
        base = datetime.fromisoformat(d["date"]).replace(
            tzinfo=ZoneInfo("America/New_York")
        )
        rs = []
        for i, item in enumerate(items):
            rs.append(
                dict(
                    id=f"{d['history_id']}-n{i + 1:03d}",
                    history_id=d["history_id"],
                    person_id=d["person_id"],
                    split=d["split"],
                    timestamp=(base + timedelta(minutes=item["minute"])).isoformat(
                        timespec="seconds"
                    ),
                    app=item["app"],
                    app_type=APP_TYPE[item["app"]],
                    sender=item["sender"],
                    title=item["title"],
                    body=item["body"],
                    gold_group=item["gold_group"],
                    label_status=item["label_status"],
                    needs_action=item["needs_action"],
                    kind=item["kind"],
                    source_line=item["source_line"],
                    annotation_status="ai_reviewed_not_human_validated",
                )
            )
        m = {
            key: d[key]
            for key in ("history_id", "person_id", "date", "split", "persona", "threads")
        }
        m.update(
            n=len(rs),
            target_standalone_share=d["noise_share"],
            added_background=len(items) - len(d["items"]),
            background_pool_exhausted=wanted > len(noise_pools()[d["split"]]),
            actual_standalone_share=sum(r["gold_group"] == "none" for r in rs) / len(rs)
            if rs
            else 0,
            calendar_days=len({r["timestamp"][:10] for r in rs}),
        )
        records.extend(rs)
        meta.append(m)
        outputs[d["history_id"]] = rs
    validate(records, meta)
    (ROOT / "histories").mkdir(parents=True, exist_ok=True)
    for key, rs in outputs.items():
        (ROOT / "histories" / f"{key}.json").write_text(
            json.dumps(rs, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
        )
    for stale in (ROOT / "histories").glob("*.json"):
        if stale.stem not in outputs:
            stale.unlink()
    (ROOT / "histories.json").write_text(
        json.dumps(meta, indent=1, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    (ROOT / "notifications.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in records),
        encoding="utf-8",
    )
    write_stats(records, meta)


def write_stats(records, meta):
    lines = [
        "# Dataset statistics",
        "",
        "Generated by `python -m data.generate`. Labels underwent hybrid review: assisted label checking, author acceptance of the review decisions, and automated consistency checks. No independent double-annotation study was performed.",
        "",
        "| Split | People/streams | Notifications | Ambiguous |",
        "| --- | ---: | ---: | ---: |",
    ]
    for split in SPLITS:
        rs = [r for r in records if r["split"] == split]
        lines.append(
            f"| {split} | {sum(m['split'] == split for m in meta)} | {len(rs)} | {sum(r['gold_group'] is None for r in rs)} |"
        )
    lines += [
        "",
        "| Stream | Split | Calendar days | Notifications | Target standalone share | Actual share | Pool exhausted |",
        "| --- | --- | ---: | ---: | ---: | ---: | --- |",
    ]
    for m in meta:
        lines.append(
            f"| {m['history_id']} | {m['split']} | {m['calendar_days']} | {m['n']} | {m['target_standalone_share']:.0%} | {m['actual_standalone_share']:.0%} | {m['background_pool_exhausted']} |"
        )
    lines += [
        "",
        "Targets are approximate: authored standalone alerts are never deleted to meet a quota, and background templates are sampled without replacement. Every person remains in one split. Cross-split normalized title/body overlap checks passed.",
        "",
    ]
    (ROOT / "STATS.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Generated {len(records)} notifications in {len(meta)} person streams.")


if __name__ == "__main__":
    main()
