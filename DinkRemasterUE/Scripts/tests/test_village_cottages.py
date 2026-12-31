"""The map's repeated drawings share a single house and a usable front door."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
KIT = '/Game/Dink/Photoreal/Structures/'
DOORS = {'S274_P07': 5, 'S350_P09': 289, 'S409_P16': 2, 'S497_P12': 66,
         'S619_P09': 161, 'S734_P31': 290}


class VillageCottages(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads((ROOT/'Content/Dink/Data/Art/structure_sets.json').read_text())['screens']
        cls.homes = [(int(k), h) for k, r in cls.rows.items() for h in r['houses']
                     if h['modules'] and h['modules'][0]['mesh'] in {
                         KIT+'SM_Cottage_Thatched_'+f+'_PR' for f in ('Small', 'Large', 'LShape')}]
        cls.corners = {s['screen']: s['corners'] for s in json.loads(
            (ROOT/'ImportData/screens.json').read_text())['screens']}

    def point(self, screen, mod):
        u, v = mod['px'][0]/600, mod['px'][1]/400
        weights = dict(nw=(1-u)*(1-v), ne=u*(1-v), sw=(1-u)*v, se=u*v)
        return [100*sum(self.corners[screen][k][i]*w for k, w in weights.items())
                + mod['offset_cm'][i] for i in (0, 1)]

    def test_shared_roofs(self):
        self.assertEqual(len(self.homes), 12)
        links = {'S350_cottage1': [318, 349], 'S469_cottage6': [437, 468, 470, 501],
                 'S501_cottage1': [469, 500], 'S619_cottage2': [587, 618]}
        for owner, screens in links.items():
            self.assertIn(owner, {h['id'] for n, h in self.homes})
            for n in screens:
                row = self.rows[str(n)]
                twin, = [h for h in row['houses'] if h.get('twin_of') == owner]
                self.assertFalse(twin['modules'])
                self.assertTrue(twin['hide'])
                for pid in twin['hide']:
                    self.assertEqual(row['stands_for'][pid], owner)
        for n, count in {318:0, 349:0, 437:0, 468:0, 469:1, 470:0,
                         500:1, 501:2, 587:0, 618:1}.items():
            self.assertEqual(len(self.rows[str(n)]['footprints']), count)

    def test_door_assemblies(self):
        for n, house in self.homes:
            with self.subTest(door=house['door']):
                body, leaf, frame = house['modules'][:3]
                self.assertEqual(leaf['mesh'], KIT+'SM_Cottage_Door_PR')
                self.assertEqual(frame['mesh'], KIT+'SM_Threshold_Oak')
                self.assertEqual(leaf['yaw'], body['yaw'])
                self.assertEqual(frame['yaw'], 180)
                lx, ly = self.point(n, leaf)
                x, y = self.point(n, frame)
                self.assertAlmostEqual(lx + 72*leaf['scale'][0], x, delta=.1)
                self.assertAlmostEqual(y-ly, 4, delta=.1)
                self.assertEqual(frame['scale'][2], leaf['scale'][2])
                a, b = self.point(n, body)
                style = body['mesh'].split('_')[-2]
                front, windows = {'Small': (275, [-170,170]), 'Large': (325, [-300,0,300]),
                                  'LShape': (540, [230])}[style]
                self.assertAlmostEqual(ly - b, front + 10, delta=.1)
                sx = body['scale'][0]
                for window in windows:
                    self.assertGreater(abs(x - a - window*sx), 101*sx + 188.5*frame['scale'][0])

    def test_real_warps(self):
        warps = {w['placement']: w for w in json.loads((ROOT/'ImportData/warps.json').read_text())['warps']}
        found = {}
        for n, house in self.homes:
            key = house['door']
            if key not in warps:
                continue
            warp = warps[key]
            found[key] = warp['dst_screen']
            self.assertEqual(n, warp['src_screen'])
            x0, _, x1, y1 = warp['trigger_rect']
            target = self.point(n, dict(px=[(x0+x1)/2, y1-5], offset_cm=(0,0)))
            leaf = house['modules'][1]
            x, y = self.point(n, leaf)
            self.assertAlmostEqual(x + 72*leaf['scale'][0], target[0], delta=.1)
            self.assertAlmostEqual(y, target[1], delta=.1)
        self.assertEqual(found, DOORS)
