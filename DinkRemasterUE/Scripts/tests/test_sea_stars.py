"""Delivery checks for the two sequence 92 sea stars and their shared secret."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts/PhotorealQA'))
import check_sea_stars as stars


class SeaStars(unittest.TestCase):
    def test_pair(self):
        stars.exports()

    def test_gameplay_roster(self):
        placements = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
        rows = [p for p in placements if p['class_id']=='starfish']
        self.assertEqual(len(rows),47)
        self.assertEqual({(p['seq'],p['frame']) for p in rows},{(92,1)})
        self.assertEqual([(p['id'], p['script']) for p in rows if p['script']],[('S481_P02','s5-sec1')])

    def test_family(self):
        config = json.loads((ROOT/'Content/Dink/Data/Art/families.json').read_text())
        row, = [r for r in config['families'] if r['family']=='starfish']
        self.assertTrue(row['scripted'])
        self.assertEqual((row['fit'],row['scale']),('none',1.6))
        names = ['SM_Starfish_Large_'+letter for letter in 'AB']
        self.assertEqual([row['mesh'],*row['variants']], [stars.FOLDER+n+'.'+n for n in names])

    def test_route(self):
        lines = stars.ROUTE.read_text().splitlines()
        shots = [Path(s).stem for s in lines if s.startswith('shot ')]
        self.assertEqual(len(set(shots)),28)
        self.assertEqual([s.split()[1] for s in lines if s.startswith('r.ForceLOD ')],['0','1','-1']*2)
        for letter in stars.EXTENTS:
            for suffix in ('0','1','over','low','detail','play'):
                self.assertIn(letter+suffix, shots)
        self.assertEqual(shots[-2:], ['secret','reward'])
        before = next(i for i,s in enumerate(lines) if s.endswith('/s481.jsonl'))
        after = next(i for i,s in enumerate(lines) if s.endswith('/post481.jsonl'))
        self.assertIn('dink.ScreenScripts 1',lines[:before])
        self.assertIn('dink.Run dam-bom main',lines[before:after])
