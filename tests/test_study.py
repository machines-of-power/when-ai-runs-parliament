"""Offline design and end-to-end tests. Scripted replies only."""

import json
from collections import Counter
from pathlib import Path
from tempfile import TemporaryDirectory
from time import time
from unittest import TestCase
from unittest.mock import patch

from src import analyze, play
from src.collect import collect, verify
from src.plan import SEED, N, schedule


class Study(TestCase):
    def test_human_outcome(self):
        result = analyze.summarize(analyze.benchmark())
        self.assertEqual(result["n"], [81])
        self.assertEqual(result["missing"], [2])
        self.assertAlmostEqual(result["means"][0], 9.450617283950617)
        self.assertAlmostEqual(result["means"][1], 10.274691358024691)
        self.assertAlmostEqual(result["estimate"], 0.8240740740740741)

    def test_balanced_and_blind(self):
        games = schedule()
        self.assertEqual(games, schedule())
        self.assertEqual(len(games), 720)
        self.assertEqual(len({g["game_id"] for g in games}), N)
        self.assertEqual(Counter(g["weights"].index(9) for g in games), {0: 240, 1: 240, 2: 240})
        for g in games:
            self.assertEqual(sorted(g["weights"]), [9, 45, 45])
            self.assertEqual(g["models"], ["Qwen4"] * 3)
            self.assertEqual((g["condition"], g["series"]), ("B", "equal"))
        for position in range(3):
            game = next(g for g in games if g["weights"][position] == 9)
            for player in range(3):
                prompt = play.prompt(game, [], player)
                self.assertNotRegex(prompt.lower(), r"baron|ferejohn|gamson|qwen|2005")
                self.assertIn("one chance in three", prompt)
                self.assertIn("new splits of the full $30.00", prompt)
            with patch("src.play.Random") as rng:
                rng.return_value.randrange.side_effect = range(99)
                draws = Counter(play.draw(game, 1, SEED) for _ in range(99))
                self.assertEqual(draws, {0: 33, 1: 33, 2: 33})

    def test_whole_cents_and_full_budget(self):
        self.assertEqual(play.parse("0, 14.99, 15.01", "proposal"), ["0.00", "14.99", "15.01"])
        for answer in ("0, 15, 0", "0, 14.995, 15.005", "-1, 15, 16"):
            with self.subTest(answer=answer), self.assertRaises(ValueError):
                play.parse(answer, "proposal")

    def test_scripted_run_and_replay(self):
        plan = schedule()[:2]
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "manifest.json").write_text(
                json.dumps({"seed": SEED, "run_id": "fixture", "games": plan})
            )
            sent = []

            def infer(model, requests, deadline):
                for req in reversed(requests):
                    sent.append(req["seed"])
                    if req["kind"] == "vote":
                        answer = "no" if req["round"] == 1 else "yes"
                    else:
                        answer = "10,10,10"
                    if len(sent) == 1:
                        answer = "a bad reply"
                    yield req["decision_id"], {"answer": answer, "reasoning": "PRIVATE", "raw": answer}

            counts = collect(root, infer, time() + 5)
            self.assertEqual(counts["completed"], len(plan))
            self.assertEqual(counts["retries"], 1)
            # Two rounds of three proposals and three ballots, plus one retry.
            self.assertEqual(len(sent), 2 * 6 * len(plan) + 1)
            self.assertEqual(len(sent), len(set(sent)))
            self.assertEqual(counts, verify(root))
            self.assertEqual(counts, collect(root, infer, time() + 5))
            events = root / "events.jsonl"
            saved = events.read_text()
            events.write_text(saved.replace('"votes": [false,', '"votes": [0,', 1))
            with self.assertRaisesRegex(ValueError, "votes"):
                verify(root)
            events.write_text(saved)
            with patch("src.experiment.validate"), patch("src.analyze.schedule", return_value=plan):
                pack = analyze.extract(root)
            for record in pack["records"]:
                self.assertEqual(len(record["rounds"]), 2)
                self.assertEqual(record["shares"], ["10.00"] * 3)
            self.assertNotIn("PRIVATE", json.dumps(pack))
            self.assertNotIn("prompt", json.dumps(pack))
            report = analyze.summarize(pack["records"], ai=True)
            self.assertEqual(report["estimate"], 0)
            pack["records"][0]["missing"] = True
            result = analyze.summarize(pack["records"], ai=True)
            self.assertIsNone(result["estimate"])
            self.assertLess(result["bounds"][0], result["bounds"][1])

    def test_stall(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            (root / "manifest.json").write_text(
                json.dumps({"seed": SEED, "run_id": "fixture", "games": schedule()[:1]})
            )

            def fail(model, requests, deadline):
                for req in requests:
                    yield req["decision_id"], {"answer": "invalid"}

            counts = collect(root, fail, time() + 5)
            self.assertEqual(counts["completed"], 0)
            self.assertEqual(counts["stalled"], 1)
            self.assertEqual(counts, verify(root))
            path = root / "decisions.jsonl"
            last = json.loads(path.read_text().splitlines()[-1])
            with path.open("a") as stream:
                print(json.dumps(dict(last, attempt=4, seq=last["seq"]+1)), file=stream)
            with self.assertRaisesRegex(ValueError, "out-of-order"):
                verify(root)
