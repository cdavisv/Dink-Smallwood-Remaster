"""Sequence 92/4 uses two spiral shells on the original gameplay cards."""
from pathlib import Path
import sys
import unittest

import numpy as np

QA = Path(__file__).resolve().parents[1]/'PhotorealQA'
sys.path.insert(0, str(QA))
import check_conch as co


class ConchTests(unittest.TestCase):
    def test_exports(self):
        co.exports()

    def test_hidden_texels(self):
        with self.assertRaisesRegex(ValueError, 'Hidden whorl'):
            co.glaze(np.array([[[.4, .07], [.41, .07], [.4, .1]]]))

    def test_family(self):
        rows = co.read(co.ROOT/'Content/Dink/Data/Art/families.json')['families']
        row, = [r for r in rows if r.get('family') == 'seashell_conch']
        self.assertEqual(row['ground'], 'pivot')
        self.assertEqual(row['fit'], 'none')
        self.assertFalse(row['yaw_from_sprite'])
        self.assertFalse(row.get('offset_cm'))
        refs = [co.FOLDER+name+'.'+name for name in co.NAMES]
        self.assertEqual([row['mesh'], *row['variants']], refs)
        self.assertEqual(row['instance_meshes'].keys()-co.roster().keys(), set())
        for k, reference in row['instance_meshes'].items():
            self.assertEqual(reference, refs[1])
            self.assertEqual(co.variant(k), co.NAMES[1])
        for a, b in [('S551_P07', 'S551_P08'), ('S761_P03', 'S761_P06')]:
            self.assertNotEqual(co.variant(a), co.variant(b))

    def test_contact(self):
        for k, p in co.roster().items():
            with self.subTest(site=k):
                xy = co.render_key(p)
                bottom = co.ground(p['screen'], xy)-1.2
                co.contact(p, co.variant(k), xy, bottom)

    def test_above_ground(self):
        p = co.roster()['S385_P06']
        with self.assertRaisesRegex(ValueError, 'Check contact'):
            co.contact(p, co.NAMES[0], co.render_key(p), .5)

    def test_packages(self):
        for name in co.NAMES:
            with (co.ROOT/'Content/Dink/Photoreal/Unclaimed'/(name+'.uasset')).open('rb') as f:
                self.assertEqual(f.read(4), bytes.fromhex('c1832a9e'))

    def test_route(self):
        lines = (QA/'conch.txt').read_text().splitlines()
        shots = [Path(line.split()[1]).stem for line in lines if line.startswith('shot ')]
        self.assertEqual(len(set(shots)), 117)
        self.assertEqual(len(shots), 117)
        for key, p in co.roster().items():
            self.assertIn(key, shots)
            self.assertIn(key+'_low', shots)
            self.assertIn('play'+str(p['screen']), shots)
        events = [s for s in lines if s.startswith(('r.Shadow.Virtual.Cache ', 'r.ForceLOD '))]
        self.assertEqual(events, ['r.Shadow.Virtual.Cache 0', 'r.ForceLOD 0', 'r.ForceLOD 1',
                                  'r.ForceLOD -1', 'r.Shadow.Virtual.Cache 1']*8)
        self.assertEqual(lines[-1], 'quit')
