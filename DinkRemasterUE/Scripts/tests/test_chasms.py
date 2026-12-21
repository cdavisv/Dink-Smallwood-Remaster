"""All Darklands cuts, including cells straddling the lip, must stay on solid fill."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
from export_chasms import build, OUTPUT  # noqa: E402
from PhotorealQA.structure_walk_check import island_access  # noqa: E402

BUNDLE = ROOT / 'ImportData'


class ChasmGround(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.atlas, cls.offsets = build(BUNDLE)
        a = cls.atlas
        cells = np.maximum.reduce([a[1:, 1:], a[1:, :-1], a[:-1, 1:], a[:-1, :-1]])
        cls.affected = (cells > 0).repeat(5, 0).repeat(5, 1)

    def test_installed_cliffs_match_map(self):
        with Image.open(OUTPUT) as image:
            np.testing.assert_array_equal(self.atlas, np.asarray(image))
        classes = json.loads((OUTPUT.parent / 'ground_classes.json').read_text())['screens']
        marked = {int(n) for n, s in classes.items() if 'chasm' in s['classes']}
        self.assertEqual(len(marked), 34)
        for n, (x, y) in self.offsets.items():
            region = self.atlas[y//5:y//5+81, x//5:x//5+121]
            self.assertEqual(region.max(), 255 if n in marked else 0, n)

    def test_clearance(self):
        screens = json.loads((BUNDLE / 'screens.json').read_text())['screens']
        coll = json.loads((BUNDLE / 'collision.json').read_text())['screens']
        offsets, access = island_access(screens, coll, 'darklands')
        self.assertEqual(offsets, self.offsets)
        self.assertFalse(np.any(self.affected & access))
        for n, (x, y) in offsets.items():
            solid = np.zeros((400, 600), bool)
            for l, t, r, b in coll[f'SCR_{n:03}']['fill_solid']:
                solid[t:b, l:r] = True
            self.assertFalse(np.any(self.affected[y:y+400, x:x+600] & ~solid), n)
        for p in json.loads((BUNDLE / 'placements.json').read_text())['placements']:
            if p['screen'] in offsets:
                x, y = offsets[p['screen']]
                x += p['map_x']
                y += p['map_y']
                self.assertFalse(self.affected[max(y-10, 0):y+10, max(x-10, 0):x+10].any(), p['id'])

    def test_93_island_survives(self):
        x, y = self.offsets[93]
        island = self.affected[y:y+400, x:x+600]
        self.assertFalse(island[277:303, 288:312].any())
        self.assertTrue(island[[215, 385], 300].all())
        self.assertTrue(island[290, [160, 435]].all())

    def test_crown_is_a_local_repeatable_cut(self):
        from export_landforms import chasm_island, installed_grids
        installed = installed_grids(OUTPUT.parent)[93]
        self.assertTrue(.9 < installed[30, 29] < 1.5)
        np.testing.assert_array_equal(np.rint(installed * 1000), np.rint(chasm_island(installed) * 1000))
        probe = np.full((41, 61), 4.3)
        changed = chasm_island(probe)
        y, x = np.where(probe != changed)
        self.assertTrue(np.all((x >= 21) & (x <= 37) & (y >= 22) & (y <= 38)))
        np.testing.assert_array_equal(changed, chasm_island(changed))
