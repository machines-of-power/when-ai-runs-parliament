"""Machines of Power • Black Bookcloth. Keep text dark on paper and marks distinct."""

INK = "#191a1b"
TAN = "#e8e2d6"
SILVER = "#c7c8c5"
WHITE = "#ffffff"
MUTED = "#686b6c"

# Deeper values of tan and silver are needed for small type and narrow strokes.
UMBER = "#705737"
GRAPHITE = "#515556"
WASH = "#f5f2ec"
MIST = "#f3f3f1"
SEAT_INKS = (INK, UMBER, GRAPHITE)
SEAT_MARKS = (INK, "#8b6c41", "#a6a8a4")
COHORTS = {"human": GRAPHITE, "qwen": INK, "muse": UMBER}
CURVES = {"human": "1 5", "qwen": "none", "muse": "9 5"}


def matrix_paper(rate):
    """Return background, label, rate, small and large payout, and share rule."""
    if rate >= .75:
        return INK, TAN, WHITE, WHITE, TAN, TAN
    if not rate:
        return MIST, GRAPHITE, MUTED, INK, UMBER, SILVER
    return TAN if rate >= .25 else WASH, INK, INK, INK, UMBER, INK
