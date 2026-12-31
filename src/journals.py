"""Verify the complete scored journals offline, or package them from the original logs."""

import argparse
import gzip
import hashlib
import heapq
import io
import json
from collections import Counter, defaultdict
from concurrent.futures import ThreadPoolExecutor

from .collect import _Election, _same
from .plan import N
from .replications import ROOT, RUNS, archive_checker, load
from .serve import valid_limits

# Pin the four reviewed input files for each run. Never sweep up other files
# in the collection directory (server logs, access details, etc.).
ORIGINALS = {
    "qwen": {
        "manifest.json": "93594c54a33e2ca211e815f66b98cfeee8cd2c7a60f0d32cf44de9c94c07ea01",
        "events.jsonl": "1011bcd6c4cef489521fc2b5fbb7b38335285407e1de43c5c15276895d0285aa",
        "games.jsonl": "763eeb75a17a06ad09472f225cffeaa331970ce39e8f5e9c36d3036cb0e13eff",
        "decisions.jsonl": "28d6488f0a24124456772f02ae5ba7e2a93e4b066648bc789cb6485acaba3a61",
    },
    "muse": {
        "manifest.json": "61139ad1815f0df2ffde923b2d7f2cd260802916f6f4d94eaa7b8b658f562885",
        "events.jsonl": "eddc294f2ae5e1b47134c61e206f20fc6d00a6645447184a8e58299e16952715",
        "games.jsonl": "b64c5fb36dba9b27eae3441e1af712f886b60cab4889231800774f8e2fdc2bfd",
        "decisions.jsonl": "1c22d5d48ffce06bc7da1fe11a636daf4cbde832e6b21f34f4748d6ed88bbb40",
    },
}


def _compress(data):
    # A fixed timestamp and no original filename keep repeated builds deterministic.
    stream = io.BytesIO()
    with gzip.GzipFile(fileobj=stream, mode="wb", compresslevel=6, mtime=0) as out:
        out.write(data)
    return stream.getvalue()


def _write(path, data):
    if not path.exists() or path.read_bytes() != data:
        path.write_bytes(data)


def _pack(key, root):
    source = root / "experiment-data" / RUNS[key][3]
    folder = root / "data" / "decisions" / key
    folder.mkdir(parents=True, exist_ok=True)
    groups = defaultdict(list)
    for file, digest in ORIGINALS[key].items():
        if file == "decisions.jsonl":
            # Preserve the exact bytes of each JSON line, including its newline.
            hasher = hashlib.sha256()
            with (source / file).open("rb") as stream:
                for line in stream:
                    hasher.update(line)
                    groups[json.loads(line)["number"]].append(line)
            if hasher.hexdigest() != digest or set(groups) != set(range(1, N + 1)):
                raise ValueError(f"Unrecognized {key} decision journal")
        else:
            data = (source / file).read_bytes()
            if hashlib.sha256(data).hexdigest() != digest:
                raise ValueError(f"Unrecognized {key} {file}")
            if file == "manifest.json":
                _write(folder / file, data)
            else:
                _write(folder / (file + ".gz"), _compress(data))

    def pack_game(number):
        data = b"".join(groups[number])
        _write(folder / f"{number:03}.jsonl.gz", _compress(data))

    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(pack_game, groups))


def _checksums(folder):
    names = ["manifest.json", "games.jsonl.gz", "events.jsonl.gz"]
    names.extend(f"{number:03}.jsonl.gz" for number in range(1, N + 1))
    lines = []
    for key in sorted(RUNS):
        if {p.name for p in (folder / key).glob("*.jsonl.gz")} != set(names) - {"manifest.json"}:
            raise ValueError(f"Missing or unexpected {key} journal files")
        for name in sorted(names):
            path = folder / key / name
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            lines.append(f"{digest}  {key}/{name}\n")
    return "".join(lines)


def build(root=ROOT):
    """Repackage the two scored runs. Only this step requires the originals."""
    for key in RUNS:
        _pack(key, root)
    folder = root / "data" / "decisions"
    _write(folder / "SHA256SUMS", _checksums(folder).encode("ascii"))


# Hash the concatenated binary SHA-256 digests of the original lines, in seq
# order. This checks every byte even if SHA256SUMS was regenerated. Only these
# small line digests need to stay in memory as we replay one game at a time.
DECISION_LINES = {
    "qwen": "9e5a7dcf8c37571af58b7ee8bcf209382a88d8df98a85e0360055998062f613d",
    "muse": "2f0238311006e7167b34cd038300d190d63d922c52effb4e62cb7736ae85011b",
}


def _entries(data, log, sequence):
    previous = 0
    for line in io.BytesIO(data):
        row = json.loads(line)
        seq = row["seq"]
        if (type(seq) is not int or seq <= previous or seq in sequence
                or not line.endswith(b"\n")):
            raise ValueError(f"Invalid sequence or incomplete row in {log}")
        previous = seq
        sequence[seq] = hashlib.sha256(line).digest() if log == "decisions" else b""
        yield seq, log, row


def _replay_game(manifest, spec, entries, check_reply, expected):
    """Reconstruct public game history and each player's own permissible input."""
    game = _Election(manifest, spec)
    invalid = 0
    for _, log, row in entries:
        if log == "decisions":
            game.decision(row)
            check_reply(row)
            if not row["reasoning"]:
                raise ValueError(f"Missing trace for {row['decision_id']}")
            invalid += row["error"] is not None
        else:
            game.advance(log, row)
    record = dict(spec, missing=not game.completed)
    if game.completed:
        record.update(rounds=game.rounds, shares=game.offers[game.drawn])
    elif game.stalled and not game.rounds and game.drawn is not None:
        # These four ballots exhausted all retries. They have opening offers
        # and a draw, but no outcome, shares, or final payment.
        record.update(opening=game.offers)
    else:
        raise ValueError(f"Unfinished game {spec['game_id']}")
    if not _same(record, expected):
        raise ValueError(f"Journal differs from numerical export for {spec['game_id']}")
    return game, invalid


def _verify_run(key, root):
    folder = root / "data" / "decisions" / key
    export = load(key, root)

    def original(name):
        data = ((folder / name).read_bytes() if name == "manifest.json"
                else gzip.decompress((folder / (name + ".gz")).read_bytes()))
        if hashlib.sha256(data).hexdigest() != ORIGINALS[key][name]:
            raise ValueError(f"Changed {key} {name}")
        return data

    manifest = json.loads(original("manifest.json"))
    if (len(manifest["games"]) != len(export["records"])
            or manifest["seed"] != export["seed"] or not valid_limits(manifest)):
        raise ValueError(f"Invalid {key} study settings")
    check_reply = archive_checker(key, manifest)
    sequence = {}
    checkpoints = defaultdict(list)
    for log in ("events", "games"):
        for entry in _entries(original(log + ".jsonl"), log, sequence):
            checkpoints[entry[2]["number"]].append(entry)

    counts = Counter()
    rejected = 0
    for spec, expected in zip(manifest["games"], export["records"]):
        number = spec["number"]
        data = gzip.decompress((folder / f"{number:03}.jsonl.gz").read_bytes())
        entries = heapq.merge(
            sorted(checkpoints.pop(number, [])), _entries(data, "decisions", sequence)
        )
        game, invalid = _replay_game(manifest, spec, entries, check_reply, expected)
        counts.update(scheduled=1, started=int(game.attempts > 0), first_votes=int(bool(game.rounds)),
                      completed=int(game.completed), unresolved=int(not game.completed),
                      stalled=int(game.stalled), attempts=game.attempts, retries=game.retries)
        rejected += invalid

    if checkpoints or sorted(sequence) != list(range(1, len(sequence) + 1)):
        raise ValueError(f"Missing or unexpected {key} checkpoints")
    lines = b"".join(sequence[n] for n in sorted(sequence))
    if hashlib.sha256(lines).hexdigest() != DECISION_LINES[key]:
        raise ValueError(f"Changed {key} decision journal")
    if not _same(dict(counts), export["counts"]):
        raise ValueError(f"Replayed {key} totals differ from numerical export")
    return dict(counts, decisions=counts["attempts"] - counts["retries"],
                traces=counts["attempts"], invalid_attempts=rejected)


def verify(root=ROOT):
    """Check file integrity and replay all saved attempts with no model calls."""
    folder = root / "data" / "decisions"
    if _checksums(folder) != (folder / "SHA256SUMS").read_text(encoding="ascii"):
        raise ValueError("Decision archive checksums differ from SHA256SUMS")
    return {key: _verify_run(key, root) for key in RUNS}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--build", action="store_true",
                        help="First rebuild data/decisions from the original scored logs")
    if parser.parse_args().build:
        build()
    print(json.dumps(verify(), indent=2))
