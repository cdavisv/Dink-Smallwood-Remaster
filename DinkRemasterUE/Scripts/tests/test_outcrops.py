"""Check the whole stone footprint against the original closed pockets, including seams."""
import json
import math
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
import outcrops as oc  # noqa: E402

ART = ROOT/'Content/Dink/Data/Art'
KIT = ROOT/'SourceAssets/Art/PhotorealPass/Outcrops'


class Outcrops(unittest.TestCase):
    def test_seam_gap_and_interior_entry(self):
        hard = np.zeros((60,100),bool)
        hard[[5,55],10:90] = True
        hard[5:56,[10,89]] = True
        rock = np.ones_like(hard)
        protected = np.zeros_like(hard)
        self.assertFalse(oc.sealed_rock(hard[:,:50],rock[:,:50],protected[:,:50]).any())
        closed = oc.sealed_rock(hard,rock,protected)
        self.assertEqual(closed.sum(),49*78)
        protected[20,25] = True
        self.assertFalse(oc.sealed_rock(hard,rock,protected).any())
        protected[:] = False
        hard[55,50] = False
        self.assertFalse(oc.sealed_rock(hard,rock,protected).any())

    def test_models(self):
        models = json.loads((KIT/'manifest.json').read_text())['modules']
        self.assertEqual(len(models),6)
        for m in models:
            self.assertTrue((ROOT/'Content/Dink/Photoreal/Structures'/(m['name']+'.uasset')).is_file())
            self.assertTrue((KIT/m['fbx']).is_file())
            self.assertTrue(m['camera_hull'])
            self.assertEqual((m['collision_hulls'],m['open_edges']),(0,0))
            a,b,c = (m[f'lod{i}_triangles'] for i in range(3))
            self.assertTrue(3000>=a>b>c>0)

    def test_every_installed_disc_fits_inside_the_outline(self):
        models = {m['name']:m for m in json.loads((KIT/'manifest.json').read_text())['modules']}
        screens = {s['screen']:s for s in json.loads((ROOT/'ImportData/screens.json').read_text())['screens']}
        collision = json.loads((ROOT/'ImportData/collision.json').read_text())['screens']
        actors = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
        data = json.loads((ART/'structure_sets.json').read_text())['screens']
        installed = {}
        for key,row in data.items():
            for h in row['houses']:
                if h['kind']=='outcrops':
                    self.assertNotIn(int(key),installed)
                    self.assertEqual(h['hide'],[])
                    installed[int(key)] = h['modules']
        self.assertEqual(len(installed),61)
        self.assertTrue({288,320,395,427,428,562,563}<=installed.keys())
        self.assertFalse({58,276,277,348,349}&installed.keys())
        used = set()
        for group,(mask,_,boxes) in oc.terrain_inputs(ROOT.parent,screens,collision,actors):
            scale = oc.minimum_scale(group)
            for n,(left,top) in boxes.items():
                for p in installed.pop(n,[]):
                    x,y = p['px']
                    self.assertTrue(0<=x<600 and 0<=y<400)
                    x,y = x+left,y+top
                    name = p['mesh'].split('/')[-1]
                    used.add(name)
                    w,d,_ = models[name]['dimensions_m']
                    sx,sy,sz = p['scale']
                    self.assertTrue(min(sx,sy,sz)>0)
                    self.assertEqual(p['offset_cm'][:2],[0,0])
                    self.assertLess(p['offset_cm'][2],0)
                    r = math.hypot(w*sx,d*sy)/(2*scale)
                    b = math.ceil(r)
                    self.assertGreaterEqual(min(x,y,mask.shape[1]-1-x,mask.shape[0]-1-y),b)
                    yy,xx = np.ogrid[-b:b+1,-b:b+1]
                    inside = mask[y-b:y+b+1,x-b:x+b+1]
                    self.assertTrue(inside[xx**2+yy**2<=r*r].all(), (n,p))
        self.assertEqual(installed,{})
        self.assertEqual(set(models),used)
