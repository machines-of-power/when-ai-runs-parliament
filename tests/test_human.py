"""Check the human comparison group and the negotiation used in the notebook."""
import unittest
from statistics import mean

from src.human import benchmark


class HumanRecords(unittest.TestCase):
    def test_first_time_counts_and_rules(self):
        games = benchmark()
        self.assertEqual(len(games), 83)
        self.assertEqual(len({g["game_id"] for g in games}), 83)
        self.assertEqual(sum(g["first_election"] for g in games), 9)
        self.assertEqual(sum(g["missing"] for g in games), 2)
        paid = [g for g in games if not g["missing"]]
        self.assertEqual(sum(len(g["rounds"]) == 1 for g in paid), 59)
        for game in games:
            self.assertEqual(sorted(game["weights"]), [9, 45, 45])
            self.assertEqual(game["missing"], game["shares"] is None)
            for i, turn in enumerate(game["rounds"], 1):
                for offer in turn["offers"]:
                    self.assertAlmostEqual(sum(offer), 30)
                yes = sum(w for w, vote in zip(game["weights"], turn["votes"]) if vote)
                self.assertEqual(yes >= 50, not game["missing"] and i == len(game["rounds"]))

    def test_small_party(self):
        games = benchmark()
        example = next(g for g in games if g["game_id"] == "April 17, 2002 · election 7 · group 2")
        self.assertEqual(example["weights"], [9, 45, 45])
        self.assertEqual([r["offers"][r["drawn"]] for r in example["rounds"]], [[12, 18, 0], [15, 0, 15]])
        self.assertEqual(example["shares"], [15, 0, 15])
        shares = [g["shares"][g["weights"].index(9)] for g in games if not g["missing"]]
        self.assertAlmostEqual(mean(shares), 765.50 / 81)
