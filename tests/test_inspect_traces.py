import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from pathlib import Path
from unittest.mock import patch

from src.book import game_signature
from src.inspect_traces import main


class TraceReader(unittest.TestCase):
    def test_private_view(self):
        row = {
            "round": 1,
            "player": 0,
            "model": "Qwen4",
            "kind": "proposal",
            "attempt": 1,
            "prompt": "Baron",
            "answer": "10,10,10",
            "reasoning": None,
        }
        rows = [dict(row, game_id="a", reasoning="BF16"),
                dict(row, game_id="b", reasoning="Fréchette"),
                dict(row, game_id="b", answer="Ferejhon", truncated=True, error="Incomplete")]

        def read(*options):
            out = io.StringIO()
            with redirect_stdout(out):
                main([str(folder), *options])
            return out.getvalue()

        with tempfile.TemporaryDirectory() as tmp, patch("src.inspect_traces.verify") as verify:
            folder = Path(tmp)
            (folder / "manifest.json").write_text("{}")
            (folder / "decisions.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
            self.assertEqual(read(), "a\nb\n")
            self.assertEqual(read("--mentions"), "b\n")
            view = read("--game", "b")
            for text in ("Fréchette", "AI player 1", "[Missing]", "Ferejhon", "Incomplete", "Output truncated"):
                self.assertIn(text, view)
            self.assertNotIn("BF16", view)
            verify.assert_called_with(folder)

    def test_offline_explorer(self):
        game = {"weights": [45, 45, 9], "shares": ["10.00"] * 3, "payments": ["18.00"] * 3, "rounds": []}
        games = [dict(game, number=2, game_id="b", shares=["14.00", "14.00", "2.00"],
                      payments=["22.00", "22.00", "10.00"]),
                 dict(game, number=1, game_id="a")]
        trace = {
            "player": 2,
            "round": 1,
            "kind": "vote",
            "prompt": "Same prompt",
            "attempt": 1,
            "reasoning": "</script><script>@@brand@@</script>",
            "answer": "no",
            "raw": "omit-me",
        }
        attempts = [dict(trace, game_id="b", attempt=2), dict(trace, game_id="a"),
                    dict(trace, game_id="b", error="Invalid", answer="?", truncated=True)]
        with tempfile.TemporaryDirectory() as tmp, patch("src.trace_view.validate") as validate:
            folder = Path(tmp)
            (folder / "manifest.json").write_text("{}")
            for name, rows in [("games", games), ("decisions", attempts)]:
                (folder / (name + ".jsonl")).write_text("".join(json.dumps(r) + "\n" for r in rows))
            validate.return_value = {"completed": 2, "scheduled": 2}
            with redirect_stdout(io.StringIO()):
                main([tmp, "--html"])
            validate.assert_called_once_with(folder, {}, require_pending=False)
            path = folder / "trace-explorer.html"
            self.assertEqual(path.stat().st_mode & 0o777, 0o600)
            html = path.read_text()
            self.assertIn(f'name="game-signature" content="{game_signature(games)}"', html)
            self.assertNotIn("omit-me", html)
            self.assertNotIn(trace["reasoning"], html)
            payload = html.split('<script type="application/json" id="records">', 1)[1]
            data = json.loads(payload.split("</script>", 1)[0])
            self.assertEqual(data["prompts"], ["Same prompt"])
            first, second = data["games"]
            self.assertEqual([first["number"], second["number"]], [1, 2])
            self.assertEqual(len(first["traces"]), 1)
            self.assertEqual(second["shares"][2], "2.00")
            self.assertEqual(second["payments"][2], "10.00")
            bad, used = second["traces"]
            self.assertTrue(bad["truncated"])
            self.assertEqual(bad["error"], "Invalid")
            self.assertIsNone(used["error"])
            self.assertEqual(used["prompt"], 0)
            self.assertEqual(used["reasoning"], trace["reasoning"])
            self.assertEqual(used["answer"], "no")

    def test_explorer_requires_final_payouts(self):
        with tempfile.TemporaryDirectory() as tmp, patch("src.trace_view.validate") as validate:
            folder = Path(tmp)
            (folder / "manifest.json").write_text("{}")
            validate.return_value = {"completed": 1, "scheduled": 2}
            with self.assertRaisesRegex(ValueError, "final payouts"):
                main([tmp, "--html"])
            self.assertFalse((folder / "trace-explorer.html").exists())

    def test_stalled_run_with_no_payment_log_keeps_its_traces(self):
        from src.trace_view import collect
        game = dict(game_id="a", number=1, weights=[9, 45, 45])
        attempt = dict(game_id="a", round=1, kind="vote", player=1, attempt=3,
                       prompt="Vote?", answer="unclear", error="Invalid")
        with tempfile.TemporaryDirectory() as tmp, patch("src.trace_view.validate") as validate:
            folder = Path(tmp)
            (folder / "decisions.jsonl").write_text(json.dumps(attempt) + "\n")
            validate.return_value = {"completed": 0, "stalled": 1, "scheduled": 1}
            record, = collect(folder, {"games": [game]})["games"]
            self.assertIsNone(record["shares"])
            self.assertIsNone(record["payments"])
            self.assertEqual(record["traces"][0]["attempt"], 3)
