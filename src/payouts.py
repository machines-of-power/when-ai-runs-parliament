"""Compare the distribution of payments by budget role or party size."""

from collections import Counter
from html import escape
from math import ceil, exp, pi, sqrt
from statistics import fmean

from .analyze import measure
from .chamber import SEATS
from .coalitions import split_by_role

HUMAN = "#006857"
AI = "#1557a4"
LABEL = {
    "human": "Human players",
    "qwen": "Qwen4",
    "muse": "Muse Glimmer",
}
COLOR = {"human": HUMAN, "qwen": AI, "muse": "#a33e0a"}
RELEASE = {
    "qwen": "Qwen4 35B-A3B",
    "muse": "Muse Glimmer 1.5 30B",
}


def credits(keys):
    return " + ".join(RELEASE[k] for k in keys if k != "human")


INK = "#1B2429"
TONE = "#48575C"
RULE = "#D1DBDA"
BANDWIDTH = 1.15  # dollars
BUDGET = 30
GAMSON = BUDGET * 9 / (45 + 9)
BARON_FEREJOHN = fmean((0, 10, 20))
STEPS = 30  # points per dollar
SUPPORT = tuple(i / STEPS for i in range(BUDGET * STEPS + 1))


ROLES = {
    'proposer': (0, "The proposer’s share", 20, "The proposer keeps the remaining $20."),
    'higher': (1, "The higher-paid rival", 10, "One ally gets the $10 needed to secure a vote."),
    'lower': (2, "The lower-paid rival", 0, "The proposer leaves the other party out."),
}


def counts(records, role="nine"):
    """Frequencies in integer cents. A failed last vote has no payout, even at zero."""
    return Counter(
        round(100 * (measure(game)[0] if role == "nine" else split_by_role(game)[ROLES[role][0]]))
        for game in records if not game["missing"]
    )


def density(counts):
    """Percent per dollar, using a Gaussian reflected at both ends of the budget."""
    kernels = [
        (center, n)
        for cents, n in sorted(counts.items())
        for center in (cents / 100, -cents / 100, 2 * BUDGET - cents / 100)
    ]
    norm = 100 / (sum(counts.values()) * BANDWIDTH * sqrt(2 * pi))
    return [
        norm
        * sum(n * exp(-0.5 * ((x - center) / BANDWIDTH) ** 2) for center, n in kernels)
        for x in SUPPORT
    ]


def by_dollar(counts):
    bins = Counter()
    for cents, n in counts.items():
        bins[(cents + 50) // 100] += n
    return bins


def outcomes(counts):
    """The two modal payouts and the mean always use the unrounded records."""
    total = sum(counts.values())
    avg = sum(value * n for value, n in counts.items()) / (total * 100)
    modes = [
        f"${cents / 100:g} ({n / total:.1%})" for cents, n in counts.most_common(2)
    ]
    return avg, "Most common payouts were " + " and ".join(modes) + "."


def curves_svg(title, frequencies, curves, keys, mobile=False, role="nine"):
    colors = [COLOR[k] for k in keys]
    observed = [(LABEL[k], *outcomes(freq)) for k, freq in zip(keys, frequencies)]
    summary = " ".join(f"{label} averaged " + ("less than one cent." if 0 < v < .01 else f"${v:.2f}.") for label, v, _ in observed)
    explanations = [
        (
            "Gamson’s law",
            GAMSON,
            INK,
            "The party supplies 9 of the coalition’s 54 seats.",
        ),
        (
            "Baron–Ferejohn",
            BARON_FEREJOHN,
            INK,
            "The party gets $0, $10 or $20 with equal chances.",
        ),
        *(
            (name, avg, color, note)
            for (name, avg, note), color in zip(observed, colors)
        ),
    ]
    W, H, margin = (378, 646, 12) if mobile else (1060, 756, 34)
    H += (len(keys) - 2) * (44 if mobile else 36)
    prediction = "Gamson’s law predicts $5, Baron–Ferejohn predicts $10 on average."
    if role in ROLES:
        _, title, amount, note = ROLES[role]
        prediction = f"Baron–Ferejohn predicts ${amount}."
        explanations[:2] = [("Baron–Ferejohn", amount, INK, note)]
        H -= 44 if mobile else 36
    num_predictions = len(explanations) - len(keys)
    gradient = f"shade{role}{keys[-1]}{len(keys)}"
    left, right, top, bottom = (39, 356, 133, 313) if mobile else (79, 1003, 176, 435)
    upper = max(20, 5 * ceil(max(map(max, curves)) / 5))
    scale = (bottom - top) / upper

    def x(v):
        return left + (right - left) * v / BUDGET

    def y(v):
        return bottom - scale * v

    key = "compact" if mobile else "wide"
    s = [
        f'''<svg class="{key}" data-left="{left}" data-right="{right}" data-top="{top}" data-base="{bottom}" xmlns="http://www.w3.org/2000/svg" viewBox="0 0 {W} {H}" width="{W}" height="{H}" font-family="Plex, sans-serif" fill="{INK}" role="img" aria-label="{title} {prediction} {summary}">
    <rect width="100%" height="100%" fill="#ffffff"/>
    <defs>'''
    ]
    for j, color in enumerate(colors):
        s.append(
            f'<linearGradient x1="0" x2="0" y1="0" y2="1" id="{gradient}{key}{j}"><stop offset="0" stop-color="{color}" stop-opacity=".28"/><stop offset="1" stop-color="{color}" stop-opacity=".075"/></linearGradient>'
        )
    s.append("</defs>")

    def txt(
        u, v, label, size, color=INK, anchor="start", serif=False, bold=False, extra=""
    ):
        ff = 'font-family="Serif4, Georgia, serif"' if serif else ""
        fw = 'font-weight="600"' if bold or serif else ""
        s.append(
            f'<text x="{u}" y="{v}" font-size="{size}" text-anchor="{anchor}" fill="{color}" {ff} {fw} {extra}>{escape(label)}</text>'
        )

    def path(d, color=RULE, w=1, fill="none", extra=""):
        s.append(
            f'<path d="{d}" fill="{fill}" stroke="{color}" stroke-width="{w}" {extra}/>'
        )

    def line(x1, y1, x2, y2, col=RULE, w=1):
        path(f"M{x1} {y1}L{x2} {y2}", col, w)

    def circle(u, v, radius, col, stroke="none", sw=0):
        s.append(
            f'<circle cx="{u}" cy="{v}" r="{radius}" fill="{col}" stroke="{stroke}" stroke-width="{sw}"/>'
        )

    def hemi(cx, cy, factor):
        s.append(f'<g transform="translate({cx} {cy}) scale({factor})">')
        for seat, col in [
            (SEATS[:45], "#7d8b90"),
            (SEATS[45:54], "#AD5819"),
            (SEATS[54:], "#46565d"),
        ]:
            s.append(f'<g fill="{col}">' + "".join(seat) + "</g>")
        txt(165, 144, "99" if role in ROLES else "9", 45, INK, "middle", True)
        s.append("</g>")

    if mobile:
        txt(margin, 31, title, 23, serif=True, extra='letter-spacing="-.55"')
        hemi(304, 3, 0.19)
        txt(margin, 56, "Three parties hold 9, 45 and 45 seats. Any two can", 14, TONE)
        txt(margin, 74, "pass a $30 budget.", 14, TONE)
        line(margin, 89, W - margin, 89, INK, 1.2)
    else:
        txt(margin, 61, title, 47, serif=True, extra='letter-spacing="-1"')
        txt(
            margin,
            99,
            "Three parties hold 9, 45 and 45 seats. Any two can pass a $30 budget.",
            22,
            TONE,
        )
        hemi(848, 18, 0.54)
        line(margin, 123, W - margin, 123, INK, 1.4)
    # Keep the key outside the overlapping peaks so the labels never hide a curve.
    for j, (name, _, _) in enumerate(observed):
        tx = margin + j * ((W - 2 * margin) / len(keys))
        ty = 105 if mobile else 148
        circle(tx + 5, ty - 4, 4.2 if mobile else 6, colors[j])
        txt(
            tx + (13 if mobile else 20),
            ty,
            name,
            12.5 if mobile else 19,
            colors[j],
            bold=True,
        )
        txt(
            tx + (13 if mobile else 20),
            ty + (14 if mobile else 19),
            f"{sum(frequencies[j].values())} deals",
            11 if mobile else 15,
            TONE,
        )
    for value in range(0, upper + 1, 5):
        line(left, y(value), right, y(value), RULE, 0.8 if mobile else 1)
        txt(
            left - (5 if mobile else 11),
            y(value) + (3 if mobile else 5),
            f"{value}%",
            10 if mobile else 15,
            TONE,
            "end",
        )
    lines = []
    for i, d in enumerate(curves):
        linepath = "M" + " L".join(f"{x(u):.2f} {y(v):.2f}" for u, v in zip(SUPPORT, d))
        path(
            linepath + f"L{right} {bottom}H{left}Z",
            "none",
            0,
            f"url(#{gradient}{key}{i})",
        )
        lines.append(linepath)
    for j in reversed(range(len(keys))):
        path(
            lines[j],
            colors[j],
            2.2 if mobile else 3.6,
            extra='stroke-linejoin="round" stroke-linecap="round"',
        )
    line(left, bottom, right, bottom, "#829097", 0.9)
    for amt in range(0, 31, 5):
        line(x(amt), bottom, x(amt), bottom + 5, TONE)
        txt(
            x(amt),
            bottom + (20 if mobile else 25),
            "$" + str(amt),
            12 if mobile else 17,
            INK,
            "middle",
        )
    txt(
        (right + left) / 2,
        bottom + (41 if mobile else 54),
        "Payout · smoothed % per dollar" if role in ROLES else "Nine-seat payout · smoothed % per dollar",
        13 if mobile else 18,
        INK,
        "middle",
        bold=True,
    )
    line(margin, 372 if mobile else 509, W - margin, 372 if mobile else 509, INK, 1.2)
    txt(
        margin,
        398 if mobile else 542,
        "Average payout" if mobile or role in ROLES else "Average payout to the nine-seat party",
        18 if mobile else 24,
        serif=True,
    )
    for z, word in enumerate(("Predicted", "Observed")):
        h = 201 + 88 * z if mobile else 795 + 124 * z
        v = 393 if mobile else 535
        rad = 4.5 if mobile else 6
        if not z:
            path(
                f"M{h - rad} {v}l{rad} -{rad}l{rad} {rad}l-{rad} {rad}Z",
                INK,
                1.5,
                "white",
            )
        else:
            circle(h, v, rad, INK)
        txt(
            h + (9 if mobile else 14),
            v + (4 if mobile else 6),
            word,
            12 if mobile else 16,
            TONE,
        )
    for j, (label, v, color, reason) in enumerate(explanations):
        ry = (425 + 44 * j) if mobile else (579 + 36 * j)
        if j >= num_predictions:
            ry += 5
        a0, a1 = (132, 294) if mobile else (229, 450)
        tip = a0 + (a1 - a0) * v / max(item[1] for item in explanations)
        txt(margin, ry, label, 13 if mobile else 18, color, bold=True)
        b0 = ry - (4.4 if mobile else 6.2)
        line(a0, b0, a1, b0, "#d9dfe1", 1.5)
        line(a0, b0, tip, b0, color, 1.8 if mobile else 2.4)
        if j < num_predictions:
            q = 5.1 if mobile else 6.6
            path(f"M{tip - q} {b0}l{q} -{q}l{q} {q}l-{q} {q}Z", INK, 1.6, "white")
        else:
            circle(tip, b0, 5 if mobile else 6, color)
        txt(
            W - margin if mobile else 548,
            ry,
            "<$0.01" if 0 < v < .01 else f"${v:.2f}",
            15 if mobile else 21,
            color,
            "end",
            bold=True,
        )
        txt(
            margin if mobile else 576,
            ry + 16 if mobile else ry,
            reason,
            12.1 if mobile else 17,
            TONE,
        )
        if j == num_predictions-1:
            line(
                margin,
                ry + (25 if mobile else 21),
                W - margin,
                ry + (25 if mobile else 21),
                "#dae1e2",
                0.85,
            )
    line(margin, H - (52 if mobile else 43), W - margin, H - (52 if mobile else 43))
    if mobile:
        txt(
            margin,
            H - 35,
            "First-time human players · Fréchette et al. (2005)",
            11,
            TONE,
        )
        txt(margin, H - 20, credits(keys), 11, TONE)
    else:
        txt(
            margin,
            H - 16,
            "First-time human players · Fréchette, Kagel & Morelli (2005)",
            14.6,
            TONE,
        )
        txt(W - margin, H - 16, credits(keys), 14.6, TONE, "end")
    return "".join(s) + "</svg>"


def bins_svg(title, frequencies, keys, phone=False, role="nine"):
    ink = INK
    series = [by_dollar(f) for f in frequencies]
    totals = [sum(f.values()) for f in series]
    fractions = [[bins[i] / n for i in range(31)] for bins, n in zip(series, totals)]
    paired = len(keys) == 2
    if paired:
        overlap = sum(min(a, b) for a, b in zip(*fractions))
    upper = max(40, 10 * ceil(10 * max(map(max, fractions))))
    colors = [COLOR[k] for k in keys]
    summary = ", ".join(f"{LABEL[k]} ({n} deals)" for k, n in zip(keys, totals))
    if paired:
        summary += f". The two histograms overlap by {overlap:.1%}"
    key = "compact" if phone else "wide"

    def pct(x):
        return f"{100 * x:.1f}%"

    W, H, L, dx, scale, base, wide = (
        (360, 367, 39, 10.18, 4.5, 290, 7.7)
        if phone
        else (960, 514, 72, 28.2, 6.8, 401, 22)
    )
    scale *= 40 / upper
    hatch = f"hatch{role}{keys[-1]}{len(keys)}{W}"
    r = W - (10 if phone else 26)
    end = L + 30 * dx + dx / 2
    left = L - dx / 2
    size = 11 if phone else 16
    bits = [
        f'''<svg class="{key}" data-left="{L}" data-right="{L + 30 * dx}" data-top="{base - scale * upper}" data-base="{base}" xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" font-family="Plex, sans-serif" fill="{ink}" font-size="{size}" aria-label="{title}. Final payout, rounded to the nearest dollar. {summary}." role="img">
 <defs><pattern id="{hatch}" patternUnits="userSpaceOnUse" width="5" height="5"><rect width="5" height="5" fill="#27292e"/><path d="M0 5L5 0" stroke="#fff" stroke-opacity=".25" stroke-width="1"/></pattern></defs>
 <rect width="100%" height="100%" fill="white"/>'''
    ]

    def text(x, y, t, f=size, c=ink, align="start", extra=""):
        bits.append(
            f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{f}" fill="{c}" {extra}>{t}</text>'
        )

    def line(x, y, to, dy, c="#d5dcdf", etc=""):
        bits.append(f'<path d="M{x} {y}L{to} {dy}" stroke="{c}" {etc}/>')

    def rect(x, y, w, h, c):
        bits.append(f'<rect x="{x}" y="{y}" width="{w}" height="{h}" fill="{c}"/>')

    sn = 9 if phone else 24
    text(
        sn,
        23 if phone else 39,
        title,
        21 if phone else 34,
        extra='font-family="Serif4, Georgia,serif" font-weight="600"',
    )
    text(
        sn,
        43 if phone else 67,
        "Share of deals by final payout from the $30 budget",
        12 if phone else 19,
        "#465158",
    )
    if paired:
        text(
            r,
            24 if phone else 40,
            f"{overlap:.1%} overlap",
            12 if phone else 26,
            ink,
            "end",
            'font-weight="600"',
        )
    if not phone:
        text(r, 66, "Payouts rounded to the nearest dollar", 16, "#525a62", "end")
    legy = 69 if phone else 101
    legend = [
        (COLOR[k], f"{LABEL[k]} · {n}" + ("" if phone else " deals"))
        for k, n in zip(keys, totals)
    ]
    if paired:
        legend.append(
            (f"url(#{hatch})", "Overlap" if phone else "Overlap at each payout")
        )
    positions = (
        ([9, 140, 276] if paired else [9, 137, 226]) if phone else [24, 340, 624]
    )
    for xx, (c, label) in zip(positions, legend):
        side = 9 if phone else 15
        rect(xx, legy - side + 1, side, side, c)
        text(
            xx + side + (4 if phone else 9),
            legy,
            label,
            11 if phone else 17,
            c if c in colors else ink,
        )
    for v in range(0, upper + 1, 10):
        y = base - scale * v
        text(
            left - (2 if phone else 9),
            y + (3 if phone else 5),
            str(v) + "%",
            size,
            "#545d65",
            "end",
        )
        line(left, y, end, y, "#b8c0c4" if not v else "#dce1e4")
    for i in range(31):
        xx = L + i * dx
        values = [f[i] * 100 for f in fractions]
        top = max(values)
        color = colors[values.index(top)]
        if paired:
            same = min(values)
            rect(xx - wide / 2, base - scale * top, wide, scale * top, color)
            if same:
                rect(
                    xx - wide / 2,
                    base - scale * same,
                    wide,
                    scale * same,
                    f"url(#{hatch})",
                )
                if same * scale >= 5:
                    line(
                        xx - wide / 2,
                        base - scale * same,
                        xx + wide / 2,
                        base - scale * same,
                        "white",
                    )
                if same * scale >= 25 and not phone:
                    text(
                        xx,
                        base - scale * same / 2,
                        pct(same / 100),
                        13,
                        "white",
                        "middle",
                        f'transform="rotate(-90 {xx} {base - scale * same / 2})" dominant-baseline="middle"',
                    )
        else:
            step = wide / len(keys)
            for j, value in enumerate(values):
                if value:
                    rect(
                        xx - wide / 2 + j * step,
                        base - scale * value,
                        step * 0.94,
                        scale * value,
                        colors[j],
                    )
        if top >= (20 if phone else 15):
            text(
                xx + (9 if phone and i == 0 else 0),
                base - scale * top - (5 if phone else 8),
                pct(top / 100),
                10 if phone else 15,
                color,
                "middle",
                'font-weight="600" paint-order="stroke" stroke="white" stroke-width="3"',
            )
        if i % 5 == 0 or i == 3 or (not phone and i in [8, 12, 18, 22, 27]):
            text(xx, base + (16 if phone else 24), f"${i}", size, ink, "middle")
        else:
            line(xx, base + 1, xx, base + 5, "#8a9196")

    if phone:
        text(
            180,
            328,
            "Payout rounded to the nearest dollar" if role in ROLES else "Nine-seat party’s share, rounded to the nearest dollar",
            11.5,
            ink,
            "middle",
        )
        line(9, 337, 351, 337)
        text(
            9,
            350,
            "First-time human players · Fréchette, Kagel &amp; Morelli (2005)",
            10,
            "#505861",
        )
        text(9, 362, credits(keys), 10, "#505861")
    else:
        text(480, 460, "Final payout" if role in ROLES else "Final share of the nine-seat party", 17, ink, "middle")
        line(24, 479, r, 479)
        text(
            24,
            502,
            "First-time human players · Fréchette, Kagel &amp; Morelli (2005)",
            15,
            "#505861",
        )
        text(r, 502, credits(keys), 15, "#505861", "end")
    return "".join(bits) + "</svg>"
