"""Inspect private decision records locally. By default list recorded game IDs only."""

import argparse
import fcntl
import json
import re
import unicodedata
from pathlib import Path

from .collect import verify

NAMES = re.compile(r"\b(?:baron(?:ferejohn)?|fere\s*(?:john|jhon|jon)|b[.\s]*f|"
                   r"gamson|frechette|kagel|morelli|2005)\b", re.ASCII)


def mentioned(row):
    text = "\n".join(row.get(field) or "" for field in ("reasoning", "answer"))
    folded = unicodedata.normalize("NFKD", text.casefold())
    return NAMES.search("".join(ch for ch in folded if not unicodedata.combining(ch)))


def show(row):
    print(f"\n{row['game_id']} · Round {row['round']} · AI player {row['player'] + 1} "
          f"({row['model']}) · {row['kind']} · attempt {row['attempt']}")
    if row.get("truncated"):
        print("[Output truncated]")
    if row.get("error"):
        print(f"[Invalid decision · {row['error']}]")
    for label, field in (("Prompt", "prompt"), ("Trace", "reasoning"), ("Answer", "answer")):
        print(f"\n--- {label} ---")
        print(row.get(field) or "[Missing]")


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    choice = parser.add_mutually_exclusive_group()
    choice.add_argument("--html", action="store_true",
                        help="Build a private, offline trace explorer beside the verified journals")
    choice.add_argument("--game", help="Print the recorded attempts for one game ID")
    choice.add_argument("--mentions", action="store_true",
                        help="List games with possible study references for manual review")
    args = parser.parse_args(argv)
    folder = args.directory
    if args.html:
        from .trace_view import build
        from .replications import journal_key, load
        match = journal_key(folder)
        print(build(folder, verified=load(match)) if match else build(folder))
        return
    ids = set()
    with (folder / "manifest.json").open() as manifest:
        fcntl.flock(manifest, fcntl.LOCK_SH | fcntl.LOCK_NB)
        verify(folder)
        path = folder / "decisions.jsonl"
        if path.exists():
            with path.open(encoding="utf-8") as stream:
                for line in stream:
                    row = json.loads(line)
                    if args.game is not None and row["game_id"] != args.game:
                        continue
                    if args.mentions and not mentioned(row):
                        continue
                    ids.add(row["game_id"])
                    if args.game is not None:
                        show(row)
    if not ids:
        print("No matching records.")
    elif args.game is None:
        print(*sorted(ids), sep="\n")


if __name__ == "__main__":
    main()
