"""The smashed barrel must fit both a placed floor prop and a saved picture."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts/tests'))
from test_dining_oak import geometry, vertices

ART = ROOT/'SourceAssets/Art'
KIT = ART/'Stonebrook/Refinements/Cooper'
SOURCE = ART/'PhotorealPass/Unclaimed/barrel_broken/Barrel_Smashed'
MESH = 'SM_Barrel_Smashed_PR'
DEST = '/Game/Dink/Props/Stonebrook/Cooper/' + MESH


class Cooperage(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads((KIT/'art_manifest.json').read_text())['assets'][MESH]
        cls.geometry = geometry(KIT/cls.record['fbx'])

    def test_original_bounds_and_source_hull(self):
        old = geometry(SOURCE/(MESH+'.fbx'))
        hull = 'UCX_'+MESH+'_01'
        self.assertEqual(set(self.geometry),{MESH,hull})
        self.assertEqual(self.record['source_hulls'],1)
        self.assertEqual(self.record['collision_hulls'],0)
        self.assertTrue(self.record['render_only'])
        ref,now = vertices(old[MESH]),vertices(self.geometry[MESH])
        for end in ('min','max'):
            np.testing.assert_allclose(getattr(ref,end)(0),getattr(now,end)(0),atol=1e-6)
        np.testing.assert_allclose(vertices(old[hull]),vertices(self.geometry[hull]),atol=1e-6)
        self.assertEqual(old[hull].first('PolygonVertexIndex').props[0],
                         self.geometry[hull].first('PolygonVertexIndex').props[0])

    def test_triangles_grain_and_wear(self):
        geo = self.geometry[MESH]
        indices = np.array(geo.first('PolygonVertexIndex').props[0]).reshape(-1,3)
        self.assertEqual(len(indices),self.record['triangles'])
        self.assertLessEqual(len(indices),6000)
        self.assertTrue((indices[:,2]<0).all())
        indices[:,2] = ~indices[:,2]
        points = vertices(geo)[indices]
        edges = points[:,1:]-points[:,:1]
        self.assertGreater(np.linalg.norm(np.cross(edges[:,0],edges[:,1]),axis=1).min(),1e-9)
        base,mask = geo.find('LayerElementUV')
        coords = np.array(base.first('UV').props[0]).reshape(-1,2)
        uv = coords[np.asarray(base.first('UVIndex').props[0]).reshape(-1,3)]
        self.assertEqual(len(uv),len(points))
        self.assertGreater(np.abs(np.linalg.det(uv[:,1:]-uv[:,:1])).min(),1e-10)
        wear = np.array(mask.first('UV').props[0]).reshape(-1,2)
        self.assertGreater(np.ptp(wear[:,0]),.5)

    def test_shared_materials_and_instancing(self):
        package = ROOT/'Content'/(DEST[6:]+'.uasset')
        self.assertEqual(self.record['content_path'],DEST)
        self.assertEqual(set(self.record['materials']),
                         {'MI_S440_WorkedOak','MI_S440_CutEnds','MI_S440_WornIron'})
        for slot in self.record['materials']:
            path = 'Dink/Materials/Stonebrook440/'+slot
            self.assertIn(('/Game/'+path).encode(),package.read_bytes())
            self.assertIn(b'bUsedWithInstancedStaticMeshes',(ROOT/'Content'/(path+'.uasset')).read_bytes())
        self.assertEqual(len(self.record['textures']),9)
        for key,rel in self.record['textures'].items():
            self.assertEqual(key,Path(rel).stem)
            self.assertEqual((KIT/rel).read_bytes()[:8],b'\x89PNG\r\n\x1a\n')

    def test_broken_family_preserves_intact_fit(self):
        data = json.loads((ROOT/'Content/Dink/Data/Art/families.json').read_text())
        intact, = [x for x in data['families'] if x['family']=='barrel']
        broken, = [x for x in data['families'] if x['family']=='barrel_broken']
        self.assertEqual(broken['mesh'],DEST+'.'+MESH)
        self.assertEqual(broken['fit'],'none')
        self.assertEqual(self.record['reference_frames'],[6])
        self.assertIn('/PhotorealBarrelV1/SM_Barrel_Oak_01.',intact['mesh'])
        self.assertEqual({x['mesh'] for x in data['collision_fit']['origins'] if x['family']=='barrel'},
                         {intact['mesh']})
