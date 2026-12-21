"""Guard the common body LOD and texture failures and check the installed ground under the pools."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

PROJECT = Path(__file__).resolve().parents[2]
KIT = PROJECT / 'SourceAssets/Art/PhotorealPass/Corpses'
sys.path.insert(0, str(PROJECT / 'Scripts'))


class BodyFit(unittest.TestCase):
    def test_three_reductions_keep_pose_and_bake(self):
        names = ['Dink_Dead'] + ['Corpse_' + kind for kind in (
            'Girl', 'Maiden', 'Merchant', 'Merchant_Green', 'Mother', 'Mother_Joppa', 'Peasant', 'Soldier')]
        for name in names:
            with self.subTest(name=name):
                meta = json.loads((KIT / name / 'manifest.json').read_text())
                self.assertEqual([row['lod'] for row in meta['lods']], [0, 1, 2])
                a, b, c = (row['triangles'] for row in meta['lods'])
                self.assertEqual(meta['lod0_triangles'], a)
                self.assertTrue(20000 >= a > b > c > 100)
                self.assertTrue(all(row['body_bounds_change_cm'] <= .1 for row in meta['lods']))
                self.assertGreater(meta['bake_stats']['albedo_luma_srgb']['p99'], 50)
                if name in ('Dink_Dead', 'Corpse_Soldier'):
                    self.assertGreater(meta['body_uv_area'], .2)

    def test_ground_supports_whole_sheet(self):
        try:
            import PIL  # noqa: F401
        except ImportError:
            self.skipTest('Pillow unavailable')
        import export_landforms as lf
        data = PROJECT / 'ImportData'
        if not (data / 'placements.json').exists():
            self.skipTest('Original placement bundle unavailable')
        grids = lf.installed_grids(PROJECT / 'Content/Dink/Data/Environment')
        screens = {s['screen']: s for s in json.loads((data / 'screens.json').read_text())['screens']}
        placements = {p['id']: p for p in json.loads((data / 'placements.json').read_text())['placements']}
        self.assertEqual(len(lf.POOL_BEDS), 9)
        v, u = np.mgrid[0:1:complex(lf.GH), 0:1:complex(lf.GW)]
        u, v = u[..., None], v[..., None]
        for key, (half, z) in lf.POOL_BEDS.items():
            p = placements[key]
            screen = p['screen']
            nw, ne, sw, se = (np.array(screens[screen]['corners'][k]) for k in ('nw', 'ne', 'sw', 'se'))
            xy = (1-v)*((1-u)*nw + u*ne) + v*((1-u)*sw + u*se)
            centre = np.array(p['world']) + [p['card']['offset_x_m'], 0.]
            # For each cell that crosses the sheet, test all four samples used to interpolate it.
            corners = np.array([xy[dy:dy+lf.GH-1, dx:dx+lf.GW-1] for dy in (0, 1) for dx in (0, 1)])
            under = ((corners.min(0) <= centre+half) & (corners.max(0) >= centre-half)).all(axis=2)
            self.assertTrue(under.any(), key)
            for dy in (0, 1):
                for dx in (0, 1):
                    h = grids[screen][dy:dy+lf.GH-1, dx:dx+lf.GW-1][under]
                    self.assertLess(np.max(np.abs(h-z)), .00051, key)
