"""Dripstone and rockfall of the cave rooms (assemble_structures.py --cave-dressing) in the published structure_sets.json."""
import json
import math
import sys
import unittest
from pathlib import Path

import numpy as np

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'Scripts'))
from PhotorealQA import structure_walk_check as walk  # noqa: E402
START = {98: (300, 180), 99: (270, 180), 100: (194, 180), 131: (270, 200), 229: (300, 200), 257: (420, 200), 259: (200, 200)}   # open floor; elsewhere left of the middle, where no prop stands
KIT = '/Game/Dink/Photoreal/CaveDress/SM_Cave_'


class CaveDressing(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        rows = json.loads((PROJECT / 'Content/Dink/Data/Art/structure_sets.json').read_text())['screens']
        cls.caves = {int(n): [m for h in row['houses'] if h['kind'] == 'cave' for m in h['modules'] if m['mesh'].startswith(KIT)] for n, row in rows.items()}
        cls.caves = {n: mods for n, mods in cls.caves.items() if mods}
        cls.screens = {s['screen']: s for s in json.loads((PROJECT / 'ImportData/screens.json').read_text())['screens']}
        cls.blocked = json.loads((PROJECT / 'ImportData/collision.json').read_text())['screens']
        cls.lamps = json.loads((PROJECT / 'Content/Dink/Data/Environment/environment.json').read_text())['indoor']['dungeon']['lanterns_px']

    def test_every_cave_room_is_dressed_with_known_meshes(self):
        self.assertGreaterEqual(len(self.caves), 16)
        for mods in self.caves.values():
            for m in mods:
                self.assertTrue((PROJECT / 'Content' / (m['mesh'].removeprefix('/Game/') + '.uasset')).is_file(), m['mesh'])

    def test_nothing_stands_on_walkable_floor(self):
        """The rooms of 1997 are closed by thin lines, props and exits: flood the floor from inside the room."""
        for n, mods in self.caves.items():
            row = self.blocked['SCR_%03d' % n]
            shut = np.zeros((400, 600), bool)
            for kind in ('solid', 'low', 'sprite', 'fill_solid', 'fill_water', 'warp'):
                for a, b, c, d in row.get(kind) or []:
                    shut[max(0, b):d, max(0, a):c] = True
            floor = np.zeros_like(shut)
            x, y = START.get(n, (150, 200))
            todo = [(y, x)]
            while todo:
                y, x = todo.pop()
                if 0 <= y < 400 and 0 <= x < 600 and not shut[y, x] and not floor[y, x]:
                    floor[y, x] = True
                    todo += [(y + 1, x), (y - 1, x), (y, x + 1), (y, x - 1)]
            self.assertGreater(floor.sum(), 20000, n)
            c = self.screens[n]['corners']
            sx, sy = math.dist(c['nw'], c['ne']) / 600, math.dist(c['nw'], c['sw']) / 400
            for m in mods:
                if 'Stalactites' in m['mesh']:
                    self.assertGreaterEqual(m['offset_cm'][2], 340)
                    continue
                solid = walk.footprint(m, sx, sy, 0.)
                self.assertIsNotNone(solid, m['mesh'])
                self.assertFalse(np.any(solid & floor), (n, m['mesh'], m['px'], int((solid & floor).sum())))

    def test_hanging_stone_clears_the_lanterns(self):
        for n, mods in self.caves.items():
            c = self.screens[n]['corners']
            sx, sy = math.dist(c['nw'], c['ne']) / 600, math.dist(c['nw'], c['sw']) / 400
            for m in mods:
                if 'Stalactites' in m['mesh']:
                    for x, y in self.lamps.get(str(n), []):
                        self.assertGreater(math.hypot((m['px'][0] - x) * sx, (m['px'][1] - y) * sy), 1.4)


if __name__ == '__main__':
    unittest.main()
