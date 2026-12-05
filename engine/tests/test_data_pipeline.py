"""Generation, fault-injection, leakage and temporal contract regression tests."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from data.pipeline import build as B
from data.pipeline.audit import audit, normalized_text
from data.pipeline.review import compare, load_annotations
from data.pipeline.schema import DataError, Message, Scenario, instant
from engine import features as F
from engine import grouping as G
from engine import metrics as M
from engine.benchmark_v2 import scorable_view

CATALOG = Path(__file__).resolve().parents[2] / "data/catalog"


class PipelineTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.files = B.build(CATALOG)
        cls.records = [
            json.loads(line)
            for line in cls.files["notifications.jsonl"].decode().splitlines()
        ]
        cls.sessions = json.loads(cls.files["days.json"])
        cls.source = json.loads((CATALOG / "scenarios.json").read_text())

    def test_byte_reproducible(self):
        self.assertEqual(self.files, B.build(CATALOG))

    def test_seed_changes_content_but_preserves_record_identity(self):
        other = B.build(CATALOG, seed=519)
        records = [
            json.loads(line)
            for line in other["notifications.jsonl"].decode().splitlines()
        ]
        self.assertNotEqual(
            other["notifications.jsonl"], self.files["notifications.jsonl"]
        )
        self.assertEqual({r["id"] for r in records}, {r["id"] for r in self.records})

    def test_source_order_does_not_change_records(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            source = copy.deepcopy(self.source)
            source["scenarios"].reverse()
            (path / "scenarios.json").write_text(json.dumps(source))
            (path / "noise.json").write_bytes((CATALOG / "noise.json").read_bytes())
            other = B.build(path)
            self.assertEqual(
                self.files["notifications.jsonl"], other["notifications.jsonl"]
            )
            # Provenance hashes deliberately record the reordered input file.
            self.assertNotEqual(self.files["manifest.json"], other["manifest.json"])

    def test_adding_scenario_does_not_renumber_existing_isolated_sessions(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp)
            source = copy.deepcopy(self.source)
            new = copy.deepcopy(source["scenarios"][0])
            new["key"] = "additional-review"
            new["family"] = "additional-review"
            source["scenarios"].append(new)
            (path / "scenarios.json").write_text(json.dumps(source))
            (path / "noise.json").write_bytes((CATALOG / "noise.json").read_bytes())
            other = B.build(path)
            name = "days/review-rescheduled-v1.json"
            self.assertEqual(self.files[name], other[name])

    def test_no_cross_split_template_or_normalized_text_overlap(self):
        result = audit(self.records, self.sessions)
        self.assertEqual(result["cross_split_normalized_text_overlap"], [])
        self.assertEqual(result["cross_split_family_overlap"], {})

    def test_injected_family_overlap_fails(self):
        records = copy.deepcopy(self.records)
        a = next(r for r in records if r["split"] == "train")
        b = next(r for r in records if r["split"] == "test")
        b["family"] = a["family"]
        with self.assertRaises(DataError):
            audit(records, self.sessions)

    def test_numeric_and_url_rewording_does_not_hide_overlap(self):
        a = {"title": "Order 123", "body": "Open https://example.invalid/a"}
        b = {"title": "ORDER 456", "body": "Open https://example.invalid/b"}
        self.assertEqual(normalized_text(a), normalized_text(b))

    def test_all_model_payloads_omit_annotations(self):
        for name, content in self.files.items():
            if name.startswith("inputs/"):
                for item in json.loads(content):
                    self.assertEqual(set(item), set(B.PUBLIC_FIELDS))

    def test_ambiguous_is_not_standalone(self):
        ambiguous = [r for r in self.records if r["label_status"] == "ambiguous"]
        self.assertGreater(len(ambiguous), 0)
        self.assertTrue(all(r["gold_group"] is None for r in ambiguous))

    def test_empty_singleton_and_noise_profiles(self):
        self.assertEqual(json.loads(self.files["days/empty-session-v1.json"]), [])
        self.assertEqual(
            len(json.loads(self.files["days/singleton-session-v3.json"])), 1
        )
        noisy = json.loads(self.files["days/mixed-train-noisy.json"])
        quiet = json.loads(self.files["days/mixed-train-quiet.json"])
        self.assertGreater(len(noisy), len(quiet) * 2)

    def test_dst_elapsed_time_and_local_offsets(self):
        fall = json.loads(self.files["days/dst-fall-back-v1.json"])
        self.assertEqual(
            (
                instant(fall[1]["timestamp"]) - instant(fall[0]["timestamp"])
            ).total_seconds(),
            3600,
        )
        self.assertTrue(fall[0]["local_timestamp"].endswith("-04:00"))
        self.assertTrue(fall[1]["local_timestamp"].endswith("-05:00"))
        self.assertEqual(
            fall[0]["local_timestamp"][11:16], fall[1]["local_timestamp"][11:16]
        )
        spring = json.loads(self.files["days/dst-spring-forward-v1.json"])
        self.assertEqual(
            (
                instant(spring[1]["timestamp"]) - instant(spring[0]["timestamp"])
            ).total_seconds(),
            1800,
        )
        self.assertEqual(spring[1]["local_timestamp"][11:16], "03:15")

    def test_delayed_occurrence_receipt_order(self):
        rs = json.loads(self.files["days/delayed-arrival-v1.json"])
        self.assertLess(instant(rs[1]["occurred_at"]), instant(rs[0]["occurred_at"]))
        self.assertGreater(instant(rs[1]["timestamp"]), instant(rs[0]["timestamp"]))

    def test_exact_duplicates_are_retained_with_unique_ids(self):
        rs = json.loads(self.files["days/exact-redelivery-v1.json"])
        self.assertEqual(rs[0]["body"], rs[1]["body"])
        self.assertNotEqual(rs[0]["id"], rs[1]["id"])
        self.assertEqual(rs[0]["gold_group"], rs[1]["gold_group"])

    def test_unicode_markup_newlines_are_not_cleaned(self):
        rs = json.loads(self.files["days/unicode-and-markup-v1.json"])
        self.assertIn("Zoë", rs[0]["sender"])
        self.assertIn("\n", rs[0]["body"])
        self.assertIn("<script>", rs[1]["body"])
        self.assertIn("☕", rs[1]["body"])

    def test_publish_is_immutable_and_idempotent(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "data"
            first = B.publish(self.files, output)
            self.assertEqual(B.publish(self.files, output), first)
            self.assertEqual(B.current_release(output), first)
            second = B.publish(B.build(CATALOG, seed=123), output)
            self.assertNotEqual(first, second)
            self.assertTrue(first.exists())

    def test_failed_publish_preserves_current(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "data"
            previous = B.publish(self.files, output)
            broken = dict(self.files)
            broken["days.json"] = b"[]"
            with self.assertRaises(DataError):
                B.publish(broken, output)
            self.assertEqual(B.current_release(output), previous)

    def test_tampering_detected(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "data"
            release = B.publish(self.files, output)
            (release / "notifications.jsonl").write_text("{}\n")
            with self.assertRaises(DataError):
                B.current_release(output)

    def test_pointer_escape_rejected(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp)
            (output / "CURRENT").write_text("../outside")
            with self.assertRaises(DataError):
                B.current_release(output)

    def test_write_failure_preserves_pointer(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "data"
            previous = B.publish(self.files, output)
            with patch(
                "data.pipeline.build.os.replace", side_effect=OSError("disk failure")
            ):
                with self.assertRaises(OSError):
                    B.publish(B.build(CATALOG, seed=12), output)
            self.assertEqual(B.current_release(output), previous)

    def test_invalid_generation_options(self):
        for options in [
            {"seed": -1},
            {"seed": True},
            {"variants": 0},
            {"variants": 100},
        ]:
            with self.subTest(options=options), self.assertRaises(DataError):
                B.build(CATALOG, **options)

    def test_invalid_source_contracts(self):
        original = self.source["scenarios"][0]
        mutations = [
            ("split", "holdout"),
            ("start", "2026-11-10T10:00:00"),
            ("tags", []),
            ("key", "../oops"),
        ]
        for key, value in mutations:
            obj = copy.deepcopy(original)
            obj[key] = value
            with self.subTest(key=key), self.assertRaises(DataError):
                Scenario.parse(obj)
        for key, value in [
            ("minute", True),
            ("minute", -1),
            ("action", "yes"),
            ("status", "unsure"),
            ("body", "bad\x00text"),
            ("occurred_minute", 999999),
        ]:
            obj = copy.deepcopy(original["messages"][0])
            obj[key] = value
            with self.subTest(key=key), self.assertRaises(DataError):
                Message.parse(obj, "test")

    def test_unknown_template_fields_rejected(self):
        for value in ["{__class__}", "{person.__class__}", "{person!r}", "{person:10}"]:
            with self.subTest(value=value), self.assertRaises(DataError):
                B.render(value, B.context_for(1, "test"))

    def test_duplicate_keys_and_unknown_topics_rejected(self):
        obj = copy.deepcopy(self.source["scenarios"][0])
        obj["messages"].append(obj["messages"][0])
        with self.assertRaises(DataError):
            Scenario.parse(obj)
        obj = copy.deepcopy(self.source["scenarios"][0])
        obj["messages"][0]["topic"] = "unknown"
        with self.assertRaises(DataError):
            Scenario.parse(obj)

    def test_engine_compatibility_and_explicit_ambiguity_mask(self):
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / "data"
            B.publish(self.files, output)
            raw = F.load_days(output)
            days, _ = F.build(raw)
            day = next(d for d in days if not d.scorable.all())
            with self.assertRaises(ValueError):
                M.score([day], [G.flat(day)])
            view, pred = scorable_view(day, G.flat(day))
            self.assertEqual(view.n, int(day.scorable.sum()))
            M.score([view], [pred])

    def test_review_comparison_is_invariant_to_label_names(self):
        records = [{"id": "a", "day": "x"}, {"id": "b", "day": "x"}]
        a = {
            i: {"reviewer": "A", "status": "resolved", "topic": "topic-a"}
            for i in ("a", "b")
        }
        b = {
            i: {"reviewer": "B", "status": "resolved", "topic": "different-name"}
            for i in ("a", "b")
        }
        self.assertEqual(compare(records, a, b)["pair_agreements"], 1)
        b["b"]["topic"] = "separate"
        self.assertEqual(compare(records, a, b)["pair_disagreements"], 1)

    def test_review_rejects_missing_or_duplicate_records(self):
        records = [{"id": "a"}, {"id": "b"}]
        row = {
            "id": "a",
            "topic": None,
            "status": "standalone",
            "rationale": "No related event",
            "reviewer": "R1",
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "review.jsonl"
            path.write_text(json.dumps(row) + "\n")
            with self.assertRaises(DataError):
                load_annotations(path, records)
            path.write_text((json.dumps(row) + "\n") * 2)
            with self.assertRaises(DataError):
                load_annotations(path, records)

    def test_review_form_roundtrip(self):
        annotation = {
            "id": "a",
            "topic": None,
            "status": "standalone",
            "rationale": "Independent alert",
            "reviewer": "A",
        }
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "form.jsonl"
            path.write_text(json.dumps({"id": "a", "annotation": annotation}) + "\n")
            self.assertEqual(load_annotations(path, [{"id": "a"}])["a"], annotation)

    def test_oversized_content_rejected_and_long_fixture_retained(self):
        obj = copy.deepcopy(self.source["scenarios"][0]["messages"][0])
        obj["body"] = "x" * 20001
        with self.assertRaises(DataError):
            Message.parse(obj, "oversized")
        records = json.loads(self.files["days/long-preview-v1.json"])
        self.assertGreater(len(records[0]["body"]), 5000)

    def test_repeated_background_alerts_have_consistent_gold(self):
        groups = {}
        for r in self.records:
            if "background" in r["tags"]:
                groups.setdefault(
                    (r["day"], r["app"], r["title"], r["body"]), []
                ).append(r)
        repeated = [rs for rs in groups.values() if len(rs) > 1]
        self.assertTrue(repeated)
        for rs in repeated:
            self.assertEqual(len({r["gold_group"] for r in rs}), 1)
            self.assertTrue(all(r["label_status"] == "resolved" for r in rs))


if __name__ == "__main__":
    unittest.main()
