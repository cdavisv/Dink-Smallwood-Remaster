"""Open granite, its gameplay clearance and the three authored detail levels."""
import hashlib
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
from export_landforms import installed_grids
from rock_beds import DOMES, SCREENS, outlines, protected, rock_beds, survey
from remaster_paths import default_data_repo

BUNDLE = ROOT/'ImportData'
ENV = ROOT/'Content/Dink/Data/Environment'
KIT = ROOT/'SourceAssets/Art/PhotorealPass/RockBeds'


def read(path):
    return json.loads(path.read_text())


class RockBeds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.screens = {s['screen']:s for s in read(BUNDLE/'screens.json')['screens']}
        cls.placements = read(BUNDLE/'placements.json')['placements']
        cls.warps = read(BUNDLE/'warps.json')['warps']
        cls.beds = {m['screen']:m for m in read(KIT/'manifest.json')['modules']}

    def test_only_open_granite_and_no_new_blockers(self):
        classes = read(ENV/'ground_classes.json')['screens']
        sets = read(ENV.parent/'Art/structure_sets.json')['screens']
        painted = {int(n) for n,row in classes.items() if row['classes'].get('rock_mass')}
        def using(kind):
            return {int(n) for n,row in sets.items() if any(h['kind']==kind for h in row['houses'])}
        self.assertEqual(set(SCREENS), painted - using('outcrops'))
        self.assertEqual(using('rock-beds'), set(SCREENS))
        self.assertEqual(set(self.beds), set(SCREENS))
        for n, bed in self.beds.items():
            name = f'SM_RockBed_{n:03}'
            self.assertEqual(name, bed['name'])
            self.assertEqual((0,0), (bed['open_edges'], bed['collision_hulls']))
            self.assertTrue(0 < bed['lod2_triangles'] < bed['lod1_triangles'] < bed['lod0_triangles'] <= 3000)
            self.assertTrue((KIT/bed['fbx']).is_file())
            asset = ROOT/'Content/Dink/Photoreal/Structures'/(name+'.uasset')
            self.assertIn(bed['materials'][0].encode(), asset.read_bytes())
            house, = [h for h in sets[str(n)]['houses'] if h['kind']=='rock-beds']
            self.assertEqual(house['hide'], [])
            self.assertEqual(house['modules'], [dict(mesh='/Game/Dink/Photoreal/Structures/'+name,
                                                   px=bed['px'], offset_cm=[0,0,0], yaw=0, scale=[1,1,1])])

    def test_grades_seams_and_actor_space(self):
        installed = installed_grids(ENV)
        after = dict(installed)
        rock_beds(after, BUNDLE, self.screens, self.placements)
        blank = {n:np.zeros_like(installed[n]) for n in SCREENS}
        rock_beds(blank, BUNDLE, self.screens, self.placements)
        for group in DOMES:
            for n in group:
                np.testing.assert_array_equal(np.rint(after[n]*1000), np.rint(installed[n]*1000))
            for a,b in zip(group,group[1:]):
                np.testing.assert_array_equal(installed[a][:,-1], installed[b][:,0])
            z = np.column_stack([blank[group[0]], *[blank[n][:,1:] for n in group[1:]]])
            self.assertFalse(z[[0,-1],:].any() or z[:,[0,-1]].any())
            for axis in (0,1):
                self.assertLessEqual(abs(np.diff(z, axis=axis)).max(), .177001)
            for grid in (z, z[:,::-1]):
                self.assertLessEqual(abs(grid[1:,1:]-grid[:-1,:-1]).max(), .250001)
            y,x = np.indices(z.shape)*10
            for i,j,r in protected(group, self.placements, self.warps):
                self.assertFalse(z[(x-i)**2+(y-j)**2 <= r*r].any(), (group,i,j))

    def test_blender_inputs_and_clearance(self):
        if not (default_data_repo(ROOT)/'tools/analyse/out/connectivity.json').is_file():
            self.skipTest('Original connectivity export required for the stone survey')
        data = survey(BUNDLE, ENV)
        for group in DOMES:
            field, distance = outlines(BUNDLE, group, self.screens, self.placements, self.warps)
            for j,n in enumerate(group):
                row, bed = data[n], self.beds[n]
                row['material'] = bed['materials'][0]
                digest = hashlib.sha256(json.dumps(row, sort_keys=True).encode()).hexdigest()
                self.assertEqual(digest, bed['fit_sha256'], f'Refit granite on {n}')
                for x,y,a,b,theta,h,seed in row['stones']:
                    x += j*600
                    self.assertGreater(field[y,x], .105)
                    if h > .05:
                        self.assertGreater(distance[y,x]*.91, a*1.30, (n,x,y))
