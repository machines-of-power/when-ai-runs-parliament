"""Test the downloadable records without access to a model or collection logs."""

import gzip
import json
import unittest

from src import journals, replications


class DecisionArchive(unittest.TestCase):
    def test_complete_replay(self):
        report = journals.verify()
        for key, attempts, decisions, invalid, stalled in [
            ("qwen", 4513, 4338, 179, 4),
            ("muse", 4566, 4566, 0, 0),
        ]:
            with self.subTest(model=key):
                counts = report[key]
                self.assertEqual(counts["attempts"], attempts)
                self.assertEqual(counts["traces"], attempts)
                self.assertEqual(counts["decisions"], decisions)
                self.assertEqual(counts["retries"], attempts - decisions)
                self.assertEqual(counts["invalid_attempts"], invalid)
                self.assertEqual(counts["stalled"], stalled)
                self.assertEqual(counts["completed"], 720 - stalled)

    def test_compression_preserves_original_bytes(self):
        # Retain insignificant whitespace and integers above JavaScript's safe range.
        data = b'{"seed": 7472287041236393856, "answer":"yes"} \n'
        packed = journals._compress(data)
        self.assertEqual(gzip.decompress(packed), data)
        self.assertEqual(packed[4:8], bytes(4))
        self.assertEqual(journals._compress(data), packed)

    def test_no_duplicate_out_of_order_or_incomplete_records(self):
        for data in [b'{"seq": true}\n', b'{"seq": 2}\n{"seq": 1}\n',
                     b'{"seq": 1}\n{"seq": 1}\n', b'{"seq": 3}']:
            with self.subTest(data=data), self.assertRaises(ValueError):
                list(journals._entries(data, "decisions", {}))
        sequence = {}
        list(journals._entries(b'{"seq": 5}\n', "events", sequence))
        with self.assertRaises(ValueError):
            list(journals._entries(b'{"seq": 5}\n', "decisions", sequence))

    def replay(self, number, edit=None):
        folder = journals.ROOT / "data" / "decisions" / "qwen"
        manifest = json.loads((folder / "manifest.json").read_bytes())
        spec = next(g for g in manifest["games"] if g["number"] == number)
        expected = next(g for g in replications.load("qwen")["records"] if g["number"] == number)
        entries = []
        for log in ("decisions", "events", "games"):
            name = f"{number:03}" if log == "decisions" else log
            data = gzip.decompress((folder / f"{name}.jsonl.gz").read_bytes())
            entries.extend(e for e in journals._entries(data, log, {}) if e[2]["number"] == number)
        if edit:
            edit(entries, expected)
        return journals._replay_game(manifest, spec, sorted(entries),
                                     replications.archive_checker("qwen", manifest), expected)

    def test_three_invalid_votes_produce_no_payment(self):
        game, invalid = self.replay(96)
        self.assertEqual((game.attempts, game.retries, invalid), (8, 2, 3))
        self.assertTrue(game.stalled)
        self.assertFalse(game.completed)
        self.assertIsNone(game.checkpoint())
        self.assertIsNone(game.votes[2])

    def test_replay_checks_prompt_trace_and_unselected_proposals(self):
        def leak(entries, expected):
            row = entries[0][2]
            row["prompt"] += "\nAnother player proposed $12, $9, $9."

        def edit_trace(entries, expected):
            entries[0][2]["reasoning"] += " edited"

        def edit_offer(entries, expected):
            turn = expected["rounds"][0]
            turn["offers"][(turn["drawn"] + 1) % 3] = ["30.00", "0.00", "0.00"]

        for edit, message in [(leak, "prompt"), (edit_trace, "raw output"),
                              (edit_offer, "numerical export")]:
            with self.subTest(edit=edit.__name__), self.assertRaisesRegex(ValueError, message):
                self.replay(125, edit)
