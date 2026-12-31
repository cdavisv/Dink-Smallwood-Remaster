"""The opening meal and the castle counters use the same glazed dish."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

KIT = ROOT/'SourceAssets/Art/Stonebrook/Refinements/Bakery'
ART = ROOT/'Content/Dink/Data/Art'
NAME = 'SM_Pie_Rustic_PR'
PATH = '/Game/Dink/Kits/Bakery/' + NAME
OBJECT = PATH + '.' + NAME
SPEC = json.loads((KIT/'art_manifest.json').read_text())
ROW = SPEC['assets'][NAME]


class Bakery(unittest.TestCase):
    def test_original_pickup_and_counters(self):
        room = json.loads((ART/'stonebrook.json').read_text())
        dish, = [r for r in room['replacements'] if r['origin'] == 'S001_P51']
        self.assertEqual(dish['mesh'], OBJECT)
        self.assertEqual(dish['scale'], [1, 1, 1])
        self.assertEqual(dish['offset_cm'], [26, 87, 89.86])
        rows = json.loads((ART/'families.json').read_text())['families']
        food, = [r for r in rows if r.get('mesh') == OBJECT]
        self.assertTrue(food['family'].startswith('421 '))
        self.assertTrue(food['placements_only'])
        self.assertEqual((food['frame'], food['scale'], food['fit']), (11, 1.17, 'none'))
        self.assertEqual(food['offset_cm'], {'S070_P24': [-29,117,100.8], 'S070_P25': [70,111,100.8]})
        self.assertEqual(ROW['content_path'], PATH)
        self.assertEqual((ROW['collision_mode'], ROW['collision_hulls']), ('visual', 0))

    def test_installed_surfaces(self):
        self.assertEqual(ROW['materials'], ['MI_Kiln_Cobalt', 'MI_Bakery_Pastry'])
        pottery = SPEC['materials']['MI_Kiln_Cobalt']
        self.assertTrue(pottery['reuse_existing'])
        self.assertEqual(pottery['package'], '/Game/Dink/Materials/Pottery/MI_Kiln_Cobalt')
        maps = SPEC['materials']['MI_Bakery_Pastry']['textures']
        self.assertEqual(set(maps), {'BC','N','ORM'})
        packages = [PATH, pottery['package'], '/Game/Dink/Materials/Bakery/MI_Bakery_Pastry']
        for file in maps.values():
            with Image.open(KIT/file) as image:
                self.assertEqual(image.size, (1024,1024))
                self.assertEqual(image.mode, 'RGB')
                image.verify()
            packages.append('/Game/Dink/Textures/Bakery/'+Path(file).stem)
        for package in packages:
            with (ROOT/'Content'/(package[6:]+'.uasset')).open('rb') as f:
                self.assertEqual(f.read(4), bytes.fromhex('c1832a9e'))

    def test_sealed_meshes_and_plate_contact(self):
        self.assertEqual(len(ROW['lod_fbx']), 3)
        self.assertEqual(ROW['lod_screen_sizes'], [1.,.0448,.0224])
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
                                     [-25.1125,-25.1125,0,25.1125,25.1125,12.35792]):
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
