"""Check every exported lantern fitting against its runtime hook and ceiling."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

KIT = ROOT/'SourceAssets/Art/Stonebrook/Refinements/LanternIron'
ART = json.loads((KIT/'art_manifest.json').read_text())
ENV = json.loads((ROOT/'Content/Dink/Data/Environment/environment.json').read_text())['indoor']


class LanternIron(unittest.TestCase):
    def test_heights(self):
        props = ENV['props']
        eye = ENV['interior']['lamp_height_cm'] - props['hanging_lantern']['socket_cm'][2]
        rooms = {'Short': ENV['interior']['ceiling_cm'],
                 'Hall': ENV['dungeon']['ceiling_cm'],
                 'Vault': ENV['dungeon']['dress']['ceiling_cm']}
        self.assertEqual(len(ART['assets']), len(rooms))
        for tag, ceiling in rooms.items():
            row = props['lantern_'+tag.lower()]
            name = 'SM_Lantern_Stem_'+tag
            data = ART['assets'][name]
            self.assertEqual(data['mount_cm'], row['mount_cm'])
            self.assertAlmostEqual(ceiling, eye+row['mount_cm'])
            self.assertEqual(data['content_path']+'.'+name, row['mesh'])
            self.assertEqual(data['materials'], ['MI_S440_WornIron'])
            self.assertEqual((data['collision_mode'], data['collision_hulls']), ('visual', 0))
            self.assertFalse(data['nanite'])

    def test_export(self):
        for asset in ART['assets'].values():
            self.assertEqual(len(asset['lod_fbx']), 3)
            previous = 1501 if asset['class'] == 'prop_small' else 6001
            for file, n in zip(asset['lod_fbx'], asset['triangles_per_lod'], strict=True):
                _, nodes = fbx.parse(KIT/file)
                body = next(node for node in nodes if node.name == 'Objects')
                mesh, = [m for m in body.find('Geometry') if m.first('LayerElementMaterial')]
                xyz = mesh.first('Vertices').props[0]
                self.assertAlmostEqual(min(xyz[2::3])*100, -1.56, delta=.001)
                self.assertAlmostEqual(max(xyz[2::3])*100, asset['mount_cm']+.45, delta=.001)
                # Clearance in BuildIndoor is radial so it also covers the rotated lamp.
                self.assertLess(max((x*x+y*y)**.5 for x, y in zip(xyz[::3], xyz[1::3]))*100, 7.1)
                indices = mesh.first('PolygonVertexIndex').props[0]
                self.assertEqual(len(indices), 3*n)
                self.assertLess(n, previous)
                previous = n
                self.assertEqual(len(mesh.first('LayerElementUV').first('UVIndex').props[0]), 3*n)
                edges = Counter()
                for a, b, c in zip(*[iter(indices)]*3):
                    self.assertGreaterEqual(min(a, b, ~c), 0)
                    edges.update(((a, b), (b, ~c), (~c, a)))
                self.assertTrue(all(k == 1 and edges[b, a] == 1 for (a, b), k in edges.items()))

    def test_iron_library(self):
        mat, = ART['materials'].values()
        self.assertTrue(mat['reuse_existing'])
        package = mat['package'].removeprefix('/Game/')
        self.assertTrue((ROOT/'Content'/(package+'.uasset')).is_file())


if __name__ == '__main__':
    unittest.main()
