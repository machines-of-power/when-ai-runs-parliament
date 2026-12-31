import csv
import gzip
import unittest

from src.replications import ROOT, RUNS, load
from src.strategy_review import recount, verify_text


class StrategyReviewTest(unittest.TestCase):
    def test_full_corpus_and_shared_ideas(self):
        counts = recount(ROOT, {k: load(k) for k in RUNS})
        for model, expected in [
            ("qwen", (1285, 1208, 1413, 1284, 1276, 1148, 85, 43, 52)),
            ("muse", (482, 920, 1327, 1440, 1327, 1, 1326, 0, 72)),
        ]:
            stats = counts[model]
            self.assertEqual(stats["total"], 1440)
            keys = ("S", "L", "D", "C", "overlap", "both", "small only", "large only", "uncertain")
            self.assertEqual(tuple(stats[k] for k in keys), expected)
            self.assertEqual(stats["overlap"], sum(stats[k] for k in keys[5:8]))

    def test_citations_and_offer_in_game_664(self):
        with gzip.open(ROOT / "data/strategy-review.csv.gz", "rt", encoding="utf-8-sig") as f:
            row, = [r for r in csv.DictReader(f) if r["model"] == "muse"
                    and r["game"] == "664" and r["proposer"] == "1"]
        self.assertEqual((row["small_usd"], row["large_rival_usd"]), ("10.01", "0.01"))
        self.assertGreater(verify_text(ROOT, row), 0)
        with self.assertRaises(ValueError):
            verify_text(ROOT, dict(row, passages=row["passages"] + " [altered]"))
