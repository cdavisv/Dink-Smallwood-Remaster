"""Regression checks for the sequence 92 and 97 pebble patches."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts/PhotorealQA'))
import check_pebble_beds as beds


class PebbleBeds(unittest.TestCase):
    def test_delivered_geometry(self):
        self.assertEqual(set(beds.exports()), set(beds.BEDS))

    def test_bound_variants(self):
        config = json.loads((ROOT/'Content/Dink/Data/Art/families.json').read_text())
        for key, mesh, letters in [('pebbles','Pebbles','ABC'), ('beach_pebbles','BeachPebbles','ABCD')]:
            row, = [x for x in config['families'] if x['family']==key]
            names = [f'SM_{mesh}_{letter}' for letter in letters]
            self.assertEqual([row['mesh'],*row['variants']], [f'/Game/Dink/Photoreal/Scatter/{n}.{n}' for n in names])
            self.assertEqual(row['fit'],'none')

    def test_placement_roster(self):
        placements = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
        counts = Counter((p['class_id'],p['seq']) for p in placements if p['class_id'] in ('pebbles','beach_pebbles'))
        self.assertEqual(counts,{('pebbles',97):238,('beach_pebbles',92):281})

    def test_route(self):
        lines = beds.ROUTE.read_text().splitlines()
        self.assertCountEqual([int(s.split()[1]) for s in lines if s.startswith('dink.Goto ')],beds.SITES)
        self.assertEqual([s.split()[1] for s in lines if s.startswith('r.ForceLOD ')],['0','1','-1']*7)
        names = [Path(s).stem for s in lines if s.startswith('shot ')]
        self.assertEqual(len(set(names)),41)
        for bed in beds.BEDS:
            stem = ('beach' if bed.startswith('Beach') else 'path') + bed[-1]
            for suffix in ('0','1','over','low'):
                self.assertIn(stem+suffix,names)
