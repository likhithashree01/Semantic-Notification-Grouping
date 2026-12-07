"""Data contracts, split isolation, ambiguity, and continuous-person histories."""

import copy
import tempfile
import unittest
from pathlib import Path

import numpy as np

from data import generate as D
from engine import features as F
from engine import grouping as G
from engine import metrics as M
from engine.evaluate import tune


class DataTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.raw = F.load_histories()
        cls.histories, _ = F.build(cls.raw)

    def parse_text(self, text):
        with tempfile.TemporaryDirectory() as folder:
            path = Path(folder) / "source.txt"
            path.write_text(text)
            return D.parse(path)

    def test_source_rejects_invalid_input_even_without_assertions(self):
        base = "@history person-01 2026-12-01 train\n@persona Example\n# event | Event\n"
        for text in [
            base + "25:00 | Gmail | | Subject | Body |",
            base + "10:00 | Gmail | | Subject | Body | Z",
            base + "10:00 | MissingApp | | Subject | Body |",
            base + "@noise nan",
            base + "@noise 1",
            base + "10:00 | Gmail | | Subject | |",
            "@history person-01 2026-12-01 train\n@persona Example\n10:00 | Gmail | | Subject | Body |",
        ]:
            with self.subTest(text=text), self.assertRaises(ValueError):
                self.parse_text(text)

    def test_split_templates_are_disjoint_and_sampling_is_bounded(self):
        pools = D.noise_pools()
        sets = [set(t[3] for t in pools[s]) for s in D.SPLITS]
        for i, left in enumerate(sets):
            for right in sets[i + 1 :]:
                self.assertFalse(left & right)
        history = D.parse(D.SRC / "train_histories.txt")[0]
        noise = D.make_noise(history, 10000, D.random.Random(1))
        self.assertEqual(len(noise), len(pools["train"]))
        self.assertTrue(all(r["gold_group"] == "none" for r in noise))

    def test_no_person_or_normalized_text_crosses_splits(self):
        records = [r for d in self.raw for r in d["records"]]
        D.validate(records, self.raw)
        self.assertEqual({d["split"] for d in self.raw}, set(D.SPLITS))
        altered = copy.deepcopy(self.raw)
        altered[-1]["persona"] = altered[0]["persona"]
        with self.assertRaisesRegex(ValueError, "person"):
            D.validate(records, altered)

    def test_cross_split_overlap_is_rejected(self):
        records = copy.deepcopy([r for d in self.raw for r in d["records"]])
        a = next(r for r in records if r["split"] == "train")
        b = next(r for r in records if r["split"] == "test")
        b["title"], b["body"] = a["title"], a["body"]
        with self.assertRaisesRegex(ValueError, "overlap"):
            D.validate(records, self.raw)

    def test_duplicate_ids_and_metadata_mismatch_are_rejected(self):
        records = copy.deepcopy([r for d in self.raw for r in d["records"]])
        records[1]["id"] = records[0]["id"]
        with self.assertRaisesRegex(ValueError, "ID"):
            D.validate(records, self.raw)
        records = [r for d in self.raw for r in d["records"]]
        meta = copy.deepcopy(self.raw)
        meta[0]["n"] += 1
        with self.assertRaisesRegex(ValueError, "count"):
            D.validate(records, meta)

    def test_reviewed_mislabels_are_corrected(self):
        person_01 = next(d for d in self.raw if d["history_id"] == "person-01")
        for record in person_01["records"]:
            if record["body"] == "Grades posted for HW2." or record["title"] == "Office hrs":
                self.assertEqual(record["gold_group"], "none")
        person_32 = next(d for d in self.raw if d["history_id"] == "person-32")
        self.assertEqual(
            next(r for r in person_32["records"] if "puppy pads" in r["body"])["gold_group"], "none"
        )

    def test_multi_day_activity_keeps_identity_and_elapsed_time(self):
        history = next(d for d in self.histories if d.meta["history_id"] == "person-46")
        topic = [i for i, r in enumerate(history.records) if r["gold_group"] == "person-46-outage-one"]
        self.assertGreater(len({history.records[i]["timestamp"][:10] for i in topic}), 1)
        self.assertEqual(len(set(history.gold[topic])), 1)
        self.assertGreater(history.t.max(), 8)
        self.assertTrue(np.all(np.diff(history.t) >= 0))
        # With identical vectors and an open group, crossing midnight never resets it.
        history.set_embedding(np.ones((history.n, 1)))
        self.assertEqual(len(set(G.online(history, G.Params(tau=0.9, close_h=48)))), 1)

    def test_duplicate_delivery_retains_separate_ids_and_shared_topic(self):
        d = next(d for d in self.raw if d["history_id"] == "person-44")
        dup = [r for r in d["records"] if r["title"] == "P732 delivered"]
        self.assertEqual(len(dup), 2)
        self.assertNotEqual(dup[0]["id"], dup[1]["id"])
        self.assertEqual(dup[0]["gold_group"], dup[1]["gold_group"])

    def test_ambiguous_records_are_present_but_not_scored(self):
        d = next(d for d in self.histories if d.meta["history_id"] == "person-41")
        scores = M.score([d], [d.gold])
        self.assertEqual(scores["observed_records"], d.n)
        self.assertEqual(scores["ambiguous_excluded"], 2)
        self.assertEqual(scores["n"], d.n - 2)
        self.assertEqual(scores["f1"], 1)

    def test_noise_profiles_and_singletons_are_not_fixed_size(self):
        shares = {d["target_standalone_share"] for d in self.raw}
        self.assertTrue(shares <= {0, 0.1, 0.2, 0.3, 0.4, 0.5} and {0, 0.5} <= shares)
        self.assertGreater(max(d["n"] for d in self.raw), min(d["n"] for d in self.raw) * 5)
        d = next(d for d in self.histories if d.meta["history_id"] == "person-48")
        self.assertEqual(len(set(d.gold)), d.n)

    def test_tuning_refuses_training_and_test_streams(self):
        for split in ("train", "test"):
            with self.assertRaisesRegex(ValueError, "validation"):
                tune([next(d for d in self.histories if d.meta["split"] == split)], 0.85, grid={})


if __name__ == "__main__":
    unittest.main()
