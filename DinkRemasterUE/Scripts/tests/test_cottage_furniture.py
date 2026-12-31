"""Check the actual chair backs and pillows against the starting house layout."""
import json
from math import cos, radians, sin
from pathlib import Path
import sys
import unittest

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'Scripts'))
from barrel_fbxparse import parse
import world_scale_convert_art as scale

KITS = PROJECT / 'SourceAssets/Art/Stonebrook/Refinements'


def high_vertices(kind):
    # Exclude the bedposts. Above 78 cm the remaining wood on the chair is
    # the back, and the only raised fabric on the bed is the pillow.
    kit = {'Chair': 'DiningOak', 'Bed': 'CottageBeds'}[kind]
    path = KITS / kit / f'SM_{kind}_Oak_01.fbx'
    _, nodes = parse(path)
    objects = next(n for n in nodes if n.name == 'Objects')
    mesh = next(g for g in objects.find('Geometry') if not g.props[1].startswith('UCX_'))
    coords = iter(mesh.first('Vertices').props[0])
    return [(100*x, -100*y) for x, y, z in zip(coords, coords, coords)
            if abs(x) < 1 and z > .78]


def projection(points, row, axis):
    pitch, yaw, roll = row['rotation_deg']
    if pitch or roll or row['scale'] != [1, 1, 1]:
        raise ValueError('Expected upright, full-size furniture')
    c, s = cos(radians(yaw)), sin(radians(yaw))
    return [(x*c - y*s, x*s + y*c)[axis] for x, y in points]


class CottageFurniture(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        room = json.loads((PROJECT / 'Content/Dink/Data/Art/stonebrook.json').read_text())
        cls.layout = json.loads((PROJECT / 'SourceAssets/Art/Stonebrook/room_layout.json').read_text())
        cls.elements = {r['name']: r for r in room['elements']}
        cls.props = {r['origin']: r for r in room['replacements']}
        data = json.loads((PROJECT / 'ImportData/placements.json').read_text())
        cls.placements = {p['id']: p for p in data['placements'] if p['screen'] == 1}

    def position(self, key):
        return [100*m + cm for m, cm in zip(self.placements[key]['world'], self.props[key]['offset_cm'])]

    def test_chair_backs_away_from_the_table(self):
        tx, ty = self.position('S001_P22')
        back = high_vertices('Chair')
        for name, side in [('Chair1', -1), ('Chair2', 1)]:
            with self.subTest(name=name):
                chair = self.elements[name]
                self.assertTrue(chair['mesh'].endswith('.SM_Chair_Oak_01'))
                self.assertTrue(chair['collision'])
                x, y, z = chair['world_cm']
                self.assertLess(abs(x - tx), 5)
                self.assertAlmostEqual(z, 0)
                # Table and seat half-depths in cm.
                gap = side*(y - ty) - 74.9 - 26.875
                self.assertTrue(15 < gap < 30, gap)
                self.assertGreater(min(side*d for d in projection(back, chair, 1)), 15)

    def test_pillows_at_wall_ends(self):
        aisle, _ = self.position('S001_P22')
        pillow = high_vertices('Bed')
        for key, side, script in [('S001_P23', -1, 's1-h1-1'), ('S001_P24', 1, 's1-h1-3')]:
            with self.subTest(origin=key):
                bed = self.props[key]
                self.assertTrue(bed['mesh'].endswith('.SM_Bed_Oak_01'))
                self.assertEqual(self.placements[key]['script'], script)
                self.assertGreater(side*(self.position(key)[0] - aisle), 125.5)
                self.assertGreater(min(side*d for d in projection(pillow, bed, 0)), 50)

    def test_furniture_source_and_window_alignment_survive_resizing(self):
        room = json.loads((PROJECT / 'Content/Dink/Data/Art/stonebrook.json').read_text())
        chairs = {e['name']: e for e in self.layout['elements']}
        for name in ('Chair1', 'Chair2'):
            self.assertEqual(chairs[name]['rotation_deg'], self.elements[name]['rotation_deg'])
        beds = {e['origin']: e for e in self.layout['replacements']}
        screens = json.loads((PROJECT / 'ImportData/screens.json').read_text())['screens']
        current, = [s for s in screens if s['screen'] == 1]
        small = {'corners': {'nw': [40, 50], 'ne': [66.25, 50], 'se': [66.25, 67.5], 'sw': [40, 67.5]}}
        for screen, target in [(current, small), (small, current), (current, None)]:
            daylight = {r.get('name'): r for r in room['lights']}
            props = {r['origin']: r for r in room['replacements']}
            for key, side in [('S001_P23', 'West'), ('S001_P24', 'East')]:
                row = props[key]
                actor = self.placements[key]
                origin = scale.generator_world(screen['corners'], (actor['map_x'], actor['map_y']), 0)
                expected = scale.generator_world(screen['corners'], beds[key]['source_pixel'], 0)
                self.assertEqual(row['rotation_deg'], beds[key]['rotation_deg'])
                for a, b, c in zip(origin, row['offset_cm'], expected):
                    self.assertAlmostEqual(a + b, c, places=4)
                # A plank joint runs under the exact centre of each window.
                # Keep the beds on flat oak just north of it, away from the
                # grazing highlights on the rails at the old positions.
                delta = daylight[f'Daylight_{side}Wall_4']['world_cm'][1] - expected[1]
                self.assertTrue(2 < delta < 6, delta)
            if target:
                report = dict(space=0, object=0, lights=0, warp_overrides=0, postprocess=0, ratio=[])
                scale.convert_manifest(room, {1: screen}, {1: target}, report)
