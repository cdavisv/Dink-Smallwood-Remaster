"""Room finishes must cover every open pixel and respect the original door triggers."""
import json
from pathlib import Path
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ENV = ROOT / 'Content/Dink/Data/Environment'


def read(path):
    return json.loads(path.read_text())


class RoomEdges(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rooms = read(ENV / 'environment.json')['indoor']['room_edges']['rooms']
        cls.screens = read(ENV / 'ground_classes.json')['screens']
        cls.bundle = ROOT / 'ImportData'

    def test_coverage(self):
        indoor = {k for k, row in self.screens.items() if row['indoor'] and 'void' in row['classes']}
        self.assertEqual(indoor, set(self.rooms) | {'1'})  # separately authored house
        self.assertEqual({'133', '197'}, {k for k, v in self.rooms.items() if v.get('empty')})
        exterior = {k: row['layer_of']['void'] for k, row in self.screens.items()
                    if not row['indoor'] and 'void' in row['classes']}
        self.assertEqual(exterior, {'145': 'ForestFloor', '256': 'CaveRock'})
        for k, row in self.screens.items():
            if not row['indoor']:
                self.assertNotIn('DungeonMasonry', row['layers'], k)

    def test_floor_covers_walkable_pixels(self):
        collision = read(self.bundle / 'collision.json')['screens']
        for k, room in self.rooms.items():
            mask = np.ones((400, 600), bool)
            blocks = collision[f'SCR_{int(k):03}']
            for kind in ('solid', 'low', 'sprite', 'fill_solid', 'fill_water', 'warp'):
                for l, t, r, b in blocks[kind]:
                    mask[t:b, l:r] = False
            for field in ('room', 'wing', 'door'):
                if field in room:
                    x, y, r, b = map(int, room[field])
                    self.assertTrue(x < r and y < b, k)
                    mask[max(y, 0):b, max(x, 0):r] = False
            self.assertEqual(mask.sum(), 0, k)
        self.assertEqual(self.rooms['289']['wing'][1::2], self.rooms['290']['wing'][1::2])

    def test_doors(self):
        warps = read(self.bundle / 'warps.json')['warps']
        portals = {k: row['portal'] for k, row in self.rooms.items() if 'portal' in row}
        self.assertEqual(len(portals), 30)
        for k, (x, y, angle, width) in portals.items():
            self.assertIn(angle, (-90, 0, 90))
            self.assertGreater(width, 40)
            hits = []
            for w in warps:
                if w['src_screen'] != int(k) or not w['trigger_rect']:
                    continue
                l, t, r, b = w['trigger_rect']
                if angle == 0:
                    hits.append(l <= x <= r and t-12 <= y <= b+12)
                else:
                    hits.append(t <= y <= b and l-12 <= x <= r+12)
            self.assertTrue(any(hits), k)

    def test_kit(self):
        kit = ROOT / 'SourceAssets/Art/PhotorealPass/Thresholds'
        modules = read(kit / 'manifest.json')['modules']
        self.assertEqual({m['name'] for m in modules}, {'SM_Threshold_'+s for s in ('Oak', 'Abbey', 'Carved')})
        for m in modules:
            self.assertTrue((kit / m['fbx']).is_file())
            a, b, c = (m[f'lod{i}_triangles'] for i in range(3))
            self.assertTrue(2500 >= a > b > c > 0)
            self.assertEqual(m['materials'][1], 'MI_Shaft_Shadow')
            self.assertEqual(m['open_edges'] + m['collision_hulls'], 0)

    def test_west_doors_and_cobbler_passage(self):
        bindings = read(ENV.parent / 'Art/families.json')['families']
        strips = next(row for row in bindings if row['family'] == 'int_wall_plaster_side')
        placements = {row['id']: row for row in read(self.bundle / 'placements.json')['placements']}
        self.assertEqual(set(strips['span_cm']), set(strips['offset_cm']))
        for key, length in strips['span_cm'].items():
            place = placements[key]
            self.assertEqual(place['class_id'], strips['family'], key)
            width = place['m_per_px'] * 100
            centre = place['map_y'] + strips['offset_cm'][key][1] / width
            radius = length / (2 * width)
            opening = {3: (149, 201), 193: (171, 217), 290: (125, 214)}.get(place['screen'])
            if opening and place['map_x'] <= 108:
                self.assertTrue(centre + radius <= opening[0] or centre - radius >= opening[1], key)
        # The booth exit shares its corridor with the 38 px passage into 290.
        _, y, yaw, span = self.rooms['289']['portal']
        self.assertEqual(yaw, -90)
        self.assertLess(y + span * 3.77 / 6.4, 189)  # whole arch, including both posts
