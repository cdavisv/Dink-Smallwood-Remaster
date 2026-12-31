"""Check the free-standing brick hearth against the original scene contract."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

KIT = ROOT/'SourceAssets/Art/Stonebrook/Refinements/BrickHearth'
DATA = ROOT/'Content/Dink/Data'
SPEC = json.loads((KIT/'art_manifest.json').read_text())
NAME, = SPEC['assets']
ROW = SPEC['assets'][NAME]


class BrickHearth(unittest.TestCase):
    def test_export(self):
        self.assertEqual(len(ROW['lod_fbx']), 3)
        self.assertEqual((ROW['collision_mode'], ROW['collision_hulls']), ('visual', 0))
        last = 20001
        for file, count in zip(ROW['lod_fbx'], ROW['triangles_per_lod'], strict=True):
            _, items = fbx.parse(KIT/file)
            body = next(n for n in items if n.name == 'Objects')
            mesh, = [m for m in body.find('Geometry') if m.first('LayerElementMaterial')]
            xyz = mesh.first('Vertices').props[0]
            bounds = [(-199.652893, 200.121384), (-77.230057, 80.241737), (0, 414.856445)]
            for axis, (lo, hi) in enumerate(bounds):
                self.assertAlmostEqual(min(xyz[axis::3])*100, lo, delta=.002)
                self.assertAlmostEqual(max(xyz[axis::3])*100, hi, delta=.002)
            ids = mesh.first('PolygonVertexIndex').props[0]
            self.assertEqual(len(ids), 3*count)
            self.assertLess(count, last)
            last = count
            edges = Counter()
            for a, b, c in zip(*[iter(ids)]*3):
                self.assertTrue(min(a, b, ~c) >= 0)
                edges.update(((a, b), (b, ~c), (~c, a)))
            self.assertTrue(all(n == 1 and edges[b, a] == 1 for (a, b), n in edges.items()))
            uv, wear = mesh.find('LayerElementUV')
            weights = wear.first('UV').props[0]
            self.assertEqual(set(weights[1::2]), {.5})
            self.assertTrue(0 < min(weights[::2]) < .1 < 1 < max(weights[::2]) < 2)
            self.assertEqual(len(uv.first('UVIndex').props[0]), len(ids))
            self.assertEqual(len(wear.first('UVIndex').props[0]), len(ids))

    def test_shared_surfaces(self):
        for key, data in SPEC['materials'].items():
            if key == 'MI_S440_WornIron':
                self.assertTrue(data['reuse_existing'])
                continue
            self.assertTrue(data['wear_uv1'])
            self.assertEqual(set(data['textures']), {'BC', 'ORM', 'N'})
            for file in data['textures'].values():
                self.assertTrue((KIT/file).is_file())
                package = data['library_textures'].removeprefix('/Game/')
                self.assertTrue((ROOT/'Content'/package/(Path(file).stem+'.uasset')).is_file())

    def test_placements(self):
        refs = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
        homes = {r['id']: (r['seq'], r['frame'], r['script']) for r in refs
                 if r['class_id'] == 'fireplace_brick'}
        self.assertEqual(homes, {'S001_P19': (64, 5, 's1-h1-2'), 'S038_P16': (64, 5, ''),
                                 'S129_P24': (64, 5, ''), 'S163_P23': (64, 5, '')})
        families = json.loads((DATA/'Art/families.json').read_text())['families']
        body, = [f for f in families if f['family'] == 'fireplace_brick']
        self.assertFalse(body.get('scripted'))
        self.assertEqual(body['mesh'], ROW['content_path']+'.'+NAME)
        self.assertEqual((body['fit'], body['anchor'], body['yaw_from_sprite']),
                         ('footprint', 'hardbox', True))

    def test_only_flames_emit_light(self):
        fire = json.loads((DATA/'Environment/environment.json').read_text())['indoor']['fire']
        self.assertNotIn('fireplace_brick', fire['classes'])
        self.assertIn('hearth_fire', fire['classes'])
        families = json.loads((DATA/'Art/families.json').read_text())['families']
        flame, = [f for f in families if f['family'] == '86 inside/details/fire-']
        self.assertEqual(flame['offset_cm'], {'S163_P24': [0, 0, 41, 1.08]})
        self.assertTrue(flame['scripted'] and flame['effect_placed'])


if __name__ == '__main__':
    unittest.main()
