"""Match Qwen4 and Muse games by ID and compare the two offers per game."""

import json
from math import sqrt
from statistics import fmean, variance

from .analyze import measure
from .plan import SEED, STUDY
from .play import draw, parse


def check_offers(offers):
    """Every recorded round has three complete, canonical dollar splits."""
    if not isinstance(offers, list) or len(offers) != 3:
        raise ValueError("Expected three proposals")
    for split in offers:
        if (not isinstance(split, list) or len(split) != 3
                or not all(isinstance(x, str) for x in split)
                or parse(",".join(split), "proposal") != split):
            raise ValueError("Invalid recorded budget")


def ordered(pack, plan):
    """Validate the study, allocations and seeded draws, independent of file order."""
    rows = {r["game_id"]: r for r in pack["records"]}
    if (pack["study"] != STUDY or pack["seed"] != SEED or len(rows) != len(plan)
            or len(rows) != len(pack["records"])):
        raise ValueError("Study, seed or game IDs differ from the schedule")
    for spec in plan:
        g = rows.get(spec["game_id"])
        if not g or any(type(g.get(k)) is not type(v) or g[k] != v for k, v in spec.items()):
            raise ValueError("Game differs from the schedule")
        turns = g.get("rounds", [])
        if type(g["missing"]) is not bool or g["missing"] != (g.get("shares") is None):
            raise ValueError("Inconsistent missing payout")
        if g["missing"]:
            # All four unresolved games in these exports reached a first draw.
            check_offers(g.get("opening"))
        for n, turn in enumerate(turns, 1):
            check_offers(turn.get("offers"))
            if type(turn.get("drawn")) is not int or turn["drawn"] != draw(spec, n, SEED):
                raise ValueError("Proposal draw differs from the scheduled draw")
            votes = turn["votes"]
            if not isinstance(votes, list) or len(votes) != 3 or any(type(v) is not bool for v in votes):
                raise ValueError("Invalid ballots")
            passed = sum(w for w, v in zip(g["weights"], votes) if v) >= 50
            if passed != (n == len(turns) and not g["missing"]):
                raise ValueError("Round history disagrees with agreement")
        if not g["missing"] and (not turns or
                g["shares"] != turns[-1]["offers"][turns[-1]["drawn"]]):
            raise ValueError("Final shares differ from the approved proposal")
        yield g


def scores(g):
    """Return (nine, average 45) for each outcome, excluding participation fees."""
    final = None if g["missing"] else measure(g)
    offers = g["rounds"][0]["offers"] if g.get("rounds") else g.get("opening")
    if offers is None:
        return final, None
    if len(offers) != 3:
        raise ValueError("Expected three player slots")
    for split in [*offers, g.get("shares")]:
        if split is not None and parse(",".join(split), "proposal") != split:
            raise ValueError("Unexpected dollar amounts")
    small = g["weights"].index(9)
    a, b = [p for p in range(3) if p != small]
    if offers[a] is None or offers[b] is None:
        if not g["missing"]:
            raise ValueError("Completed game lacks opening offers")
        return final, None
    # Compare the two potential allies in the same proposal. Never use the
    # proposer's own share, or condition on selection or successful passage.
    opening = (fmean([float(offers[a][small]), float(offers[b][small])]),
               fmean([float(offers[a][b]), float(offers[b][a])]))
    return final, opening


def summary(pairs, limits):
    complete = [pair for pair in pairs if pair is not None]
    gaps = [large - small for small, large in complete]
    n = len(gaps)
    result = {
        "n": n,
        "missing": len(pairs) - n,
        "mean_nine": None,
        "mean_45": None,
        "gap": None,
        "standard_error": None,
        "interval95": None,
        "missing_bounds": None,
    }
    if n != len(pairs):
        # Preserve the original study's rule against substituting for lost games.
        result["missing_bounds"] = [fmean(bound) for bound in zip(*limits)]
    else:
        result["mean_nine"], result["mean_45"] = map(fmean, zip(*complete))
        result["gap"] = fmean(gaps)
        if n > 1:
            se = sqrt(variance(gaps) / n)
            result["standard_error"] = se
            result["interval95"] = [result["gap"] + sign*1.96*se for sign in (-1, 1)]
    return result


def contrast(qwen, muse, bounds):
    def limits(pair):
        return bounds if pair is None else (pair[1]-pair[0],)*2

    if len(qwen) != len(muse):
        raise ValueError("Mismatched game counts")
    q_limits, m_limits = list(map(limits, qwen)), list(map(limits, muse))
    changes = [None if x is None or y is None else (y[0]-x[0], y[1]-x[1])
               for x, y in zip(qwen, muse)]
    change_limits = [(y[0]-x[1], y[1]-x[0]) for x, y in zip(q_limits, m_limits)]
    return {
        "qwen": summary(qwen, q_limits),
        "muse": summary(muse, m_limits),
        "muse_minus_qwen": summary(changes, change_limits),
    }


if __name__ == "__main__":
    from .replications import load, paired

    print(json.dumps(paired(load("qwen")["records"], load("muse")["records"]),
                     indent=2, allow_nan=False))
