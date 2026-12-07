"""Behavioral checks for activity references, abstention and causal decisions."""

import copy
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from engine import features as F
from engine import grouping as G
from engine import metrics as M
from engine.export import why
from engine.tests.test_engine import history_of, record


def notification(i, title, body, sender="Booking Desk"):
    r = record(i, body=body)
    r.update(title=title, sender=sender)
    return r


class SafeguardTests(unittest.TestCase):
    def setUp(self):
        self.params = G.Params(tau=0.7, safeguards=True, gamma=0.4, close_h=48)

    def test_same_sender_different_references_do_not_merge(self):
        h = history_of(
            [
                notification(0, "Reservation Q71", "Room reserved under Q71."),
                notification(1, "Reservation Q72", "Room reserved under Q72."),
            ]
        )
        self.assertEqual(G.online(h, self.params).tolist(), [0, 1])

    def test_matching_reference_connects_cross_app_updates(self):
        rs = [
            notification(0, "Repair Z93", "Your device has been received."),
            notification(1, "Z93", "Ready at reception."),
        ]
        rs[1]["app"], rs[1]["app_type"] = "Messages", "sms"
        h = history_of(rs, [[1, 0], [0.3, np.sqrt(0.91)]])
        self.assertEqual(G.online(h, self.params).tolist(), [0, 0])
        self.assertIn("z93", why(h, 1, [0], self.params)["references"])

    def test_numeric_orders_are_references_but_money_is_not(self):
        a = notification(0, "Order 76231", "Paid $36.00 at 12:30.")
        b = notification(1, "Parcel 76231", "Handed to the courier.")
        self.assertEqual(F.references(a)["reference"], F.references(b)["reference"])
        self.assertFalse(F.references(notification(2, "Payment", "Paid $36.00 at 12:30.")))

    def test_assignments_in_same_course_stay_separate(self):
        h = history_of(
            [
                notification(0, "Math homework 4", "HW4 due soon."),
                notification(1, "Math homework 5", "HW5 due soon."),
                notification(2, "Math homework 4", "HW4 extension approved."),
            ]
        )
        self.assertEqual(G.online(h, self.params).tolist(), [0, 1, 0])

    def test_sender_alone_cannot_join_without_text_support(self):
        h = history_of(
            [
                notification(0, "Appointment", "Dental appointment."),
                notification(1, "Dinner", "Restaurant reservation."),
            ],
            [[1, 0], [0, 1]],
        )
        p = G.Params(tau=0.3, gamma=0.8, safeguards=True)
        self.assertEqual(G.online(h, p).tolist(), [0, 1])

    def test_hidden_empty_and_multi_reference_messages_abstain(self):
        rs = [
            notification(0, "Q71", "Reservation Q71 confirmed."),
            notification(1, "Q71", "Preview unavailable."),
            notification(2, "Q71", ""),
            notification(3, "Q71 and Q72", "Change both reservations Q71 and Q72."),
            notification(4, "Q71", "Reservation Q71 updated."),
        ]
        h = history_of(rs)
        self.assertEqual(G.online(h, self.params).tolist(), [0, 1, 2, 3, 0])

    def test_performance_metric_is_not_a_reference(self):
        refs = F.references(notification(0, "Latency alert", "payments-api p99 > 2s"))
        self.assertFalse(refs)

    def test_non_latin_body_is_not_treated_as_empty(self):
        r = notification(0, "预约", "明天见")
        self.assertTrue(F.groupable(r, F.references(r)))

    def test_shared_reference_does_not_reopen_expired_group(self):
        rs = [
            notification(0, "Repair Z93", "Device received."),
            notification(1, "Repair Z93", "Ready for collection."),
        ]
        rs[1]["timestamp"] = "2026-11-13T10:00:00"
        self.assertEqual(G.online(history_of(rs), self.params).tolist(), [0, 1])

    def test_guarded_grouping_ignores_labels_and_future_arrivals(self):
        rs = [
            notification(0, "Q71", "Reserved Q71."),
            notification(1, "Q72", "Reserved Q72."),
            notification(2, "Q71", "Updated Q71."),
        ]
        h = history_of(rs)
        expected = G.online(h, self.params)
        for n in range(1, len(rs) + 1):
            np.testing.assert_array_equal(G.online(history_of(rs[:n]), self.params), expected[:n])
        altered = copy.deepcopy(rs)
        for r in altered:
            r["gold_group"] = "fake"
            r["label_status"] = "ambiguous"
            r["needs_action"] = True
        np.testing.assert_array_equal(G.online(history_of(altered), self.params), expected)

    def test_explanation_score_matches_actual_join_for_each_link(self):
        h = history_of(
            [notification(0, "Z93", "Repair accepted."), notification(1, "Z93", "Device collected.")]
        )
        for link in ("avg", "max"):
            p = G.Params(tau=0.7, link=link, safeguards=True)
            self.assertEqual(G.online(h, p).tolist(), [0, 0])
            self.assertAlmostEqual(why(h, 1, [0], p)["score"], G.score_members(h, 1, [0], p), places=6)
        with self.assertRaises(ValueError):
            G.score_members(h, 0, [1], self.params)

    def test_parameter_selection_prefers_recall_not_arbitrary_card_reduction(self):
        a = dict(precision=0.9, recall=0.8, f1=0.85, clutter=0.3)
        b = dict(precision=0.9, recall=0.5, f1=0.64, clutter=0.6)
        self.assertGreater(M.pick_key(a), M.pick_key(b))
        self.assertGreater(M.pick_key(b), M.pick_key(dict(precision=0.8, recall=1, f1=0.89, clutter=0.9)))

    def test_development_loader_does_not_read_test_files(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            (root / "histories").mkdir()
            (root / "histories.json").write_text(
                json.dumps(
                    [
                        dict(history_id="train-example", split="train"),
                        dict(history_id="test-example", split="test"),
                    ]
                )
            )
            (root / "histories/train-example.json").write_text("[]")
            # The test file deliberately does not exist.
            with patch.object(F, "DATA", root):
                loaded = F.load_histories(splits={"train", "validation"})
            self.assertEqual([h["history_id"] for h in loaded], ["train-example"])

    def test_invalid_safeguard_parameters(self):
        for values in ({"min_text": 1.1}, {"reference_bonus": -1}, {"safeguards": "yes"}):
            with self.subTest(values=values), self.assertRaises(ValueError):
                G.Params(**values)


if __name__ == "__main__":
    unittest.main()
