"""Runs of repeated modules in structure_sets.json close at the present world scale, and the tool that closes them does it once."""
import copy
import json
import math
import os
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'Scripts'))
import rescale_structure_runs as runs    # noqa: E402

FENCE = '/Game/Dink/Photoreal/Structures/SM_Fence_SplitRail_4m_PR'
WALL = '/Game/Dink/Photoreal/Structures/SM_Castle_Wall_8m'
DECK = '/Game/Dink/Photoreal/Structures/SM_Bridge_Wood_Deck_PR'


def module(mesh, x, y, yaw, sx, sy=1.0):
    return {'mesh': mesh, 'px': [x, y], 'offset_cm': [0.0, 0.0, 0.0], 'yaw': yaw, 'scale': [sx, sy, 1.0]}


def sets(modules, footprints=()):
    return {'screens': {'1': {'houses': [{'id': 'S1_x', 'kind': 'x', 'hide': [], 'modules': modules}], 'footprints': list(footprints)}}}


def ends(layout, n, m):
    """the two ends of a module on the ground, along its own X"""
    x, y = layout.world(n, m['px'])
    half, a = runs.PITCH[runs.name(m)] * m['scale'][0] / 2.0, math.radians(m['yaw'])
    return (x - half * math.cos(a), y - half * math.sin(a)), (x + half * math.cos(a), y + half * math.sin(a))


def joint(p, q):
    return min(math.dist(a, b) for a in p for b in q)


class Published(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        with open(runs.SETS) as f:
            cls.rows = json.load(f)['screens']
        with open(os.path.join(ROOT, 'ImportData/screens.json')) as f:
            cls.layout = runs.Layout(json.load(f)['screens'])

    def test_runs_have_no_gaps(self):
        joints, open_ = 0, []
        for key, row in self.rows.items():
            if int(key) not in self.layout.screens:
                continue
            for house in row['houses']:
                modules = [m for m in house['modules'] if runs.name(m) in runs.PITCH and not runs.is_stub(m)]
                for p, q in zip(modules, modules[1:]):
                    if p['mesh'] != q['mesh'] or abs(p['yaw'] - q['yaw']) > 2.0 or abs(p['scale'][0] - q['scale'][0]) > 0.02:
                        continue
                    gap = joint(ends(self.layout, int(key), p), ends(self.layout, int(key), q))
                    if gap > (1.0 if 'Fence' in p['mesh'] else 3.0):    # another run of the same length, or the opening for a gate
                        continue
                    joints += 1
                    # two fence pictures of 1997 may end a few pixels apart; the end posts of the module reach 0.44 m past its pitch
                    if gap > (0.6 if 'Fence' in p['mesh'] else 0.15):
                        open_.append((house['id'], runs.name(p), round(gap, 2)))
        self.assertGreater(joints, 500)
        self.assertEqual(open_, [])

    def test_castle_corners_are_closed(self):
        """Two wall runs that turn a corner meet on their middle lines: outside, a wedge stays open. A stub, a tower or a pier covers it."""
        walls, covers = [], []
        for key, row in self.rows.items():
            for house in row['houses']:
                if house['kind'] != 'castle' or house.get('twin_of') or 'stands for its pictures' in house.get('note', ''):
                    continue
                for m in house['modules']:
                    kind, at = runs.name(m), self.layout.world(int(key), m['px'])
                    if kind == 'SM_Castle_Wall_8m' and not runs.is_stub(m):
                        walls.append((house['id'], m['yaw'], ends(self.layout, int(key), m)))
                    elif kind == 'SM_Castle_Wall_8m':
                        covers.append((at, 2.6))
                    elif kind == 'SM_Castle_Wall_Pier':
                        covers.append((at, 0.5))
                    elif 'Tower' in kind or 'Gatehouse' in kind:
                        covers.append((at, 3.2 * m['scale'][0]))
        corners, open_ = 0, []
        for i, (a, yaw, p) in enumerate(walls):
            for b, other, q in walls[i + 1:]:
                if joint(p, q) > 0.4:
                    continue
                corner = min(p, key=lambda e: min(math.dist(e, f) for f in q))
                turn = abs((yaw - other + (180.0 if p.index(corner) == min((0, 1), key=lambda k: math.dist(corner, q[k])) else 0.0) + 180.0) % 360.0 - 180.0)
                if turn < 8.0:
                    continue
                corners += 1
                if not any(math.dist(corner, at) < reach for at, reach in covers):
                    open_.append((a, b, round(turn)))
        self.assertGreater(corners, 20)
        self.assertEqual(open_, [])


class Tool(unittest.TestCase):
    OLD = {1: (0.1, 0.08), 33: (0.1, 0.1)}
    NEW = {1: (0.12, 0.12)}
    MAP = runs.Layout([{'screen': 1, 'corners': {'nw': (0, 0), 'ne': (72, 0), 'sw': (0, 48), 'se': (72, 48)}},
                       {'screen': 33, 'corners': {'nw': (0, 48), 'ne': (72, 48), 'sw': (0, 108), 'se': (72, 108)}}])

    def close(self, data):
        before = copy.deepcopy(data)
        done = runs.rescale(data, before, self.OLD, self.MAP)
        again = copy.deepcopy(data)
        self.assertEqual(runs.rescale(again, before, self.OLD, self.MAP)['houses'], 0)
        self.assertEqual(again, data)
        return done, data['screens']['1']['houses'][0]['modules']

    def ends(self, modules):
        q = [p for m in modules for p in runs.segment(m, self.NEW[1])]
        return min(q), max(q)

    def test_a_fence_keeps_its_ends_on_the_map(self):
        _, out = self.close(sets([module(FENCE, 120, 200, 0.0, 1.0), module(FENCE, 160, 200, 0.0, 1.0), module(FENCE, 200, 200, 0.0, 1.0)]))
        self.assertEqual(len(out), 4)                      # 14.4 m: four modules of 3.6 m
        a, b = self.ends(out)
        self.assertAlmostEqual(a[0], 100.0, 1)
        self.assertAlmostEqual(b[0], 220.0, 1)

    def test_a_diagonal_turns_with_the_map(self):
        yaw = math.degrees(math.atan2(0.08, 0.1))          # one pixel south for one pixel east
        _, out = self.close(sets([module(FENCE, 300, 200, yaw, 1.0)]))
        self.assertAlmostEqual(out[0]['yaw'], 45.0, 1)

    def test_a_deck_widens_and_its_dry_ground_too(self):
        _, data = None, sets([module(DECK, 300, 100, 90.0, 1.0, 1.5), module(DECK, 300, 131.25, 90.0, 1.0, 1.5)],
                             [{'px': [300, 115.6], 'yaw': 0.0, 'rect_cm': [-100.0, -250.0, 100.0, 250.0]}])
        done, out = self.close(data)
        self.assertEqual(done['footprints'], 1)
        self.assertAlmostEqual(out[0]['scale'][1], 1.8, 3)
        self.assertEqual(data['screens']['1']['footprints'][0]['rect_cm'], [-120.0, -375.0, 120.0, 375.0])

    def test_two_decks_a_step_apart_meet(self):
        done, out = self.close(sets([module(DECK, 300, 100, 90.0, 1.0, 1.5), module(DECK, 300, 136.25, 90.0, 1.0, 1.5)]))
        self.assertEqual(done['deck_gaps'], 1)
        for m, o in zip(out, out[1:]):
            self.assertLess(joint(runs.deck_ends(m, 1, self.MAP), runs.deck_ends(o, 1, self.MAP)), 0.02)

    def test_a_castle_wall_stays_square_with_its_stubs_and_does_not_outgrow_them(self):
        # one wall of 10 m whose stubs stand 1.25 m inside its ends
        _, out = self.close(sets([module(WALL, 300, 200, 0.0, 1.265), module(WALL, 262.5, 200, 90.0, 0.3125), module(WALL, 337.5, 200, 90.0, 0.3125)]))
        self.assertAlmostEqual(out[0]['scale'][0] * 8.0, 75 * 0.12 + 2.5, 2)
        self.assertEqual([m['yaw'] for m in out], [0.0, 90.0, 90.0])
        self.assertEqual([m['scale'][0] for m in out[1:]], [0.3125, 0.3125])

    def test_a_module_that_is_not_the_old_one_is_left_alone(self):
        data = sets([module(FENCE, 120, 200, 0.0, 1.2)])
        before = sets([module(FENCE, 120, 200, 0.0, 1.0)])
        kept = copy.deepcopy(data)
        self.assertEqual(runs.rescale(data, before, self.OLD, self.MAP)['houses'], 0)
        self.assertEqual(data, kept)


if __name__ == '__main__':
    unittest.main()
