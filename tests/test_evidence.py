"""Reader-facing trace links and counts must agree with the numerical records."""
import gzip
import hashlib
import json
import re
import unittest
from pathlib import Path

from src import evidence, replications

ROOT = Path(__file__).resolve().parents[1]


class PublishedEvidence(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.runs = {k: replications.load(k) for k in replications.RUNS}

    def test_opening_proposers_and_recognition(self):
        counts = evidence.recount(ROOT, self.runs)
        for model, expected in [('qwen', (102, 96, 345, 22, 20, 2)),
                                ('muse', (720, 719, 1107, 434, 0, 434))]:
            c = counts[model]
            self.assertEqual(c['proposals'], 1440)
            self.assertEqual((len(c['named']), len(c['opening']), c['matched'],
                              c['selected'], c['both'], c['small_only']), expected)

    def test_citations_and_proposal_headers(self):
        folder = ROOT / 'data/sample-traces'
        index = (folder / 'README.md').read_text()
        sources = sorted(folder.glob('*.txt'))
        self.assertEqual(len(sources), 10)
        self.assertEqual(index.count('blob/main/data/sample-traces/'), 14)
        for path in sources:
            model, game = path.stem.split('-')
            g = next(g for g in self.runs[model]['records'] if g['number'] == int(game))
            first = g['rounds'][0]
            p = first['drawn']
            lines = path.read_text().splitlines()
            archive = ROOT / 'data/decisions' / model / f"{int(game):03}.jsonl.gz"
            with gzip.open(archive) as stream:
                matches = [r for r in map(json.loads, stream) if r['round'] == 1
                           and r['kind'] == 'proposal' and r['player'] == p and not r['error']]
            self.assertEqual(len(matches), 1)
            digest = hashlib.sha256(matches[0]['reasoning'].encode()).hexdigest()
            self.assertEqual(lines[5], 'SHA-256 of original reasoning: ' + digest)
            self.assertIn(f'Game {game}  /  Round 1  /  Player {p+1}', lines[0])
            self.assertTrue(lines[2].endswith(' / '.join(map(str, g['weights']))))
            self.assertTrue(lines[3].endswith(' / '.join('$' + x for x in first['offers'][p])))
            self.assertTrue(lines[4].endswith(' / '.join('yes' if v else 'no' for v in first['votes'])))
            ranges = re.findall(re.escape(path.name) + r'#L(\d+)(?:-L(\d+))?', index)
            self.assertTrue(ranges)
            for start, end in ranges:
                self.assertTrue(9 < int(start) <= int(end or start) <= len(lines))
                self.assertTrue(lines[int(start)-1].strip())
