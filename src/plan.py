"""Schedule for the 720 nine-seat games, in their original randomized order."""

from random import Random

from .serve import MODEL

SEED = 2026123001
N = 720
STUDY = "seats"
SERIES = "equal"  # Every proposal has the same chance of selection.
CONDITION = "B"  # Fréchette, Kagel and Morelli (2005).


def schedule():
    games = []
    for i in range(N):
        # The recorded schedule used each position twice before rotating.
        weights = [45, 45, 45]
        weights[(i // 2) % 3] = 9
        games.append(
            {
                "game_id": f"{STUDY}-{SERIES}-{i + 1:03}",
                "series": SERIES,
                "condition": CONDITION,
                "number": i + 1,
                "weights": weights,
                "models": [MODEL] * 3,
                "answer_format": "single_line",
            }
        )
    Random(SEED).shuffle(games)
    return games
