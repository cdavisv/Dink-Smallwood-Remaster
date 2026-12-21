"""Recheck mainland bank joins, the marked water openings and two offshore placement fixes."""
from collections import defaultdict
import hashlib
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
import headlands

SOURCE = ROOT/'SourceAssets/Art/PhotorealPass/Headlands'
ART = ROOT/'Content/Dink/Data/Art'


def read(path):
    return json.loads(path.read_text())


class Headlands(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.fit = headlands.sites()
        cls.models = {m['screen']:m for m in read(SOURCE/'manifest.json')['modules']}
        cls.rows = read(ART/'structure_sets.json')['screens']

    def test_every_shared_lip_uses_the_same_height_and_direction(self):
        joins = defaultdict(list)
        for n,info in self.fit.items():
            for e in info['edges']:
                side = e['side']
                a,b = headlands.edge(info['corners'],side)
                z = np.rot90(np.array(info['bed_mm']),'NESW'.index(side))[0]
                self.assertTrue(0<=e['lo']<e['hi']<=10*(len(z)-1))
                for key,i,p in [('start',0,a),('end',-1,b)]:
                    if key in e:
                        self.assertGreater(np.dot(e['normal'],e[key]),.48)
                        joins[p].append((z[i],e[key]))
        self.assertEqual(len(joins),48)
        for point,pair in joins.items():
            self.assertEqual(len(pair),2,point)
            self.assertEqual(*pair,point)

    def test_estuaries_keep_their_submerged_bed(self):
        for n,side in ((320,'E'),(765,'S'),(736,'E')):
            info = self.fit[n]
            z = np.rot90(np.array(info['bed_mm']),'NESW'.index(side))[0]
            edge, = [e for e in info['edges'] if e['side']==side]
            self.assertGreaterEqual(z[edge['lo']//10:edge['hi']//10+1].min(),-200)
            self.assertLess(z.min(),-200)
        for n,side in ((117,'N'),(298,'N'),(298,'W'),(425,'N')):
            row, = [e for e in self.fit[n]['edges'] if e['side']==side]
            self.assertLess(row['hi']-row['lo'],600 if side=='N' else 400)

    def test_coastal_assets_match_the_atlas_and_have_no_collision(self):
        installed = {int(n):h for n,row in self.rows.items() for h in row['houses'] if h['kind']=='headlands'}
        self.assertEqual(len(installed),40)
        self.assertEqual(installed.keys(),self.fit.keys())
        self.assertEqual(installed.keys(),self.models.keys())
        for n,model in self.models.items():
            signature = hashlib.sha256(json.dumps(self.fit[n],sort_keys=True).encode()).hexdigest()
            self.assertEqual(model['fit_sha256'],signature,n)
            self.assertEqual(model['materials'],self.fit[n]['materials'])
            self.assertTrue((SOURCE/model['fbx']).is_file())
            self.assertEqual(model['collision_hulls'],0)
            self.assertEqual(model['open_edges'],0)
            self.assertTrue(0<model['lod2_triangles']<model['lod1_triangles']<model['lod0_triangles']<=3000)
            self.assertEqual(installed[n]['hide'],[])
            self.assertEqual(installed[n]['modules'],[dict(mesh='/Game/Dink/Photoreal/Structures/'+model['name'],
                px=model['px'],offset_cm=[0,0,0],yaw=0,scale=[1,1,1])])

    def test_the_church_fence_stays_on_land(self):
        modules = self.rows['188']['houses'][0]['modules']
        fence = [m['px'] for m in modules if m['mesh'].endswith('/SM_Fence_SplitRail_4m_PR')]
        self.assertEqual(len(fence),25)
        self.assertTrue(all(-600<x<600 and 0<y<400 for x,y in fence))
