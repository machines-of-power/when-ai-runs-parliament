"""One seat per vote, in five concentric rows from the left to the right aisle."""

from math import cos, pi, sin

from .palette import SEAT_INKS, SEAT_MARKS

EQUAL = (33, 33, 33)
UNEQUAL = (9, 45, 45)


def positions():
    # Sort across rows by angle so each party has one contiguous sector.
    places = []
    for row, count in enumerate((13, 17, 20, 23, 26)):
        radius = 80 + 19 * row
        for i in range(count):
            angle = pi * (i + 0.5) / count
            x, y = 165 - radius * cos(angle), 165 - radius * sin(angle)
            places.append((angle, f'<circle cx="{x:.2f}" cy="{y:.2f}" r="7.2"/>'))
    return tuple(dot for _, dot in sorted(places))


SEATS = positions()


def chamber(weights, *, opening=False):
    """Render the seats in player order. Only the opening illustration needs callouts."""
    if len(weights) != 3 or sum(weights) != len(SEATS) or min(weights) < 0:
        raise ValueError("Expected three parties sharing 99 seats")
    label = ", ".join(f"Player {i} holds {w} seats" for i, w in enumerate(weights, 1))
    size = ('width="420" height="202" viewBox="-45 -37 420 202"' if opening
            else 'width="92" height="46" viewBox="0 0 330 165"')
    out = [
        (
            f'<svg xmlns="http://www.w3.org/2000/svg" class="chamber" {size} '
            f'role="img" aria-label="{label}. 50 votes to pass.">'
        )
    ]
    start = 0
    for i, (color, count) in enumerate(zip(SEAT_MARKS, weights), 1):
        out.append(f'<g class="bloc player-{i}" fill="{color}">')
        out.extend(SEATS[start:start + count])
        out.append('</g>')
        start += count
    if opening:
        # Direct labels sit just outside the same three sectors as in the worked example.
        out.append('<g text-anchor="middle" font-family="Plex,Arial,sans-serif" font-weight="600">')
        for (x, y, line), count, color in zip((
            (-21, 115, 'M-34 123H-13L1 139'),
            (51, -12, 'M34 -4H70L83 18'),
            (358, 23, 'M374 31H340L304 70'),
        ), weights, SEAT_INKS):
            out.append(f'<path d="{line}" fill="none" stroke="{color}" stroke-width="1.5"/>'
                       f'<text x="{x}" y="{y}" font-size="24" fill="{color}">{count}</text>')
        out.append('<text x="165" y="132" font-family="Serif4,Georgia,serif" font-size="25" '
                   'fill="#191a1b">99 seats</text>'
                   '<text x="165" y="154" font-size="17" fill="#515556" font-weight="400">'
                   '50 to pass</text></g>')
    return "".join(out) + '</svg>'
