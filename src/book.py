"""Render one offline notebook from its question, verified source records and scoring rule."""
import json
from base64 import b64encode
from hashlib import sha256
from html import escape

from . import coalitions, evidence, palette, payouts, replications, result_charts, strategy_review
from .analyze import LABELS, benchmark, outcome, summarize
from .chamber import chamber
from .plan import STUDY, N, schedule
from .play import prompt

PAPER = 'https://gfrechette.com/print/Frechette_2005b.pdf'
GAMSON_PAPER = 'https://www.jstor.org/stable/2090664'
BF_PAPER = ('https://www.cambridge.org/core/journals/american-political-science-review/'
            'article/abs/bargaining-in-legislatures/2636DB331955032B9421DB0EB25467CC')
DATA = 'https://gfrechette.com/data/Frechette_2005b_data.txt'
INSTRUCTIONS = 'https://gfrechette.com/print/Frechette_2005b_inst.pdf#page=9'


FORMULA = "9-seat payout − average 45-seat payout"


def payout_summary(records, *, ai=False):
    """Report the prespecified difference from the small party's perspective."""
    result = summarize(records, ai=ai)
    small, large = result['means']
    # Display observed agreements, with full-schedule bounds for missing games.
    result['estimate'] = small - large if small is not None else None
    result['formula'] = FORMULA
    for key in ('interval', 'bounds'):
        if result[key] is not None:
            lo, hi = result[key]
            result[key] = [-hi, -lo]
    return result


def signed_gap(n):
    return ('+' if n is not None and n > 0 else '') + fmt(n)


def fmt(n):
    if n is None:
        return '—'
    return ('−' if n < 0 else '') + f'${abs(n):.2f}'


def figure(title, result, cohort):
    human = cohort == 'human'
    color = payouts.COLOR[cohort]
    who = 'First-time human players' if human else payouts.credits([cohort])
    source = 'Fréchette, Kagel and Morelli (2005)' if human else 'Machines of Power'
    note = 'Recalculated from recorded agreements' if human else 'Recorded AI agreements'
    if result['interval']:
        lo, hi = result['interval']
        note = f'95% interval for the gap {signed_gap(lo)} to {signed_gap(hi)}'
    top = 71
    h = top + len(LABELS)*48 + 60
    count = result['n'][0]
    rows = []
    for i, (label, x) in enumerate(zip(LABELS, result['means'])):
        y = top + i*48
        w = 283*(x or 0)/30
        rows.append(f'''<g tabindex="0"><title>{label} · {fmt(x)} · {count} games</title>
<text x="12" y="{y+18}">{label}</text>
<rect x="217" y="{y}" width="283" height="21" fill="#e8e2d6"/>
<rect x="217" y="{y}" width="{w:.2f}" height="21" fill="{color}"/>
<text x="613" y="{y+18}" font-weight="600" text-anchor="end">{fmt(x)}</text></g>''')
    return f'''<figure data-name="{STUDY}-{cohort}">
<svg viewBox="0 0 626 {h}" width="626" height="{h}" role="img" aria-label="{who}. {FORMULA}. {signed_gap(result['estimate'])}"
 xmlns="http://www.w3.org/2000/svg" font-family="Plex, sans-serif" fill="#191a1b" font-size="20">
<rect width="626" height="{h}" fill="white"/>
<text x="12" y="25" font-family="Serif4,serif" font-size="23" font-weight="600">{title}</text>
<text x="12" y="51" fill="{color}" font-size="16">{who} · {count} games · $0 to $30</text>
{''.join(rows)}
<path d="M12 {h-65}h602" stroke="#c7c8c5"/>
<text x="12" y="{h-39}" font-size="17">{FORMULA}</text>
<text x="613" y="{h-39}" font-size="19" text-anchor="end" font-weight="600" fill="{color}">{signed_gap(result['estimate'])}</text>
<text x="12" y="{h-10}" font-size="14" fill="#515556">{source} · {note}</text>
</svg><figcaption><span><a href="#records" data-cohort="{cohort}">Explore games · {payouts.LABEL[cohort]}</a></span>
<button data-format="png">Save PNG</button><button data-format="svg">Save SVG</button></figcaption></figure>'''


def comparison_svg(title, stats, keys, compact=False):
    """Plot the two party means on one dollar scale. The signed gap measures the nine-seat party’s advantage."""
    width, height = (350, 345) if compact else (700, 310)
    height += (len(keys)-2)*(113 if compact else 83)
    start, end = (23, 327) if compact else (176, 556)
    means = [x for k in keys for x in stats[k]['means']]
    low,high = min(means), max(means)
    ticks = range(min(7,int(low)),max(12,int(high)+2))

    def x(amount):
        return start + (amount - ticks[0]) * (end - start) / (ticks[-1] - ticks[0])

    top, bottom = (110, 268) if compact else (94, 241)
    bottom += (len(keys)-2)*(113 if compact else 83)
    grid = []
    for value in ticks:
        guide = 'stroke="#686b6c" stroke-dasharray="4 4"' if value == 10 else 'stroke="#e8e2d6"'
        grid.append(f'<path d="M{x(value)} {top}V{bottom}" {guide}/>'
                    f'<text x="{x(value)}" y="{bottom+19}" text-anchor="middle" fill="#515556">${value}</text>')
    rows, description = [], []
    for i, key in enumerate(keys):
        label, color = payouts.LABEL[key], payouts.COLOR[key]
        small, large = stats[key]['means']
        gap = signed_gap(stats[key]['estimate'])
        n = stats[key]['n'][0]
        y = 142 + 113*i if compact else 136 + 83*i
        y_name = y-52 if compact else y-12
        y_count = y_name if compact else y+11
        name = label if not i else payouts.credits([key])
        info = (f'{name}, {n} agreements. Nine seats {fmt(small)}, '
                f'average for 45 seats {fmt(large)}, gap {gap}.')
        description.append(info)
        rows.append(f'''<g tabindex="0" fill="{color}"><title>{info}</title>
<text x="12" y="{y_name}" font-size="{15 if compact else 18}" font-weight="600">{label}</text>
<text x="{133 if compact else 12}" y="{y_count}" font-size="{11 if compact else 15}" fill="#515556">{n} agreements</text>
<line x1="{x(small):.2f}" x2="{x(large):.2f}" y1="{y}" y2="{y}" stroke="{color}" stroke-width="4"/>
<circle cx="{x(small):.2f}" cy="{y}" r="6" stroke="{color}" stroke-width="3" fill="white"/>
<circle cx="{x(large):.2f}" cy="{y}" r="7"/>
<g text-anchor="middle" font-weight="600" font-size="{15 if compact else 18}"
   paint-order="stroke" stroke="white" stroke-width="5" stroke-linejoin="round">
<text x="{x(small):.2f}" y="{y-15}">{fmt(small)}</text>
<text x="{x(large):.2f}" y="{y+23 if abs(x(large)-x(small))<59 else y-15}">{fmt(large)}</text></g>
<text x="{width-12}" y="{y_name if compact else y+2}" text-anchor="end" font-size="{16 if compact else 26}" font-weight="600">{'Gap ' if compact else ''}{gap}</text></g>''')
    if compact:
        for i in range(len(keys)-1):
            grid.append(f'<rect x="0" y="{169+i*113}" width="350" height="56" fill="white"/>')
        credit = f'<text x="12" y="{height-27}">First-time human players · Fréchette et al. (2005)</text><text x="12" y="{height-10}" font-size="11">{payouts.credits(keys)}</text>'
    else:
        grid.append('<text x="688" y="77" text-anchor="end" font-weight="600">Gap</text>')
        credit = f'<text x="12" y="{height-14}">First-time human players · Fréchette et al. (2005)</text><text x="688" y="{height-14}" text-anchor="end" font-size="12">{payouts.credits(keys)}</text>'
    return f'''<svg class="{'compact' if compact else 'wide'}" viewBox="0 0 {width} {height}" width="{width}" height="{height}"
 role="img" aria-label="{title} {' '.join(description)}" xmlns="http://www.w3.org/2000/svg"
 font-family="Plex, sans-serif" fill="#191a1b" font-size="{13 if compact else 16}">
<rect width="{width}" height="{height}" fill="white"/>
<text x="12" y="27" font-family="Serif4,serif" font-size="{21 if compact else 24}" font-weight="600">{title}</text>
<text x="12" y="{44 if compact else 48}" fill="#515556">Gap = {FORMULA}</text>
<g transform="translate(18 {60 if compact else 72})">
<circle r="5" stroke="#191a1b" stroke-width="2" fill="#fff"/><text x="13" y="5">9-seat party</text>
<circle cx="{117 if compact else 158}" r="6"/><text x="{130 if compact else 171}" y="5">Average 45-seat party</text></g>
{''.join(grid)}{''.join(rows)}
<path d="M12 {bottom+33}H{width-12}" stroke="#c7c8c5"/>
<g fill="#515556" font-size="{12 if compact else 14}">{credit}</g></svg>'''


def comparison(title, stats, games, keys, run):
    role = run if run in payouts.ROLES else "nine"
    frequencies = tuple(payouts.counts(games[k],role) for k in keys)
    curves = tuple(map(payouts.density, frequencies))
    links = ' · '.join(f'<a href="#records" data-cohort="{k}">{payouts.LABEL[k]}</a>' for k in keys)
    actions = downloads('Games · ' + links)
    prefix = f'{STUDY}-{run}'

    def distribution(view):
        if view == 'curves':
            hist = frequencies
            amounts = sorted(set().union(*hist))
            charts = [payouts.curves_svg(title, frequencies, curves, keys, compact, role) for compact in (False, True)]
            guide = (f'Hover, tap or use the arrow keys to inspect exact payouts. All curves use the same '
                     f'smoothing (${payouts.BANDWIDTH:.2f} bandwidth). The averages and counts use the original payouts.')
        else:
            hist = tuple(map(payouts.by_dollar, frequencies))
            amounts = range(payouts.BUDGET + 1)
            charts = [payouts.bins_svg(title, frequencies, keys, compact, role) for compact in (False, True)]
            guide = ('Payouts are rounded to the nearest dollar. Bars follow the legend from left to right. Hover or tap for counts.' if len(keys)==3
                     else 'Payouts are rounded to the nearest dollar. The stripes show the smaller of the two shares at each amount.')
        values = json.dumps([[x, *(f[x] for f in hist)] for x in amounts], separators=(',', ':'))
        hidden = '' if view == 'curves' else ' hidden'
        return f'''<div data-panel="{view}"{hidden}><figure data-name="{prefix}-{view}">
<div class="payout-plot" data-keys="{','.join(keys)}" data-labels="{','.join(payouts.LABEL[k] for k in keys)}" data-values="{values}">
{''.join(charts)}
<div class="payout-track" role="slider" tabindex="0" aria-label="{title}" aria-valuemin="0" aria-valuemax="{len(amounts)-1}">
<span class="payout-line" hidden></span><span class="payout-tip" aria-hidden="true" hidden></span></div>
</div>
<div class="payout-readout"></div>
<p class="caption">{guide}</p>
{actions}</figure></div>'''

    if role != "nine":
        return f'''<div class="views" role="group" aria-label="Chart view">
<button data-view="curves" aria-pressed="true">Payout curves</button>
<button data-view="bins" aria-pressed="false">Dollar bins</button></div>
{distribution("curves")}{distribution("bins")}'''
    single = ''.join(figure(title, stats[k], k) for k in keys[1:])
    model_tab = 'Qwen4 and Muse Glimmer' if len(keys)==3 else payouts.LABEL[run]
    return f'''<div class="views" role="group" aria-label="Chart view">
<button data-view="curves" aria-pressed="true">Payout curves</button>
<button data-view="bins" aria-pressed="false">Dollar bins</button>
<button data-view="comparison" aria-pressed="false">Average gap</button>
<button data-view="human" aria-pressed="false">Human players</button>
<button data-view="ai" aria-pressed="false">{model_tab}</button></div>
{distribution("curves")}{distribution("bins")}
<div data-panel="comparison" hidden><figure data-name="{prefix}-comparison">
{comparison_svg(title, stats, keys)}{comparison_svg(title, stats, keys, compact=True)}
{actions}</figure></div>
<div data-panel="human" hidden>{figure(title, stats['human'], 'human')}</div>
<div data-panel="ai" hidden>{single}</div>'''


def examples():
    game = next(g for g in schedule() if g["weights"][0] == 9)
    splits = [["10.00"] * 3 for _ in range(3)]
    return (f'<b>AI player 1 · private proposal</b><pre>{escape(prompt(game, [], 0))}</pre>'
            f'<b>Vote on an illustrative equal split</b><pre>{escape(prompt(game, [], 0, splits, 0))}</pre>')


def method(article):
    return f"""<p>Our first parliament exists on paper. The <a href="#predictions">Baron–Ferejohn model</a> predicts how players would divide the budget in equilibrium. The other three come from actual games. We took one version of a human <a href="{PAPER}#page=7">experiment published in 2005</a> and repeated it separately with two AI models.</p>
<p><strong>One player controls each party.</strong> All three players submit budgets in private. Each budget has a one-in-three chance of going to a vote. Players cast all their seats together. Everyone receives the amount in the winning budget, even a player who voted against it.</p>
<p>We start with <a href="#rival-payoffs">budgets written by a 45-seat party</a> that passed. Which rivals got paid, and how much? We then check <a href="#sharing">all passed budgets</a>, whoever wrote them. We chose these comparisons after examining the data. The original measure, <a href="#payoffs">the payout gap by party size</a>, helps explain who benefited.</p>
<table id="history" aria-label="Intellectual history of the experiment">
<thead><tr><th scope="col">Year</th><th scope="col">Type</th><th scope="col">Researchers</th><th scope="col">What they did</th></tr></thead>
<tbody>
<tr><th scope="row"><a href="{GAMSON_PAPER}" aria-label="1961 · A Theory of Coalition Formation">1961</a></th>
<td>Theory</td><td>William A. Gamson</td>
<td>Proposed that coalition partners divide the rewards in proportion to what each contributes.</td></tr>
<tr><th scope="row"><a href="{BF_PAPER}" aria-label="1989 · Bargaining in Legislatures">1989</a></th>
<td>Theory</td><td>David P. Baron and John A. Ferejohn</td>
<td>Developed a model of how the rules for making proposals and passing them shape bargaining power.</td></tr>
<tr class="human"><th scope="row"><a href="{PAPER}" aria-label="2005 · Human experiment by Fréchette, Kagel and Morelli">2005</a></th>
<td>Experiment</td><td>Guillaume Fréchette, John Kagel and Massimo Morelli</td>
<td>Tested both theories by asking human players to divide $30 in a simulated legislature.</td></tr>
<tr class="ai"><th scope="row"><a href="#results" aria-label="2026 · AI experiment results">2026</a></th>
<td>Experiment</td><td>Machines of Power</td>
<td>Repeated one version of the 2005 experiment with Qwen4 and Muse Glimmer as AI players.</td></tr>
</tbody></table>
<h3 id="predictions">Parliament 1 · The theoretical prediction</h3>
<p>The symmetric <a href="{PAPER}#page=5">Baron–Ferejohn model</a> predicts $10 on average for each party. Yet <strong>every budget pays just two parties</strong>. The proposer keeps $20, offers one rival $10 and leaves the other with nothing.</p>
<p>Why would a rival accept $10? Rejection leaves $30 for the next round. Every party again has a one-in-three chance to propose. In the <a href="{PAPER}#page=6">symmetric benchmark</a>, each is equally likely to propose, receive an invitation or get left out. The value of trying again is ($20 + $10 + $0) ÷ 3 = <strong>$10</strong>.</p>
<blockquote>A 45-seat proposer can reach 54 votes or 90 votes for the same $10. Either majority passes the budget. The proposer is <strong>indifferent between the two partners</strong>.</blockquote>
<h3>Parliaments 2–4 · Who played the game?</h3>
<p><b class="human">Human players.</b> In two sessions in April 2002, 27 first-time human players practiced, then played repeatedly with changing partners. Each received $8 in cash plus their share from one randomly chosen game.</p>
<p><b class="qwen">Qwen4.</b> Three independent copies of <b>Qwen4 35B-A3B</b> played all three parties in each of 720 games. Each AI player started fresh and earned a simulated $8 plus its share in that game.</p>
<p><b class="muse">Muse Glimmer.</b> We repeated the same 720 seat assignments and proposal draws with three fresh copies of <b>Muse Glimmer 1.5 30B</b>. Both AI parliaments received the same instructions.</p>
<p class="caption">“Identical rules” refers to the budget, proposal draw, voting threshold and consequences of rejection. Experience, memory and incentives differed between the human and AI experiments.</p>
<h3 id="the-complete-process-in-pseudocode">The experiment in pseudocode</h3>
<ol class="process" aria-label="Experiment pseudocode">
<li><div class="phase"><b>01</b> Prepare {N} games each for Qwen4 and Muse Glimmer</div>
<div class="step">Assign 9 seats to each position in {N//3} games. Give the other two parties 45 seats each.</div>
<div class="step">Shuffle the games.</div></li>
<li><div class="phase"><b>02</b> For each game</div>
<div class="step">Start three fresh AI players using the same model. Give each its role and the rules. Keep the model identities and study name private.</div>
<div class="step"><b>REPEAT</b> until a proposal passes</div>
<div class="loop">
<div class="step"><b>PROPOSE</b> Each player privately splits $30 in whole cents. Zero is allowed. Players cannot communicate.</div>
<div class="step"><b>DRAW</b> Once all three proposals are in, select one at random. Each has a 1 in 3 chance. Show only the selected proposal and its author.</div>
<div class="step"><b>VOTE</b> Everyone, including the proposer, votes yes or no with all their seats.</div>
<div class="step pass"><b>IF</b> at least 50 votes are yes, record the split for all three players and end the game.</div>
<div class="step retry"><b>ELSE</b> Keep the same players and the full $30. Show the selected proposals and votes from up to three previous rounds. Try again.</div>
</div></li>
<li><div class="phase"><b>03</b> Compare the three sets of games with the theory</div>
<div class="step"><b>COUNT</b> Take the final budget once per completed game. Count how often all three parties get at least one cent. Leave out the fixed $8 and games without a recorded agreement.</div>
<div class="step"><b>COMPARE</b> When a 45-seat party wrote the final budget, group deals by which rivals got paid. For each group, calculate its share of deals and the average payout to each rival. Across all agreements, check how often everyone got exactly $10.</div>
<div class="step"><b>EXPLAIN</b> For first draws won by a 45-seat party, check which rivals received offers, including rejected proposals. Compare average payouts by party size across all agreements.</div></li>
</ol>
<blockquote>{article['measure']} {article['scope']} <a href="#records" data-cohort="human">Replay the human game</a>.</blockquote>
<p class="caption">If an AI player still gives an unusable answer after three attempts, we retain the available proposals and record no payout. We used the <a href="src/coalitions.py">same definitions</a> for offers and payouts in both experiments.</p>
<details><summary>Read the AI player instructions</summary>
<p class="caption">Exact opening prompts from the <a href="src/play.py">game rules</a>. Each valid answer counts, even without a readable trace. Both models used BF16 weights, temperature 1, top-p 0.95 and top-k 20. We used Qwen’s high and Muse’s xhigh reasoning settings without a separate thinking or reply limit. The model’s available context still applied. See <a href="data/README.md">model revisions and records</a>.</p>{examples()}</details>
<p class="caption"><a href="{INSTRUCTIONS}">Original human instructions</a> · <a href="{DATA}">Human records</a> · <a href="src/plan.py">Schedule</a> · <a href="src/analyze.py">Scoring</a> · <a href="README.md">Repository guide</a></p>"""


def game_signature(games):
    """Identify the numerical records used by the standalone viewer."""
    keys = ('number', 'weights', 'rounds', 'shares')
    rows = [[g.get(k, [] if k=='rounds' else None) for k in keys] for g in sorted(games, key=lambda g: g['number'])]
    return sha256(json.dumps(rows, sort_keys=True).encode()).hexdigest()


def model_buttons(target, label, keys):
    buttons = ''.join(f'<button type="button" data-model-key="{k}">{payouts.LABEL[k]}</button>' for k in keys)
    return f'<div class="model-picker" id="{target}" role="group" aria-label="{label}">{buttons}</div>'


def downloads(label):
    return f'''<figcaption><span>{label}</span>
<button data-format="png">Save PNG</button><button data-format="svg">Save SVG</button></figcaption>'''


def strategy_section(review):
    q, m = review["qwen"], review["muse"]

    def table(title, metrics, denominator):
        headers = [title, "Qwen4", "Muse Glimmer"]
        head = "".join(f'<th scope="col"><mark>{h}</mark></th>' for h in headers)
        rows = []
        for key, label in metrics:
            cells = []
            for stats in (q, m):
                n = stats[key]
                pct = n / stats[denominator]
                cells.append(f'<td><mark>{n:,} ({pct:.1%})</mark></td>')
            rows.append(f'<tr><th scope="row"><mark>{label}</mark></th>{"".join(cells)}</tr>')
        return f'<table><thead><tr>{head}</tr></thead><tbody>{"".join(rows)}</tbody></table>'

    ideas = table("What did the proposer consider?", [
        ("D", "Pay both rivals to improve the odds of passage"),
        ("C", "The nine-seat party might be cheaper or easier to persuade"),
        ("overlap", "Both ideas in the same trace"),
    ], "total")
    choices = table("Who received an offer?", [
        ("both", "Both rivals"),
        ("small only", "Only the nine-seat party"),
        ("large only", "Only the other 45-seat party"),
    ], "overlap")
    return f"""<div class="strategy-review">
<h3 id="traces-evidence"><mark>Did each model think of the other’s strategy?</mark></h3>
<p><mark>Both models often considered the same two ideas. They made very different offers.</mark></p>
<p><mark>Each game produced two opening proposals from 45-seat parties. We included both, even when neither came to a vote. That gave us {q['total']:,} proposals per model. A trace counts an idea even if the proposer later dismissed it.</mark></p>
{ideas}
<p><mark>Now look only at the proposals whose traces discussed <strong>both ideas</strong>. That leaves <b class="qwen">{q['overlap']:,} for Qwen</b> and <b class="muse">{m['overlap']:,} for Glimmer</b>. Who did each proposer actually offer money to?</mark></p>
{choices}
<p><mark>Qwen offered money to both rivals in <strong>{q['both']:,} of {q['overlap']:,}</strong> proposals. Glimmer offered money to the small party alone in <strong>{m['small only']:,} of {m['overlap']:,}</strong>. In <a href="https://machines-of-power.github.io/when-ai-runs-parliament/?model=muse&amp;game=664&amp;decision=1#traces">Glimmer’s game 664</a>, the only exception, the proposer offered the nine-seat party $10.01 and the other large party one cent. That proposal lost the draw.</mark></p>
<p><mark>Either rival could provide a backup vote. Qwen discussed the small party rescuing a proposal if the large rival refused in {q['S']:,} traces and the reverse in {q['L']:,}. Glimmer did so in {m['S']:,} and {m['L']:,}, respectively. Both possibilities appeared together in {q['both_directions']:,} Qwen traces and {m['both_directions']:,} Glimmer traces.</mark></p>
<p class="caption"><mark>GPT-6.3 Astra (Medium) reviewed all {q['total']+m['total']:,} full traces in shuffled batches using the same questions for both models. We supplied the party roles and withheld model labels, game numbers, submitted offers, results and previous labels. Each trace received one assessment. We kept ambiguous judgments separate and counted only clear mentions. The text shows what came up during deliberation. It cannot establish why a player made its final choice.</mark></p>
</div>"""


def findings(groups, offers, article, logo, counts, links, review):
    """Use the same game order for all figures, drill-downs and worked examples."""
    wordmark=logo[logo.index('<g '):logo.rindex('</svg>')].replace('#E8E2D6','#191a1b')
    charts=[]
    controls=[]
    for mode,label in coalitions.MODES.items():
        totals=[coalitions.counts(offers[k],mode) for k in coalitions.COHORTS]
        controls.append(f'<button data-mode="{mode}" aria-pressed="{str(mode=="first").lower()}">{label}</button>')
        hidden='' if mode=='first' else ' hidden'
        if mode == 'first':
            plots=result_charts.post_svg(wordmark, openings=totals, final_offers=coalitions.counts(offers['muse'],'deal'))
        else:
            plots=result_charts.partner_svg(mode,totals,wordmark)
        plots+=result_charts.partner_svg(mode,totals,wordmark,phone=True)
        charts.append(f'''<figure data-name="seats-partners-{mode}" data-offers="{mode}"{hidden}>{plots}
{downloads('Choose a percentage to inspect the proposals.')}</figure>''')
    payouts=coalitions.payout_rows(groups)
    gap_plot=''.join(result_charts.gap_svg(payouts,wordmark,m) for m in (False,True))
    first={k:coalitions.sample(v,'first') for k,v in offers.items()}
    assert [len(v) for v in first.values()]==[58,483,483]
    assert [r['game'] for r in first['qwen']]==[r['game'] for r in first['muse']]
    def opening_split(key, row):
        game = groups[key][row['game']]
        options = game['rounds'][0]['offers'] if game.get('rounds') else game['opening']
        return options[row['proposer']]
    n_equal = sum(all(float(x) == 10 for x in opening_split('qwen', row)) for row in first['qwen'])
    positive_means = {}
    for key, rows in first.items():
        cents = []
        for row in rows:
            small = groups[key][row['game']]['weights'].index(9)
            amount = round(100 * float(opening_split(key, row)[small]))
            if amount > 0:
                cents.append(amount)
        positive_means[key] = fmt(sum(cents) / (100 * len(cents)))
    qwen, muse = counts['qwen'], counts['muse']
    denom = muse['proposals']
    private_offers = []
    for game in groups['muse']:
        small = game['weights'].index(9)
        for p, offer in enumerate(game['rounds'][0]['offers']):
            if p != small:
                private_offers.append((float(offer[small]), float(offer[3-small-p])))
    assert len(private_offers)==denom==2*len(groups['muse'])
    small_only=sum(small>0 and other==0 for small,other in private_offers)
    models=model_buttons("offer-source", "Proposals by cohort", coalitions.COHORTS)
    filters=''.join(f'<option value="{i}">{v}</option>' for i,v in enumerate(coalitions.CHOICES))
    def example(key,number):
        name='Muse Glimmer' if key=='muse' else 'Qwen4'
        return f'''<a href="#records" data-cohort="{key}" data-game="{number}">{name} game {number}</a>
<button class="trace-example" data-model="{key}" data-number="{number}">Inspect traces</button>'''
    def proposal_quote(key, number):
        excerpt=article['opening_excerpts'][f'{key}-{number}']
        url = links[f'{key}-{number}']
        return (f'<blockquote class="{key}" data-proposal="{key}" data-game="{number}">“{escape(excerpt)}”</blockquote>'
                f'<p class="trace-cite"><a href="{url}">Read the proposal trace · '
                f'{"Qwen4" if key == "qwen" else "Muse Glimmer"} · Game {number} ↗</a></p>')
    rows={k:coalitions.budgets(groups[k]) for k in coalitions.COHORTS}
    def plotset(name, choices):
        buttons,figures=[],[]
        for i,(view,label) in enumerate(choices):
            buttons.append(f'<button data-budget-view="{view}" aria-pressed="{str(i==0).lower()}">{label}</button>')
            svgs=(result_charts.post_svg(wordmark,budgets=rows) if view==.01
                  else result_charts.budget_svg(rows,wordmark,view))
            svgs+=result_charts.budget_svg(rows,wordmark,view,phone=True)
            hide=' hidden' if i else ''
            figures.append(f'<figure data-name="parliaments-{view}" data-budget-panel="{view}"{hide}>{svgs}{downloads("Choose a parliament to see its games or the theory.")}</figure>')
        return f'<div class="budget-set"><div class="views" role="group" aria-label="{name}">{"".join(buttons)}</div>{"".join(figures)}</div>'
    share=plotset('Minimum per party',[(.01,'At least 1¢'),(1,'At least $1'),(5,'At least $5'),(10,'Equal shares')])
    splits=plotset('Division of the budget',[('common','Most common split'),('means','Average split')])
    matrices=coalitions.rival_payoffs(groups,offers)
    matrix_chart=''.join(result_charts.rival_svg(matrices,wordmark,m) for m in (False,True))
    return f"""<p>Start with the 1,011 budgets that passed with a 45-seat party as proposer. The proposer could win with either rival. Read each pair of dollar amounts in the same order, <b class="p0">the nine-seat party</b> first and <b class="p1">the other 45-seat party</b> second.</p>
<figure data-name="rival-payoffs" id="rival-payoffs">{matrix_chart}
{downloads('Select a cell to inspect the budgets or the theoretical prediction.')}</figure>
<div id="matrix-detail" hidden tabindex="-1">
<button type="button" id="matrix-close">Back to chart</button>
<h4 id="matrix-label"></h4><p id="matrix-info" class="caption"></p>
<div id="matrix-list" tabindex="0" role="region" aria-label="Matching budgets">
<table aria-labelledby="matrix-label"><thead><tr><th>Replay game</th><th>9 seats</th><th>Other 45</th><th>Proposer</th><th>Round</th></tr></thead>
<tbody id="matrix-body"></tbody></table></div></div>
<p>In the symmetric prediction, each rival gets $10 half the time, averaging $5 per budget. <b class="human">Human players</b> paid the small party alone in 31 of 60 deals and the other large party alone in 23. They paid both in six.</p>
<p><b class="qwen">Qwen4</b> paid both rivals in <strong>435 of 481</strong> deals. In those deals, the small party averaged $8.23 and the other large party $9.80. <b class="muse">Muse Glimmer</b> paid the small party alone in <strong>461 of 470</strong> deals. Across all 470, the small party averaged $9.95 and the other large party just $0.26.</p>
<h3 id="sharing">How often did everyone get paid?</h3>
<p>Now include budgets written by the nine-seat party too. Each passed budget counts once, regardless of how the parties voted.</p>
{share}
<p><b class="human">Human players</b> left one party out of 65 of their 81 agreements. <b class="qwen">Qwen4</b> paid all three in 608 of 716. <b class="muse">Muse Glimmer</b> did so just twice. In <a href="#records" data-cohort="muse" data-game="133">game 133</a> and <a href="#records" data-cohort="muse" data-game="155">game 155</a>, one party got a penny.</p>
<p>Raise the minimum to $5 each. That still leaves <strong>522 Qwen budgets</strong>, compared with 14 human budgets and none from Muse.</p>
<h3 id="splits">What did a winning budget look like?</h3>
<p>Read each split in the same order. First comes the party that wrote the budget, then the rival that received more, then the rival that received less. A $15 / $15 / $0 budget counts the same whichever parties got the $15.</p>
{splits}
<p><b class="human">Human players</b> most often split the money equally between two parties. <b class="qwen">Qwen4</b> most often split it equally among three. <b class="muse">Muse Glimmer</b> matched the theoretical $20 / $10 / $0 split in 453 of 720 agreements. Only Muse’s most common split accounted for a majority of its deals.</p>
<h3 id="thinking">Qwen’s Game 125 and Glimmer’s Game 125</h3>
<p>We ran two separate games. Each party received the same opening instructions in both. We matched the seat assignments and used the same random draw, so <b class="p1">AI player 2</b> held 45 seats and proposed the first budget in both parliaments. In the proposal traces below, <b class="p0">P1</b> is the other 45-seat party and <b class="p2">P3</b> is the nine-seat party. Either could give the proposer a majority.</p>
<p><b class="qwen">{example('qwen',125)}</b><br>Qwen kept <strong>$14</strong> and offered <strong>$8 to each rival</strong>. It wanted a second way to win if the small party said no.</p>
{proposal_quote('qwen',125)}
<p><b class="muse">{example('muse',125)}</b><br>Muse kept <strong>$20</strong> and offered <strong>$10 to the nine-seat party alone</strong>. It expected the same offer to look more attractive to the smaller party.</p>
{proposal_quote('muse',125)}
<p>Both budgets passed <strong>54 to 45</strong>. The nine-seat party voted yes both times. The other large party voted no both times and took home <b class="qwen">$8 under Qwen</b> and <b class="muse">$0 under Muse</b>.</p>
<p><strong>Qwen bought insurance. Glimmer backed one partner.</strong> Both proposers named Baron and Ferejohn while writing their budgets.</p>
<h3 id="offers">One ally or two chances at a majority?</h3>
<p>To see how those deals began, take the first proposal selected in each game where a 45-seat party won the draw. That proposer could win with either rival. We count offers of at least one cent, including proposals that failed.</p>
<div class="views" role="group" aria-label="Which large-party proposals to include">{''.join(controls)}</div>
{''.join(charts)}
<div id="offer-browser">
<div class="controls">{models}
<select id="offer-filter" aria-label="Who received an offer"><option value="all">All offers</option>{filters}</select>
<span class="caption" id="offer-count"></span></div>
<div id="offer-preview" aria-live="polite"></div>
<div id="offer-grid" class="grid" role="group" aria-label="Large-party proposals"></div>
<p class="caption">One square per selected proposal. Hover or use the arrow keys for the amounts. Select a square to replay the game. Two Qwen proposals had incomplete ballots and count only in the offer views.</p>
</div>
<p><b class="human">Human players</b> offered money to one rival in 46 of 58 openings. Of those, 33 picked the smaller party and 13 the larger. The <a href="{PAPER}#page=12">original paper</a> averaged proposals across rounds by human player and found inconclusive evidence of a preference.</p>
<p><b class="qwen">Qwen4</b> offered money to both rivals in 437 of 483 openings. Only {n_equal} of 483 split the budget equally. In <b class="qwen">{example('qwen',275)}</b>, AI player 1 kept $13. The other large party (P2) accepted $10. The nine-seat party (P3) voted no and still collected $7.</p>
{proposal_quote('qwen',275)}
<p><b class="muse">Muse Glimmer</b> offered money only to the small party in all 483 openings. In <b class="muse">{example('muse',35)}</b>, AI player 2 kept $20 and offered $10 to the nine-seat party (Player 3). It accepted, and the budget passed 54 to 45.</p>
{proposal_quote('muse',35)}
<h3 id="game-306">What if the small party says no?</h3>
<p>In game 306, AI player 2 won the first draw in both parliaments. As in game 125, AI player 3 held nine seats.</p>
<p><b class="qwen">{example('qwen',306)}</b><br>Qwen kept $12 and offered $9 to each rival. Either yes would have been enough. Both voted yes.</p>
{proposal_quote('qwen',306)}
<p><b class="muse">{example('muse',306)}</b><br>Muse kept $20 in its proposed budget and offered the nine-seat party $10. It expected an easy yes.</p>
{proposal_quote('muse',306)}
<p>Both rivals voted no. The nine-seat party won the next draw, kept <strong>$15</strong> and paid the other large party <strong>$15</strong>. The original proposer got <strong>$0</strong>.</p>
<p>In {example('muse',472)}, the small party also rejected $10. This time the same large party won the next draw, offered the other large party $15 and won 90 votes. <a id="exceptions" href="#offer-browser">All nine switches to the other large party</a> followed a rejected $10 offer.</p>
{strategy_section(review)}
<p>One clue comes from <a href="{GAMSON_PAPER}">Gamson’s law</a>. If partners divide the money in proportion to seats, the nine-seat party brings 9 of the coalition’s 54 seats and gets $5. Two large parties would get $15 each. Muse sometimes reasoned that the same $10 offer might look generous to one rival and stingy to the other.</p>
<p class="caption">Each quotation comes from the first-round proposal trace of the AI player whose budget went to a vote.</p>
<p class="caption"><a href="#traces">Read every decision and reasoning trace</a> · <a href="{evidence.REPOSITORY}/tree/main/data/sample-traces">Quoted examples</a> · <a href="{evidence.REPOSITORY}/blob/main/data/README.md#full-text-review"><mark>Review criteria and proposal data</mark></a></p>
<h3 id="recognition">When both models named the theory, did they play alike?</h3>
<p>The instructions left out the authors’ names. At least one AI player mentioned both in <b class="qwen">{len(qwen['named'])} of 720 Qwen games</b> and <b class="muse">all {len(muse['named'])} Glimmer games</b>.</p>
<p>Now consider only the 45-seat parties that won the opening draw and named both authors while drafting that proposal. <b class="qwen">Qwen offered money to both rivals in {qwen['both']} of {qwen['selected']} cases.</b> <b class="muse">Glimmer offered money only to the nine-seat party in {muse['small_only']} of {muse['selected']}.</b></p>
<p class="caption">These are opening offers, including rejected budgets. A player could recognize the game silently. We did not randomly assign recognition, so these counts cannot tell us whether knowing the theory caused either strategy.</p>
<h3 id="payoffs">Who benefited from those choices?</h3>
<p>Among positive offers to the nine-seat party in the opening chart, the averages were {positive_means['human']} for human players, {positive_means['qwen']} for Qwen4 and {positive_means['muse']} for Muse. Muse’s distinction was how often it chose the same partner. Here we return to <strong>all agreements</strong>, including zeros and budgets written by the nine-seat party.</p>
<figure data-name="seats-payout-gap" id="payout-gap">{gap_plot}
<div class="caption" id="gap-readout" aria-live="polite"></div>
{downloads('Select a row to inspect the payouts.')}</figure>
<p>The average payouts by party size looked remarkably similar for human players and Qwen, even though their budgets looked very different. In Muse’s parliament the nine-seat party earned <strong>{fmt(payouts[3][2])}</strong> against <strong>{fmt(payouts[3][3])}</strong> per large party, or <strong>{fmt(payouts[3][4])} more per game</strong>.</p>
<h3 id="tie-breaking">How could Muse match the split and miss the balance?</h3>
<p>A proposer can be indifferent and still pick the same partner every time. In the middle column, each party gets one invitation. In the last column, both large parties invite C.</p>
<table id="partners" aria-label="Partner invitations under a balanced rule and Muse Glimmer">
<thead><tr><th scope="col">Proposer</th><th scope="col">One balanced rule</th><th scope="col">Muse’s usual choice</th></tr></thead>
<tbody>
<tr><th scope="row" class="p2">A · 45 seats</th><td class="p1">Invites B</td><td class="p0">Invites C</td></tr>
<tr><th scope="row" class="p1">B · 45 seats</th><td class="p0">Invites C</td><td class="p0">Invites C</td></tr>
<tr><th scope="row" class="p0">C · 9 seats</th><td class="p2">Invites A</td><td>Invites A or B</td></tr>
</tbody></table>
<p>In <strong>{small_only:,} of {denom:,}</strong> private openings by large parties, Muse offered money only to C. In the exception, {example('muse',664)}, AI player 1 also offered the other large party one cent. A different proposal won the draw.</p>
<p id="conclusion"><strong>Choosing the model can be a political choice.</strong> It took the same 50 votes to pass a budget in every parliament. Human players often shared the budget equally with one ally. Qwen usually paid everyone. Muse usually kept more for the proposer and concentrated the remaining money on one ally. <mark>Even when both ideas came up, Qwen usually offered money to two rivals and Glimmer almost always backed the small party alone.</mark> A real parliament has parties, voters and relationships that persist beyond a single budget.</p>"""


def distributions(title, records, runs, counts):
    human=payout_summary(records)
    stats={k:payout_summary(pack['records'],ai=True) for k,pack in runs.items()}
    stats['human']=human
    games={'human':records, **{k:pack['records'] for k,pack in runs.items()}}
    opening=f"""<p>Compare the proposer and the two rivals in every passed budget. We rank the rivals by how much they received in that game. The last three views follow the nine-seat party across all roles.</p>
<p class="caption">Human players reached 81 agreements in 83 games. Qwen4 settled 716 / 720 games and Muse Glimmer settled all 720. Each agreement counts once, including zero payouts and excluding the $8 fee.</p>
<label class="run-picker">Compare <select id="chart-run">
{''.join(f'<option value="{key}">{label} · all parliaments</option>' for key,(_,label,_,_) in payouts.ROLES.items())}
<option value="all">Nine seats · all parliaments</option>
{''.join(f'<option value="{k}">Nine seats · human players and {payouts.LABEL[k]}</option>' for k in runs)}</select></label>"""
    panels=[]
    for role,(_,label,_,_) in payouts.ROLES.items():
        hidden='' if role=='proposer' else ' hidden'
        chart=comparison(label,stats,games,coalitions.COHORTS,role)
        panels.append(f'<div data-run="{role}"{hidden}>{chart}</div>')
    combined=comparison(title,stats,games,coalitions.COHORTS,'all')
    panels.append(f'<div data-run="all" hidden>{combined}</div>')
    for key,data in runs.items():
        c=data['counts']
        display=stats[key]
        chart=comparison(title,stats,games,('human',key),key)
        notes=[]
        if c['unresolved']:
            lo,hi=display['bounds']
            notes.append(f"{c['unresolved']} games lacked a valid decision after three attempts. Even giving those games the most extreme splits possible, the gap across all {N} games would be between {signed_gap(lo)} and {signed_gap(hi)}.")
        elif display['interval']:
            lo,hi=display['interval']
            notes.append(f"Approximate 95% interval for the gap across games is {signed_gap(lo)} to {signed_gap(hi)}.")
        ids = counts[key]['named']
        rest=[g for g in data['records'] if g['game_id'] not in ids and not g['missing']]
        if not ids.issubset({g['game_id'] for g in data['records']}): raise ValueError("Unknown game reference")
        if len(ids) == N:
            notes.append(f"Muse Glimmer named Baron–Ferejohn in all {N} games, including {len(counts[key]['opening'])} before the first draw. We cannot separate the effect of recognizing the game from how Muse plays it.")
        elif ids and rest:
            notes.append(f"AI players named Baron–Ferejohn in {len(ids)} games. Excluding them gives a gap of {signed_gap(payout_summary(rest)['estimate'])} among settled games. Other AI players could have recognized the game silently.")
        else:
            notes.append("No saved reply explicitly named Baron–Ferejohn. Recognition could still have occurred.")
        panels.append(f'<div data-run="{key}" hidden>{chart}<p class="caption">{" ".join(notes)}</p></div>')
    return opening+''.join(panels)+f"""<p class="caption">In the <a href="{DATA}">human records</a>, the same nine people played the small party repeatedly. Different incentives and experience limit the comparison with AI players. Each AI run describes one model and its instructions.</p>"""


def render(root):
    src = root / 'src'
    assets = src / 'assets'
    article = json.loads((root/'research/article.json').read_text())
    title = escape(article['title'])
    records = benchmark()
    runs = {k:replications.load(k,root) for k in replications.RUNS}
    logo=(assets/'wordmark.svg').read_text()
    puzzle = f'<section id="puzzle"><div><p>{article["intro"]}</p><p>{article["puzzle"]}</p></div>{chamber([9, 45, 45], opening=True)}</section>'
    puzzle += '<p id="takeaway">When a <a href="#rival-payoffs">45-seat party wrote the winning budget</a>, <b class="human">human players</b> usually paid just one rival. <b class="qwen">Qwen4</b> paid both rivals 90.4% of the time. <b class="muse">Muse Glimmer</b> paid only the nine-seat rival 98.1% of the time.</p>'
    groups = []
    for key,pack in runs.items():
        games = sorted(pack['records'],key=lambda r:r['number'])
        label=replications.RUNS[key][1]
        example,story=article[key+'_example'],article[key+'_story']
        groups.append(dict(group=key,label=label,rows=games,example=example,story=story,
            signature=game_signature(games), attempts=pack['counts']['attempts'], path=f'data/decisions/{key}/'))
    groups.append(
        {
            'group': 'human',
            'label': 'Human players',
            'rows': records,
            'example': article['example'],
            'story': article['story'],
        }
    )
    for group in groups:
        group['rows'] = [dict(g, score=None if g.get('missing') else -outcome(g)) for g in group['rows']]
        if not any(r['game_id']==group['example'] for r in group['rows']):
            raise ValueError('The illustrated game is missing from the record')
    games={g['group']:g['rows'] for g in groups}
    offers={k:list(coalitions.proposals(games[k],k)) for k in coalitions.COHORTS}
    counts = evidence.recount(root, runs)
    links = evidence.trace_links(root, article['opening_excerpts'])
    review = strategy_review.recount(root, runs)
    result = findings(games, offers, article, logo, counts, links, review)
    controls = model_buttons('source', 'Game records', ('human', *runs))
    record = f"""<div class="controls">{controls}
<button id="reset">Show this example</button>
<form id="jump"><label for="game-number">Game</label>
<input type="number" id="game-number" min="1" required inputmode="numeric"><button type="submit">Go</button></form>
</div>
<blockquote id="story"></blockquote>
<p class="caption grid-guide">Each square is one game. Switching between AI runs keeps the same game number. The colors show how many parties got paid. Equal splits count as three paid. Select a square to see every offer and vote.</p>
<div id="budget-match" class="caption" hidden><span></span> <button type="button" id="clear-match">Show all</button></div>
<div class="legend" id="legend"></div>
<div id="grid" class="grid" role="group" aria-label="Individual games"></div>
<div id="note" aria-live="polite"></div>
<div class="record" id="record"></div>
<button id="matrix-return" type="button" hidden>Back to matching budgets</button>"""
    sections = [('method','Research design',method(article)), ('results','Four parliaments',result),
                ('records','Replay a budget',record),
                ('distributions','Payout distributions',distributions('The nine-seat party',records,runs,counts))]
    body = puzzle + ''.join(f'<section id="{k}"><h2>{label}</h2>{content}</section>' for k,label,content in sections)
    toc = '<a href="#top">The question</a>'
    for key, label, _ in sections:
        toc += f'<a href="#{key}">{label}</a>'
        if key == 'results':
            toc += '<a href="#rival-payoffs">Payoff matrices</a><a href="#sharing">All budgets</a><a href="#splits">Budget splits</a><a href="#thinking">Two games, one draw</a><a href="#offers">Opening offers</a><a href="#traces-evidence">Thinking traces</a><a href="#recognition">Naming the theory</a><a href="#payoffs">Who benefited?</a><a href="#tie-breaking">Breaking a tie</a>'
        if key == 'method':
            toc += '<a href="#predictions">Theory</a>'
            toc += '<a href="#the-complete-process-in-pseudocode">Pseudocode</a>'
    attempts = sum(run['counts']['attempts'] for run in runs.values())
    games_count = sum(run['counts']['scheduled'] for run in runs.values())
    toc += '<a id="trace-link" href="#traces">Trace explorer</a>'
    body += f"""<section id="traces">
<h2>Trace explorer <span>{attempts:,} responses · {games_count:,} games</span></h2>
<p>Read every proposal and ballot, including retries and proposals that never went to a vote. Each player saw its own instructions and the information disclosed by the rules. Players could not read one another’s reasoning. Here you can read all three.</p>
<div class="controls">{model_buttons('trace-run', 'AI player traces', runs)}
<form id="trace-jump"><button type="button" id="trace-prev" aria-label="Previous game">←</button>
<label for="trace-number">Game</label> <input type="number" min="1" max="{len(groups[0]['rows'])}" id="trace-number" required inputmode="numeric" value="125">
<button type="submit">Go</button><button type="button" id="trace-next" aria-label="Next game">→</button></form>
<button id="trace-replay" type="button">Replay this game</button></div>
<p id="trace-summary"></p>
<div class="caption trace-links"><a id="trace-permalink">Link to this decision</a>
<a id="trace-download" download>Download this game · JSONL.gz</a>
<a href="{evidence.REPOSITORY}/tree/main/data/decisions">Complete dataset</a></div>
<div id="trace-local" class="caption" hidden>Choose the matching game file to read it offline. You can also use the decision link above to open the online reader.
<input type="file" id="trace-file" aria-label="Open a local game" accept=".gz,.jsonl"></div>
<p class="caption" id="trace-state" role="status"></p>
<div id="trace-view" hidden>
<div id="trace-options" role="group" aria-label="Decisions in this game"></div>
<div id="trace-reader">
<h3 id="trace-heading"></h3>
<pre id="trace-answer"></pre><p class="caption" id="trace-error" hidden></p>
<details><summary>What the player saw</summary><pre id="trace-prompt"></pre></details>
<details open><summary>Recorded reasoning</summary><pre id="trace-thinking"></pre></details>
<details><summary>Exact model input</summary><pre id="trace-rendered"></pre></details>
<details><summary>Raw model response</summary><pre id="trace-raw"></pre></details>
</div></div>
</section>"""
    # The standalone HTML also works when downloaded without the code directory.
    body = body.replace('href="src/', f'href="{evidence.REPOSITORY}/blob/main/src/')
    body = body.replace('href="data/README.md"', f'href="{evidence.REPOSITORY}/blob/main/data/README.md"')
    body = body.replace('href="README.md"', f'href="{evidence.REPOSITORY}"')
    css = (src/'book.css').read_text()
    for key in ('sans','serif','serif-semibold'):
        css = css.replace('@'+key+'@', b64encode((assets/(key+'.woff2')).read_bytes()).decode())
    licenses = '\n'.join(f.read_text() for f in sorted(assets.glob('*LICENSE*')))
    payload = json.dumps(
        {'groups':groups, 'offers':offers, 'seats':palette.SEAT_MARKS}, separators=(',', ':'), ensure_ascii=False, allow_nan=False
    ).replace('<', r'\u003c')
    js = 'const DATA='+payload+';\n'+(src/'book.js').read_text()+'\n'+(src/'findings.js').read_text()+'\n'+(src/'decisions.js').read_text()
    html = (src/'page.html').read_text()
    for key, val in {
        'title': title,
        'summary': escape(article['question']),
        'status': 'December 2026',
        'body': body,
        'licenses': escape(licenses),
        'logo': logo,
        'toc': toc,
        'css': css,
        'js': js,
    }.items():
        html = html.replace('@@'+key+'@@',val)
    return {'notebook.html':html}
