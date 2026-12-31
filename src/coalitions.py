"""Compare whole budgets, then examine partner choices by large parties."""

from collections import Counter
from statistics import fmean

from .play import draw
from .plan import SEED

COHORTS = ("human", "qwen", "muse")
NAMES = ("Human players", "Qwen4", "Muse Glimmer")
MODES = {"first": "First draw", "vote": "All rounds", "deal": "Final deals"}
CHOICES = ("9-seat party only", "Other 45-seat party only", "Both parties")


def proposals(games, cohort):
    """Link every drawn large-party proposal to its game and round in the record viewer."""
    for index, game in enumerate(games):
        weights = game["weights"]
        small = weights.index(9)
        rounds = game.get("rounds")
        if not rounds:
            # The numerical export retains the opening offers but omits invalid ballots.
            # Replay the scheduled draw only, never impute a vote or final payout.
            if not game["missing"] or cohort != "qwen":
                raise ValueError("Missing round history")
            rounds = [
                dict(drawn=draw(game, 1, SEED), offers=game["opening"], votes=None)
            ]
        for n, row in enumerate(rounds, 1):
            p = row["drawn"]
            if cohort != "human" and p != draw(game, n, SEED):
                raise ValueError("Selection inconsistent with schedule")
            if p == small:
                continue
            amounts = [round(float(x) * 100) for x in row["offers"][p]]
            other = 3 - small - p
            if sum(amounts) != 3000 or min(amounts) < 0 or amounts[p] == 3000:
                raise ValueError("Unexpected offer")
            choice = 0 if not amounts[other] else 1 if not amounts[small] else 2
            yield dict(
                game=index,
                round=n,
                proposer=p,
                choice=choice,
                passed=not game["missing"] and n == len(rounds),
            )


def sample(records, mode):
    if mode == "first":
        return [r for r in records if r["round"] == 1]
    if mode == "deal":
        return [r for r in records if r["passed"]]
    if mode == "vote":
        return records
    raise ValueError(mode)


def counts(records, mode):
    tally = Counter(r["choice"] for r in sample(records, mode))
    return [tally[i] for i in range(3)]


def random_partner(game):
    """Expected payout to the small party under a fair coin flip, conditional on passage."""
    p = game["rounds"][-1]["drawn"]
    kept = round(100 * float(game["shares"][p]))
    return kept / 100 if game["weights"][p] == 9 else (3000 - kept) / 200


def payout_rows(groups):
    rows = [("Baron–Ferejohn", "Theory", 10, 10, 0)]
    for key, name in zip(COHORTS, NAMES):
        deals = [g for g in groups[key] if not g["missing"]]
        small = fmean(float(g["shares"][g["weights"].index(9)]) for g in deals)
        large = (30 - small) / 2
        label = f"{len(deals)} agreements"
        rows.append((name, label, small, large, small - large))
    return rows


def split_by_role(game):
    """Rank the two rivals within each deal, regardless of seat count or vote."""
    amounts = list(map(float, game["shares"]))
    kept = amounts.pop(game["rounds"][-1]["drawn"])
    return kept, max(amounts), min(amounts)


def budgets(games):
    """One observation per passed budget."""
    deals = [split_by_role(g) for g in games if not g["missing"]]
    if any(min(d) < 0 or abs(sum(d) - 30) > 1e-8 for d in deals):
        raise ValueError("Invalid final budget")
    common, count = Counter(deals).most_common(1)[0]
    return dict(n=len(deals), common=common, frequency=count,
                means=tuple(map(fmean, zip(*deals))),
                counts={minimum: sum(min(d) >= minimum for d in deals)
                        for minimum in (0.01, 1, 5, 10)})


def rival_payoffs(groups, offers):
    """Order each pair by party size, never by amount. Only the last passed draw counts."""
    # Each cell contains the payoff pairs in its underlying agreements. For the
    # symmetric prediction these are two equally likely outcomes, not observations.
    result = {"theory": {2: [], 0: [(10, 0)], 1: [(0, 10)], 3: []}}
    for key in COHORTS:
        cells = {choice: [] for choice in result["theory"]}
        selected = sample(offers[key], "deal")
        for row in selected:
            game = groups[key][row["game"]]
            small, proposer = game["weights"].index(9), row["proposer"]
            other = 3 - small - proposer
            final = game["rounds"][-1]
            if (final["drawn"] != proposer or final["offers"][proposer] != game["shares"]
                    or game["weights"][proposer] != 45 or game["missing"]):
                raise ValueError("Expected a final budget proposed by a 45-seat party")
            cells[row["choice"]].append(tuple(float(game["shares"][j]) for j in (small, other)))
        result[key] = cells
    return result
