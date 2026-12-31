"""Reconstruct first-time human players' games from the authors' original data."""

import csv
from collections import defaultdict
from datetime import datetime
from hashlib import sha256
from pathlib import Path
from zipfile import ZipFile

from .plan import CONDITION, SERIES

ARCHIVE = Path(__file__).resolve().parents[1] / "data" / "study.zip"
DIGEST = "7046af0a27500067a4a685f8691153a7c196f4d622e6900c53df5e8007b0f22c"


def benchmark():
    """First-time players in condition B, including games with no recorded deal."""
    with ZipFile(ARCHIVE) as archive:
        raw = archive.read("Frechette_2005b_data.txt")
    if sha256(raw).hexdigest() != DIGEST:
        raise ValueError("The original decision file has changed")
    text = raw.decode("ascii")
    lines = text[text.index("election\tround\t") :].splitlines()
    sessions = defaultdict(lambda: defaultdict(list))
    for row in csv.DictReader(lines, delimiter="\t"):
        # Unequal seats, equal proposal probabilities and no cost of rejection.
        if (
            row["experienced"] == row["dropped"] == "0"
            and row["weight"] in {"9", "45"}
            and row["probability"] == ".3333333"
            and row["delta"] == "1"
        ):
            key = (int(row["date"]), int(row["election"]), int(row["group"]))
            sessions[key][int(row["round"])].append(row)

    games = []
    for (date, election, group), turns in sorted(sessions.items()):
        day = datetime.strptime(str(date).zfill(6), "%m%d%y")
        label = f"{day:%B} {day.day}, {day.year} · election {election} · group {group}"
        rounds = []
        for number in sorted(turns):
            rows = sorted(turns[number], key=lambda row: row["subject"])
            weights = [int(row["weight"]) for row in rows]
            (drawn,) = [i for i, row in enumerate(rows) if row["selected"] == "1"]
            offers = [[float(row["amount" + j]) for j in "123"] for row in rows]
            votes = [row["vote"] == "1" for row in rows]
            rounds.append({"offers": offers, "drawn": drawn, "votes": votes})
        passed = sum(w for w, yes in zip(weights, votes) if yes) >= 50
        games.append(
            {
                "game_id": label,
                "condition": CONDITION,
                "weights": weights,
                "models": ["Human"] * 3,
                "rounds": rounds,
                "first_election": election == 1,
                "shares": offers[drawn] if passed else None,
                "series": SERIES,
                "missing": not passed,
            }
        )
    return games
