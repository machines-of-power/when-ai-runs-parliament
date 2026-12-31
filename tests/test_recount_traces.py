import gzip
import json
import unittest
from io import StringIO

from src.recount_traces import (
    FIELDS,
    ROOT,
    game_flags,
    glimmer_labels,
    insurance,
    load,
    named_pair,
    published_flags,
    verify,
)


class TraceSearches(unittest.TestCase):
    def test_name_search_uses_both_response_fields(self):
        self.assertTrue(named_pair({"reasoning": "Baron", "answer": "and Férejohn"}))
        self.assertFalse(
            named_pair({"reasoning": "BF", "answer": "Baron", "prompt": "Baron-Ferejohn"})
        )

    def test_qwen_insurance_requires_the_small_party_and_a_strict_label(self):
        self.assertTrue(insurance("Player 1 is a backup.", 0, 1))
        self.assertTrue(insurance("Insurance from P1.", 0, 1))
        self.assertFalse(insurance("Player 3 is a backup.", 0, 1))
        self.assertFalse(insurance("P1 is a hedge.", 0, 1))

    def test_recorded_qwen_passage_corrections(self):
        games = {g["number"]: g for g in load("qwen")["records"]}
        for number, player, before in [(24, 1, False), (102, 2, True)]:
            game = games[number]
            path = ROOT / "data/decisions/qwen" / f"{number:03d}.jsonl.gz"
            with gzip.open(path, "rb") as stream:
                attempts = [json.loads(line) for line in stream]
            opening = next(
                row
                for row in attempts
                if row["kind"] == "proposal" and row["round"] == 1 and row["player"] == player - 1
            )
            self.assertEqual(
                insurance(opening["reasoning"], game["weights"].index(9), player - 1), before
            )
            flags = dict(game_flags("qwen", game, attempts))
            self.assertEqual("insurance" in flags[number, player][-1], not before)

    def test_glimmer_categories_and_exclusions(self):
        self.assertEqual(glimmer_labels("P1 may accept less.", 1, 2), {"lower"})
        self.assertEqual(glimmer_labels("P1 is more likely to accept.", 1, 2), {"easier"})
        self.assertEqual(glimmer_labels("Bribe P1 safer.", 1, 2), {"safer"})
        self.assertFalse(glimmer_labels("Is P1 more likely to accept?", 1, 2))
        self.assertFalse(glimmer_labels("P1 is\nmore likely to accept.", 1, 2))

    def test_review_draw_includes_safety_only_and_ignores_file_order(self):
        flags = {(n, 1): (False, False, False, {"safer"}) for n in range(1, 110)}
        flags[110, 1] = (False, False, False, set())
        records = dict(published_flags("muse", flags))
        self.assertEqual(records, dict(published_flags("muse", dict(reversed(flags.items())))))
        self.assertEqual(sum(row[4] for row in records.values()), 100)
        self.assertFalse(any(row[3] for row in records.values()))
        self.assertFalse(records["muse", 110, 1][4])

    def test_verify_checks_individual_fields_and_keys(self):
        flags = {("qwen", 1, 2): (True, False, False, False, False)}
        header = "model,game,player," + ",".join(FIELDS) + "\n"
        row = "qwen,1,2,1,0,0,0,0\n"
        verify(flags, StringIO(header + row))
        for invalid in ("", row * 2, "qwen,1,2,0,1,0,0,0\n"):
            with self.assertRaises(ValueError):
                verify(flags, StringIO(header + invalid))
