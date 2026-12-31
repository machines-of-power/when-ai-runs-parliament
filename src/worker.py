"""Serve Qwen4 on one GPU through newline-delimited JSON over SSH.

Run with --weights pointing to the verified, pinned snapshot. Only protocol
messages are written to stdout. Consume stderr separately from the data stream.
"""
import argparse
import hashlib
import json
import os
import sys
from functools import partial
from pathlib import Path

if __package__:
    from .serve import (
        MODEL,
        RELEASES,
        REVISIONS,
        THINKING,
        TOKEN_LIMITS,
        TOP_K,
        decode,
        encode,
        reasoning_markers,
        split_output,
        thinking_usage,
        valid_limits,
    )
else:  # A remote snapshot contains these two scripts side by side.
    from serve import (
        MODEL,
        RELEASES,
        REVISIONS,
        THINKING,
        TOKEN_LIMITS,
        TOP_K,
        decode,
        encode,
        reasoning_markers,
        split_output,
        thinking_usage,
        valid_limits,
    )


# The scheduler can queue a whole wave. Only this many sequences are live on GPU.
ACTIVE = {MODEL: 32}


def engine_options(model, location, max_seqs, eager):
    if model != MODEL:
        raise ValueError("Expected Qwen4")
    options = {
        "model": location,
        "trust_remote_code": True,
        "dtype": "bfloat16",
        "tensor_parallel_size": 1,
        "language_model_only": True,
        "enforce_eager": eager,
        "max_model_len": -1,
        "gpu_memory_utilization": 0.95,
        "max_num_seqs": max_seqs,
        "max_num_batched_tokens": 2048,
        "enable_chunked_prefill": True,
        "enable_prefix_caching": False,
        "enable_flashinfer_autotune": False,
        "attention_config": {"indexer_kv_dtype": "fp8"},
    }
    if not eager:
        # Limit graph memory on 80 GB devices.
        options["cudagraph_capture_sizes"] = [
            n for n in (1, 2, 4, 8, 16, 32, 64, 128) if n < max_seqs
        ] + [max_seqs]
    return options


def load_worker(model, revision, weights, max_seqs, eager):
    import torch
    import transformers
    import vllm
    from vllm.config import ReasoningConfig
    from vllm.inputs import tokens_input
    from vllm.sampling_params import RequestOutputKind

    if vllm.__version__.split("+")[0] != "0.36.0":
        raise RuntimeError("The streaming worker requires vLLM 0.36.0")
    location = str(weights.resolve(strict=True))
    options = engine_options(model, location, max_seqs, eager)
    tokenizer = transformers.AutoTokenizer.from_pretrained(
        location, trust_remote_code=options["trust_remote_code"], local_files_only=True,
    )
    template = "encoding_qwen4.py"
    template_id = hashlib.sha256((weights / template).read_bytes()).hexdigest()
    encode(tokenizer, model, "Please read the instructions.")
    start, end = reasoning_markers(model)
    config = ReasoningConfig(reasoning_start_str=start, reasoning_end_str=end)
    llm = vllm.LLM(**options, reasoning_config=config)
    active = llm.llm_engine.vllm_config.reasoning_config
    if not active or not active.enabled:
        raise RuntimeError("The engine did not enable reasoning marker tracking")
    markers = {
        "start_ids": list(active.reasoning_start_token_ids),
        "end_ids": list(active.reasoning_end_token_ids),
    }
    if (decode(tokenizer, model, markers["start_ids"]) != start
            or decode(tokenizer, model, markers["end_ids"]) != end):
        raise RuntimeError("The engine uses different reasoning markers from the tokenizer")
    window = int(llm.llm_engine.model_config.max_model_len)
    if window < 1:
        raise RuntimeError("The engine returned no usable context window")
    options["max_model_len"] = window
    sampling = dict(
        temperature=1.0, top_p=0.95, top_k=TOP_K[model], min_p=0.0,
        presence_penalty=0.0, frequency_penalty=0.0, repetition_penalty=1.0,
        **TOKEN_LIMITS, detokenize=False,
    )
    settings = {
        "model_id": RELEASES[model], "revision": revision, "tokenizer_revision": revision,
        "tokenizer": type(tokenizer).__name__, "template": template, "template_sha256": template_id,
        "thinking": THINKING[model], "precision": "bfloat16", "engine": options,
        "reasoning_markers": markers, "sampling": sampling, "vllm": vllm.__version__, "transformers": transformers.__version__,
        "torch": str(torch.__version__), "cuda": torch.version.cuda,
    }
    info = {"model": model, "revision": revision, "settings": settings}
    params = partial(vllm.SamplingParams, **sampling, output_kind=RequestOutputKind.FINAL_ONLY)
    return Worker(info, tokenizer, llm, tokens_input, params)


def validate(batch):
    if not isinstance(batch, dict) or set(batch) != {"requests"} or not isinstance(batch["requests"], list):
        raise ValueError("Expected a requests array")
    seen = set()
    for row in batch["requests"]:
        if (not isinstance(row, dict) or set(row) != {"id", "prompt", "seed"}
                or type(row["id"]) not in (str, int) or row["id"] in seen
                or not isinstance(row["prompt"], str) or not row["prompt"].strip()
                or type(row["seed"]) is not int or not 0 <= row["seed"] < 2**63):
            raise ValueError("Each decision requires a unique ID, prompt and integer seed")
        seen.add(row["id"])
    return batch["requests"]


class Worker:
    def __init__(self, info, tokenizer, llm, tokens_input, params):
        self.info = info
        self.tokenizer = tokenizer
        self.llm = llm
        self.tokens_input = tokens_input
        self.params = params

    def stream(self, requests):
        """Submit all requests together, then emit finished decisions in completion order."""
        model = self.info["model"]
        settings = self.info["settings"]
        window = settings["engine"]["max_model_len"]
        limits = settings["sampling"]
        if not valid_limits(limits):
            raise ValueError("Missing or changed generation limits")
        markers = settings["reasoning_markers"]
        engine = self.llm.llm_engine
        pending = {}
        encodings = {}
        for slot, row in enumerate(requests):
            text = row["prompt"]
            if text not in encodings:
                encodings[text] = encode(self.tokenizer, model, text)
            ids, rendered = encodings[text]
            if len(ids) >= window:
                raise ValueError("Prompt leaves no room for a response in the context window")
            pending[str(slot)] = (row, ids, rendered)

        # In vLLM 0.36, add_request returns an internal identifier. Finished
        # RequestOutputs carry the external identifier supplied to add_request.
        for key, (row, ids, _) in pending.items():
            params = self.params(seed=row["seed"], max_tokens=window-len(ids))
            engine.add_request(key, self.tokens_input(ids.copy()), params)
        while engine.has_unfinished_requests():
            for output in engine.step():
                if not output.finished:
                    continue
                if output.request_id not in pending or len(output.outputs) != 1:
                    raise RuntimeError("Unexpected or repeated completion")
                row, ids, rendered = pending.pop(output.request_id)
                if list(output.prompt_token_ids) != ids:
                    raise RuntimeError("Engine changed prompt token IDs")
                completion = output.outputs[0]
                tokens = list(completion.token_ids)
                raw = decode(self.tokenizer, model, tokens)
                trace, answer = split_output(model, rendered, raw)
                used = thinking_usage(ids, tokens, **markers)
                if len(tokens) + len(ids) > window:
                    raise RuntimeError("Inference engine exceeded the context window")
                yield {"id": row["id"], "reply": {
                    **self.info, "seed": row["seed"], "rendered": rendered,
                    **({} if completion.finish_reason in ("stop", "length") else
                       {"request_error": "Engine stopped without a complete answer"}),
                    "input_token_ids": ids, "output_token_ids": tokens,
                    "prompt_tokens": len(ids), "completion_tokens": len(tokens),
                    "raw": raw, "reasoning": trace, "answer": answer,
                    "thinking_tokens": used,
                    "finish_reason": completion.finish_reason, "stop_reason": completion.stop_reason,
                    "truncated": completion.finish_reason == "length",
                }}
        if pending:
            raise RuntimeError("The engine stopped with missing completions")


def exchange(worker, incoming, outgoing):
    def emit(marker, record):
        # ASCII escaping keeps control characters, line separators and marker-like
        # strings inside a reply from becoming protocol lines of their own.
        data = json.dumps(record, ensure_ascii=True, allow_nan=False, separators=(",", ":"))
        print(marker, data, file=outgoing, flush=True)

    emit("@@READY", worker.info)
    for line in incoming:
        for result in worker.stream(validate(json.loads(line))):
            emit("@@RESULT", result)
        # Never mark an interrupted or incomplete batch done.
        print("@@DONE", file=outgoing, flush=True)


def protocol_output():
    # Reserve the original stdout for protocol writes before importing GPU
    # libraries. Native code and spawned children also see fd 1 as stderr.
    sys.stdout.flush()
    writer = os.fdopen(os.dup(1), "w", encoding="ascii")
    os.dup2(2, 1)
    return writer


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--model", choices=RELEASES, required=True)
    parser.add_argument("--weights", type=Path, required=True)
    parser.add_argument("--revision", choices=REVISIONS.values(), required=True)
    parser.add_argument("--max-seqs", type=int, help="Concurrent sequences on one GPU")
    parser.add_argument("--eager", action="store_true", help="Disable graph capture for diagnostics")
    args = parser.parse_args()
    if args.max_seqs is not None and not 1 <= args.max_seqs <= 128:
        parser.error("Choose --max-seqs between 1 and 128")
    os.environ.update(HF_HUB_OFFLINE="1", HF_HUB_DISABLE_TELEMETRY="1", VLLM_NO_USAGE_STATS="1",
                      VLLM_WORKER_MULTIPROC_METHOD="spawn", TOKENIZERS_PARALLELISM="false")
    with protocol_output() as outgoing:
        worker = load_worker(args.model, args.revision, args.weights, args.max_seqs or ACTIVE[args.model],
                             args.eager)
        exchange(worker, sys.stdin, outgoing)


if __name__ == "__main__":
    main()
