"""Recount the two trace screens and locate notebook quotations in public transcripts."""
import csv
import gzip
import re
from pathlib import Path

from .plan import SEED
from .play import draw

REPOSITORY = "https://github.com/machines-of-power/when-ai-runs-parliament"


def trace_range(path, quotation):
    """Preserve punctuation, allowing for line wrapping and typographic quotes."""
    source = path.read_text(encoding="utf-8")
    quotes = str.maketrans("“”’", "\"\"'")
    words = quotation.translate(quotes).split()
    pattern = r"\s+".join(re.escape(word) for word in words)
    matches = list(re.finditer(pattern, source.translate(quotes)))
    if not words or len(matches) != 1:
        raise ValueError(f"Expected one passage in {path.name}, found {len(matches)}")
    match = matches[0]
    start = source.count("\n", 0, match.start()) + 1
    end = source.count("\n", 0, match.end()) + 1
    return f"L{start}-L{end}" if start != end else f"L{start}"


def trace_links(root, excerpts):
    links = {}
    for key, text in excerpts.items():
        relative = f"data/sample-traces/{key}.txt"
        lines = trace_range(root / relative, text)
        links[key] = f"{REPOSITORY}/blob/main/{relative}#{lines}"
    return links


def recount(root, runs):
    """One coded observation per large party per game, including undrawn offers."""
    with gzip.open(root / "data/trace-flags.csv.gz", "rt", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    expected = {(model, game["number"], i + 1): game
                for model, pack in runs.items() for game in pack["records"]
                for i, seats in enumerate(game["weights"]) if seats == 45}
    out = {m: dict(named=set(), opening=set(), proposals=0, matched=0,
                   reviewed=0, selected=0, both=0, small_only=0) for m in runs}
    seen = {}
    for row in rows:
        model = row["model"]
        number, player = int(row["game"]), int(row["player"])
        g = expected.pop((model, number, player), None)
        if g is None:
            raise ValueError("Duplicate or unknown proposal")
        flags = [int(row[k]) for k in ("named_any", "named_opening", "named_proposer",
                                      "strategy_match", "review_sample")]
        any_name, opening, proposer, match, reviewed = flags
        if (not set(flags) <= {0, 1} or not proposer <= opening <= any_name
                or seen.setdefault((model, number), flags[:2]) != flags[:2]):
            raise ValueError("Inconsistent trace flags")
        stats = out[model]
        stats["proposals"] += 1
        stats["matched"] += match
        stats["reviewed"] += reviewed
        if any_name:
            stats["named"].add(g["game_id"])
        if opening:
            stats["opening"].add(g["game_id"])
        if not proposer or draw(g, 1, SEED) != player - 1:
            continue
        offers = g["opening"] if g["missing"] else g["rounds"][0]["offers"]
        offer = offers[player - 1]
        small = g["weights"].index(9)
        positive = float(offer[small]) > 0
        other = float(offer[3 - small - (player - 1)]) > 0
        stats["selected"] += 1
        stats["both"] += positive and other
        stats["small_only"] += positive and not other
    if expected:
        raise ValueError("Missing trace flags")
    return out


if __name__ == "__main__":
    from .replications import RUNS, load

    totals = recount(Path(__file__).resolve().parents[1], {m: load(m) for m in RUNS})
    for model, counts in totals.items():
        print(model, {k: len(v) if isinstance(v, set) else v for k, v in counts.items()})
