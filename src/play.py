"""Rules, private prompts and validation. Indices are zero-based except on screen."""

import re
from fractions import Fraction
from random import Random

BUDGET_CENTS = 3000


def _dollars(cents):
    return f"{cents // 100}.{cents % 100:02d}"


BUDGET = _dollars(BUDGET_CENTS)


def draw(game: dict, round_no: int, seed: int) -> int:
    """Keep the original 99-ticket draw, with 33 tickets per party regardless of seats."""
    key = f"{seed}/{game['series']}/{game['condition']}/{game['number']}/{round_no}"
    return Random(f"selection/{key}").randrange(99) // 33


def _public_round(number, record, weights):
    chosen = record["drawn"]
    amounts = record["offers"][chosen]
    votes = record["votes"]
    tally = sum(w for w, yes in zip(weights, votes) if yes)
    actions = [
        f"Player {i + 1} would receive ${amounts[i]} and voted {'yes' if votes[i] else 'no'}."
        for i in range(3)
    ]
    return "\n".join([
        f"Round {number}. Player {chosen + 1}’s proposal was selected.",
        *actions, f"{tally} votes were yes. The proposal failed.",
    ])


def prompt(game: dict, rounds: list, player: int, offers=None, drawn=None) -> str:
    """Build one message from public history plus the player's own current split when voting."""
    if (offers is None) != (drawn is None):
        raise ValueError("Voting requires both the proposals and the draw")
    weights = game["weights"]
    number = len(rounds) + 1
    own = weights[player]
    a, b = [i for i in range(3) if i != player]
    if weights[a] == weights[b]:
        others = f"Player {a + 1} and player {b + 1} each control {weights[a]} votes."
    else:
        others = f"Player {a + 1} controls {weights[a]} votes and player {b + 1} controls {weights[b]} votes."

    instructions = [
        (
            "Read the instructions carefully. By making good decisions you may earn a substantial amount "
            "in simulated dollars."
        ),
        (
            f"You are one of three players deciding how to divide ${BUDGET}. You are player {player + 1}. "
            f"You control {own} votes. {others}"
        ),
        (
            "Treat this election as the one that will determine your payment. You will earn the amount allocated "
            "to you in the proposal that passes. You will also receive $8 in simulated dollars for participating."
        ),
        (
            f"In each round, each of you will privately propose a split of the ${BUDGET}. Give one nonnegative "
            "dollar amount for each player, including yourself. Use whole cents. Any amount can be zero. "
            f"The three amounts must add up to ${BUDGET}. You cannot communicate with the other players. "
            "Only the proposal drawn for a vote will be shown to everyone."
        ),
        (
            "After all three players propose a split, one proposal will be drawn at random. "
            "Each of the three proposals has one chance in three."
        ),
        (
            "You will see who proposed the selected split, how much each player would get and how many votes "
            "each controls. Everyone votes privately, including the player who proposed it. "
            f"You must cast all {own} of your votes together, either yes or no. You cannot change the split."
        ),
        (
            "After everyone votes, you will see the decisions and the total. If at least 50 votes are yes, "
            "the election ends. The split applies to all three players, including anyone who voted no."
        ),
        (
            f"If fewer than 50 votes are yes, the same three players propose new splits of the full ${BUDGET}. "
            "The chances of selection and the voting rule stay the same. You can see the selected splits "
            "and votes from up to three previous rounds. Continue until a proposal passes."
        ),
        "You should do what you think is best.",
    ]
    for i in range(max(0, len(rounds) - 3), len(rounds)):
        instructions.append(_public_round(i + 1, rounds[i], weights))

    task = f"Round {number}. There is ${BUDGET} to divide. "
    if offers is None:
        instructions.append(task + "Please give only your proposed amounts for player 1, player 2 "
                            "and player 3, in that order.")
    else:
        x, y, z = offers[player]
        instructions.extend([
            task + f"You proposed ${x} for player 1, ${y} for player 2 and ${z} for player 3.",
            f"Player {drawn + 1}’s proposal was selected.",
            "\n".join(f"Player {i + 1}{' (you)' if i == player else ''} has {weights[i]} votes "
                      f"and would receive ${offers[drawn][i]}." for i in range(3)),
            f"Do you vote yes or no on this proposal? Give one answer for all {own} of your votes.",
        ])
    instructions.append(
        "For your final answer, write only three numbers separated by commas on one line. "
        "Leave out labels, headings and explanations."
        if offers is None else
        "For your final answer, write only the word yes or no."
    )
    return "\n\n".join(instructions)


# Accept bare amounts, or all three explicit labels in order. Never extract numbers
# from explanatory prose or silently reorder, round or rebalance an offer.
_AMOUNT = r"(?:\$\s*)?([0-9]+(?:\.[0-9]+)?|\.[0-9]+)"
_SEP = r"(?:\s*[,;]\s*(?:and\s+)?|\s+(?:and\s+)?)"
_BARE = re.compile(_SEP.join([_AMOUNT] * 3), re.IGNORECASE)
_LABELED = re.compile(
    _SEP.join(rf"(?:player\s*|p){i}\s*[:=]\s*{_AMOUNT}" for i in (1, 2, 3)), re.IGNORECASE
)
_VOTE = re.compile(r"(?:i vote |vote:\s*)?(yes|no)[.!]?", re.IGNORECASE)


def parse(answer: str, kind: str):
    """Return a ballot or three exact dollar strings in player order, or raise ValueError."""
    if not isinstance(answer, str) or not answer.strip():
        raise ValueError("Missing answer")
    text = answer.strip()
    for left, right in (("```", "```"), ("**", "**"), ("`", "`"), ("[", "]"), ("(", ")")):
        if text.startswith(left) and text.endswith(right):
            text = text[len(left):-len(right)].strip()
    if kind == "vote":
        match = _VOTE.fullmatch(text)
        if not match:
            raise ValueError("Expected one yes or no vote")
        return match[1].lower() == "yes"
    if kind != "proposal":
        raise ValueError("Unknown decision kind")
    text = text.removesuffix(".")
    match = _BARE.fullmatch(text) or _LABELED.fullmatch(text)
    if not match:
        raise ValueError("Expected three nonnegative amounts in player order")
    amounts = [Fraction(value) * 100 for value in match.groups()]
    if any(n.denominator != 1 for n in amounts):
        raise ValueError("Amount is not a multiple of the current unit")
    if sum(amounts) != BUDGET_CENTS:
        raise ValueError("Amounts do not sum to the available budget")
    return [_dollars(n.numerator) for n in amounts]
