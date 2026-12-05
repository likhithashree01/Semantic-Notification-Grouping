"""Content overlap diagnostics and structural invariants for generated records."""

import re
import unicodedata
from collections import Counter, defaultdict

from .schema import SPLITS, instant, require


def normalized_text(record: dict) -> str:
    """Ignore case, Unicode compatibility, whitespace, URLs and numeric substitutions."""
    text = unicodedata.normalize(
        "NFKC", record["title"] + "\n" + record["body"]
    ).casefold()
    text = re.sub(r"https?://\S+", "<url>", text)
    text = re.sub(r"\d+", "#", text)
    return " ".join(text.split())


def audit(records: list[dict], sessions: list[dict]) -> dict:
    """Fail on broken contracts; report textual overlap without silently removing data."""
    ids = [r["id"] for r in records]
    require(len(ids) == len(set(ids)), "Duplicate notification IDs")
    session_map = {s["day"]: s for s in sessions}
    require(len(session_map) == len(sessions), "Duplicate session IDs")
    by_session = defaultdict(list)
    families = defaultdict(set)
    signatures = defaultdict(list)
    for r in records:
        require(r["day"] in session_map, f"{r['id']}: unknown session")
        s = session_map[r["day"]]
        require(r["split"] == s["split"], f"{r['id']}: split mismatch")
        require(
            r["label_status"] in ("resolved", "standalone", "ambiguous"),
            "Invalid label status",
        )
        require(
            r["label_status"] != "ambiguous" or r["gold_group"] is None,
            "Ambiguous record has a forced gold label",
        )
        require(
            r["label_status"] != "standalone" or r["gold_group"] == "none",
            "Standalone record has a topic",
        )
        require(
            r["label_status"] != "resolved" or r["gold_group"] in s["threads"],
            "Unknown topic",
        )
        require(
            type(r["needs_action"]) is bool or r["needs_action"] is None,
            "Invalid action label",
        )
        require(
            instant(r["occurred_at"]) <= instant(r["timestamp"]),
            "Event occurs after receipt",
        )
        by_session[r["day"]].append(r)
        families[r["family"]].add(r["split"])
        signature = normalized_text(r)
        if signature:
            signatures[signature].append(r)
    for s in sessions:
        rs = by_session[s["day"]]
        require(len(rs) == s["n"], f"{s['day']}: wrong record count")
        times = [instant(r["timestamp"]) for r in rs]
        require(
            times == sorted(times), f"{s['day']}: receipt timestamps are not sorted"
        )
        families[s["family"]].add(s["split"])
    crossed = {f: sorted(splits) for f, splits in families.items() if len(splits) > 1}
    require(
        not crossed, f"Scenario/template families cross split boundaries: {crossed}"
    )
    overlap = []
    for signature, rs in signatures.items():
        if len({r["split"] for r in rs}) > 1:
            overlap.append(
                {"ids": sorted(r["id"] for r in rs), "normalized_text": signature}
            )
    counts = {}
    for split in SPLITS:
        subset = [r for r in records if r["split"] == split]
        counts[split] = {
            "sessions": sum(s["split"] == split for s in sessions),
            "records": len(subset),
            "labels": dict(sorted(Counter(r["label_status"] for r in subset).items())),
        }
    coverage = Counter(tag for s in sessions for tag in s["tags"])
    return {
        "split_counts": counts,
        "coverage_sessions": dict(sorted(coverage.items())),
        "coverage_records": dict(
            sorted(Counter(tag for r in records for tag in r["tags"]).items())
        ),
        "workload_sessions": dict(
            sorted(Counter(s["profile"] for s in sessions).items())
        ),
        "cross_split_family_overlap": crossed,
        "cross_split_normalized_text_overlap": overlap,
        "notes": [
            "Normalization detects numeric/URL substitutions, not all semantic paraphrases.",
            "Within-split variants are correlated; session count is not independent-author count.",
        ],
    }
