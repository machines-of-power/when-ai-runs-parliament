"""Score one prespecified outcome. Never load a model or read free text into the notebook."""

import argparse
import fcntl
import gzip
import json
from math import sqrt
from pathlib import Path
from statistics import fmean, variance

from .collect import _Run
from .human import benchmark
from .plan import SEED, STUDY, schedule

LABELS = ["9 seats", "Each 45-seat party"]
UNITS = "dollars"
BOUNDS = (-30, 15)
FORMULA = "Average large share − small share"



def measure(game):
    """Components in display order. Each trial has one scalar outcome."""
    y = game["shares"]
    small = game["weights"].index(9)
    large = [float(v) for i, v in enumerate(y) if i != small]
    return [float(y[small]), fmean(large)]


def outcome(game):
    small, large = measure(game)
    return large - small


def summarize(records, *, ai=False):
    """Estimate the mean within-game gap. Each agreement counts once."""
    if not records:
        raise ValueError("No games to summarize")
    pairs = [measure(game) for game in records if not game["missing"]]
    gaps = [large - small for small, large in pairs]
    n = len(pairs)
    missing = len(records) - n
    means = [fmean(column) for column in zip(*pairs)] if pairs else [None, None]

    # Report the observed human agreements. Withhold an incomplete AI estimate.
    point = fmean(gaps) if n and not (ai and missing) else None
    bounds = interval = None
    if missing:
        bounds = [(sum(gaps) + missing * endpoint) / len(records) for endpoint in BOUNDS]
    elif ai and n > 1:
        margin = 1.96 * sqrt(variance(gaps) / n)
        if margin:
            interval = [point - margin, point + margin]
    return {
        "labels": LABELS,
        "means": means,
        "formula": FORMULA,
        "units": UNITS,
        "n": [n],
        "missing": [missing],
        "estimate": point,
        "interval": interval,
        "bounds": bounds,
    }


def extract(directory):
    """Replay private journals and allow only the listed numerical decisions into public data."""
    from .experiment import validate
    from .replications import RUNS, archive_checker, journal_key, load
    from .serve import valid_limits

    with (directory / "manifest.json").open() as f:
        fcntl.flock(f, fcntl.LOCK_SH | fcntl.LOCK_NB)
        manifest = json.load(f)
        key = journal_key(directory)
        plan = schedule()
        if key:
            # Check historical journals against their reviewed numerical export.
            plan = [dict(g, models=[RUNS[key][0]] * 3) for g in plan]
            if manifest["games"] != plan or manifest["seed"] != SEED or not valid_limits(manifest):
                raise ValueError("Journal does not match the study protocol")
        else:
            validate(directory, manifest, require_pending=False)
        run = _Run(directory, manifest, check_reply=archive_checker(key, manifest) if key else None)
        records = []
        for info in plan:
            g = run.games[info["game_id"]]
            item = dict(info, missing=not g.completed)
            if g.completed:
                item.update(rounds=g.rounds, shares=g.offers[g.drawn])
            else:
                item.update(opening=g.rounds[0]["offers"] if g.rounds else g.offers)
            records.append(item)
        result = {"study": STUDY, "seed": SEED, "counts": run.counts(), "records": records}
        if key and result != load(key):
            raise ValueError("Replayed games differ from the reviewed export")
        return result


if __name__ == "__main__":
    from .replications import RUNS, load

    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", nargs="?", type=Path)
    parser.add_argument("--export", type=Path, metavar="FILE.json.gz")
    args = parser.parse_args()
    if args.export and args.directory is None:
        parser.error("Supply a private run directory for export")
    packs = ({"run": extract(args.directory)} if args.directory else
             {key: load(key) for key in RUNS})
    report = {"human": summarize(benchmark())}
    for key, pack in packs.items():
        report[key] = dict(counts=pack["counts"], **summarize(pack["records"], ai=True))
    print(json.dumps(report, indent=2))
    if args.export:
        pack = packs["run"]
        c = pack["counts"]
        if c["completed"] + c["stalled"] != c["scheduled"]:
            parser.error("Complete all pending decisions before export")
        with args.export.open("xb") as f:
            f.write(gzip.compress(json.dumps(pack, separators=(",", ":")).encode(), mtime=0))
