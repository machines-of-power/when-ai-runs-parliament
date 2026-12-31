"""The published figures and interactive records must agree with the saved decisions."""
import json
import re
import unittest
from collections import Counter
from pathlib import Path
from xml.etree import ElementTree

from src import analyze, book, payouts, replications, coalitions, palette

ROOT = Path(__file__).resolve().parents[1]


class Notebook(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.html = book.render(ROOT)['notebook.html']
        data, _ = json.JSONDecoder().raw_decode(cls.html.split('const DATA=', 1)[1])
        cls.groups = {g['group']: g for g in data['groups']}
        cls.offers = data['offers']
        cls.lottery = [coalitions.random_partner(g) for g in cls.groups['muse']['rows']]

    def test_figure_keys(self):
        # The same three line styles distinguish the curves in grayscale.
        self.assertEqual(len(set(palette.CURVES.values())), 3)
        for dash in palette.CURVES.values():
            self.assertIn(f'stroke-dasharray="{dash}"', self.html)
        for group, split in [('qwen', 2), ('muse', 0)]:
            key = f'data-rival="{group}" data-split="{split}" data-inverse="1"'
            self.assertEqual(self.html.count(key), 2)  # desktop and phone
            for block in self.html.split(key)[1:]:
                cell = block.split('</g>', 1)[0]
                self.assertNotIn(f'fill="{palette.UMBER}"', cell)
                self.assertIn(f'fill="{palette.WHITE}"', cell)
        seats = json.dumps(palette.SEAT_MARKS, separators=(',', ':'))
        self.assertIn(f'"seats":{seats}', self.html)

    def test_downloadable_split_chart_includes_zero_and_matches_approved_proposals(self):
        svg = ElementTree.parse(ROOT / "figures/split-30-all.svg")
        labels = [node.get("aria-label") for node in svg.findall(".//*[@aria-label]")]
        for cohort, name in zip(coalitions.COHORTS, coalitions.NAMES):
            groups = [[], [], []]
            for g in self.groups[cohort]["rows"]:
                if g["missing"]:
                    continue
                p = g["rounds"][-1]["drawn"]
                if g["weights"][p] != 45:
                    continue
                s = g["weights"].index(9)
                amounts = [float(g["shares"][i]) for i in (p, s, 3-p-s)]
                choice = {(True, False): 0, (False, True): 1, (True, True): 2}
                groups[choice[amounts[1] > 0, amounts[2] > 0]].append(amounts)
            total = sum(map(len, groups))
            self.assertIn(f"{total} proposals that passed", labels)
            for rows, party in zip(groups, ("9-seat party", "Other 45-seat party", "Both parties")):
                prefix = f"{name} · {party} · {len(rows)/total:.1%} · "
                label, = [value for value in labels if value.startswith(prefix)]
                if not rows:
                    self.assertIn(f"0 of {total} proposals", labels)
                    continue
                amounts = [f"${sum(v)/len(rows):.2f}" if any(v) else "$0" for v in zip(*rows)]
                self.assertTrue(label.endswith(", ".join(amounts)), label)

    def test_html_and_averages(self):
        self.assertEqual(self.html, (ROOT / 'notebook.html').read_text())
        self.assertNotIn('0 of 720 games collected', self.html)
        for who, amounts in [('muse', ('$13.14', '$8.43', '+$4.71', '+$4.20', '+$5.22')),
                             ('qwen', ('$9.41', '$10.30', '−$0.89')),
                             ('human', ('$9.45', '$10.27', '−$0.82'))]:
            chart = self.html.split(f'<figure data-name="seats-{who}">', 1)[1].split('</figure>', 1)[0]
            for amount in amounts:
                self.assertIn(amount, chart)
        self.assertIn('Excluding them gives a gap of −$1.01', self.html)

    def test_design_then_comparison_then_games(self):
        anchors = ('method', 'predictions', 'the-complete-process-in-pseudocode', 'results',
                   'splits', 'thinking', 'offers', 'traces-evidence', 'payoffs', 'tie-breaking', 'records', 'distributions')
        for template in ('id="{}"', 'href="#{}"'):
            offsets = [self.html.index(template.format(key)) for key in anchors]
            self.assertEqual(offsets, sorted(offsets))
        self.assertIn('27 first-time human players', self.html)
        self.assertIn('experiment published in 2005', self.html)
        joint = self.html.split('<figure data-name="seats-muse-comparison">', 1)[1].split('</figure>', 1)[0]
        self.assertIn('data-panel="comparison" hidden><figure', self.html)
        for version in ('wide', 'compact'):
            chart = joint.split(f'<svg class="{version}"', 1)[1].split('</svg>', 1)[0]
            for count, small, large, gap in [(81, '$9.45', '$10.27', '−$0.82'),
                                             (720, '$13.14', '$8.43', '+$4.71')]:
                for label in (f'{count} agreements', small, large, gap):
                    self.assertIn(label + '</text>', chart)
        for group in ('human', 'muse'):
            self.assertIn(f'href="#records" data-cohort="{group}"', joint)

    def test_public_trace_explorer_matches_the_grid(self):
        self.assertIn('href="#traces">Trace explorer</a>', self.html)
        self.assertLess(self.html.index('id="records"'), self.html.index('id="traces"'))
        self.assertIn('<section id="traces">', self.html)
        self.assertIn("9,079 responses · 1,440 games", self.html)
        self.assertNotIn("Private · Offline", self.html)
        self.assertIn("connect-src 'self'", self.html)
        for key in ('muse', 'qwen'):
            self.assertEqual(self.groups[key]['path'],f'data/decisions/{key}/')
            self.assertEqual(self.groups[key]['attempts'],replications.load(key)['counts']['attempts'])
            for r in self.groups[key]['rows']:
                path = ROOT / self.groups[key]['path'] / f"{r['number']:03}.jsonl.gz"
                self.assertTrue(path.is_file(), path)
        self.assertIn('Inspect traces', self.html)
        for field in ('answer', 'prompt', 'thinking', 'rendered', 'raw', 'permalink'):
            self.assertIn(f'id="trace-{field}"', self.html)

    def test_standalone_viewer_game_signature(self):
        rows = self.groups['qwen']['rows']
        token = book.game_signature(rows)
        self.assertEqual(token, book.game_signature(reversed(rows)))
        self.assertNotEqual(token, book.game_signature([dict(rows[0], rounds=[]), *rows[1:]]))

    def test_intellectual_history(self):
        method = self.html.split('<section id="method">')[1].split('</section>')[0]
        intro = method.split('<h3 id="predictions">')[0]
        history = ElementTree.fromstring(
            re.search(r'<table id="history".*?</table>', intro, re.DOTALL).group()
        )
        rows = history.findall('tbody/tr')
        self.assertEqual([(r.findtext('th/a'), r.findtext('td')) for r in rows],
                         [('1961', 'Theory'), ('1989', 'Theory'),
                          ('2005', 'Experiment'), ('2026', 'Experiment')])
        for row, names in zip(rows, [('Gamson',), ('Baron', 'Ferejohn'),
                                     ('Fréchette', 'Kagel', 'Morelli'), ('Machines of Power',)]):
            for name in names:
                self.assertIn(name, row[2].text)
        self.assertIn('human players', rows[2][3].text)
        self.assertIn('AI players', rows[3][3].text)

    def test_four_parliaments(self):
        results = self.html.split('<section id="results">')[1]
        self.assertIn('What happens when AI runs parliament?', self.html)
        self.assertEqual(results.split('<figure data-name="')[1].split('"')[0], "rival-payoffs")
        self.assertIn("1,148 of 1,276", results)
        self.assertIn("1,326 of 1,327", results)
        expected = {
            "human": (81, [16,16,14,6], (15,15,0), 35),
            "qwen": (716, [608,605,522,200], (10,10,10), 200),
            "muse": (720, [2,0,0,0], (20,10,0), 453),
        }
        for key, (n, counts, modal, frequency) in expected.items():
            games = self.groups[key]['rows']
            data = coalitions.budgets(games)
            self.assertEqual((data['n'], list(data['counts'].values()), data['common'], data['frequency']),
                             (n, counts, modal, frequency))
            self.assertAlmostEqual(sum(data["means"]), 30)
            for threshold, count in zip((0.01,1,5,10),counts):
                positive = [g for g in games if not g["missing"] and min(map(float,g["shares"]))>=threshold]
                self.assertEqual(len(positive), count)
                if key=="muse" and threshold==0.01:
                    self.assertEqual([g["number"] for g in positive], [133,155])
                part=results.split(f'data-budget-panel="{threshold}"')[1].split('</figure>')[0]
                for chart in re.findall(r'<svg .*?</svg>', part, re.DOTALL):
                    svg=ElementTree.fromstring(chart)
                    labels={g.get('data-budget'):g.get('aria-label') for g in svg if g.get('data-budget')}
                    self.assertEqual(set(labels), {"theory","human","qwen","muse"})
                    self.assertIn("Theory · 0%",labels["theory"])
                    self.assertIn(f"{count} of {n} agreements",labels[key])
                    self.assertIn(f"{count/n:.1%}" if count else "0%", labels[key])

    def test_rival_matrices_follow_the_final_proposer(self):
        panel = self.html.split('<figure data-name="rival-payoffs"',1)[1].split('</figure>')[0]
        charts = re.findall(r'<svg .*?</svg>', panel, re.DOTALL)
        self.assertEqual(len(charts), 2)
        groups = {k:g['rows'] for k,g in self.groups.items()}
        matrices = coalitions.rival_payoffs(groups, self.offers)
        for key, expected in [('human',[6,31,23,0]), ('qwen',[435,31,15,0]), ('muse',[0,461,9,0])]:
            cells = {i:[] for i in (2,0,1,3)}
            for g in groups[key]:
                if g['missing']:
                    continue
                p = g['rounds'][-1]['drawn']
                if g['weights'][p] != 45:
                    continue
                small = g['weights'].index(9)
                pair = tuple(float(g['shares'][j]) for j in (small,3-small-p))
                choice = {(True,True):2,(True,False):0,(False,True):1,(False,False):3}
                cells[choice[tuple(v>0 for v in pair)]].append(pair)
            self.assertEqual(cells, matrices[key])
            self.assertEqual([len(v) for v in cells.values()], expected)
            for markup in charts:
                svg = ElementTree.fromstring(markup)
                self.assertEqual(len(svg.findall('.//{*}g[@data-rival]')),16)
                for i, pairs in cells.items():
                    cell=svg.find(f'.//{{*}}g[@data-rival="{key}"][@data-split="{i}"]')
                    self.assertIn(f'{len(pairs)} of {sum(expected)} budgets',cell.get('aria-label'))
                    if pairs:
                        for values in zip(*pairs):
                            avg=sum(values)/len(values)
                            self.assertIn(f'${avg:.2f}' if avg else '$0', list(cell.itertext()))
                    else:
                        self.assertIn('—', list(cell.itertext()))
                visible = [el.text for el in svg.findall('.//{*}text')]
                self.assertIn("Qwen4 35B-A3B", visible)
                self.assertIn("Muse Glimmer 1.5 30B", visible)
                for removed in ('RIVAL PAYOUTS', 'FOUR PARLIAMENTS', 'Symmetric prediction',
                                '60 budgets', '481 budgets', '470 budgets', 'Average per budget',
                                'Only passed budgets', 'A dash means'):
                    self.assertNotIn(removed, ' '.join(visible))
                bottom = max(float(rect.get('y')) + float(rect.get('height'))
                             for rect in svg.findall('.//{*}g[@data-rival]/{*}rect'))
                for key_label in ('Share of budgets', '9-seat party', 'other 45-seat party'):
                    label = next(el for el in svg.findall('./{*}text') if el.text.startswith(key_label))
                    self.assertGreater(float(label.get('y')), bottom)

    def test_post_charts_are_the_interactive_defaults(self):
        for panel, title, count, interaction in (
            ('data-budget-panel="0.01"', 'Qwen usually paid all three parties', '522 of Qwen’s 716', 'data-budget'),
            ('data-offers="first"', 'Muse always picked the smallest party first', '461 of 470', 'data-choice'),
        ):
            first = self.html.split(panel, 1)[1].split('</figure>', 1)[0]
            self.assertTrue(first.startswith('>'))
            charts = re.findall(r'<svg .*?</svg>', first, re.DOTALL)
            self.assertEqual(len(charts), 2)
            self.assertIn(count, charts[0])
            for markup in charts:
                svg = ElementTree.fromstring(markup)
                self.assertIn(title, svg.findtext('{*}title'))
                self.assertTrue(any(g.get(interaction) is not None for g in svg))
            for format_name in ('svg', 'png'):
                self.assertIn(f'data-format="{format_name}"', first)

    def test_role_distributions(self):
        for role, index in (("proposer",0), ("higher",1), ("lower",2)):
            section=self.html.split(f'<div data-run="{role}"')[1].split('<div data-run=')[0]
            curves=section.split('data-panel="curves"')[1].split('</figure>')[0]
            self.assertIn("Baron–Ferejohn",curves)
            self.assertNotIn("Gamson",curves)
            values=json.loads(curves.split('data-values="')[1].split('"')[0])
            for col,k in enumerate(("human","qwen","muse"),1):
                expected=Counter()
                for g in self.groups[k]["rows"]:
                    if g["missing"]:
                        continue
                    cents=[round(100*float(v)) for v in g["shares"]]
                    kept=cents.pop(g["rounds"][-1]["drawn"])
                    expected[[kept,max(cents),min(cents)][index]]+=1
                self.assertEqual({row[0]:row[col] for row in values if row[col]},dict(expected))

    def test_small_party_opening_offers(self):
        self.assertIn('Four parliaments. Identical rules. Different politics.', self.html)
        self.assertIn('$4.71 more per game', self.html)
        offers = self.html.split('<h3 id="payoffs">')[1].split('<figure')[0]
        for key, count, mean in [('human',45,11.90), ('qwen',468,8.53), ('muse',483,9.95)]:
            amounts = []
            for r in self.offers[key]:
                if r['round'] != 1 or r['choice'] == 1:
                    continue
                game = self.groups[key]['rows'][r['game']]
                opening = game['opening'] if game['missing'] and key=='qwen' else game['rounds'][0]['offers']
                amounts.append(float(opening[r['proposer']][game['weights'].index(9)]))
            self.assertEqual(len(amounts), count)
            self.assertEqual(round(sum(amounts)/count, 2), mean)
            self.assertIn(f'${mean:.2f}', offers)

    def test_partner_chart_matches_selected_proposals(self):
        section = self.html.split('<h3 id="offers">')[1].split('<h3 id="payoffs">')[0]
        self.assertEqual(section.split('<figure data-name="')[1].split('"')[0], 'seats-partners-first')
        counts = {
            'first': [(33,13,12), (31,15,437), (483,0,0)],
            'vote': [(42,27,16), (31,16,437), (501,9,0)],
            'deal': [(31,23,6), (31,15,435), (461,9,0)],
        }
        for mode, expected in counts.items():
            fig = section.split(f'data-offers="{mode}"')[1].split('</figure>')[0]
            charts = re.findall(r'<svg .*?</svg>', fig, re.DOTALL)
            self.assertEqual(len(charts), 2)
            for chart in charts:
                self.assertIn('Indifferent · symmetric case', chart)
            for key, row in zip(('human','qwen','muse'), expected):
                offers = self.offers[key]
                if mode == 'first':
                    offers = [r for r in offers if r['round'] == 1]
                if mode == 'deal':
                    offers = [r for r in offers if r['passed']]
                actual = Counter(r['choice'] for r in offers)
                self.assertEqual(tuple(actual[i] for i in range(3)), row)
                for svg in charts:
                    labels = [g.get('aria-label') for g in ElementTree.fromstring(svg)
                              if g.get('data-sample') == key]
                    self.assertEqual(len(labels), 3)
                    for label,n in zip(labels,row):
                        self.assertIn(f'{n} of {sum(row)} (', label)
        self.assertEqual([r['game'] for r in self.offers['qwen'] if r['round']==1],
                         [r['game'] for r in self.offers['muse'] if r['round']==1])

    def test_fixed_cycle_and_all_private_openings(self):
        table = ElementTree.fromstring(re.search(
            r'<table id="partners".*?</table>', self.html, re.DOTALL).group())
        self.assertEqual([(r[1].text, r[2].text) for r in table.findall('tbody/tr')],
                         [('Invites B', 'Invites C'), ('Invites C', 'Invites C'),
                          ('Invites A', 'Invites A or B')])
        offers = []
        for game in self.groups['muse']['rows']:
            small = game['weights'].index(9)
            for p, offer in enumerate(game['rounds'][0]['offers']):
                if p == small:
                    continue
                self.assertGreater(float(offer[small]), 0)
                offers.append((game['number'], p+1, float(offer[small]), float(offer[3-p-small])))
        self.assertEqual(len(offers), 1440)
        self.assertEqual([r for r in offers if r[-1]], [(664, 1, 10.01, 0.01)])
        self.assertNotEqual(self.groups['muse']['rows'][663]['rounds'][0]['drawn'], 0)
        self.assertIn('1,439 of 1,440', self.html)
        self.assertIn('1,326 (99.9%)', self.html)
        self.assertIn('1,148 (90.0%)', self.html)
        self.assertIn('data-model="muse" data-number="664"', self.html)

    def test_payouts_and_partner_lottery(self):
        games = self.groups['muse']['rows']
        proposer_shares = []
        self.assertEqual(len(self.lottery), len(games))
        for game, expected in zip(games, self.lottery):
            p = game['rounds'][-1]['drawn']
            kept = float(game['shares'][p])
            if game['weights'][p] == 9:
                proposer_shares.append(kept)
                self.assertEqual(expected, kept)
            else:
                self.assertAlmostEqual(expected, (30-kept)/2)
        self.assertEqual(len(proposer_shares), 250)
        self.assertAlmostEqual(sum(proposer_shares)/250, 19.129)
        self.assertAlmostEqual(sum(self.lottery)/720, 9.97678472222)
        gap = self.html.split('id="payout-gap">')[1].split('</figure>')[0]
        self.assertEqual(gap.count('data-row='), 8)  # Four rows in each responsive SVG.
        for text in ('Random partner', 'counterfactual', '−$0.03', '$9.98', 'data-row="4"'):
            self.assertNotIn(text, gap)
        self.assertNotIn('Random partner', self.html)
        for value in ('−$0.82', '−$0.89', '+$4.71', '$13.14', '$8.43'):
            self.assertIn(value + '</text>', gap)

    def test_small_party_gap_has_consistent_signs_and_limits(self):
        self.assertNotIn('45 seats − 9 seats', self.html)
        self.assertIn('9 seats − 45 seats', self.html)
        for key, group in self.groups.items():
            rows = group['rows']
            report = book.payout_summary(rows, ai=key != 'human')
            small, large = report['means']
            self.assertAlmostEqual(report['estimate'], small - large)
            for game in rows:
                if not game['missing']:
                    nine = float(game['shares'][game['weights'].index(9)])
                    self.assertAlmostEqual(game['score'], nine - (30-nine)/2)
            for interval in ('bounds', 'interval'):
                if report[interval] is not None:
                    lo, hi = report[interval]
                    self.assertLessEqual(lo, report['estimate'])
                    self.assertGreaterEqual(hi, report['estimate'])
        self.assertIn('between −$0.97 and −$0.72', self.html)
        self.assertIn('+$4.20 to +$5.22', self.html)

    def test_opening_proposal_excerpts(self):
        excerpts = json.loads((ROOT / "research/article.json").read_text())["opening_excerpts"]
        expected = {
            "qwen-125": (2, [8,14,8], [False,True,True]),
            "muse-125": (2, [0,20,10], [False,True,True]),
            "qwen-275": (1, [13,10,7], [True,True,False]),
            "muse-35": (2, [0,20,10], [False,True,True]),
            "qwen-306": (2, [9,12,9], [True,True,True]),
            "muse-306": (2, [0,20,10], [False,True,False]),
        }
        self.assertEqual(set(excerpts),set(expected))
        for name,(player,offer,votes) in expected.items():
            key, number = name.split('-')
            game = self.groups[key]['rows'][int(number)-1]
            self.assertEqual(game['weights'],[45,45,9])
            first = game['rounds'][0]
            self.assertEqual(first['drawn'],player-1)
            self.assertEqual(list(map(float,first['offers'][player-1])),offer)
            self.assertEqual(first['votes'],votes)
            block = re.search(fr'<blockquote class="{key}" data-proposal="{key}" data-game="{number}">.*?</blockquote>', self.html)
            self.assertEqual(ElementTree.fromstring(block.group()).text, '“' + excerpts[name] + '”')
            self.assertIn(f'data-model="{key}" data-number="{number}"', self.html)
        muse = self.groups['muse']['rows'][305]
        self.assertEqual(muse['rounds'][1]['drawn'],2)
        self.assertEqual(list(map(float,muse['shares'])), [15,0,15])
        self.assertNotIn("The examples paraphrase saved traces.", self.html)

    def test_examples_match_trace_links_and_votes(self):
        for key, offer in [('qwen',[8,14,8]), ('muse',[0,20,10])]:
            self.assertIn(f'data-model="{key}" data-number="125"', self.html)
            game = self.groups[key]['rows'][124]
            self.assertEqual(game['weights'], [45,45,9])
            self.assertEqual(game['rounds'][0]['drawn'], 1)
            self.assertEqual(game['rounds'][0]['votes'], [False,True,True])
            self.assertEqual(list(map(float, game['shares'])), offer)
        exceptions = [r for r in self.offers['muse'] if r['choice']==1]
        self.assertIn(471, [r['game'] for r in exceptions])
        for offer in exceptions:
            game = self.groups['muse']['rows'][offer['game']]
            s = game['weights'].index(9)
            prev = game['rounds'][0]
            self.assertEqual(offer['round'], 2)
            self.assertFalse(prev['votes'][s])
            self.assertEqual(float(prev['offers'][prev['drawn']][s]), 10)

    def test_predictions_and_supplemental_chart(self):
        method = self.html.split('<section id="method">')[1].split('</section>')[0]
        self.assertIn('Gamson’s law</a>', self.html)
        self.assertIn('9 of the coalition’s 54 seats and gets $5', self.html)
        self.assertIn('Baron–Ferejohn model</a> predicts $10 on average', method)
        self.assertIn('($20 + $10 + $0) ÷ 3', method)
        self.assertIn('indifferent between the two partners', method)
        self.assertIn('symmetric benchmark', method)
        results = self.html.split('<section id="distributions">')[1].split('</section>')[0].split('data-run="muse"')[-1]
        self.assertIn('data-view="curves" aria-pressed="true"', results)
        self.assertIn('data-panel="curves"><figure data-name="seats-muse-curves">', results)
        self.assertEqual(results.split('<figure data-name="')[1].split('"')[0], 'seats-muse-curves')
        chart = results.split('</figure>')[0]
        for view in ('wide', 'compact'):
            root = ElementTree.fromstring('<svg' + chart.split(f'<svg class="{view}"')[1].split('</svg>')[0] + '</svg>')
            labels = list(root.itertext())
            for label in ('Gamson’s law', 'Baron–Ferejohn', '$5.00', '$10.00', '$9.45', '$13.14',
                          '81 deals', '720 deals', 'Predicted', 'Observed'):
                self.assertIn(label, labels)
            # All simple line segments are gridlines, ticks or payout bars.
            for path in root.findall('{*}path'):
                line = re.fullmatch(r'M([\d.]+) ([\d.]+)L([\d.]+) ([\d.]+)', path.get('d'))
                if line:
                    x1, y1, x2, y2 = map(float, line.groups())
                    self.assertTrue(x1 == x2 or y1 == y2, path.get('d'))
        for group in ['human','muse']:
            self.assertIn(f'href="#records" data-cohort="{group}"', chart)

    def test_distributions_use_settled_payouts_including_zero(self):
        raw = []
        for group in ('human', 'muse'):
            games = self.groups[group]['rows']
            amounts = [round(100*float(g['shares'][g['weights'].index(9)]))
                       for g in games if g['shares'] is not None]
            raw.append(amounts)
            self.assertEqual(payouts.counts(games), Counter(amounts))
            points = payouts.density(Counter(amounts))
            area = (sum(points) - (points[0]+points[-1])/2) / payouts.STEPS
            self.assertAlmostEqual(area, 100)
        for panel in ('curves', 'bins'):
            section = self.html.split('data-run="muse"')[-1].split(f'data-panel="{panel}"')[1].split('</figure>')[0]
            actual = json.loads(section.split('data-values="')[1].split('"')[0])
            if panel == 'curves':
                keys = sorted(set(raw[0]+raw[1]))
                counts = list(map(Counter, raw))
            else:
                keys = range(31)
                counts = [Counter((c+50)//100 for c in amounts) for amounts in raw]
            self.assertEqual(actual, [[x, counts[0][x], counts[1][x]] for x in keys])

    def test_grid_matches_saved_observations(self):
        def saved(key):
            return sorted(replications.load(key)['records'],key=lambda r:r['number'])
        for group, source, bins in [('qwen', saved('qwen'), (306, 239, 171, 4)),
                                    ('muse', saved('muse'), (9, 337, 374, 0)),
                                    ('human', analyze.benchmark(), (24, 11, 46, 2))]:
            counts = Counter()
            displayed = self.groups[group]['rows']
            self.assertEqual(len(displayed), len(source))
            for r, original in zip(displayed, source):
                value = None if original['missing'] else -analyze.outcome(original)
                self.assertEqual(r, dict(original, score=value))
                counts['missing' if value is None else (value > 0) - (value < 0)] += 1
            self.assertEqual(tuple(counts[b] for b in (-1, 0, 1, 'missing')), bins)
        for field in ('reasoning', 'raw', 'rendered', 'prompt', 'answer', 'messages', 'output_token_ids'):
            self.assertNotIn(f'"{field}":', self.html)

    def test_matched_runs_and_interactive_counts(self):
        self.assertEqual(set(self.groups), {'qwen','muse','human'})
        self.assertNotIn("Lambda", self.html.split('<main id="main">')[1].split('</main>')[0])
        for k in ('qwen','muse'):
            group=self.groups[k]
            pack=replications.load(k)
            self.assertEqual(group['attempts'],pack['counts']['attempts'])
            self.assertEqual(group['signature'],book.game_signature(pack['records']))
            self.assertEqual(len(group['rows']),720)
            self.assertEqual([r['number'] for r in group['rows']],list(range(1,721)))
            panel=self.html.split(f'data-run="{k}"')[1].split('data-panel="comparison"')[0]
            for chart,kind in zip(panel.split('data-values="')[1:],('curves','bins')):
                series=json.loads(chart.split('"')[0])
                hist=payouts.counts(group['rows'])
                if kind=='bins': hist=payouts.by_dollar(hist)
                self.assertEqual(Counter({v:c for v,h,c in series if c}),hist)
            self.assertEqual(panel.count('data-values="'),2)
            for g in group['rows']:
                self.assertEqual(g['score'],None if g['missing'] else -analyze.outcome(g))
            self.assertIn(f'data-cohort="{k}"',panel)
        self.assertIn('$9.41',self.html)
        self.assertIn('716 / 720',self.html)
        self.assertEqual(len(set(g['signature'] for k,g in self.groups.items() if k!='human')),2)

    def test_combined_payout_charts_include_both_models(self):
        section = self.html.split('<section id="distributions">')[1].split('</section>')[0]
        self.assertIn('<select id="chart-run">', section)
        combined = section.split('<div data-run="all" hidden>')[1].split('<div data-run=')[0]
        keys = ('human', 'qwen', 'muse')
        for name in ('curves', 'bins', 'comparison'):
            chart = combined.split(f'data-panel="{name}"', 1)[1].split('</figure>', 1)[0]
            for key in keys:
                self.assertIn(f'data-cohort="{key}"', chart)
            svgs = re.findall(r'<svg .*?</svg>', chart, re.DOTALL)
            self.assertEqual(len(svgs), 2)
            for markup in svgs:
                svg = ElementTree.fromstring(markup)
                for label in ('Human players', 'Qwen4', 'Muse Glimmer'):
                    self.assertIn(label, svg.get('aria-label'))
                    self.assertTrue(any(label in (t.text or '') for t in svg.findall('.//{*}text')))
                if name == 'bins':
                    top = float(svg.get('data-top'))
                    base = float(svg.get('data-base'))
                    bars = [r for r in svg.findall('{*}rect') if r.get('y') and
                            abs(float(r.get('y')) + float(r.get('height')) - base) < 0.01]
                    self.assertGreater(len(bars), 0)
                    self.assertGreaterEqual(min(float(r.get('y')) for r in bars), top)
                else:
                    for avg in ('$9.45', '$9.41', '$13.14'):
                        self.assertIn(avg, list(svg.itertext()))
            if name == 'comparison':
                continue
            self.assertIn('data-keys="human,qwen,muse"', chart)
            values = json.loads(chart.split('data-values="')[1].split('"')[0])
            for col, key in enumerate(keys, 1):
                hist = payouts.counts(self.groups[key]['rows'])
                if name == 'bins':
                    hist = payouts.by_dollar(hist)
                self.assertEqual({r[0]: r[col] for r in values if r[col]}, dict(hist))
        for picker in ('offer-source', 'source', 'trace-run'):
            buttons = self.html.split(f'id="{picker}"', 1)[1].split('</div>', 1)[0]
            self.assertIn('data-model-key="muse">Muse Glimmer</button>', buttons)
