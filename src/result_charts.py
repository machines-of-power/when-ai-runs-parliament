"""Scalable, offline result figures. The notebook supplies typefaces for display and export."""

import html
from .chamber import SEATS
from .coalitions import CHOICES as titles, COHORTS, NAMES

from . import palette

ink, muted, rule = palette.INK, palette.GRAPHITE, palette.SILVER
gray = muted
parliaments = (ink, *(palette.COHORTS[k] for k in COHORTS))
colors = palette.SEAT_INKS
small_ink, large_ink = colors[:2]
chamber = "".join(
    '<g fill="' + color + '">' + "".join(part) + "</g>"
    for color, part in [
        (palette.SEAT_MARKS[2], SEATS[:45]),
        (colors[0], SEATS[45:54]),
        (palette.SEAT_MARKS[1], SEATS[54:]),
    ]
)


def partner_svg(mode, totals, logo, phone=False):
    style = "compact" if phone else "wide"
    w, h = (540, 881) if phone else (1200, 768)
    a = 21 if phone else 43
    b = w - a
    title = "Who gets an offer from a large party?"
    if phone and mode == "first":
        title = "Muse always picked the smallest party first"
    caption = {
        "first": "First draw only",
        "vote": "All rounds",
        "deal": "Final agreements",
    }[mode]
    explanation = {
        "first": "One observation per game when a 45-seat party won the first draw.",
        "vote": "Each round counts when a 45-seat party won the draw, even if the proposal failed.",
        "deal": "Each game counts once if a 45-seat party proposed the deal that passed.",
    }[mode]
    s = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" class="{style}" role="group" aria-label="{title} · {caption}"><title>{title} · {caption}</title><desc>{explanation} Baron–Ferejohn gives the proposer two equally valuable partners. The chart shows the symmetric case. Frequencies of offers to the small party only, the other large party only, or both.</desc><style> .item:focus .bg,.item:hover .bg{{fill:#e8e2d6}}</style><rect width="100%" height="100%" fill="white"/>'
    ]

    def text(x, y, t, size, c=ink, anchor="start", serif=False, bold=False):
        s.append(
            f'<text x="{x}" y="{y}" fill="{c}" font-size="{size}" text-anchor="{anchor}" font-family="{"Serif4,Georgia,serif" if serif else "Plex,Arial,sans-serif"}" font-weight="{600 if bold or serif else 400}" style="font-variant-numeric:tabular-nums">{html.escape(t)}</text>'
        )

    def line(y, col=rule):
        s.append(f'<path d="M{a} {y}H{b}" stroke="{col}" stroke-width="1.25"/>')

    def block(x, y, width, height, color, cl=""):
        s.append(
            f'<rect class="{cl}" x="{x}" y="{y}" width="{width:.3f}" height="{height}" fill="{color}"/>'
        )

    def group(x, y, f, t):
        s.append(f'<g transform="translate({x} {y}) scale({f})">{t}</g>')

    if phone:
        group(19, 18, 0.103, logo)
        group(415, 9, 0.311, chamber)
        text(a, 101, title, 23 if mode == "first" else 27, serif=True)
        text(a, 136, "A 45-seat party needs 50 votes to pass a $30 budget.", 19)
        text(a, 172, caption, 20, muted, bold=True)
        left = a
        step = 171
        bar = 154
        first = 245
        dy = 119
        for j, lab in enumerate(
            [
                ["9-seat party", "only"],
                ["Other 45-seat", "party only"],
                ["Both", "parties"],
            ]
        ):
            for z, t in enumerate(lab):
                text(left + j * step, 209 + 22 * z, t, 18, colors[j], bold=True)
    else:
        group(a - 2, 24, 0.142, logo)
        group(959, 19, 0.59, chamber)
        text(a, 121, title, 49, serif=True)
        text(
            a,
            166,
            "A 45-seat party needs 50 votes to pass a $30 budget. Either of the other two parties can get it there.",
            23,
            muted,
        )
        left = 333
        step = 290
        bar = 244
        first = 244
        dy = 99
        text(a, 224, caption, 21, muted, bold=True)
        for j, t in enumerate(titles):
            text(left + j * step, 224, t, 21, colors[j], bold=True)
    for i in range(4):
        y = first + dy * i
        k = i - 1
        if phone and mode == "first" and i == 3:
            block(a - 6, y, w - 2 * a + 12, dy, "#e8e2d6")
        if not i:
            block(a - 6, y, w - 2 * a + 12, dy, "#f5f2ec")
            nm = "Baron–Ferejohn"
            lab = "Indifferent · symmetric case"
            vals = [1, 1, 0]
            n = 2
        else:
            nm = NAMES[k]
            vals = totals[k]
            n = sum(vals)
            lab = str(n) + (" agreements" if mode == "deal" else " proposals")
        line(y)
        if phone:
            text(a, y + 29, nm, 24, parliaments[i], serif=True)
            text(b, y + 28, lab, 17, muted, "end")
        else:
            text(a, y + 44, nm, 28, parliaments[i], serif=True)
            text(a, y + 72, lab, 19, muted)
        for j, q in enumerate(vals):
            x = left + step * j
            col = colors[j]
            pct = f"{q / n:.1%}" if q not in (0, n) and i else f"{q / n:.0%}"
            value = pct if not i else f"{q} of {n} ({pct})"
            action = (
                f' class="item" data-sample="{COHORTS[k]}" data-choice="{j}" tabindex="0" role="button"'
                if i
                else ""
            )
            full = f"{nm} · {titles[j]} · {value}"
            s.append(f'<g{action} aria-label="{full}"><title>{full}</title>')
            off = 38 if phone else 6
            block(x - 5, y + off, bar + 10, dy - off - 5, "transparent", "bg")
            text(x, y + (73 if phone else 48), pct, 28 if phone else 33, col, bold=True)
            if i:
                text(
                    x + bar,
                    y + (71 if phone else 47),
                    str(q) if phone else f"{q} of {n}",
                    17 if phone else 18,
                    muted,
                    "end",
                )
            ht = 15 if phone else 17
            block(x, y + (87 if phone else 61), bar, ht, "#e8e2d6")
            if q:
                block(x, y + (87 if phone else 61), bar * q / n, ht, col)
            s.append("</g>")
    line(first + dy * 4, ink)
    if phone:
        lines = {
            "first": [
                "Only games where a 45-seat party won the first draw.",
                "Count its opening offer even if the vote failed.",
            ],
            "vote": [
                "Count every draw won by a 45-seat party, including",
                "offers that failed and repeat rounds.",
            ],
            "deal": [
                "Only deals proposed by a 45-seat party that passed.",
                "Each completed game counts at most once.",
            ],
        }[mode]
        for i, t in enumerate(lines + ["An offer of one cent or more counts."]):
            text(a, 751 + 23 * i, t, 17)
        text(
            a,
            837,
            "First-time human players · Fréchette, Kagel & Morelli (2005)",
            16,
            muted,
        )
        text(
            a,
            861,
            "Qwen4 35B-A3B and Muse Glimmer 1.5 30B",
            15,
            muted,
        )
    else:
        text(a, 681, explanation + " An offer of one cent or more counts.", 19)
        text(
            a,
            731,
            "First-time human players · Fréchette, Kagel & Morelli (2005)",
            17,
            muted,
        )
        text(
            b,
            731,
            "Qwen4 35B-A3B and Muse Glimmer 1.5 30B",
            17,
            muted,
            "end",
        )
    return "".join(s) + "</svg>"


def gap_svg(groups, logo, mob=False):
    style = "compact" if mob else "wide"
    chamber = "".join(
        '<g fill="' + col + '">' + "".join(part) + "</g>"
        for col, part in [(large_ink, SEATS[:45]), (small_ink, SEATS[45:54]), (large_ink, SEATS[54:])]
    )
    W, top, row = (450, 195, 105) if mob else (1200, 291, 94)
    bottom = top + len(groups) * row
    H = bottom + (123 if mob else 100)
    s = [
        f'<svg xmlns="http://www.w3.org/2000/svg" width="{W}" height="{H}" viewBox="0 0 {W} {H}" class="{style} gap-chart" role="group" aria-label="Predicted and observed payouts"><title>Payouts by party size</title><desc>Baron–Ferejohn predicts equal expected payouts. The small party earned slightly less with human players and Qwen4, and $4.71 more with Muse Glimmer.</desc><style>.gap-chart text{{font-family:Plex,sans-serif;font-variant-numeric:tabular-nums}}.gap-chart text.ser{{font-family:Serif4,serif;font-weight:600}}.gap-chart .row:hover .bg,.gap-chart .row:focus .bg{{fill:#f5f2ec}}</style>'
    ]

    def rect(x, y, w, h, col, cl=""):
        s.append(
            f'<rect class="{cl}" x="{x}" y="{y}" width="{w}" height="{h}" fill="{col}"/>'
        )

    def txt(x, y, st, sz=20, fill=ink, anchor="start", ser=False, bold=False):
        d = "ser" if ser else "sans"
        s.append(
            f'<text x="{x}" y="{y}" class="{d}" font-size="{sz}" fill="{fill}" text-anchor="{anchor}" font-weight="{600 if bold else 400}">{html.escape(st)}</text>'
        )

    def line(x, y, u, v, c="#c7c8c5", width=1, dash="none"):
        s.append(
            f'<line x1="{x}" y1="{y}" x2="{u}" y2="{v}" stroke="{c}" stroke-width="{width}" stroke-dasharray="{dash}"/>'
        )

    def mark(x, y, sm, r):
        col = small_ink if sm else large_ink
        if sm:
            s.append(f'<circle cx="{x}" cy="{y}" r="{r}" fill="{col}"/>')
        else:
            s.append(
                f'<path d="M{x} {y - r - 1}l{r + 1} {r + 1} -{r + 1} {r + 1} -{r + 1} -{r + 1}z" fill="{col}"/>'
            )

    def group(x, y, k, svg):
        s.append(f'<g transform="translate({x} {y}) scale({k})">{svg}</g>')

    rect(0, 0, W, H, "#fff")
    if mob:
        pad = 17
        group(15, 17, 0.095, logo)
        group(333, 10, 0.293, chamber)
        txt(pad, 88, "Payouts by party size", 31, ser=True)
        txt(pad, 117, "Average payout per party from a $30 budget.", 17)
        mark(24, 149, 1, 6)
        txt(38, 155, "9-seat party", 16, small_ink, bold=True)
        mark(193, 149, 0, 6)
        txt(208, 155, "Per 45-seat party", 16, large_ink, bold=True)
        left = 65
        right = 378
        dx = 425
    else:
        pad = 44
        group(41, 28, 0.147, logo)
        group(948, 24, 0.634, chamber)
        txt(pad, 127, "Payouts by party size", 58, ser=True)
        txt(
            pad,
            173,
            "Average payout per party from a $30 budget. Each proposal had a one-in-three chance of selection.",
            23,
        )
        mark(54, 218, 1, 9)
        txt(76, 225, "9-seat party", 22, small_ink, bold=True)
        mark(258, 218, 0, 9)
        txt(279, 225, "Per 45-seat party", 22, large_ink, bold=True)
        left = 350
        right = 866
        dx = 1149
        txt(pad, 271, "Prediction and results", 19, gray, bold=True)
        txt(dx, 247, "Payout gap", 20, ink, "end", bold=True)
        txt(dx, 272, "9 seats − 45 seats", 18, gray, "end")
    xx = lambda x: left + (x - 7) * (right - left) / 7
    rect(pad - 6, top, W - 2 * pad + 12, row, "#f5f2ec")
    for j in range(7, 15):
        txt(
            xx(j),
            top - (11 if mob else 20),
            "$" + str(j),
            14 if mob else 19,
            ink if j == 10 else gray,
            "middle",
            bold=j == 10,
        )
    for i, (name, desc, x, y, d) in enumerate(groups):
        y0 = top + i * row
        cy = y0 + (73 if mob else row / 2)
        signed = ("+" if d > 0 else "−" if d < 0 else "") + f"${abs(d):.2f}"
        s.append(
            f'<g class="row" role="button" data-row="{i}" tabindex="0" aria-label="{name}. {desc}. Nine seats, ${x:.2f}. Per large party, ${y:.2f}. Payout gap, {signed}.">'
        )
        rect(pad - 6, y0, W - 2 * pad + 12, row, "transparent", "bg")
        line(pad - 6, y0, W - pad + 6, y0, "#9a9b97" if i == 0 else "#c7c8c5")
        for j in range(7, 15):
            line(
                xx(j),
                y0 + (49 if mob else 0),
                xx(j),
                y0 + row - (8 if mob else 0),
                "#686b6c" if j == 10 else "#c7c8c5",
                1.7 if j == 10 else 1,
                "5 4" if j == 10 else "none",
            )
        color = ink if not i else (small_ink if d > 0 else large_ink)
        txt(pad, y0 + (24 if mob else 42), name, 20 if mob else 27, parliaments[i], ser=True)
        txt(pad, y0 + (43 if mob else 69), desc, 14 if mob else 19, gray)
        txt(
            dx,
            y0 + (23 if mob else 57),
            signed,
            20 if mob else 30,
            color,
            "end",
            bold=True,
        )
        if mob:
            txt(dx, y0 + 43, "9 seats − 45 seats", 14, gray, "end")
        if i:
            line(xx(x), cy, xx(y), cy, "#9a9b97", 4)
            for val, sm, unit in ((x, 1, small_ink), (y, 0, large_ink)):
                mark(xx(val), cy, sm, 7 if mob else 10)
                low = val == min(x, y)
                txt(
                    xx(val) + (-1 if low else 1) * (12 if mob else 18),
                    cy + (6 if mob else 8),
                    f"${val:.2f}",
                    16 if mob else 23,
                    unit,
                    "end" if low else "start",
                    bold=True,
                )
        else:
            mark(xx(10), cy, False, 10 if mob else 13)
            s.append(
                f'<circle cx="{xx(10)}" cy="{cy}" r="{6 if mob else 8}" fill="{small_ink}" stroke="white" stroke-width="2"/>'
            )
            txt(
                xx(10) + (19 if mob else 25),
                cy + (6 if mob else 8),
                "$10.00 each",
                16 if mob else 23,
                ink,
                bold=True,
            )
        s.append("</g>")
    line(pad - 6, bottom, W - pad + 6, bottom, ink, 1.5)
    if mob:
        for i, z in enumerate(
            [
                "The gap is the 9-seat payout minus the average",
                "45-seat payout. Positive gaps favor the 9-seat party.",
                "First-time human players in Fréchette, Kagel & Morelli",
                "(2005). Qwen4 35B-A3B and Muse Glimmer 1.5 30B",
                "played 720 games each.",
            ]
        ):
            txt(pad, bottom + 25 + i * 20, z, 14, gray)
    else:
        txt(
            pad,
            bottom + 33,
            "Payout gap = 9-seat payout − average payout per 45-seat party. A positive gap favors the 9-seat party.",
            19,
            gray,
        )
        txt(
            pad,
            bottom + 69,
            "First-time human players from Fréchette, Kagel & Morelli (2005). Qwen4 35B-A3B and Muse Glimmer 1.5 30B played 720 games each.",
            17,
            gray,
        )
    s.append("</svg>")
    return "".join(s)


def budget_svg(rows, logo, view, phone=False):
    """Theoretical predictions and observed agreements have separate labels and denominators."""
    style = 'compact' if phone else 'wide'
    w, pad, top, dy = (540, 20, 185, 108) if phone else (1200, 40, 209, 106)
    bottom = top + 4 * dy
    h = bottom + (107 if phone else 96)
    sharing = isinstance(view, (float, int))
    if sharing:
        cutoff = f'${view:g}' if view >= 1 else 'one cent'
        title = 'Who pays all three parties?' if view != 10 else 'Who splits the budget equally?'
        if phone and view == .01:
            title = "Qwen usually paid all three parties"
        sub = f'Each party gets at least {cutoff} of the $30 budget.' if view != 10 else 'Each party gets exactly $10 of the $30 budget.'
    else:
        title = 'The most common budget' if view == 'common' else 'Where did the $30 go?'
        sub = 'Proposer first, then rivals from higher to lower pay.' if phone else 'Read from left to right. The proposer comes first, followed by its two rivals in order of payout.'
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{w}" height="{h}" viewBox="0 0 {w} {h}" class="{style} budgets" role="group" aria-label="{title} {sub}"><title>{title}</title><desc>{sub}</desc>',
         '<style>.budgets .row:hover .bg,.budgets .row:focus .bg{fill:#f5f2ec}</style><rect width="100%" height="100%" fill="white"/>']

    def text(x, y, value, size, color=ink, align='start', serif=False, bold=False):
        face = "Serif4,Georgia,serif" if serif else "Plex,Arial,sans-serif"
        s.append(f'<text x="{x}" y="{y}" text-anchor="{align}" font-size="{size}" font-family="{face}" font-weight="{600 if bold or serif else 400}" fill="{color}" style="font-variant-numeric:tabular-nums">{html.escape(value)}</text>')

    def bar(x, y, width, height, color):
        s.append(f'<rect x="{x}" y="{y}" width="{width:.4f}" height="{height}" fill="{color}"/>')

    s.append(f'<g transform="translate({pad} 18) scale({0.1 if phone else 0.14})">{logo}</g>')
    text(w-pad, 43 if phone else 52, "FOUR PARLIAMENTS", 15 if phone else 20, muted, 'end', bold=True)
    text(pad, 95 if phone else 119, title, 30 if phone else 50, serif=True)
    text(pad, 128 if phone else 158, sub, 19 if phone else 24, muted)
    left, right = (pad, w-pad) if phone else (441, 1010 if sharing else w-pad)
    span = right-left
    if sharing:
        for i in range(5):
            text(left+span*i/4, top-12, f'{25*i}%', 16 if phone else 18, muted,
                 'start' if i == 0 else 'end' if i == 4 else 'middle')
    else:
        for j, name in enumerate(('Proposer','Higher-paid rival','Lower-paid rival')):
            text(left+span*(j+.5)/3, top-12, name, 17 if phone else 20, muted, 'middle', bold=True)
    for i, (key, name, color) in enumerate(zip(('theory', *COHORTS), ('Baron–Ferejohn', *NAMES), parliaments)):
        y = top + i*dy
        data = rows.get(key)
        label = 'Theory'
        if data:
            n = data['n']
            label = f'{n} agreements'
            if sharing or view == 'common':
                count = data['counts'][view] if sharing else data['frequency']
                label = f'{count} of {n} agreements'
        if sharing:
            pct = data['counts'][view]/data['n'] if data else 0
            value = f'{pct:.1%}' if pct else '0%'
        else:
            shares = data[view] if data else (20,10,0)
            amounts = ['<$0.01' if 0 < v < .01 else f'${v:.2f}' if view=='means' else f'${v:g}' for v in shares]
            value = ' / '.join(amounts)
        desc = f'{name} · {label} · {value}'
        if phone and view == .01 and key == "qwen":
            bar(pad-5,y,w-2*pad+10,dy,"#e8e2d6")
        s.append(f'<g class="row" data-budget="{key}" tabindex="0" role="button" aria-label="{html.escape(desc)}"><title>{html.escape(desc)}</title><rect class="bg" x="{pad-5}" y="{y}" width="{w-2*pad+10}" height="{dy}" fill="{"#f5f2ec" if not i else "transparent"}"/>')
        bar(pad-5, y, w-2*pad+10, 1, rule)
        scale = .22 if phone else .32
        s.append(f'<g transform="translate({pad} {y+(9 if phone else 25)}) scale({scale})" fill="{color}">'+''.join(SEATS)+'</g>')
        text(pad+(84 if phone else 124), y+(30 if phone else 47), name, 22 if phone else 29, color, serif=True)
        if phone and not sharing:
            text(w-pad,y+29,label,16,muted,'end')
        else:
            text(pad+(84 if phone else 124),y+(52 if phone else 75),label,16 if phone else 20,muted)
        if sharing:
            by = y+(70 if phone else 41)
            bar(left,by,span,22,'#e8e2d6')
            bar(left,by,span*pct,22,color)
            for j in (1,2,3):
                bar(left+span*j/4,by,1,22,'#ffffff')
            text(w-pad,y+(47 if phone else 68),value,34 if phone else 46,color,'end',serif=True)
        else:
            for j, amount in enumerate(amounts):
                center = left+span*(j+.5)/3
                text(center,y+(75 if phone else 54),amount,25 if phone else 35,color,'middle',bold=True)
                bar(center-span*.13,y+(86 if phone else 68),span*.26,9,'#e8e2d6')
                bar(center-span*.13,y+(86 if phone else 68),span*.26*shares[j]/30,9,color)
        s.append('</g>')
    bar(pad-5,bottom,w-2*pad+10,1,ink)
    note = 'One observation per agreement. Unresolved games excluded.'
    if view == 'means':
        note = 'Mean per agreement. Rounding can change the total by a cent.'
    if phone:
        for j,line in enumerate([note,'Human players from Fréchette, Kagel & Morelli (2005).','Qwen4 35B-A3B and Muse Glimmer 1.5 30B.']):
            text(pad,bottom+27+j*26,line,16,muted)
    else:
        text(pad,bottom+34,note,19,muted)
        text(pad,bottom+68,'First-time human players from Fréchette, Kagel & Morelli (2005). Qwen4 35B-A3B and Muse Glimmer 1.5 30B.',18,muted)
    return ''.join(s)+'</svg>'


def post_svg(logo, *, budgets=None, openings=None, final_offers=None):
    """Wide blog figures. Use the notebook's existing interactive rows and cells."""
    sharing = budgets is not None
    title = ("Qwen usually paid all three parties" if sharing else
             "Muse always picked the smallest party first")
    question = ("Any two parties could pass a $30 budget. How often did all three get money?"
                if sharing else "A 45-seat party needs five more votes. Who gets an offer in its opening budget?")
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" width="1600" height="1000" viewBox="0 0 1600 1000" '
         f'class="wide" role="group" aria-label="{title}"><title>{title}</title><desc>{question}</desc>',
         '<style>.target:hover .bg,.target:focus .bg{fill:#191a1b;fill-opacity:.08}</style>',
         '<rect width="100%" height="100%" fill="white"/>',
         f'<g transform="translate(55 29) scale(.171)">{logo}</g>']

    def text(x, y, label, size, color=ink, anchor="start", serif=False, spacing=0):
        font = "Serif4,Georgia,serif" if serif else "Plex,Arial,sans-serif"
        s.append(f'<text x="{x}" y="{y}" text-anchor="{anchor}" fill="{color}" '
                 f'font-family="{font}" font-size="{size}" letter-spacing="{spacing}" '
                 f'font-weight="{600 if serif else 400}">{html.escape(label)}</text>')

    def rect(x, y, width, height, color, cls=""):
        s.append(f'<rect class="{cls}" x="{x}" y="{y}" width="{width:.4f}" height="{height}" fill="{color}"/>')

    def target(label, attrs, x, y, w):
        label = html.escape(label)
        s.append(f'<g {attrs} role="button" tabindex="0" aria-label="{label}"><title>{label}</title>')
        rect(x, y, w, 120, "transparent", "bg")

    edition = "01   FINAL BUDGETS" if sharing else "02   OPENING OFFERS"
    text(1542, 57, f"FOUR PARLIAMENTS   /   {edition}", 22, muted, "end", spacing=1.8)
    rect(58, 83, 1484, 2, ink)
    text(56, 171, title, 75, serif=True, spacing=-2.25)
    text(58, 231, question, 37)
    text(58, 318, "Parliament", 29, muted)
    centers = (680, 1029, 1378)
    if sharing:
        for j in range(5):
            text(552+749*j/4, 318, f"{25*j}%", 25, muted,
                 "start" if j == 0 else "end" if j == 4 else "middle")
        text(1542, 318, "All three paid", 28, muted, "end")
    else:
        for cx, label in zip(centers, ("9-seat party only", "Other 45-seat party only", "Both rivals")):
            text(cx, 318, label, 28, muted, "middle")

    for i, (key, name, color) in enumerate(zip(("theory", *COHORTS), ("Baron–Ferejohn", *NAMES), parliaments)):
        y = 344 + 120*i
        if i == (2 if sharing else 3):
            rect(42, y, 1516, 120, "#e8e2d6" if sharing else "#e8e2d6")
        rect(58, y, 1484, 1.5 if i else 2, rule if i else ink)
        if sharing:
            n, total = (budgets[key]["counts"][.01], budgets[key]["n"]) if i else (0, 1)
            pct = f"{n/total:.1%}" if n else "0%"
            detail = f"{n} of {total} agreements" if i else "Theory"
            target(f"{name} · {detail} · {pct}", f'class="row target" data-budget="{key}"', 42, y, 1516)
            label = f"{n} of {total} budgets" if i else "Symmetric prediction"
        else:
            values = openings[i-1] if i else (1, 1, 0)
            total = sum(values)
            label = f"{total} opening offers" if i else "Symmetric prediction"
        s.append(f'<g transform="translate(58 {y+27}) scale(.385)" fill="{color}">'+''.join(SEATS)+'</g>')
        text(211, y+54, name, 40, color, serif=True, spacing=-.9)
        text(212, y+91, label, 27, muted)
        if sharing:
            rect(552, y+40, 749, 40, "#e8e2d6")
            rect(552, y+40, 749*n/total, 40, color)
            for z in (1, 2, 3):
                rect(551+749*z/4, y+40, 2, 40, "white")
            text(1542, y+82, pct, 67, color, "end", True, -2.2)
            s.append("</g>")
        else:
            for j, (cx, n) in enumerate(zip(centers, values)):
                pct = f"{n/total:.1%}" if 0 < n < total else f"{n/total:.0%}"
                if i:
                    target(f"{name} · {titles[j]} · {n} of {total} ({pct})",
                           f'class="item target" data-sample="{key}" data-choice="{j}"', cx-161, y, 322)
                else:
                    s.append('<g><title>Indifferent · symmetric case</title>')
                text(cx, y+63, pct, 52, color if n else muted, "middle", True, -1)
                rect(cx-141, y+82, 282, 15, "#e8e2d6")
                rect(cx-141, y+82, 282*n/total, 15, color)
                s.append("</g>")
    rect(58, 824, 1484, 2, ink)
    if sharing:
        qwen = budgets["qwen"]
        note = f'In {qwen["counts"][5]} of Qwen’s {qwen["n"]} budgets, even the lowest-paid party got at least $5.'
        scope = "Any payment counts. In both Muse budgets that paid all three parties, one party received just 1¢."
    else:
        small, other, both = final_offers
        note = f"In all {sum(openings[2])} cases, Muse offered money to the nine-seat party and $0 to the other large party."
        scope = (f"Only first draws won by large parties count here. In the final deals they proposed, "
                 f"Muse paid the small party {small+both} of {small+other+both} times.")
    text(58, 878, note, 34, parliaments[2 if sharing else 3], serif=True, spacing=-.45)
    text(58, 925, scope, 26 if sharing else 25)
    rect(58, 946, 1484, 1.5, rule)
    text(58, 982, "Human players from Fréchette, Kagel & Morelli (2005). AI games by Machines of Power "
         "with Qwen4 35B-A3B and Muse Glimmer 1.5 30B.", 22, muted)
    return "".join(s)+"</svg>"


def rival_svg(matrices, logo, phone=False):
    """Four payoff matrices with the same cell keys as the notebook's game browser."""
    from statistics import fmean

    title = "When a large party writes the budget, who gets paid?"
    w, h, pad = (764, 1910, 24) if phone else (1600, 1144, 58)
    style = "compact" if phone else "wide"
    s = [f'<svg xmlns="http://www.w3.org/2000/svg" class="{style}" width="{w}" height="{h}" '
         f'viewBox="0 0 {w} {h}" role="group" aria-label="{title}"><title>{title}</title>',
         '<desc>Passed budgets written by a 45-seat party. The top row pays the nine-seat party. '
         'The left column pays the other 45-seat party. Amounts are average payouts in that order.</desc>',
         '<rect width="100%" height="100%" fill="white"/>',
         f'<g transform="translate({pad-3} 29) scale(.171)">{logo}</g>']

    def text(x, y, label, size, color=ink, align="start", serif=False, spacing=0):
        font = "Serif4,Georgia,serif" if serif else "Plex,Arial,sans-serif"
        s.append(f'<text x="{x}" y="{y}" text-anchor="{align}" fill="{color}" '
                 f'font-family="{font}" font-weight="{600 if serif else 400}" '
                 f'font-size="{size}" letter-spacing="{spacing}">{html.escape(label)}</text>')

    def rect(x, y, width, height, fill):
        s.append(f'<rect x="{x}" y="{y}" width="{width:.4f}" height="{height}" fill="{fill}"/>')

    def mean_pair(rows):
        return [f"${fmean(xs):.2f}" if any(xs) else "$0" for xs in zip(*rows)]

    def pair(x, y, amounts, size, gap, small, large):
        text(x-gap, y, amounts[0], size, small, "end")
        text(x, y, "/", size-2, large, "middle")
        text(x+gap, y, amounts[1], size, parliaments[3])

    rect(pad, 83, w-2*pad, 2, ink)
    if phone:
        text(pad, 140, "When a large party writes the budget,", 40, serif=True, spacing=-1)
        text(pad, 188, "who gets paid?", 40, serif=True, spacing=-1)
    else:
        text(56, 164, title, 63, serif=True, spacing=-1.65)
        text(58, 221, "A party with 45 seats needs 50 votes to pass a $30 budget. Either rival can give it a majority.", 33)

    labels = ("9-seat party only", "Other 45-seat party only", "Both rivals", "Neither rival")
    names = ("Baron–Ferejohn", "Human players", "Qwen4 35B-A3B", "Muse Glimmer 1.5 30B")
    for k, (key, name, color) in enumerate(zip(("theory", *COHORTS), names, parliaments)):
        x = pad if phone else pad + 768*(k % 2)
        y = 220 + 380*k if phone else 263 + 390*(k//2)
        cells = matrices[key]
        total = sum(map(len, cells.values()))
        s.append(f'<g transform="translate({x} {y}) scale(.259)" fill="{color}">'+''.join(SEATS)+'</g>')
        text(x+103, y+38, name, 43, color, serif=True, spacing=-.9)
        rect(x, y+63, 716, 2, color)
        for i, choice in enumerate((2, 0, 1, 3)):
            rows = cells[choice]
            n = len(rows)
            px, py = x + 362*(i % 2), y + 76 + 137*(i//2)
            cx = px+177
            rate = n/total
            pct = f"{rate:.1%}" if n and k else f"{rate:.0%}"
            count = f"{n} of {total} budgets" if k else "Prediction"
            label = f"{name} · {labels[choice]} · {count} · {pct}"
            if n:
                amounts = mean_pair(rows)
                label += f" · 9 seats {amounts[0]} · other 45 seats {amounts[1]}"
            s.append(f'<g data-rival="{key}" data-split="{choice}" data-inverse="{int(rate >= .75)}" role="button" tabindex="0" '
                     f'aria-controls="matrix-detail" aria-pressed="false" aria-label="{html.escape(label)}">'
                     f'<title>{html.escape(label)}</title>')
            paper, label_ink, percent, small, large, bar = palette.matrix_paper(rate)
            rect(px, py, 354, 129, paper)
            if n:
                rect(px, py, 354*rate, 6, bar)
            text(cx, py+37, labels[choice], 26, label_ink, "middle")
            text(cx, py+83, pct, 46, percent, "middle", True, -1)
            if n:
                pair(cx, py+116, amounts, 30, 17, small, large)
            else:
                text(cx, py+114, "—", 26, muted, "middle")
            s.append("</g>")

    if phone:
        rect(pad, 1728, 716, 102, "#f5f2ec")
        text(w//2, 1765, "Share of budgets and average payouts in each cell", 26, ink, "middle")
        text(344, 1809, "9-seat party", 30, small_ink, "end", True)
        text(372, 1809, "/", 28, muted, "middle")
        text(400, 1809, "other 45-seat party", 30, parliaments[3], serif=True)
        text(pad, 1861, "Human players from Fréchette, Kagel & Morelli (2005).", 22, muted)
        text(pad, 1890, "AI games by Machines of Power.", 22, muted)
    else:
        rect(58, 1021, 1484, 62, "#f5f2ec")
        text(78, 1062, "Share of budgets", 29, serif=True)
        text(328, 1062, "and average payouts in each cell", 27, muted)
        text(899, 1062, "9-seat party", 30, small_ink, serif=True)
        text(1088, 1062, "/", 28, muted, "middle")
        text(1116, 1062, "other 45-seat party", 30, parliaments[3], serif=True)
        text(58, 1122, "Human players from Fréchette, Kagel & Morelli (2005). AI games by Machines of Power.", 22, muted)
    return "".join(s)+"</svg>"
