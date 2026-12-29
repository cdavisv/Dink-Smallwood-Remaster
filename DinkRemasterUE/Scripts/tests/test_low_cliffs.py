"""Profiles of the smaller mainland scarps and their clearance from the walkable map."""
import hashlib
import json
import math
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
import low_cliffs as cliffs
import scarps

SOURCE = ROOT/'SourceAssets/Art/PhotorealPass/LowCliffs'
ENV = ROOT/'Content/Dink/Data/Environment'


class FittedCliffChecks:
    @classmethod
    def setUpClass(cls):
        cls.source = SOURCE.parent / cls.kit
        cls.models = {m['screen']:m for m in cliffs.read(cls.source/'manifest.json')['modules']}

    def test_mesh_contract(self):
        rows = cliffs.read(ENV.parent/'Art/structure_sets.json')['screens']
        installed = {int(n):h for n,row in rows.items() for h in row['houses'] if h['kind']==self.kind}
        self.assertEqual(installed.keys(),self.models.keys())
        self.assertEqual(len(installed),self.expected)
        for n,m in self.models.items():
            house = installed[n]
            self.assertFalse(house['hide'])
            self.assertEqual(house['modules'],[dict(mesh='/Game/Dink/Photoreal/Structures/'+m['name'],
                px=m['px'],offset_cm=[0,0,0],yaw=0,scale=[1,1,1])])
            self.assertTrue(all(p%10==0 for p in m['px']))
            self.assertEqual(m['collision_hulls'],0)
            self.assertEqual(m['open_edges'],0)
            self.assertTrue(0<m['lod2_triangles']<m['lod1_triangles']<m['lod0_triangles']<=self.lod0_limit)
            self.assertLessEqual(m['lod1_triangles'],3000)
            self.assertTrue((self.source/m['fbx']).is_file())
            asset = ROOT/'Content/Dink/Photoreal/Structures'/(m['name']+'.uasset')
            self.assertLessEqual(m['max_shallow_sample_m'],.071)
            for material in m['materials']:
                self.assertIn(material.encode(),asset.read_bytes())

    def test_footprints_and_survey_inputs(self):
        if not (cliffs.default_data_repo(ROOT)/'tools/analyse/out/connectivity.json').is_file():
            self.skipTest('Original connectivity data needed for the scarp footprint test')
        checked = set()
        for n,paint,free,closed,info in self.profiles():
            checked.add(n)
            self.assertEqual(hashlib.sha256(json.dumps(info,sort_keys=True).encode()).hexdigest(),
                             self.models[n]['fit_sha256'], f'Rebuild {self.kit} on {n}')
            for x,y,a,b,angle,h,count,seed in info['stones']:
                self.assertTrue(paint[y,x])
                c,sn = math.cos(angle),math.sin(angle)
                r = math.ceil(a*1.17)+1
                area = np.s_[max(0,y-r):y+r+1,max(0,x-r):x+r+1]
                yy,xx = np.ogrid[:400,:600]
                u,v = xx[:,area[1]]-x,yy[area[0]]-y
                footprint = np.hypot((c*u+sn*v)/a,(c*v-sn*u)/b)<=1.17
                self.assertTrue(free[area][footprint].all(), (n,x,y))
                if h>.052:
                    self.assertTrue(closed[area][footprint].all(), (n,x,y))
        self.assertEqual(checked,set(self.models))


class LowCliffs(FittedCliffChecks,unittest.TestCase):
    kind,kit,expected = 'low-cliffs','LowCliffs',83
    lod0_limit = 10000   # kit_piece hard cap, including rounded shoulders

    def profiles(self):
        grids = cliffs.installed_grids(ENV)
        for n,s,paint,mineral,free,closed in cliffs.sites():
            stones = cliffs.fit(n,paint,mineral,free,closed)
            grid = grids.get(n,np.zeros((41,61)))
            info = dict(corners=s['corners'],bed_mm=np.rint(grid*1000).astype(int).tolist(),stones=stones)
            yield n,paint,free,closed,info


class Scarps(FittedCliffChecks,unittest.TestCase):
    kind,kit,expected = 'scarps','Scarps',104
    lod0_limit = 3000

    def test_woodland_path_and_rocky_grass_use_separate_parts_of_the_mask(self):
        bundle = ROOT/'ImportData'
        if not (bundle/'screens.json').is_file():
            self.skipTest('Exported terrain masks needed to verify material splits')
        screen = next(s for s in cliffs.read(bundle/'screens.json')['screens'] if s['screen']==184)
        facts = cliffs.read(ENV/'ground_classes.json')['screens']['184']
        path = facts['regional_layers']['EarthPath']
        self.assertEqual((path['north_of'],path['channel']),(160,'RockyGrass'))
        self.assertFalse(facts['merged'] or facts['dropped'])
        layers,_ = scarps.weights(bundle,screen)
        band = layers[path['channel']]
        cut = round((len(band)-1)*path['north_of']/400)
        self.assertGreater(band[:cut].max(),.9)
        self.assertGreater(band[cut:].max(),.9)
        self.assertLessEqual(band[cut-2:cut+3].max(),.01)

    def test_sandstone_slot_has_a_clear_split(self):
        bundle = ROOT/'ImportData'
        if not (bundle/'screens.json').is_file():
            self.skipTest('Exported terrain masks needed to verify material splits')
        screens = {s['screen']:s for s in cliffs.read(bundle/'screens.json')['screens']}
        # DinkLandforms::SplitBank puts the join inside an unpainted channel.
        for n,axis,px,span in [(252,1,160,600),(275,0,80,400),(276,0,240,400),(277,0,240,400)]:
            layers,_ = scarps.weights(bundle,screens[n])
            band = np.moveaxis(layers['GraniteScree'],axis,0)
            cut = round((len(band)-1)*px/span)
            self.assertGreater(band[:cut].max(),.5,n)
            self.assertGreater(band[cut:].max(),.5,n)
            self.assertAlmostEqual(band[cut-2:cut+3].max(),0.,places=12,msg=str(n))

    def test_contour_angles_match_scalar_rounding(self):
        # Include the shallow eastward gradient at (478, 10) on screen 180.
        gx, gy = np.mgrid[-6:7, -6:7].astype(np.float32)
        gx[0, 0], gy[0, 0] = .001981616, .091319084
        expected = np.array([math.atan2(y, x) for x, y in zip(gx.flat, gy.flat)],
                            dtype=np.float32).reshape(gx.shape) + np.float32(math.pi / 2)
        np.testing.assert_array_equal(scarps.contour_angle(gx, gy), expected, strict=True)

    def test_chasm_vertices_on_both_sides_of_a_screen_boundary(self):
        profile = np.zeros((641,961),dtype=np.uint8)
        profile[35,120] = 1
        for n,x in [(25,595),(26,0)]:
            allowed = scarps.chasm_ground(profile,n)
            self.assertEqual(allowed.shape,(400,600))
            self.assertEqual(np.count_nonzero(~allowed),50)
            self.assertFalse(allowed[170:180,x:x+5].any())
        self.assertTrue(scarps.chasm_ground(profile,27).all())

    def profiles(self):
        for n,s,key,material,scales,grid,paint,rock,free,pocket,grain,seam in scarps.profiles():
            stones = cliffs.fit(n,paint,rock,free,pocket,scales=scales,grain=grain,seam=seam)
            info = dict(corners=s['corners'],bed_mm=np.rint(grid*1000).astype(int).tolist(),
                        stones=stones,region=key,material=material)
            self.assertTrue(stones,n)
            self.assertEqual(self.models[n]['materials'],[material])
            yield n,paint,free,pocket,info
