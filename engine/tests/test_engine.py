"""Behavioral and data-contract tests; run with python -m unittest discover -s engine/tests."""

import contextlib
import copy
import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

import numpy as np

from data import generate
from engine import features as F
from engine import grouping as G
from engine import metrics as M
from engine.evaluate import oracle_history
from engine.export import export_history


def record(i, *, timestamp=None, gold="topic", app="Mail", body="project alpha review"):
    return dict(
        id=f"n{i}",
        timestamp=timestamp or f"2026-11-10T10:{i:02}:00",
        history_id="person-01",
        split="train",
        app=app,
        app_type="email",
        sender="",
        title="Project alpha",
        body=body,
        gold_group=gold,
        needs_action=False,
        kind="thread",
    )


def history_of(records, vectors=None):
    d = F.History(
        dict(history_id="person-01", date="2026-11-10", split="train", persona="Test", records=records),
        F.Idf([]),
    )
    if vectors is None:
        vectors = np.ones((len(records), 1), dtype=np.float32)
    d.set_embedding(
        np.array(vectors, dtype=np.float32).reshape(len(records), -1) if len(records) else np.empty((0, 2))
    )
    return d


class GroupingTests(unittest.TestCase):
    def test_join_at_threshold_and_split_below(self):
        d = history_of([record(0), record(1), record(2)], [[1, 0], [1, 0], [0, 1]])
        self.assertEqual(G.online(d, G.Params(tau=1)).tolist(), [0, 0, 1])

    def test_group_closes_across_midnight(self):
        d = history_of(
            [record(0, timestamp="2026-11-10T23:00:00"), record(1, timestamp="2026-11-11T02:00:00")]
        )
        self.assertEqual(G.online(d, G.Params(close_h=2)).tolist(), [0, 1])
        self.assertEqual(G.online(d, G.Params(close_h=3)).tolist(), [0, 0])

    def test_time_penalty_changes_join(self):
        d = history_of([record(0), record(1, timestamp="2026-11-10T16:00:00")])
        self.assertEqual(G.online(d, G.Params(tau=0.9, delta=0.2)).tolist(), [0, 1])

    def test_negative_cosine_best_member_does_not_pick_nonmember(self):
        d = history_of([record(0), record(1)], [[1, 0], [-1, 0]])
        self.assertEqual(G.online(d, G.Params(tau=-0.5, link="max")).tolist(), [0, 1])

    def test_gold_labels_do_not_influence_predictions(self):
        rs = [record(i) for i in range(4)]
        first = history_of(rs)
        changed = copy.deepcopy(rs)
        for i, r in enumerate(changed):
            r["gold_group"] = str(i)
            r["needs_action"] = True
        np.testing.assert_array_equal(G.online(first, G.Params()), G.online(history_of(changed), G.Params()))

    def test_future_notifications_do_not_change_past_groups(self):
        d = history_of([record(i) for i in range(5)], [[1, 0], [0, 1], [1, 0], [0, 1], [1, 0]])
        for n in range(1, d.n + 1):
            prefix = history_of(d.records[:n], d.X[:n])
            np.testing.assert_array_equal(G.online(prefix, G.Params()), G.online(d, G.Params())[:n])

    def test_zero_vectors_stay_separate_without_signals(self):
        self.assertEqual(
            G.online(history_of([record(0), record(1)], [[0, 0], [0, 0]]), G.Params()).tolist(), [0, 1]
        )

    def test_empty_and_singleton_inputs(self):
        self.assertEqual(G.online(history_of([]), G.Params()).tolist(), [])
        self.assertEqual(oracle_history(history_of([record(0)]), G.Params(), 0.5).tolist(), [0])

    def test_invalid_parameters(self):
        for kw in [{"link": "wrong"}, {"tau": float("nan")}, {"close_h": -1}, {"beta": -1}]:
            with self.subTest(kw=kw), self.assertRaises(ValueError):
                G.Params(**kw)

    def test_reject_unsorted_timestamps(self):
        with self.assertRaises(ValueError):
            history_of([record(2), record(0)])


class MetricTests(unittest.TestCase):
    def setUp(self):
        self.history = history_of([record(0), record(1), record(2, gold="none"), record(3, gold="none")])

    def test_known_wrong_merge_and_split(self):
        m = M.score([self.history], [np.array([0, 1, 0, 2])])
        self.assertEqual((m["tp"], m["fp"], m["fn"]), (0, 1, 1))
        self.assertEqual(m["precision"], 0)
        self.assertEqual(m["noise_iso"], 0.5)
        self.assertEqual(m["clutter"], 0.25)

    def test_singletons_are_not_a_gold_topic(self):
        m = M.score([self.history], [np.zeros(4, dtype=int)])
        self.assertEqual((m["tp"], m["fp"]), (1, 5))

    def test_flat_precision_is_vacuous(self):
        m = M.score([self.history], [G.flat(self.history)])
        self.assertEqual((m["precision"], m["recall"], m["clutter"]), (1, 0, 0))

    def test_gold_is_perfect(self):
        m = M.score([self.history], [self.history.gold])
        self.assertEqual((m["precision"], m["recall"], m["f1"], m["ari"]), (1, 1, 1, 1))

    def test_no_pairs_cross_day_boundaries(self):
        a = M.score([self.history], [self.history.gold])
        b = M.score([self.history, self.history], [self.history.gold, self.history.gold])
        self.assertEqual(b["tp"], 2 * a["tp"])
        self.assertEqual(b["ari"], 1)

    def test_shape_mismatch_is_not_silently_truncated(self):
        for histories, preds in [([self.history], []), ([self.history], [[0, 0]]), ([], [])]:
            with self.assertRaises(ValueError):
                M.score(histories, preds)


class FeatureTests(unittest.TestCase):
    def test_cleaning_preserves_original(self):
        r = record(0, body="Code 123456 https://example.com")
        original = r.copy()
        self.assertNotIn("123456", F.text_of(r))
        self.assertNotIn("https://", F.text_of(r))
        self.assertEqual(r, original)

    def test_tfidf_fits_only_train_and_cache_tracks_split(self):
        a = dict(history_id="person-01", split="train", records=[record(0, body="apricot")])
        b = dict(history_id="person-02", split="heldout", records=[record(1, body="zebra")])
        a["records"][0]["title"] = b["records"][0]["title"] = ""
        with tempfile.TemporaryDirectory() as tmp, patch.object(F, "CACHE", Path(tmp)):
            X = F.embed_all([a, b], "tfidf")
            self.assertLess((X[1] @ X[0].T).item(), 1)
            b["split"], a["split"] = "train", "heldout"
            F.embed_all([a, b], "tfidf")
            self.assertEqual(len(list(Path(tmp).glob("*.npy"))), 2)

    def test_bad_embedding_shape_rejected(self):
        with self.assertRaises(ValueError):
            history_of([record(0)]).set_embedding(np.ones((2, 2)))


class DatasetTests(unittest.TestCase):
    def test_source_rebuild_matches_committed_dataset(self):
        with tempfile.TemporaryDirectory() as tmp, patch.object(generate, "ROOT", Path(tmp)):
            with contextlib.redirect_stdout(io.StringIO()):
                generate.main()
            for relative in ["notifications.jsonl", "histories.json", "STATS.md"]:
                self.assertEqual(
                    (Path(tmp) / relative).read_bytes(), (F.DATA / relative).read_bytes(), relative
                )
            for path in (Path(tmp) / "histories").glob("*.json"):
                self.assertEqual(
                    path.read_bytes(), (F.DATA / "histories" / path.name).read_bytes(), path.name
                )

    def test_all_exported_notifications_match_engine_and_originals(self):
        histories, idf = F.build()
        cfg = json.loads((F.ROOT / "results/config.json").read_text())
        vectors = F.embed_all([d.meta for d in histories], cfg["method"])
        for d, X in zip(histories, vectors):
            with self.subTest(history_id=d.meta["history_id"]):
                d.set_embedding(X)
                expected = export_history(d, idf, G.Params(**cfg["params"]))
                actual = json.loads((F.ROOT / "prototype/data" / f"{d.meta['history_id']}.json").read_text())
                self.assertEqual(actual, expected)
                seen = set()
                for source, item in zip(d.records, actual["items"]):
                    for key in ["id", "timestamp", "title", "body", "sender", "app"]:
                        self.assertEqual(source[key], item[key])
                    self.assertNotIn("gold_group", item)
                    self.assertNotIn("needs_action", item)
                    why = item["semantic"]["why"]
                    if why:
                        self.assertTrue(set(why["previous_ids"]) <= seen)
                        self.assertGreaterEqual(why["score"] + 1e-6, why["threshold"])
                    seen.add(item["id"])


if __name__ == "__main__":
    unittest.main()
