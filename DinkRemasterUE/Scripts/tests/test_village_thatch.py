"""Check the exported thatch, including the lower-detail versions used across a lane."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

STRUCTURES = ROOT/'SourceAssets/Art/PhotorealPass/Structures'
INDEX = json.loads((STRUCTURES/'manifest.json').read_text())
HOUSES = [('Stonebrook', 'Small', 3), ('Stonebrook', 'Large', 3), ('Misc', 'LShape', 8)]


def shells(path):
    _, nodes = fbx.parse(path)
    for geometry in next(n for n in nodes if n.name == 'Objects').children:
        if geometry.name == 'Geometry' and geometry.props[1].startswith(path.stem+'_LOD'):
            yield geometry


class VillageThatch(unittest.TestCase):
    def test_catalog_and_runtime_binding(self):
        for kit, kind, hulls in HOUSES:
            folder = STRUCTURES/kit
            name = 'SM_Cottage_Thatched_'+kind+'_PR'
            catalog = json.loads((folder/'manifest.json').read_text())
            spec, = [r for r in catalog['modules'] if r['name'] == name]
            source, = [r for r in json.loads((folder/'modules.json').read_text()) if r['name'] == name]
            self.assertEqual(source, {k: spec[k] for k in source})
            path = folder/spec['fbx']
            records = fbx.inspect(path)
            self.assertEqual(records['unit_scale_factor'], 100)
            models = records['models']
            self.assertEqual(sum(key.startswith('UCX_') for key in models), hulls)
            counts = []
            for i in range(3):
                model = models[f'{name}_LOD{i}']
                self.assertEqual(model['translation'], [0, 0, 0])
                self.assertEqual(model['tris'], spec[f'lod{i}_triangles'])
                counts.append(model['tris'])
            self.assertLessEqual(counts[0], 60000, name)
            if kit == 'Misc':
                validation = json.loads((folder/'validation.json').read_text())
                checked, = [entry for entry in validation['assets'] if entry['name'] == name]
                self.assertTrue(checked['passed'])
                self.assertEqual(checked['tris_per_lod'], {f'LOD{i}': t for i,t in enumerate(counts)})
            self.assertGreater(counts[0], counts[1])
            self.assertGreater(counts[1], counts[2])
            self.assertEqual(spec['materials'][2], 'MI_Struct_Thatch')
            self.assertEqual(spec['slot_override'], {'MI_Struct_Thatch':'MI_S440_Thatch'})
            for data in (INDEX, INDEX['kits'][kit], catalog):
                item = data['integration']['assets'][name]
                self.assertEqual(item['lod_triangles'], counts)
                self.assertEqual(item['slot_override'], spec['slot_override'])
                mat = data['integration']['materials']['MI_S440_Thatch']
                self.assertTrue(mat['existing'])
                self.assertEqual(mat['folder'], '/Game/Dink/Materials/Stonebrook440')
            runtime = ROOT/'Content/Dink/Photoreal/Structures'/(name+'.uasset')
            self.assertIn(b'/Game/Dink/Materials/Stonebrook440/MI_S440_Thatch', runtime.read_bytes())

    def test_closed_straw_and_unwrapped_bundles(self):
        for kit, kind, _ in HOUSES:
            path = STRUCTURES/kit/('SM_Cottage_Thatched_'+kind+'_PR.fbx')
            roofs = list(shells(path))
            self.assertEqual(len(roofs), 3)
            bounds = []
            for geo in roofs:
                # Decimation can flatten the lead strips to opposing faces.
                # Check the complete exported frame, including the window edges.
                for attr in ('Normal', 'Tangent', 'Binormal'):
                    data = geo.first('LayerElement'+attr).first(attr+'s').props[0]
                    self.assertTrue(len(data) and len(data) % 3 == 0)
                    triples = zip(*[iter(data)]*3)
                    self.assertTrue(all(.99 < x*x+y*y+z*z < 1.01 for x,y,z in triples),
                                    kind+' '+attr)
                xyz = geo.first('Vertices').props[0]
                tri = geo.first('PolygonVertexIndex').props[0]
                slots = geo.first('LayerElementMaterial').first('Materials').props[0]
                uv = geo.first('LayerElementUV')
                index = uv.first('UVIndex').props[0]
                tex = uv.first('UV').props[0]
                self.assertEqual(len(tri), len(slots)*3)
                edges = Counter()
                for i, slot in enumerate(slots):
                    if slot != 2:
                        continue
                    a, b, end = tri[3*i:3*i+3]
                    c = ~end  # FBX complements the last vertex of each polygon.
                    edges.update(((a,b), (b,c), (c,a)))
                    (x,y),(u,v),(s,t) = [tex[j*2:j*2+2] for j in index[3*i:3*i+3]]
                    self.assertGreater(abs((u-x)*(t-y)-(s-x)*(v-y)), 1.e-9, kind)
                self.assertTrue(edges)
                self.assertTrue(all(n == edges[b,a] == 1 for (a,b), n in edges.items()), kind)
                vertices = {a for a, _ in edges}
                axes = zip(*(xyz[j*3:j*3+3] for j in vertices))
                bounds.append([value for axis in axes for value in (min(axis), max(axis))])
            for axis in zip(*bounds):
                self.assertLess(max(axis)-min(axis), .035, kind)
            self.assertTrue(2.78 < bounds[0][4] < 2.92, 'Check door clearance on '+kind)
