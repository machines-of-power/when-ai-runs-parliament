"""Make a searchable, standalone viewer for the scored run. Never used by build.py."""

import fcntl
import json
import os
import tempfile
from base64 import b64encode
from pathlib import Path

from .book import game_signature
from .experiment import validate

SRC = Path(__file__).resolve().parent


def records(path):
    with path.open(encoding="utf-8") as stream:
        for line in stream:
            yield json.loads(line)


def collect(folder, manifest, verified=None):
    """Join by the stable game ID. Do not treat an unsuccessful attempt as a vote."""
    if verified:
        # The numerical export has no trace text. Replay the actual journals before
        # associating recorded decisions with its payouts.
        from .analyze import extract
        if extract(folder) != verified:
            raise ValueError("Journal records differ from the numerical export")
        counts = verified["counts"]
    else:
        counts = validate(folder, manifest, require_pending=False)
    if counts["completed"] + counts.get("stalled",0) != counts["scheduled"]:
        raise ValueError("The explorer requires the final payouts of a completed run.")
    games = {}
    completed = records(folder / "games.jsonl") if counts["completed"] else ()
    for row in completed:
        game = {key: row[key] for key in ("number", "weights", "shares", "payments", "rounds")}
        games[row["game_id"]] = dict(game, traces=[])

    if counts.get("stalled"):
        for g in manifest["games"]:
            if g["game_id"] not in games:
                games[g["game_id"]] = dict(number=g["number"], weights=g["weights"],
                                           shares=None, payments=None, rounds=[], traces=[])
    if len(games) != counts["scheduled"]:
        raise ValueError("Missing game records")
    # Many opening instructions repeat. Store each distinct prompt only once.
    prompts = {}
    fields = ("round", "player", "kind", "attempt", "reasoning", "answer", "error",
              "truncated", "thinking_tokens")
    for row in records(folder / "decisions.jsonl"):
        trace = {key: row.get(key) for key in fields}
        trace["prompt"] = prompts.setdefault(row["prompt"], len(prompts))
        games[row["game_id"]]["traces"].append(trace)

    for game in games.values():
        game["traces"].sort(key=lambda t: (t["round"], t["kind"], t["player"], t["attempt"]))
    return {"games": sorted(games.values(), key=lambda g: g["number"]), "prompts": list(prompts)}


def render(data):
    html = (SRC / "trace_view.html").read_text(encoding="utf-8")
    html = html.replace("@@signature@@", game_signature(data["games"]))
    assets = SRC / "assets"
    for name in ("sans", "serif-semibold"):
        encoded = b64encode((assets / (name + ".woff2")).read_bytes()).decode("ascii")
        html = html.replace("@@" + name + "@@", encoded)
    html = html.replace("@@brand@@", (assets / "wordmark.svg").read_text())
    html = html.replace("@@licenses@@", "\n".join(p.read_text() for p in sorted(assets.glob("*LICENSE*"))))
    html = html.replace("@@script@@", (SRC / "trace_view.js").read_text(encoding="utf-8"))
    # Never parse player-generated text as markup or substitute tokens inside it.
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(",", ":"))
    return html.replace("@@records@@", payload.replace("<", r"\u003c"))


def build(folder, verified=None):
    with (folder / "manifest.json").open() as stream:
        fcntl.flock(stream, fcntl.LOCK_SH | fcntl.LOCK_NB)
        data = collect(folder, json.load(stream), verified)
    if verified and sum(len(g['traces']) for g in data['games'])!=verified['counts']['attempts']:
        raise ValueError("Missing trace records")
    destination = folder / "trace-explorer.html"
    # Write a complete, owner-only file even when replacing an older explorer.
    html = render(data)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=folder, delete=False) as tmp:
        try:
            tmp.write(html)
            tmp.flush()
            os.replace(tmp.name, destination)
        finally:
            Path(tmp.name).unlink(missing_ok=True)
    return destination.resolve()
