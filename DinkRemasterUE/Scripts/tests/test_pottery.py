"""Verify the wheel-thrown set at the export boundary, independently of Blender."""

from collections import Counter
import json
from pathlib import Path
import struct
import sys
import unittest

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'Scripts'))
import barrel_fbxparse as fbx

SOURCE = PROJECT / 'SourceAssets/Art/Pottery'
FORMS = (
    'Bowl Dish Flask Cup Urn Crock Goblet Crock Crock Bottle Bottle Crock Bottle Cup Flask Crock Goblet Urn'
).split()
FINISHES = (
    'Cream Cream Celadon Slate Honey Sage Pewter Slate Honey Honey Sage '
    'Oxblood Plum Cobalt Honey Cobalt Brass Celadon'
).split()


class Pottery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads((SOURCE / 'art_manifest.json').read_text())

    def test_frame_identity_and_player_footprint(self):
        rows = json.loads((PROJECT / 'Content/Dink/Data/Art/families.json').read_text())['families']
        frames = [r for r in rows if r['family'].split()[0] == '448']
        self.assertEqual(sorted(r['frame'] for r in frames), list(range(1, 19)))
        ps = {
            p['id']: p
            for p in json.loads((PROJECT / 'ImportData/placements.json').read_text())['placements']
            if p['seq'] == 448
        }
        self.assertEqual((len(ps), len({p['screen'] for p in ps.values()})), (70, 14))
        for family, names in [('bowl', ['Bowl']), ('jar_vase', ['Vase', 'Storage', 'Jug'])]:
            (base,) = [r for r in rows if r['family'] == family]
            self.assertEqual(
                [v.split('.')[-1] for v in [base['mesh'], *base.get('variants', [])]],
                ['SM_Jar_' + name + '_PR' for name in names],
            )
            self.assertEqual(base['fit'], 'none')
            self.assertFalse(base['yaw_from_sprite'])
            self.assertFalse(
                set(base).intersection(('anchor', 'scale', 'offset_cm', 'yaw_offset', 'class_blocker'))
            )
        for row in frames:
            i = row['frame'] - 1
            name = f'SM_{FORMS[i]}_{FINISHES[i]}_01'
            asset = self.spec['assets'][name]
            self.assertEqual(row['mesh'], asset['content_path'] + '.' + name)
            self.assertEqual(asset['frame'], i + 1)
            self.assertEqual(asset['materials'], ['MI_Kiln_' + FINISHES[i]])
            self.assertIs(row['class_blocker'], True)
            self.assertEqual(row['fit'], 'none')
            self.assertFalse(row.get('scripted'))
            for origin, offset in row.get('offset_cm', {}).items():
                self.assertEqual(ps[origin]['frame'], row['frame'])
                self.assertEqual(len(offset), 3)
            self.assertTrue((PROJECT / 'Content' / asset['content_path'][6:]).with_suffix('.uasset').is_file())

    def test_shared_sheet(self):
        maps = {k: f'Textures/T_Kiln_Wheel_{k}.png' for k in ('BC', 'N', 'ORM')}
        for path in maps.values():
            data = (SOURCE / path).read_bytes()
            self.assertEqual(struct.unpack('>II', data[16:24]), (1024, 1024))
        for mat in self.spec['materials'].values():
            self.assertEqual(mat['textures'], maps)
        self.assertEqual(sum('library_textures' not in m for m in self.spec['materials'].values()), 1)

    def test_closed_shells_and_lods(self):
        self.assertEqual(len(self.spec['assets']), 18)
        for name, asset in self.spec['assets'].items():
            limit = 1501
            self.assertEqual(len(asset['lod_fbx']), 3)
            self.assertEqual(asset['lod_screen_sizes'], [1.0, 0.096, 0.038])
            for level, relative in enumerate(asset['lod_fbx']):
                with self.subTest(path=relative):
                    f = SOURCE / relative
                    key = f'{name}_LOD{level}'
                    info = fbx.inspect(f)
                    self.assertEqual(info['unit_scale_factor'], 100)
                    self.assertEqual(set(info['models']), {key})
                    model = info['models'][key]
                    self.assertAlmostEqual(model['min'][2], 0, delta=0.0001)
                    self.assertTrue(0 < model['tris'] < limit)
                    self.assertEqual(asset['triangles_per_lod'][key], model['tris'])
                    limit = model['tris']
                    _, nodes = fbx.parse(f)
                    objects = next(n for n in nodes if n.name == 'Objects')
                    self.assertEqual(
                        [m.props[1].split(chr(0))[0] for m in objects.find('Material')], asset['materials']
                    )
                    (body,) = objects.find('Geometry')
                    uv = body.first('LayerElementUV').first('UV').props[0]
                    self.assertTrue(uv and all(0 < q < 1 for q in uv))
                    normals = iter(body.first('LayerElementNormal').first('Normals').props[0])
                    self.assertTrue(
                        all(0.99 < x * x + y * y + z * z < 1.01 for x, y, z in zip(normals, normals, normals))
                    )
                    # A consistently wound shell has paired half-edges and Euler characteristic 2.
                    indices = iter(body.first('PolygonVertexIndex').props[0])
                    edges = Counter()
                    for a, b, last in zip(indices, indices, indices):
                        self.assertTrue(a >= 0 and b >= 0 and last < 0)
                        c = ~last
                        edges.update(((a, b), (b, c), (c, a)))
                    self.assertTrue(all(n == 1 and (b, a) in edges for (a, b), n in edges.items()))
                    vertices = len(body.first('Vertices').props[0]) // 3
                    self.assertEqual(vertices - len(edges) // 2 + model['tris'], 2)


if __name__ == '__main__':
    unittest.main()
