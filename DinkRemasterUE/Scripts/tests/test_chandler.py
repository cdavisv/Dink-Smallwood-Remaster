"""The lit and dormant prickets share their mesh and keep their separate lighting."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

KIT = ROOT/'SourceAssets/Art/Stonebrook/Refinements/Chandler'
ART = ROOT/'Content/Dink/Data/Art'
NAME = 'SM_Candle_Iron_PR'
PATH = '/Game/Dink/Kits/Chandler/' + NAME
OBJECT = PATH + '.' + NAME
SPEC = json.loads((KIT/'art_manifest.json').read_text())
ROW = SPEC['assets'][NAME]


class Chandler(unittest.TestCase):
    def test_cottage_wicks(self):
        room = json.loads((ART/'stonebrook.json').read_text())
        sticks = [r for r in room['elements'] if r['mesh']==OBJECT]
        self.assertEqual([r['name'] for r in sticks], ['Candle1','Candle2'])
        self.assertEqual(sticks[0]['wick_cm'], [.8,-.1,44.5])
        self.assertNotIn('wick_cm', sticks[1])
        for stick,base in zip(sticks,[89.82,166.5]):
            self.assertEqual(stick['world_cm'][2], base)
            self.assertEqual(stick['rotation_deg'], [0,0,0])
            self.assertEqual(stick['scale'], [1,1,1])
            self.assertTrue(stick['collision'])

    def test_shared_pricket(self):
        rows = json.loads((ART/'families.json').read_text())['families']
        candle, = [r for r in rows if r['family']=='candle']
        self.assertEqual(candle['mesh'], OBJECT)
        self.assertEqual(candle['fit'], 'none')
        self.assertFalse(candle['yaw_from_sprite'])
        settings = json.loads((ART.parent/'Environment/environment.json').read_text())
        holder = settings['indoor']['props']['candle']
        self.assertEqual(holder['mesh'], OBJECT)
        self.assertEqual(holder['socket_cm'], [.3,0,45.2])
        self.assertEqual(holder['flame_cm'], [2.5,6])
        self.assertEqual(ROW['content_path'], PATH)
        self.assertEqual((ROW['collision_mode'], ROW['collision_hulls']), ('visual', 0))

    def test_installed_surfaces(self):
        self.assertEqual(ROW['materials'], ['MI_S440_WornIron', 'MI_Chandler_Tallow'])
        iron = SPEC['materials']['MI_S440_WornIron']
        self.assertTrue(iron['reuse_existing'])
        self.assertEqual(iron['package'], '/Game/Dink/Materials/Stonebrook440/MI_S440_WornIron')
        maps = SPEC['materials']['MI_Chandler_Tallow']['textures']
        self.assertEqual(set(maps), {'BC','N','ORM'})
        packages = [PATH, iron['package'], '/Game/Dink/Materials/Chandler/MI_Chandler_Tallow']
        for file in maps.values():
            with Image.open(KIT/file) as image:
                self.assertEqual(image.size, (1024,1024))
                self.assertEqual(image.mode, 'RGB')
                image.verify()
            packages.append('/Game/Dink/Textures/Chandler/'+Path(file).stem)
        for package in packages:
            with (ROOT/'Content'/(package[6:]+'.uasset')).open('rb') as f:
                self.assertEqual(f.read(4), bytes.fromhex('c1832a9e'))

    def test_sealed_meshes_and_foot_contact(self):
        self.assertEqual(len(ROW['lod_fbx']), 3)
        self.assertEqual(ROW['lod_screen_sizes'], [1.,.0435,.0218])
        previous = 5001
        for lod, file in enumerate(ROW['lod_fbx']):
            key = f'{NAME}_LOD{lod}'
            data = fbx.inspect(KIT/file)['models']
            self.assertEqual(set(data), {key})
            model = data[key]
            self.assertEqual(model['tris'], ROW['triangles_per_lod'][lod])
            self.assertLess(model['tris'], previous)
            previous = model['tris']
            for got, expected in zip(model['min_cm']+model['max_cm'],
                                     [-10.077819,-9.965219,0,10.000376,9.823991,45.0254]):
                self.assertAlmostEqual(got,expected,places=4)
            _, blocks = fbx.parse(KIT/file)
            mesh, = next(b for b in blocks if b.name=='Objects').find('Geometry')
            ids = mesh.first('PolygonVertexIndex').props[0]
            self.assertEqual(len(ids), 3*model['tris'])
            edges = Counter()
            for a,b,c in zip(*[iter(ids)]*3):
                self.assertTrue(a>=0 and b>=0 and c<0)
                edges.update([(a,b),(b,~c),(~c,a)])
            self.assertTrue(all(n==1 and edges[b,a]==1 for (a,b),n in edges.items()))
            slots = mesh.first('LayerElementMaterial').first('Materials').props[0]
            self.assertEqual(set(slots), {0,1})
            uv = mesh.first('LayerElementUV').first('UV').props[0]
            self.assertTrue(0 <= min(uv) < max(uv) <= 1)


if __name__ == '__main__':
    unittest.main()
