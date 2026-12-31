"""Keep Qwen4 resident for the run and receive completions over one SSH stream."""
import json
import queue
import shlex
import subprocess
import threading
import time

from .collect import _append
from .experiment import read, write
from .serve import MODEL, RELEASES, REVISIONS, THINKING, valid_limits


def stable_settings(settings):
    """vLLM resolves max_model_len=-1 at each load. No other option may drift."""
    engine = dict(settings["engine"])
    window = engine.pop("max_model_len", None)
    if type(window) is not int or window < 1:
        raise ValueError("Invalid resolved context window")
    return dict(settings, engine=engine)


def _receive(stream, mailbox):
    try:
        for line in stream:
            if line.startswith("@@"):
                mailbox.put(line.rstrip("\n"))
    finally:
        mailbox.put(None)


class Resident:
    def __init__(self, directory, ssh):
        self.directory = directory
        self.ssh = ssh
        self.proc = None
        saved = directory / "servers.json"
        self.servers = read(saved) if saved.is_file() else {}
        history = directory / "loads.json"
        self.loads = read(history) if history.is_file() else {}
        if set(self.servers) - {MODEL} or any(load["model"] != MODEL for load in self.loads.values()):
            raise ValueError("Expected Qwen4 load history")
        if set(self.loads) != {str(i + 1) for i in range(len(self.loads))}:
            raise ValueError("Inconsistent model load history")
        if not self.loads and (directory / "submitted.jsonl").exists():
            raise ValueError("Cannot resume submitted requests without load history")
        self.load_id = None
        self.log = None
        if not valid_limits(read(directory / "manifest.json")):
            raise ValueError("Invalid generation limits in the run manifest")

    def __enter__(self):
        self.log = (self.directory / "runtime.log").open("ab")
        return self

    def __exit__(self, *args):
        try:
            self.unload()
        finally:
            self.log.close()

    def unload(self):
        if self.proc is None:
            return
        proc, self.proc = self.proc, None
        self.load_id = None
        try:
            proc.stdin.close()
            if proc.wait(timeout=75):
                raise RuntimeError("Qwen4 worker failed to exit cleanly")
        except BaseException:
            proc.kill()
            proc.wait()
            raise
        finally:
            self.listener.join(timeout=3)
            proc.stdout.close()

    def _line(self, deadline):
        try:
            line = self.mailbox.get(timeout=max(0, deadline - time.time()))
        except queue.Empty:
            raise TimeoutError("Run reached its spending deadline") from None
        if line is None:
            raise RuntimeError("Worker disconnected. See private runtime.log")
        tag, _, payload = line.partition(" ")
        if tag == "@@ERROR":
            raise RuntimeError("Inference worker failed. See private runtime.log")
        return tag, json.loads(payload) if payload else None

    def _start(self, model, deadline):
        if model != MODEL:
            raise ValueError("Expected Qwen4")
        if self.proc is not None:
            if self.load_id is None:
                raise RuntimeError("Worker did not finish loading")
            return 0.0
        if time.time() >= deadline:
            raise TimeoutError("No time left to load Qwen4")
        start = time.time()
        command = ("cd experiment && export PATH=$HOME/experiment/.venv/bin:$PATH "
                   "CUDA_VISIBLE_DEVICES=0 OMP_NUM_THREADS=4 HF_HUB_OFFLINE=1 "
                   "TOKENIZERS_PARALLELISM=false VLLM_NO_USAGE_STATS=1 && exec " +
                   shlex.join(["flock", "-n", "gpu.lock", ".venv/bin/python", "-u", "worker.py",
                               "--model", model, "--weights", "weights/" + model,
                               "--revision", REVISIONS[model]]))
        self.proc = subprocess.Popen(self.ssh + [command], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, stderr=self.log, text=True,
                                     encoding="utf-8", bufsize=1)
        self.mailbox = queue.Queue()
        self.listener = threading.Thread(target=_receive, args=(self.proc.stdout, self.mailbox),
                                         daemon=True)
        self.listener.start()
        tag, info = self._line(deadline)
        if tag != "@@READY" or info.get("model") != model or info["revision"] != REVISIONS[model]:
            raise RuntimeError("Unexpected worker release")
        settings = info["settings"]
        if (settings["model_id"] != RELEASES[model] or settings["precision"] != "bfloat16"
                or settings["thinking"] != THINKING[model] or settings["revision"] != REVISIONS[model]
                or settings["tokenizer_revision"] != REVISIONS[model]
                or not valid_limits(settings.get("sampling"))):
            raise RuntimeError("Unexpected model settings")
        config = stable_settings(settings)
        if model in self.servers and config != stable_settings(self.servers[model]["settings"]):
            raise RuntimeError("Settings changed on reload")
        # Keep the first recorded configuration as a fixed reference. A stop
        # between these writes may leave a first load that never sent work.
        if not self.loads:
            self.servers[model] = info
            write(self.directory / "servers.json", self.servers)
        elif model not in self.servers:
            raise ValueError("Missing reference configuration for previous load")
        self.load_id = str(len(self.loads) + 1)
        self.loads[self.load_id] = info
        write(self.directory / "loads.json", self.loads)
        return time.time() - start

    def __call__(self, model, requests, deadline):
        loaded = self._start(model, deadline)
        # Transport-only IDs are local to the batch. Only the prompt reaches the tokenizer.
        pending = {str(i): row for i, row in enumerate(requests)}
        items = [{"id": k, "prompt": r["prompt"], "seed": r["seed"]} for k, r in pending.items()]
        payload = json.dumps({"requests": items}, ensure_ascii=False)
        started = time.time()
        tokens, first = 0, None
        _append(
            self.directory / "submitted.jsonl",
            {
                "started_at": started,
                "model": model,
                "load_id": self.load_id,
                "decisions": [[r["decision_id"], r["attempt"], r["seed"]] for r in requests],
            },
        )
        self.proc.stdin.write(payload + "\n")
        self.proc.stdin.flush()
        try:
            while True:
                tag, packet = self._line(deadline)
                if tag == "@@DONE":
                    if pending:
                        raise ValueError("Batch ended before every reply was saved")
                    break
                if tag != "@@RESULT" or packet["id"] not in pending:
                    raise ValueError("Unknown or duplicate completion")
                row, reply = pending.pop(packet["id"]), packet["reply"]
                now = time.time()
                if not reply.get("request_error") or reply.get("raw") is not None:
                    if (reply["model"] != model or row["prompt"] not in reply["rendered"]
                            or row["seed"] != reply["seed"] or reply["revision"] != REVISIONS[model]
                            or reply["settings"] != self.loads[self.load_id]["settings"]
                            or type(reply.get("completion_tokens")) is not int
                            or type(reply.get("prompt_tokens")) is not int
                            or not 0 < reply["prompt_tokens"] < reply["settings"]["engine"]["max_model_len"]
                            or not 0 <= reply["completion_tokens"] <= (
                                reply["settings"]["engine"]["max_model_len"] - reply["prompt_tokens"])
                            or not isinstance(reply.get("output_token_ids"), list)
                            or len(reply["output_token_ids"]) != reply["completion_tokens"]):
                        raise ValueError("Response differs from submitted request")
                    tokens += reply["completion_tokens"]
                    if first is None:
                        first = now - started
                yield row["decision_id"], dict(reply, load_id=self.load_id,
                                               started_at=started, elapsed_seconds=now-started)
        finally:
            seconds = max(1e-9, time.time() - started)
            _append(
                self.directory / "throughput.jsonl",
                {
                    "model": model,
                    "load_id": self.load_id,
                    "requested": len(requests),
                    "returned": len(requests) - len(pending),
                    "model_load_seconds": loaded,
                    "generation_seconds": seconds,
                    "first_completion_seconds": first,
                    "generated_tokens": tokens,
                    "generated_tokens_per_second": tokens / seconds,
                },
            )
