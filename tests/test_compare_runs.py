"""Only numeric exports and scripted games are used here."""
import gzip
import json
import tempfile
import unittest
from pathlib import Path

from src import analyze, replications, serve
from src.plan import schedule
from src import compare_runs as paired


class PairedComparison(unittest.TestCase):
    def test_raw_replies_must_match_recorded_decisions_and_protocol(self):
        check = replications.archive_checker("qwen", {
            "revisions": serve.REVISIONS, "thinking": serve.THINKING,
            "stage": "scored", "max_attempts": 3,
        })
        model = serve.MODEL
        revision = serve.REVISIONS[model]
        settings = dict(model_id=serve.RELEASES[model], revision=revision,
                        tokenizer_revision=revision, thinking=serve.THINKING[model],
                        precision="bfloat16", engine={"max_model_len": 128},
                        sampling=dict(serve.TOKEN_LIMITS, temperature=1, top_p=.95, top_k=20))
        row = dict(model=model, revision=revision, settings=settings, finish_reason="stop",
                   prompt="Vote", rendered="Vote<think>", raw="example</think>yes",
                   reasoning="example", answer="yes", truncated=False,
                   input_token_ids=[1, 2], output_token_ids=[3, 4, 5],
                   prompt_tokens=2, completion_tokens=3)
        check(row)
        for change in (dict(answer="no"), dict(reasoning="edited"), dict(truncated=True),
                       dict(completion_tokens=4), dict(settings=dict(settings, precision="float16"))):
            with self.subTest(change=change), self.assertRaises(ValueError):
                check(dict(row, **change))

    def test_matched_games_and_intervals(self):
        qwen = replications.load("qwen")["records"]
        muse = replications.load("muse")["records"]
        report = replications.paired(qwen, muse)
        final = report["large_minus_small"]["all"]
        expected = analyze.summarize(muse, ai=True)
        self.assertEqual(final["muse"]["gap"], expected["estimate"])
        self.assertEqual(final["muse"]["interval95"], expected["interval"])
        self.assertEqual(final["qwen"]["n"], 716)
        self.assertEqual(final["qwen"]["missing"], 4)
        self.assertIsNone(final["muse_minus_qwen"]["gap"])
        self.assertEqual(report["large_minus_small"]["observed_pairs"]["muse"]["n"], 716)
        opening = report["opening_offers"]["all"]
        self.assertEqual(opening["muse_minus_qwen"]["n"], 720)
        self.assertAlmostEqual(opening["qwen"]["gap"], 0.974132, places=6)
        self.assertAlmostEqual(opening["muse"]["gap"], -9.965972, places=6)
        with self.assertRaises(ValueError):
            replications.paired(qwen, muse[:-1])
        with self.assertRaises(ValueError):
            replications.paired(qwen, muse[::-1])

    def test_two_offers_exclude_the_proposer(self):
        g = {
            "weights": [45, 9, 45],
            "missing": False,
            "shares": ["12.00", "3.00", "15.00"],
            "rounds": [
                {
                    "offers": [
                        ["12.00", "6.00", "12.00"],
                        ["9.00", "12.00", "9.00"],
                        ["12.00", "3.00", "15.00"],
                    ]
                }
            ],
        }
        final, offers = paired.scores(g)
        self.assertEqual(final, [3, 13.5])
        self.assertEqual(offers, (4.5, 12))

    def test_change_uses_paired_differences(self):
        # Gaps change from 5, 11 to 2, 14. The paired differences are -3 and +3.
        report = paired.contrast([(5, 10), (2, 13)], [(8, 10), (2, 16)], (-30, 30))
        change = report["muse_minus_qwen"]
        self.assertEqual(change["gap"], 0)
        self.assertEqual(change["standard_error"], 3)
        self.assertEqual(change["interval95"], [-5.88, 5.88])

    def test_missing_final_uses_known_partner_bounds(self):
        report = paired.contrast([(10, 10), (10, 10)], [None, (10, 10)], (-30, 15))
        change = report["muse_minus_qwen"]
        self.assertEqual(change["n"], 1)
        self.assertEqual(change["missing"], 1)
        self.assertIsNone(change["gap"])
        self.assertEqual(change["missing_bounds"], [-15, 7.5])

    def test_reordering_and_invalid_games(self):
        a = replications.load("qwen")
        first = a["records"][0]
        shuffled = dict(a, records=a["records"][::-1])
        self.assertEqual(list(paired.ordered(shuffled, schedule())), a["records"])
        turn = first["rounds"][0]
        for update in [
            {"weights": [9, 9, 45]},
            {"game_id": a["records"][1]["game_id"]},
            {"shares": ["5.00", "5.00", "5.00"]},
            {"rounds": [dict(turn, drawn=(turn["drawn"]+1)%3)]},
        ]:
            with self.subTest(update=update), self.assertRaises(ValueError):
                b = dict(a, records=[dict(first, **update), *a["records"][1:]])
                list(paired.ordered(b, schedule()))
        with self.assertRaises(ValueError):
            list(paired.ordered(dict(a, seed=a["seed"]+1), schedule()))

    def test_all_proposals_are_checked_even_if_they_lost_a_later_draw(self):
        pack = replications.load("muse")
        game = next(g for g in pack["records"] if len(g["rounds"]) > 1)
        turn = game["rounds"][1]
        i = (turn["drawn"] + 1) % 3
        for bad in (None, ["0.00"] * 3, ["10.001", "9.999", "10.00"], [10, 10, 10]):
            turn["offers"][i] = bad
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                list(paired.ordered(pack, [dict(g, models=["Muse"]*3) for g in schedule()]))

    def test_boolean_draw_and_incomplete_opening_are_rejected(self):
        pack = replications.load("qwen")
        game = next(g for g in pack["records"] if g["missing"])
        original = game["opening"].pop()
        with self.assertRaisesRegex(ValueError, "three proposals"):
            list(paired.ordered(pack, schedule()))
        game["opening"].append(original)
        turn = next(g["rounds"][0] for g in pack["records"]
                    if not g["missing"] and g["rounds"][0]["drawn"] == 1)
        turn["drawn"] = True
        with self.assertRaisesRegex(ValueError, "draw"):
            list(paired.ordered(pack, schedule()))

    def test_attempt_and_completion_counts_agree_with_round_history(self):
        pack = replications.load("qwen")
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "data/qwen.json.gz"
            path.parent.mkdir()
            for field in pack["counts"]:
                counts = pack["counts"].copy()
                counts[field] += 1
                path.write_bytes(gzip.compress(json.dumps(dict(pack, counts=counts)).encode()))
                with self.subTest(field=field), self.assertRaisesRegex(ValueError, "counts"):
                    replications.load("qwen", Path(tmp))
