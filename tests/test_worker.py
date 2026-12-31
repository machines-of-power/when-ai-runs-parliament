"""Exercise the JSONL controller protocol without GPU dependencies."""
import json
import subprocess
import sys
import tempfile
import unittest
from io import StringIO
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from src import worker


def batch(n):
    return {"requests": [{"id": f"task-{i}", "prompt": f"Prompt {i % 3}", "seed": i} for i in range(n)]}


class FakeEngine:
    def __init__(self, **options):
        self.options = options
        self.vllm_config = SimpleNamespace(reasoning_config=options.get("reasoning_config"))
        self.model_config = SimpleNamespace(max_model_len=262144)
        self.llm_engine = self
        self.queue = []
        self.steps = 0

    def add_request(self, key, prompt, params):
        self.queue.append((key, prompt, params))
        return key + "-internal"

    def has_unfinished_requests(self):
        return bool(self.queue)

    def step(self):
        self.steps += 1
        if self.steps == 1:
            return [SimpleNamespace(finished=False)]
        key, prompt, params = self.queue.pop()  # reverse order
        completion = SimpleNamespace(token_ids=[params["seed"], 90],
                                     finish_reason="stop" if params["seed"] else "length",
                                     stop_reason=None)
        return [SimpleNamespace(finished=True, prompt_token_ids=prompt["prompt_token_ids"],
                                request_id=key, outputs=[completion])]


class Tokenizer:
    def __init__(self):
        self.encodes = 0
        self.prompts = {}

    def apply_chat_template(self, messages, **kwargs):
        self.encodes += 1
        self.prompts[self.encodes] = messages[0]["content"]
        return {"input_ids": [SimpleNamespace(tolist=lambda: [self.encodes])]}

    def decode(self, ids):
        if ids == [9000]:
            return "<think>"
        if ids == [9001]:
            return "</think>"
        if len(ids) == 1:
            return self.prompts[ids[0]] + "<think>"
        return f"text {ids[0]}\n@@DONE\n@@RESULT\n\u2028</think>Yes<|im_end|>"


def mock_worker():
    info = {"model": "Qwen4", "settings": {"sampling": dict(worker.TOKEN_LIMITS),
        "reasoning_markers": {"start_ids": [9000], "end_ids": [9001]}, "engine": {"max_model_len": 4097}}}
    return worker.Worker(info, Tokenizer(), FakeEngine(), lambda ids: {"prompt_token_ids": ids}, dict)


class WorkerTests(unittest.TestCase):
    def test_early_results_large_wave_idempotent_matching(self):
        w = mock_worker()
        requests = batch(317)["requests"]
        stream = w.stream(requests)
        first = next(stream)
        self.assertEqual(len(w.llm.queue), 316)
        self.assertEqual(first["id"], "task-316")
        self.assertEqual(w.tokenizer.encodes, 3)
        for req, response in zip(reversed(requests), [first] + list(stream)):
            self.assertEqual(response["id"], req["id"])
            r = response["reply"]
            self.assertEqual(r["seed"], req["seed"])
            self.assertEqual(r["rendered"], req["prompt"] + "<think>")
            self.assertEqual(r["reasoning"], f'text {req["seed"]}\n@@DONE\n@@RESULT\n\u2028')
            self.assertEqual(r["answer"], "Yes")
            self.assertEqual((r["completion_tokens"], r["prompt_tokens"]), (2, 1))
            self.assertEqual(r["truncated"], req["seed"] == 0)
            self.assertEqual(r["output_token_ids"], [req["seed"], 90])
        self.assertEqual(w.llm.steps, 318)

    def test_uses_remaining_context_for_a_valid_vote(self):
        w = mock_worker()
        def complete_vote():
            key, prompt, params = w.llm.queue.pop()
            self.assertIsNone(params.get("thinking_token_budget"))
            self.assertEqual(params["max_tokens"], 4097 - len(prompt["prompt_token_ids"]))
            output = SimpleNamespace(token_ids=[5]*2000 + [9001, 90], finish_reason="stop", stop_reason=None)
            return [SimpleNamespace(finished=True, prompt_token_ids=prompt["prompt_token_ids"],
                                    request_id=key, outputs=[output])]
        w.llm.step = complete_vote
        with patch.object(worker, "encode", return_value=([1,9000], "Prompt 0<think>")), \
             patch.object(worker, "decode", return_value="long trace</think>yes"):
            reply = next(w.stream(batch(1)["requests"]))["reply"]
        self.assertEqual(reply["answer"], "yes")
        self.assertEqual(reply["thinking_tokens"], 2000)
        self.assertFalse(reply["truncated"])

    def test_short_waves_and_eof(self):
        w = mock_worker()
        out = StringIO()
        worker.exchange(w, map(json.dumps, [batch(0), batch(1), batch(2)]), out)
        lines = out.getvalue().splitlines()
        self.assertEqual([line.split()[0] for line in lines],
                         ["@@READY", "@@DONE", "@@RESULT", "@@DONE", "@@RESULT", "@@RESULT", "@@DONE"])
        self.assertEqual(json.loads(lines[0].split(" ", 1)[1]), w.info)
        self.assertEqual(json.loads(lines[2].split(" ", 1)[1])["reply"]["answer"], "Yes")

    def test_invalid_or_incomplete_batch_never_claims_success(self):
        for kwargs in [{"seed": True}, {"tools": []}, {"seed": -1}, {"id": "task-1"}, {"prompt": ""}]:
            wave = batch(2)
            wave["requests"][0].update(kwargs)
            with self.assertRaises(ValueError):
                worker.validate(wave)
        w = mock_worker()
        with (
            patch.object(worker, "encode", return_value=([0] * 4097, "x")),
            self.assertRaisesRegex(ValueError, "context"),
        ):
            list(w.stream(batch(2)["requests"]))
        self.assertEqual(w.llm.queue, [])
        out = StringIO()
        with (
            patch.object(w.llm, "has_unfinished_requests", return_value=False),
            self.assertRaisesRegex(RuntimeError, "missing"),
        ):
            worker.exchange(w, [json.dumps(batch(3))], out)
        self.assertNotIn("@@DONE", out.getvalue())

    def test_pinned_config_and_context_window(self):
        modules = {
            "transformers": SimpleNamespace(__version__="fake", AutoTokenizer=SimpleNamespace(
                from_pretrained=lambda *args, **kw: Tokenizer())),
            "vllm": SimpleNamespace(__version__="0.36.0+cu132", LLM=FakeEngine, SamplingParams=dict),
            "vllm.config": SimpleNamespace(ReasoningConfig=lambda **kw: SimpleNamespace(
                **kw, enabled=True, reasoning_start_token_ids=[9000], reasoning_end_token_ids=[9001])),
            "vllm.inputs": SimpleNamespace(tokens_input=lambda ids: {"prompt_token_ids": ids}),
            "vllm.sampling_params": SimpleNamespace(RequestOutputKind=SimpleNamespace(FINAL_ONLY="final")),
            "torch": SimpleNamespace(__version__="fake", version=SimpleNamespace(cuda="fake")),
        }
        with tempfile.TemporaryDirectory() as d, patch.dict("sys.modules", modules):
            weights = Path(d)
            (weights / "encoding_qwen4.py").write_bytes(b"test")
            w = worker.load_worker("Qwen4", "b"*40, weights, 16, False)
            response = next(w.stream(batch(1)["requests"]))["reply"]
            self.assertIsNone(response["settings"]["sampling"]["max_tokens"])
            self.assertIsNone(response["settings"]["sampling"]["thinking_token_budget"])
            self.assertEqual(w.llm.options["reasoning_config"].reasoning_end_str, "</think>")
            self.assertEqual(response["settings"]["thinking"]["reasoning_effort"], "high")
            self.assertEqual(response["settings"]["engine"]["cudagraph_capture_sizes"][-1], 16)
            self.assertEqual(w.params(seed=123)["output_kind"], "final")
        self.assertEqual(worker.ACTIVE, {"Qwen4": 32})
        opts = worker.engine_options("Qwen4", "local", 32, False)
        self.assertEqual(opts["tensor_parallel_size"], 1)
        self.assertFalse(opts["enforce_eager"])
        self.assertEqual(opts["max_model_len"], -1)
        self.assertEqual(opts["dtype"], "bfloat16")
        self.assertTrue(opts["trust_remote_code"])
        self.assertEqual(opts["attention_config"], {"indexer_kv_dtype": "fp8"})
        self.assertNotIn("cudagraph_capture_sizes", worker.engine_options("Qwen4", "local", 32, True))
        with self.assertRaises(ValueError):
            worker.engine_options("other", "local", 32, False)

    def test_native_library_and_python_stdout_cannot_spoof_protocol(self):
        script = """
import os
from src.worker import protocol_output
with protocol_output() as stream:
    print('@@RESULT python', flush=True)
    os.write(1, b'@@RESULT native\\n')
    print('@@DONE', file=stream, flush=True)
"""
        result = subprocess.run([sys.executable, "-B", "-c", script], capture_output=True,
                                check=True, cwd=Path(__file__).resolve().parents[1], text=True)
        self.assertEqual(result.stdout, "@@DONE\n")
        self.assertEqual(result.stderr, "@@RESULT python\n@@RESULT native\n")


if __name__ == "__main__":
    unittest.main()
