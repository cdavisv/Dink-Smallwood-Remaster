"""Water without collision fill, the coastal joins and the Joppa gate."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
from export_import_bundle import painted_sheet  # noqa: E402
from export_landforms import SHEET_BANKS, installed_grids, sheet_beds, sheet_bed, islet_beds, shore_samples  # noqa: E402

BUNDLE = ROOT / 'ImportData'
ENV = ROOT / 'Content/Dink/Data/Environment'


def read(path):
    return json.loads(path.read_text())


class ShallowBanks(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.screens = {s['screen']: s for s in read(BUNDLE/'screens.json')['screens']}

    def alpha(self, n):
        with Image.open(BUNDLE/self.screens[n]['ground_mask']) as im:
            return np.asarray(im.getchannel('A'))

    def test_the_unreachable_islets_keep_open_water_deep_at_the_map_boundary(self):
        grids = installed_grids(ENV)
        generated = {n:np.zeros_like(grids[n]) for n in (117,298)}
        islet_beds(generated,BUNDLE,self.screens)
        for n,bed in generated.items():
            with self.subTest(screen=n):
                self.assertFalse(self.screens[n]['reached'])
                dry = shore_samples(self.alpha(n))>=127.5
                self.assertTrue((bed[dry]==0.).all())
                self.assertTrue((np.rint(1000*grids[n])<=np.rint(1000*bed))[~dry & (bed<0.)].all())
                # A whole row or column used to rise to zero, forming a square in the sea.
                deep = grids[n][5:26,0] if n==117 else grids[n][-1,1:53]
                self.assertLessEqual(deep.max(),-1.3)
        np.testing.assert_array_equal(grids[117][-1],grids[149][0])
        np.testing.assert_array_equal(grids[298][:,-1],grids[299][:,0])

    def test_scope(self):
        rows = read(ENV/'ground_classes.json')['screens']
        self.assertEqual(set(SHEET_BANKS), {int(n) for n, r in rows.items() if r.get('water_tiles')})
        coll = read(BUNDLE/'collision.json')['screens']
        for n in SHEET_BANKS:
            self.assertFalse(coll[f'SCR_{n:03}']['fill_water'])
        self.assertEqual(self.alpha(353).max(), 0)
        self.assertEqual(self.screens[353]['water_sea_patch'], [1.]*9)

    def test_blue_only_near_water(self):
        tiles = np.zeros((400,600), bool)
        tiles[:50, :50] = True
        paint = Image.new('RGB', (600,400), (160, 146, 99))
        paint.paste((60,85,180), (0,0,100,30))
        paint.paste((60,85,180), (300,120,400,250))
        wet = painted_sheet(paint, tiles)
        self.assertTrue(wet[2,17])  # spill over the edge of the first tile
        self.assertFalse(wet[12,3])
        self.assertFalse(wet[:,24:].any())

    def test_joins_and_inlet(self):
        def top(n):
            a = self.alpha(n) < 128
            return np.where(a.any(0), a.argmax(0), a.shape[0])
        joppa = top(385)
        self.assertTrue((joppa[52:69] == 0).all())
        self.assertTrue((self.alpha(385)[14:24, 51:70] > 128).all())
        # The narrowing of the river must span several metres, not one texel.
        river = top(465)[:26]
        self.assertGreaterEqual(int(river[-1]-river[0]), 5)
        self.assertLessEqual(abs(np.diff(river)).max(), 2)
        marsh = top(633)[69:]
        self.assertGreater(int(marsh[0]-marsh[-1]), 7)
        self.assertLessEqual(abs(np.diff(marsh)).max(), 2)

    def test_no_sand_spur_at_river_join(self):
        # Between the two banks the channel stays deep across the join,
        # including the filled neighbour's last few texels.
        l, r = self.alpha(464), self.alpha(465)
        np.testing.assert_array_equal(l[:, -1], r[:, 0])
        channel = np.column_stack((l[:, -4:], r[:, :4]))
        self.assertLess(channel[33:43].max(), 10)

    def test_bed_repeatable_and_shared_edges_unchanged(self):
        installed = installed_grids(ENV)
        grids = dict(installed)
        sheet_beds(grids, BUNDLE, self.screens)
        np.testing.assert_array_equal(grids[464][:,-1], grids[465][:,0])
        np.testing.assert_array_equal(grids[633][:,-1], grids[634][:,0])
        np.testing.assert_array_equal(grids[704][-1], grids[736][0])
        for n in set(SHEET_BANKS) | {464, 634, 704}:
            np.testing.assert_array_equal(np.rint(installed[n]*1000), np.rint(grids[n]*1000))
        for n in SHEET_BANKS:
            src = np.full_like(grids[n], .008)
            fit = sheet_bed(src, self.alpha(n))
            np.testing.assert_array_equal(src[[0,-1]], fit[[0,-1]])
            np.testing.assert_array_equal(src[:,[0,-1]], fit[:,[0,-1]])
            self.assertGreaterEqual(fit.min(), -.25)
            self.assertLess(fit.min(), -.015)
        self.assertEqual({n for n in installed if installed[n] is not grids[n]}, set(SHEET_BANKS) | {464, 634, 704})

    def test_joppa_origins_and_gate(self):
        rows = read(ENV.parent/'Art/structure_sets.json')['screens']
        origins = read(BUNDLE/'placements.json')['placements']
        n_arch = 0
        for n in (385,386,387,388,417,420,449,450,451,452):
            row = rows[str(n)]
            wall, = [h for h in row['houses'] if h['kind'] == 'seawall']
            pieces = [p for p in origins if p['screen']==n and p['seq']==80]
            self.assertFalse(any(p['script'] or p['vision'] or p['is_warp'] for p in pieces))
            self.assertCountEqual([p['id'] for p in pieces], wall['hide'])
            for key in wall['hide']:
                self.assertEqual(row['stands_for'][key], wall['id'])
            for m in wall['modules']:
                if m['mesh'].endswith('_Curve'):
                    parts = m['player_hulls_cm']
                    self.assertEqual(len(parts), 6)
                    for i in range(5):
                        self.assertEqual(parts[i][1:3], parts[i+1][::3])
                if m['mesh'].endswith('_Arch'):
                    left, right = m['player_hulls_cm']
                    self.assertLess(max(x for x,y in left), 65)
                    self.assertGreater(min(x for x,y in right), 185)
                    n_arch += 1
                    self.assertEqual(n, 451)
                    self.assertAlmostEqual(m['px'][0]+125*m['scale'][0]/11.5, 250., places=3)
        self.assertEqual(n_arch, 2)
