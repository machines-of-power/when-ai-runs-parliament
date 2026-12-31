"""Collect independent decisions concurrently. One local writer owns every checkpoint.

The three JSONL files share a sequence number. Replaying them in that order checks
the visible instructions, draws, ballots and payments without contacting a model.
"""

import fcntl
import heapq
import json
import os
from pathlib import Path
from random import Random
from time import time

from .play import BUDGET, draw, parse, prompt
from .serve import MODEL

TRIES = 3
LOGS = ("decisions", "events", "games")


def _append(path, row):
    line = json.dumps(row, ensure_ascii=False, allow_nan=False) + "\n"
    fd = os.open(path, os.O_WRONLY | os.O_APPEND | os.O_CREAT | os.O_NOFOLLOW, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        os.fchmod(fd, 0o600)
        f.write(line)
        f.flush()
        os.fsync(fd)


def _rows(path, log):
    if not path.exists():
        return
    with path.open(encoding="utf-8") as f:
        for number, line in enumerate(f, 1):
            if not line.endswith("\n"):
                raise ValueError(f"Incomplete line in {log} at {number}. Preserve and inspect before resuming.")
            record = json.loads(line)
            yield record.pop("seq"), log, record


def _same(actual, expected):
    if type(actual) is not type(expected):
        return False
    if isinstance(expected, list):
        return len(actual) == len(expected) and all(
            _same(a, b) for a, b in zip(actual, expected)
        )
    if isinstance(expected, dict):
        return actual.keys() == expected.keys() and all(
            _same(actual[k], v) for k, v in expected.items()
        )
    return actual == expected


def _check(row, expected):
    # JSON types matter, in particular 0 vs false for ballots and player indices.
    for k, v in expected.items():
        if k not in row or not _same(row[k], v):
            raise ValueError(f"Checkpoint mismatch in {k} for {row.get('game_id')}")


def _parse(row):
    if row.get("request_error"):
        return None, row["request_error"]
    if row["truncated"]:
        return None, "Incomplete response"
    try:
        return parse(row["answer"], row["kind"]), None
    except ValueError as exc:
        return None, str(exc)


def _payment(share):
    dollars, cents = share.split(".")
    return f"{int(dollars) + 8}.{cents}"


class _Election:
    """The only mutable state of one game. Reconstruct entirely from saved actions."""

    def __init__(self, manifest, game):
        self.info = dict(game, run_id=manifest["run_id"])
        self.seed = manifest["seed"]
        self.rounds = []
        self.attempts = self.retries = 0
        self.completed = False
        self._start_round()

    def _start_round(self):
        n = len(self.rounds) + 1
        self.round = dict(self.info, round=n, round_id=f"{self.info['game_id']}/{n}",
                          budget=BUDGET)
        self.offers = [None] * 3
        self.drawn = None
        self.votes = [None] * 3
        self.tries = [0] * 3
        self.passed = False

    @property
    def choices(self):
        return self.offers if self.drawn is None else self.votes

    @property
    def stalled(self):
        return any(value is None and self.tries[i] >= TRIES
                   for i, value in enumerate(self.choices))

    def request(self, i):
        if (self.completed or self.passed or type(i) is not int or i not in (0, 1, 2)
                or self.choices[i] is not None or self.tries[i] >= TRIES):
            raise ValueError("Duplicate or out-of-order decision")
        voting = self.drawn is not None
        kind = "vote" if voting else "proposal"
        decision_id = f"{self.round['round_id']}/{kind}/{i}"
        attempt = self.tries[i] + 1
        seed = Random(f"decision/{self.seed}/{decision_id}/{attempt}").getrandbits(63)
        text = prompt(self.info, self.rounds, i, self.offers if voting else None, self.drawn)
        return dict(self.round, player=i, model=self.info["models"][i], kind=kind, seed=seed,
                    decision_id=decision_id, attempt=attempt, prompt=text,
                    messages=[{"role": "user", "content": text}])

    def decision(self, row):
        i = row["player"]
        _check(row, self.request(i))
        value, error = _parse(row)
        _check(row, {"parsed": value, "error": error})
        self.choices[i] = value
        self.tries[i] += 1
        self.attempts += 1
        self.retries += self.tries[i] > 1

    def checkpoint(self):
        """Return the next obligatory record, if any, before any further request."""
        if self.completed or None in self.choices:
            return None
        if self.passed:
            shares = self.offers[self.drawn]
            paid = [_payment(amount) for amount in shares]
            result = dict(self.info, rounds=self.rounds, shares=shares, payments=paid)
            return "games", result
        voting = self.drawn is not None
        selected = self.drawn if voting else draw(self.info, self.round["round"], self.seed)
        record = dict(self.round, drawn=selected, split=self.offers[selected],
                      proposal_id=f"{self.round['round_id']}/proposal/{selected}", event="draw")
        if voting:
            tally = sum(w for w, yes in zip(self.info["weights"], self.votes) if yes)
            record.update(event="outcome", votes=self.votes, yes_votes=tally, passed=tally >= 50)
        return "events", record

    def advance(self, log, row):
        expected = self.checkpoint()
        if not expected or expected[0] != log:
            raise ValueError("Out-of-order checkpoint")
        _check(row, expected[1])
        if log == "games":
            self.completed = True
        elif row["event"] == "draw":
            self.drawn = row["drawn"]
            self.tries = [0] * 3
        else:
            self.rounds.append({"offers": self.offers, "drawn": self.drawn, "votes": self.votes})
            self.passed = row["passed"]
            if not self.passed:
                self._start_round()


class _Run:
    def __init__(self, directory, manifest, *, check_reply=None):
        self.directory = directory
        self.games = {g["game_id"]: _Election(manifest, g) for g in manifest["games"]}
        if len(self.games) != len(manifest["games"]):
            raise ValueError("Duplicate game ID")
        self.seq = 0
        streams = [_rows(self.path(log), log) for log in LOGS]
        for seq, log, row in heapq.merge(*streams, key=lambda item: item[0]):
            if type(seq) is not int or seq != self.seq + 1 or row["game_id"] not in self.games:
                raise ValueError("Missing, duplicate or unexpected checkpoint")
            game = self.games[row["game_id"]]
            if log == "decisions":
                game.decision(row)
                if check_reply is not None:
                    check_reply(row)
            else:
                game.advance(log, row)
            self.seq = seq

    def path(self, log):
        return self.directory / (log + ".jsonl")

    def save(self, log, row):
        self.seq += 1
        _append(self.path(log), dict(row, seq=self.seq, saved_at=time()))

    def advance(self, game):
        # Also repairs an interruption between a final ballot, outcome and payout.
        while (next_row := game.checkpoint()) is not None:
            self.save(*next_row)
            game.advance(*next_row)

    def counts(self):
        games = self.games.values()
        started = sum(g.attempts > 0 for g in games)
        completed = sum(g.completed for g in games)
        return {
            "scheduled": len(games),
            "started": started,
            "first_votes": sum(bool(g.rounds) for g in games),
            "completed": completed,
            "unresolved": started - completed,
            "stalled": sum(g.stalled for g in games),
            "attempts": sum(g.attempts for g in games),
            "retries": sum(g.retries for g in games),
        }


def _decision(request, reply, started):
    """Pair a worker response with its request before writing the checkpoint."""
    if not isinstance(reply, dict):
        reply = {"request_error": "TypeError"}
    row = {
        "reasoning": None,
        "answer": None,
        "truncated": False,
        "raw": None,
        "rendered": None,
        "settings": {},
    }
    row.update(reply)
    for field in ("model", "seed"):
        if field in reply and reply[field] != request[field]:
            row["reported_" + field] = reply[field]
            row["request_error"] = f"Unexpected {field}"
    if reply.get("error"):
        row["request_error"] = reply["error"]
    row.update(request, wave_started_at=started)
    row.setdefault("started_at", started)
    row.setdefault("elapsed_seconds", time() - row["started_at"])
    if not (row["reasoning"] or "").strip():
        row["reasoning"] = None
    row["parsed"], row["error"] = _parse(row)
    return row


def verify(directory: Path) -> dict:
    """Read-only replay. No calls to a model, even for incomplete elections."""
    with (directory / "manifest.json").open(encoding="utf-8") as manifest:
        fcntl.flock(manifest, fcntl.LOCK_SH | fcntl.LOCK_NB)
        return _Run(directory, json.load(manifest)).counts()


def _batch(run):
    return [game.request(i)
            for game in run.games.values() if not game.completed and not game.stalled
            for i, value in enumerate(game.choices) if value is None]


def collect(directory: Path, infer, deadline: float, progress=None) -> dict:
    """Call infer(model, requests, deadline) serially, with parallelism inside infer.

    Each yielded (decision_id, reply) is saved before consuming the next one.
    The caller owns the resident model, enforces the absolute Unix deadline
    during inference and sends only each request's prompt and seed to the server.
    On transport failure, drain the batch and pause until explicitly restarted.
    An interrupted iterator leaves unreturned requests open. Malformed answers
    alone get automatic retries, subject to the ordinary per-decision limit.
    """
    with (directory / "manifest.json").open(encoding="utf-8") as manifest:
        fcntl.flock(manifest, fcntl.LOCK_EX | fcntl.LOCK_NB)
        run = _Run(directory, json.load(manifest))
        for game in run.games.values():
            run.advance(game)  # Finish any draw, result or payout interrupted mid-save.

        while time() < deadline:
            requests = _batch(run)
            if not requests or time() >= deadline:
                break
            pending = {r["decision_id"]: r for r in requests}
            failures = 0
            started = time()
            for key, reply in infer(MODEL, requests, deadline):
                if key not in pending:
                    raise ValueError("Unknown or duplicate decision in the batch")
                request = pending.pop(key)
                row = _decision(request, reply, started)
                run.save("decisions", row)
                game = run.games[request["game_id"]]
                game.decision(row)
                if None not in game.choices:
                    run.advance(game)
                failures += bool(row.get("request_error"))
            if progress:
                progress(
                    {
                        "model": MODEL,
                        "requested": len(requests),
                        "returned": len(requests) - len(pending),
                        "technical_failures": failures,
                        "counts": run.counts(),
                    }
                )
            if failures or pending:
                break
        return run.counts()
