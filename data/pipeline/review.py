"""Compare two independently supplied annotations without inventing human review.

The blank review export lives beside the release, not in the immutable source data.
Input JSONL fields: id, topic (local label or null), status, rationale, reviewer.
No automatic adjudication changes gold labels.
"""

import argparse
import json
from pathlib import Path

from .build import canonical, current_release
from .schema import LABELS, exact_keys, nonempty, require


def load_annotations(path: Path, records: list[dict]) -> dict:
    expected = {r["id"] for r in records}
    result = {}
    reviewers = set()
    for number, line in enumerate(path.read_text(encoding="utf-8").splitlines(), 1):
        if not line.strip():
            continue
        item = json.loads(line)
        if isinstance(item, dict) and "annotation" in item:
            require(
                isinstance(item["annotation"], dict)
                and item.get("id") == item["annotation"].get("id"),
                "Review form ID mismatch",
            )
            item = item["annotation"]
        exact_keys(
            item,
            {"id", "topic", "status", "rationale", "reviewer"},
            set(),
            f"{path.name}:{number}",
        )
        require(item["id"] in expected, f"Unknown record: {item['id']}")
        require(item["id"] not in result, f"Duplicate annotation: {item['id']}")
        require(item["status"] in LABELS, "Invalid annotation status")
        if item["status"] == "resolved":
            nonempty(item["topic"], "Resolved topic")
        else:
            require(item["topic"] is None, "Standalone/ambiguous topic must be null")
        reviewers.add(nonempty(item["reviewer"], "reviewer"))
        nonempty(item["rationale"], "rationale")
        result[item["id"]] = item
    require(
        set(result) == expected, f"Missing {len(expected - set(result))} annotations"
    )
    require(len(reviewers) == 1, "Each annotation file must identify one reviewer")
    return result


def compare(records: list[dict], a: dict, b: dict) -> dict:
    require(
        {r["reviewer"] for r in a.values()}.isdisjoint(
            {r["reviewer"] for r in b.values()}
        ),
        "Reviewers must differ",
    )
    status_disagreements = [
        r["id"] for r in records if a[r["id"]]["status"] != b[r["id"]]["status"]
    ]
    sessions = {}
    for r in records:
        sessions.setdefault(r["day"], []).append(r["id"])
    same = different = excluded = 0
    related_a = related_b = 0
    disagreements = []
    for day, ids in sessions.items():
        for i, left in enumerate(ids):
            for right in ids[i + 1 :]:
                if any(
                    ann[item]["status"] == "ambiguous"
                    for ann in (a, b)
                    for item in (left, right)
                ):
                    excluded += 1
                    continue
                related = [
                    ann[left]["status"] == ann[right]["status"] == "resolved"
                    and ann[left]["topic"] == ann[right]["topic"]
                    for ann in (a, b)
                ]
                related_a += int(related[0])
                related_b += int(related[1])
                if related[0] == related[1]:
                    same += 1
                else:
                    different += 1
                    disagreements.append({"day": day, "left": left, "right": right})
    total = same + different
    observed = same / total if total else None
    expected = (
        ((related_a * related_b + (total - related_a) * (total - related_b)) / total**2)
        if total
        else None
    )
    kappa = (
        (observed - expected) / (1 - expected)
        if expected is not None and expected < 1
        else None
    )
    return {
        "status_disagreements": status_disagreements,
        "pair_agreements": same,
        "pair_disagreements": different,
        "ambiguous_pairs_excluded": excluded,
        "pair_agreement_fraction": same / (same + different)
        if same + different
        else None,
        "pairs_to_adjudicate": disagreements,
        "pair_cohen_kappa": kappa,
        "warning": "Pairs within a session are dependent. Kappa adjusts binary related/unrelated agreement for marginals, not annotation validity. Null means no scored pairs or degenerate marginals. Inspect disagreements and ambiguity separately.",
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--data-dir", type=Path, default=Path(__file__).resolve().parents[1] / "v2"
    )
    parser.add_argument("--reviewer-a", type=Path)
    parser.add_argument("--reviewer-b", type=Path)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    release = current_release(args.data_dir)
    records = [
        json.loads(line)
        for line in (release / "notifications.jsonl").read_text().splitlines()
    ]
    require(
        not args.output.resolve().is_relative_to(args.data_dir.resolve()),
        "Write review work outside the immutable dataset directory",
    )
    require(
        not args.output.exists(),
        "Review output already exists; choose a new output path",
    )
    if bool(args.reviewer_a) != bool(args.reviewer_b):
        parser.error("Supply both reviewers or neither")
    if args.reviewer_a:
        payload = canonical(
            compare(
                records,
                load_annotations(args.reviewer_a, records),
                load_annotations(args.reviewer_b, records),
            )
        )
    else:
        payload = b"".join(
            (
                json.dumps(
                    {
                        **{
                            k: r[k]
                            for k in (
                                "id",
                                "day",
                                "timestamp",
                                "app",
                                "sender",
                                "title",
                                "body",
                            )
                        },
                        "annotation": {
                            "id": r["id"],
                            "topic": None,
                            "status": None,
                            "rationale": "",
                            "reviewer": "",
                        },
                    },
                    ensure_ascii=False,
                )
                + "\n"
            ).encode()
            for r in records
        )
    args.output.parent.mkdir(parents=True, exist_ok=True)
    with args.output.open("xb") as stream:
        stream.write(payload)
    print(args.output)


if __name__ == "__main__":
    main()
