"""The authored stream vegetation, lower detail meshes and dry lane in Stonebrook."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts/tests'))
from test_dining_oak import geometry, vertices
from fit_stream_plants import fit

KIT = ROOT/'SourceAssets/Art/StonebrookFields/WaterPlants'
ART = ROOT/'Content/Dink/Data/Art'
SLOT = 'MI_Veg_GroundCover'


class StreamPlants(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.assets = json.loads((KIT/'art_manifest.json').read_text())['assets']
        cls.shore = json.loads((KIT.parent/'ShorePlants/art_manifest.json').read_text())['assets']
        cls.field = json.loads((ART/'stonebrook_fields_471.json').read_text())

    def test_original_frames_and_no_collision(self):
        refs = json.loads((KIT.parent/'inventory_471.json').read_text())['placements']
        wet = {r['name']:r for r in self.field['elements'] if 'StreamPlant' in r['mesh']}
        self.assertEqual(len(wet), 3)
        self.assertEqual(len(self.assets), 3)
        self.assertEqual(self.field['preserve_low_collision_screens'], [471])
        for sprite in refs[4:7]:
            name = f"SM_StreamPlant_{sprite['frame']:02}"
            record = self.assets[name]
            self.assertEqual(sprite['seq'], 65)
            self.assertEqual(record['reference_frames'], [sprite['frame']])
            self.assertEqual(record['origin'], sprite['id'])
            self.assertEqual(record['families'], [sprite['class_id']])
            self.assertEqual(record['collision_hulls'], 0)
            plant = wet[sprite['id']+'_Grass']
            self.assertEqual(plant['mesh'], record['content_path']+'.'+name)
            self.assertEqual(plant['scale'], [1,1,1])
            self.assertEqual(plant['world_cm'][2], -80.)
            self.assertFalse(plant['collision'])
            self.assertIs(plant['can_affect_navigation'], False)

    def test_fans_keep_blades_and_pinned_roots_at_each_distance(self):
        self.assertEqual(set(self.shore), {f'SM_StreamPlant_{i:02}' for i in (2,3,4)})
        for name, record in (self.assets | self.shore).items():
            count = {1:70, 2:14, 3:54, 4:12, 5:12, 6:14}[record['reference_frames'][0]]
            self.assertEqual([lod['lod'] for lod in record['lods']], [0,1,2])
            previous = 8001
            for lod in record['lods']:
                folder = KIT if name in self.assets else KIT.parent/'ShorePlants'
                model = geometry(folder/lod['fbx'])
                self.assertEqual(list(model), [name+'_LOD'+str(lod['lod'])])
                part, = model.values()
                xyz = vertices(part)
                np.testing.assert_allclose(np.ptp(xyz,0), record['dimensions_m'], atol=.024)
                self.assertAlmostEqual(xyz[:,2].min(), 0., places=4)
                ids = np.array(part.first('PolygonVertexIndex').props[0])
                self.assertEqual(len(ids), 3*lod['triangles'])
                self.assertLess(lod['triangles'], previous)
                previous = lod['triangles']
                ids = np.where(ids < 0, -1-ids, ids)
                uv = np.array(part.first('LayerElementUV').first('UV').props[0]).reshape(-1,2)
                self.assertTrue(np.all(uv >= 0.) and np.all(uv[:,0] < .1875) and np.all(uv[:,1] <= 1.))
                channel = part.first('LayerElementColor')
                wind = np.array(channel.first('Colors').props[0]).reshape(-1,4)
                corners = wind[np.array(channel.first('ColorIndex').props[0])]
                self.assertEqual(len(corners), len(ids))
                self.assertEqual(float(corners[xyz[ids,2]<.025,2].max()), 0.)
                self.assertEqual(float(corners[:,2].max()), 1.)
                # Each folded blade is a separate grid. Outer corners survive simplification.
                grid = xyz.reshape(count, (13,7,4)[lod['lod']], -1, 3)
                ends = grid[:,[0,-1]][:,:,[0,-1]]
                if lod['lod'] == 0:
                    reference = ends
                else:
                    np.testing.assert_allclose(ends, reference, atol=1e-5)

    def test_shared_material(self):
        for row in (self.assets | self.shore).values():
            self.assertEqual(row['materials'], [SLOT])
            for texture in row['textures'].values():
                self.assertTrue((KIT/texture).is_file())
            package = ROOT/'Content'/(row['content_path'][6:]+'.uasset')
            self.assertIn(b'/Game/Dink/Photoreal/Vegetation/MI_Veg_GroundCover', package.read_bytes())

    def test_farm_lane_stops_before_sand(self):
        yard = json.loads((ART/'stonebrook_exterior.json').read_text())
        path, = [e for e in yard['elements'] if e['name'].startswith('DirtPath')]
        track = json.loads((KIT/'track_manifest.json').read_text())
        self.assertEqual(path['mesh'], track['content_path']+'.'+track['name'])
        self.assertFalse(path['collision'])
        self.assertFalse(path['can_affect_navigation'])
        self.assertEqual(path['rotation_deg'], [0,90,0])
        self.assertEqual(path['scale'], [1,1,1])
        mesh = geometry(KIT/track['fbx'])[track['name']]
        v = vertices(mesh)
        self.assertTrue(np.allclose(v[:,2], 0.))
        self.assertLess(path['world_cm'][1]+100*v[:,0].max(), 50200.)
        self.assertLess(np.ptp(v[v[:,0]>10.7,1]), .5*np.ptp(v[:,1]))
        self.assertGreater(np.ptp(v[-11:,0]), .3)
        triangles = np.asarray(mesh.first('PolygonVertexIndex').props[0]).reshape(-1,3)
        self.assertEqual(len(triangles), track['triangles'])
        a,b,c = v[np.where(triangles<0,-1-triangles,triangles)].transpose(1,0,2)
        self.assertGreater(np.cross(b-a,c-a)[:,2].min(), .0001)
        package = ROOT/'Content'/(track['content_path'][6:]+'.uasset')
        self.assertIn(b'/Game/Dink/Materials/Environment/MI_Env_Terrain_EarthLane',package.read_bytes())

    def test_refit_is_stable(self):
        from copy import deepcopy
        yard = json.loads((ART/'stonebrook_exterior.json').read_text())
        field,gate = deepcopy((self.field,yard))
        fit(field,gate)
        self.assertEqual((field,gate),(self.field,yard))
        for plant in field['elements']:
            if 'StreamPlant' in plant['mesh']:
                plant['mesh'] = 'Kit.SM_Grass_Meadow_01'
                plant['scale'] = [.8,.8,.8]
                plant.pop('can_affect_navigation')
        path, = [e for e in gate['elements'] if e['name']=='DirtPath0']
        path['mesh']='Kit.SM_Path_Earth_8m_01'
        gate['elements'].append(dict(path,name='DirtPath1'))
        fit(field,gate)
        self.assertEqual((field,gate),(self.field,yard))
        path['collision']=True
        with self.assertRaises(ValueError):
            fit(field,gate)


if __name__ == '__main__':
    unittest.main()
