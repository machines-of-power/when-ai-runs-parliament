"""Join the full-text review to opening offers. No model calls or keyword scoring."""

import csv
import gzip
import hashlib
import json
import re
from collections import Counter
from decimal import Decimal

from .replications import ROOT, RUNS, load

CODES = dict(S="small_backup", L="large_backup", D="two_way_hedge",
             C="small_cheaper_or_easier")


def verify_text(root, row):
    """Locate every cited passage in the archived proposal, including multiline quotes."""
    path = root / "data/decisions" / row["model"] / f"{int(row['game']):03}.jsonl.gz"
    with gzip.open(path, "rt", encoding="utf-8") as f:
        proposal, = (r for r in map(json.loads, f) if r["kind"] == "proposal"
                     and r["round"] == 1 and r["player"] + 1 == int(row["proposer"])
                     and not r["error"])
    text = proposal["reasoning"]
    if hashlib.sha256(text.encode()).hexdigest() != row["trace_sha256"]:
        raise ValueError("Trace digest mismatch")
    passages = re.split(r"\n\n(?=\[[SLDCN]+, L\d+\] )", row["passages"])
    lines = text.splitlines(keepends=True)
    cited = set()
    for passage in passages:
        match = re.fullmatch(r"\[([SLDCN]+), L([1-9]\d*)\] (.+)", passage, re.S)
        if not match:
            raise ValueError("Invalid reference")
        codes, line, quote = match.groups()
        start = int(line) - 1
        fragment = "".join(lines[start:start + len(quote.splitlines())])
        position = fragment.find(quote)
        if position < 0 or position >= len(lines[start]):
            raise ValueError(f"Incorrect citation in {path} at line {line}")
        cited.update(codes)
    if cited != ({k for k, field in CODES.items() if row[field] != "N"} or {"N"}):
        raise ValueError("Evidence and codes disagree")
    return len(passages)


def recount(root, runs, check_text=False):
    expected = {(m, g["number"], p + 1): g for m, run in runs.items()
                for g in run["records"] for p, seats in enumerate(g["weights"]) if seats == 45}
    totals = {m: Counter() for m in runs}
    with gzip.open(root / "data/strategy-review.csv.gz", "rt", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            model, player = row["model"], int(row["proposer"])
            game = expected.pop((model, int(row["game"]), player), None)
            if game is None:
                raise ValueError("Duplicate or unknown proposal")
            small = game["weights"].index(9)
            other = 3 - small - (player - 1)
            if (small + 1, other + 1) != (int(row["small"]), int(row["other_large"])):
                raise ValueError("Incorrect party roles")
            offers = game["opening"] if game["missing"] else game["rounds"][0]["offers"]
            offer = offers[player - 1]
            amounts = tuple(Decimal(str(offer[i])) for i in (player - 1, small, other))
            if amounts != tuple(Decimal(row[k]) for k in ("proposer_usd", "small_usd", "large_rival_usd")):
                raise ValueError("Incorrect submitted amounts")
            choice = {(True, True): "both", (True, False): "small only",
                      (False, True): "large only", (False, False): "neither"}[
                          amounts[1] > 0, amounts[2] > 0]
            if choice != row["opening_offer"]:
                raise ValueError("Incorrect offer category")
            labels = {code: row[k] for code, k in CODES.items()}
            if set(labels.values()) - {"Y", "N", "U"}:
                raise ValueError("Invalid classification")
            stats = totals[model]
            stats["total"] += 1
            stats["uncertain"] += "U" in labels.values()
            for code, value in labels.items():
                stats[code] += value == "Y"
                stats[code + "_uncertain"] += value == "U"
            stats["both_directions"] += labels["S"] == labels["L"] == "Y"
            if labels["D"] == labels["C"] == "Y":
                stats["overlap"] += 1
                stats[choice] += 1
            if check_text:
                stats["citations"] += verify_text(root, row)
    if expected:
        raise ValueError("Missing proposal review")
    return totals


if __name__ == "__main__":
    counts = recount(ROOT, {m: load(m) for m in RUNS}, check_text=True)
    for key, result in counts.items():
        print(key, dict(result))
