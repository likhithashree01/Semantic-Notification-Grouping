"""Deterministic generation and transactional, content-addressed dataset releases."""

import hashlib
import json
import os
import random
import tempfile
from datetime import timedelta, timezone
from pathlib import Path
from string import Formatter
from zoneinfo import ZoneInfo

from .audit import audit
from .schema import SPLITS, Scenario, exact_keys, instant, nonempty, require

VERSION = "2.0.0"
FIELDS = {
    "person",
    "project",
    "place",
    "order",
    "other_order",
    "otp",
    "other_otp",
    "course",
}
PUBLIC_FIELDS = (
    "id",
    "timestamp",
    "occurred_at",
    "app",
    "app_type",
    "sender",
    "title",
    "body",
)
PROFILES = {"quiet": 0.1, "balanced": 0.35, "noisy": 0.65}


def canonical(value: object) -> bytes:
    return (
        json.dumps(value, ensure_ascii=False, sort_keys=True, indent=2, allow_nan=False)
        + "\n"
    ).encode("utf-8")


def sha(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def stable_rng(seed: int, namespace: str) -> random.Random:
    return random.Random(int(sha(f"{seed}:{namespace}".encode()), 16))


def render(text: str, context: dict[str, str]) -> str:
    for _, field, spec, conversion in Formatter().parse(text):
        if field is not None:
            require(
                field in FIELDS and not spec and not conversion,
                f"Unsupported template field: {field}",
            )
    return text.format_map(context)


def context_for(seed: int, namespace: str) -> dict[str, str]:
    rng = stable_rng(seed, namespace)
    order, other = rng.sample(range(10000, 99999), 2)
    return {
        "person": rng.choice(
            [
                "Maya Chen",
                "Arjun Rao",
                "Sam Rivera",
                "Elena Cruz",
                "Noor Ali",
                "Alex Kim",
            ]
        ),
        "project": rng.choice(
            ["Cedar", "Harbor", "Juniper", "Orchid", "Sequoia", "Willow"]
        ),
        "place": rng.choice(
            ["Maple House", "Garden Terrace", "Riverside", "Elm Corner", "Park Lane"]
        ),
        "order": str(order),
        "other_order": str(other),
        "otp": f"{rng.randrange(1000000):06}",
        "other_otp": f"{rng.randrange(1000000):06}",
        "course": str(rng.choice([214, 518, 552, 601])),
    }


def load_catalog(directory: Path) -> tuple[list[Scenario], dict]:
    source = json.loads((directory / "scenarios.json").read_text(encoding="utf-8"))
    exact_keys(source, {"schema_version", "authorship", "scenarios"}, set(), "catalog")
    require(source["schema_version"] == 2, "Unsupported catalog schema version")
    require(isinstance(source["scenarios"], list), "scenarios must be an array")
    scenarios = [Scenario.parse(s) for s in source["scenarios"]]
    require(len({s.key for s in scenarios}) == len(scenarios), "Repeated scenario keys")
    require(
        {s.split for s in scenarios} == set(SPLITS),
        "Catalog must include all three splits",
    )
    noise = json.loads((directory / "noise.json").read_text(encoding="utf-8"))
    require(
        set(noise) == set(SPLITS),
        "Noise pools must have exactly train, validation and test",
    )
    for split, templates in noise.items():
        require(
            isinstance(templates, list) and bool(templates),
            f"{split}: empty noise pool",
        )
        keys = set()
        for t in templates:
            exact_keys(
                t, {"key", "app", "app_type", "title", "body", "action"}, set(), "noise"
            )
            for key in ("key", "app", "app_type", "title", "body"):
                nonempty(t[key], f"noise.{key}")
            require(t["key"] not in keys, f"{split}: duplicate noise key")
            keys.add(t["key"])
            require(type(t["action"]) is bool, "Noise action must be boolean")
            render(t["title"], context_for(0, "validate"))
            render(t["body"], context_for(0, "validate"))
    return sorted(scenarios, key=lambda s: s.key), noise


def make_session(
    scenarios: list[Scenario],
    seed: int,
    key: str,
    profile: str,
    noise: dict,
    *,
    isolated: bool,
) -> tuple[dict, list[dict]]:
    require(profile in PROFILES or profile == "clean", f"Unknown profile: {profile}")
    require(
        bool(scenarios) and len({s.split for s in scenarios}) == 1,
        "A session must contain one split",
    )
    split = scenarios[0].split
    records, topics = [], {}
    for scenario in scenarios:
        context = context_for(seed, key + ":" + scenario.key)
        start = instant(scenario.start).astimezone(timezone.utc)
        for topic, label in sorted(scenario.topics.items()):
            topics[f"{key}:{scenario.key}:{topic}"] = render(label, context)
        for m in scenario.messages:
            received = start + timedelta(minutes=m.minute)
            occurred = start + timedelta(
                minutes=m.occurred_minute if m.occurred_minute is not None else m.minute
            )
            record = {
                "id": "n-" + sha(f"{key}:{scenario.key}:{m.key}".encode())[:20],
                "day": key,
                "split": split,
                "timestamp": received.isoformat(timespec="seconds"),
                "occurred_at": occurred.isoformat(timespec="seconds"),
                "local_timestamp": received.astimezone(
                    ZoneInfo("America/New_York")
                ).isoformat(timespec="seconds"),
                "app": m.app,
                "app_type": m.app_type,
                **{
                    field: render(getattr(m, field), context)
                    for field in ("sender", "title", "body")
                },
                "gold_group": f"{key}:{scenario.key}:{m.topic}"
                if m.topic
                else "none"
                if m.status == "standalone"
                else None,
                "needs_action": m.action,
                "kind": "thread" if m.status == "resolved" else m.status,
                "label_status": m.status,
                "rationale": render(m.reason, context),
                "family": scenario.family,
                "source_key": f"{scenario.key}/{m.key}",
                "tags": list(scenario.tags),
                "annotation_status": "unreviewed_synthetic",
            }
            records.append(record)
    # Empty and singleton fixtures must keep their defining property.
    preserve_size = isolated and any(
        t in {"empty_stream", "singleton_stream"} for t in scenarios[0].tags
    )
    if records and not preserve_size and profile != "clean":
        target = PROFILES[profile]
        # Profiles control added background traffic, not a predetermined gold
        # singleton percentage. Repeated deliveries can themselves be related.
        count = round(target * len(records) / (1 - target))
        start = min(instant(r["timestamp"]) for r in records)
        span = max(
            60,
            int(
                (max(instant(r["timestamp"]) for r in records) - start).total_seconds()
                / 60
            ),
        )
        for i in range(count):
            rng = stable_rng(seed, f"{key}:noise:{i}")
            template = rng.choice(sorted(noise[split], key=lambda t: t["key"]))
            context = context_for(seed, f"{key}:noise:{i}")
            received = start + timedelta(
                minutes=rng.randrange(span + 1), seconds=rng.randrange(60)
            )
            records.append(
                {
                    "id": "n-" + sha(f"{key}:noise:{i}".encode())[:20],
                    "day": key,
                    "split": split,
                    "timestamp": received.isoformat(timespec="seconds"),
                    "occurred_at": received.isoformat(timespec="seconds"),
                    "local_timestamp": received.astimezone(
                        ZoneInfo("America/New_York")
                    ).isoformat(timespec="seconds"),
                    "app": template["app"],
                    "app_type": template["app_type"],
                    "sender": "",
                    "title": render(template["title"], context),
                    "body": render(template["body"], context),
                    "gold_group": "none",
                    "needs_action": template["action"],
                    "kind": "noise",
                    "label_status": "standalone",
                    "rationale": "Generated standalone alert; no scenario activity is assigned.",
                    "family": f"noise-{split}-{template['key']}",
                    "source_key": f"noise/{split}/{template['key']}",
                    "tags": ["background", template["key"]],
                    "annotation_status": "unreviewed_synthetic",
                }
            )
        duplicates = {}
        for r in records:
            if r["kind"] == "noise":
                duplicates.setdefault((r["app"], r["title"], r["body"]), []).append(r)
        for signature, members in duplicates.items():
            if len(members) < 2:
                continue
            topic = f"{key}:background-redelivery:{sha(canonical(signature))[:16]}"
            topics[topic] = f"Repeated delivery: {signature[1]}"
            for r in members:
                r.update(
                    gold_group=topic,
                    label_status="resolved",
                    kind="thread",
                    rationale="Intentional repeat delivery of the same generated background alert.",
                )
                r["tags"].append("duplicate_delivery")
    records.sort(key=lambda r: (instant(r["timestamp"]), r["source_key"], r["id"]))
    # Sessions are streams, not necessarily calendar days; some span midnight or several days.
    meta = {
        "day": key,
        "date": scenarios[0].start[:10],
        "split": split,
        "persona": "Fictional scenario participant",
        "n": len(records),
        "threads": topics,
        "family": scenarios[0].family if isolated else f"mixed-{split}",
        "scenario_families": sorted(s.family for s in scenarios),
        "tags": sorted(
            {t for s in scenarios for t in s.tags}
            | ({"mixed_workload"} if not isolated else set())
        ),
        "profile": profile,
        "suite": "isolated" if isolated else "mixed",
        "description": scenarios[0].description
        if isolated
        else "Concurrent synthetic activities with varied background load.",
    }
    return meta, records


def build(catalog: Path, seed: int = 518, variants: int = 3) -> dict[str, bytes]:
    require(
        type(seed) is int and 0 <= seed < 2**64,
        "seed must be an unsigned 64-bit integer",
    )
    require(type(variants) is int and 1 <= variants <= 20, "variants must be in 1..20")
    scenarios, noise = load_catalog(catalog)
    records, sessions = [], []
    for scenario in scenarios:
        for variant in range(variants):
            profile = ("clean", "balanced", "noisy")[variant % 3]
            key = f"{scenario.key}-v{variant + 1}"
            meta, rs = make_session(
                [scenario], seed, key, profile, noise, isolated=True
            )
            sessions.append(meta)
            records.extend(rs)
    for split in SPLITS:
        eligible = [
            s
            for s in scenarios
            if s.split == split
            and not {"empty_stream", "singleton_stream", "dst"} & set(s.tags)
        ]
        for profile in PROFILES:
            key = f"mixed-{split}-{profile}"
            meta, rs = make_session(eligible, seed, key, profile, noise, isolated=False)
            sessions.append(meta)
            records.extend(rs)
    records.sort(key=lambda r: (r["day"], r["timestamp"], r["source_key"], r["id"]))
    sessions.sort(key=lambda s: s["day"])
    quality = audit(records, sessions)
    require(
        not quality["cross_split_normalized_text_overlap"],
        "Normalized text crosses splits; inspect catalog wording before publishing",
    )
    quality["authorship"] = (
        "AI-authored synthetic scenarios. No independent human validation is claimed."
    )
    quality["release_status"] = "development_challenge_dataset"
    quality["review_required"] = len(records)
    quality["generation"] = {
        "seed": seed,
        "variants_per_scenario": variants,
        "generator_version": VERSION,
    }
    files = {"days.json": canonical(sessions), "audit.json": canonical(quality)}
    files["notifications.jsonl"] = b"".join(
        (
            json.dumps(r, ensure_ascii=False, sort_keys=True, allow_nan=False) + "\n"
        ).encode()
        for r in records
    )
    for s in sessions:
        rs = [r for r in records if r["day"] == s["day"]]
        files[f"days/{s['day']}.json"] = canonical(rs)
        files[f"inputs/{s['day']}.json"] = canonical(
            [{k: r[k] for k in PUBLIC_FIELDS} for r in rs]
        )
    files["review.jsonl"] = b"".join(
        (
            json.dumps(
                {
                    "id": r["id"],
                    "day": r["day"],
                    "source_key": r["source_key"],
                    "proposed_topic": r["gold_group"],
                    "proposed_status": r["label_status"],
                    "rationale": r["rationale"],
                    "reviewer_a": None,
                    "reviewer_b": None,
                    "adjudication": None,
                },
                ensure_ascii=False,
            )
            + "\n"
        ).encode()
        for r in records
    )
    manifest = {
        "schema_version": 2,
        "generator_version": VERSION,
        "seed": seed,
        "variants": variants,
        "catalog_sha256": {
            p.name: sha(p.read_bytes()) for p in sorted(catalog.glob("*.json"))
        },
        "code_sha256": {
            p.name: sha(p.read_bytes())
            for p in sorted(Path(__file__).parent.glob("*.py"))
        },
        "files": {name: sha(content) for name, content in sorted(files.items())},
        "records": len(records),
        "sessions": len(sessions),
        "human_review_completed": False,
    }
    files["manifest.json"] = canonical(manifest)
    return files


def verify_release(path: Path) -> dict:
    manifest = json.loads((path / "manifest.json").read_text(encoding="utf-8"))
    require(manifest.get("schema_version") == 2, "Unsupported release schema")
    for name, expected in manifest["files"].items():
        target = (path / name).resolve()
        require(
            target.is_relative_to(path.resolve()),
            "Manifest path escapes release directory",
        )
        require(
            target.is_file() and sha(target.read_bytes()) == expected,
            f"Integrity failure: {name}",
        )
    records = [
        json.loads(line)
        for line in (path / "notifications.jsonl")
        .read_text(encoding="utf-8")
        .splitlines()
    ]
    sessions = json.loads((path / "days.json").read_text(encoding="utf-8"))
    report = audit(records, sessions)
    require(
        not report["cross_split_normalized_text_overlap"], "Cross-split text overlap"
    )
    require(
        len(records) == manifest["records"] and len(sessions) == manifest["sessions"],
        "Manifest count mismatch",
    )
    return manifest


def publish(files: dict[str, bytes], output: Path) -> Path:
    """Create an immutable release; atomically replace only the CURRENT pointer.

    Failed builds never replace a previous dataset. Existing releases are verified,
    never rewritten. Multiple successful concurrent builds are safe; last pointer wins.
    """
    require(not output.is_symlink(), "Output root must not be a symlink")
    output.mkdir(parents=True, exist_ok=True)
    releases = output / "releases"
    require(not releases.is_symlink(), "Release directory must not be a symlink")
    releases.mkdir(exist_ok=True)
    revision = sha(files["manifest.json"])[:20]
    destination = releases / revision
    with tempfile.TemporaryDirectory(prefix=".building-", dir=releases) as temporary:
        staging = Path(temporary) / "release"
        staging.mkdir()
        for name, content in files.items():
            target = staging / name
            require(
                target.resolve().is_relative_to(staging.resolve()),
                "Output path escapes release",
            )
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_bytes(content)
        verify_release(staging)
        try:
            staging.rename(destination)
        except OSError:
            if not destination.exists():
                raise
            require(
                not destination.is_symlink(), "Existing release must not be a symlink"
            )
            verify_release(destination)
            require(
                (destination / "manifest.json").read_bytes() == files["manifest.json"],
                "Release identity conflict",
            )
    fd, temporary = tempfile.mkstemp(prefix=".CURRENT-", dir=output)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as stream:
            stream.write(f"releases/{revision}\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, output / "CURRENT")
    finally:
        Path(temporary).unlink(missing_ok=True)
    return destination.resolve()


def current_release(output: Path) -> Path:
    require(
        not (output / "releases").is_symlink(),
        "Release directory must not be a symlink",
    )
    relative = (output / "CURRENT").read_text(encoding="utf-8").strip()
    target = (output / relative).resolve()
    require(
        target.is_relative_to((output / "releases").resolve()),
        "CURRENT points outside releases",
    )
    verify_release(target)
    return target
