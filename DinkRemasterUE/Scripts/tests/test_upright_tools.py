"""Inspect the upright kit independently of Blender and the live field tool poses."""
import hashlib
import json
from pathlib import Path
import struct
import sys
import unittest

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'Scripts'))
import barrel_fbxparse as fbx

KIT = PROJECT / 'SourceAssets/Art/Stonebrook440'
MATERIAL = 'MI_S440_HandTools'
# Original upright envelopes, centimetres. All three levels share a base-centre pivot.
BOUNDS = {'Pitchfork': (18.8661, 7.6031, 165.5609), 'Scythe': (80.7040, 24.2476, 155.6876),
          'Hoe': (16.5, 18.2530, 143.5), 'Shovel': (27.7385, 6.4754, 107.5330)}


class UprightTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads((KIT / 'art_manifest.json').read_text())
        cls.exports = {a['name']: a for a in json.loads((KIT / 'Export/manifest.json').read_text())['assets']}

    def test_shared_maps_and_companion_exports(self):
        for kind in BOUNDS:
            name = f'SM_{kind}_Ash_01'
            with self.subTest(name=name):
                row = self.spec['assets'][name]
                self.assertEqual(row['materials'], [MATERIAL])
                self.assertNotIn('MI_S440_' + name[3:], self.spec['materials'])
                self.assertNotIn('bake', row)
                self.assertEqual(row['tex_px'], 512)
                self.assertEqual(row['validation'], dict(passed=True, errors=0, warnings=0))
                entry = self.exports[name]
                self.assertEqual(entry['material_slots'], [MATERIAL])
                self.assertFalse(entry['nanite'])
                self.assertEqual({t['role'] for t in entry['textures']}, {'N', 'BC', 'ORM'})
                for t in entry['textures']:
                    path = (KIT / 'Export' / t['file']).resolve()
                    self.assertEqual(path, KIT / 'Textures' / f"T_S440_HandTools_{t['role']}.png")
                    self.assertEqual(t['size'], [512, 512])
                    self.assertEqual(hashlib.sha256(path.read_bytes()).hexdigest(), t['sha256'])
                data = (KIT / 'Export' / entry['files']['glb']).read_bytes()
                magic, version, size, n, tag = struct.unpack_from('<4sIII4s', data)
                self.assertEqual((magic, version, size, tag), (b'glTF', 2, len(data), b'JSON'))
                doc = json.loads(data[20:20+n])
                self.assertEqual([m['name'] for m in doc['materials']], [MATERIAL])
                self.assertEqual(len(doc['images']), 3)
                self.assertTrue(all('bufferView' in im for im in doc['images']))

    def test_original_envelopes_and_authored_lods(self):
        for kind, dims in BOUNDS.items():
            name = f'SM_{kind}_Ash_01'
            row = self.spec['assets'][name]
            self.assertFalse(row['nanite'])
            self.assertEqual(row['lod_screen_sizes'], [1, .15, .075])
            self.assertEqual(len(row['lod_fbx']), 3)
            previous = 3200
            for level, rel in enumerate(row['lod_fbx']):
                with self.subTest(name=name, level=level):
                    path = KIT / rel
                    report = fbx.inspect(path)
                    self.assertEqual(report['unit_scale_factor'], 100)
                    models = report['models']
                    lod = name + '_LOD' + str(level)
                    mesh = models.pop(lod)
                    self.assertEqual(sorted(models), sorted(self.exports[name]['collision']) if not level else [])
                    self.assertEqual(len(models), 2 if not level else 0)
                    self.assertEqual(mesh['translation'], [0, 0, 0])
                    self.assertLess(mesh['tris'], previous)
                    previous = mesh['tris']
                    self.assertEqual(previous, row['triangles_per_lod'][lod])
                    for axis, dim in enumerate(dims):
                        self.assertAlmostEqual(mesh['size_cm'][axis], dim, delta=.001)
                        self.assertAlmostEqual(mesh['min_cm'][axis], -dim/2 if axis < 2 else 0, delta=.001)
                    _, nodes = fbx.parse(path)
                    objects = next(n for n in nodes if n.name == 'Objects')
                    self.assertEqual([m.props[1].split(chr(0))[0] for m in objects.find('Material')], [MATERIAL])
                    body, = [g for g in objects.find('Geometry') if not g.props[1].startswith('UCX_')]
                    uv = body.first('LayerElementUV').first('UV').props[0]
                    self.assertTrue(uv and all(0 < t < 1 for t in uv))
                    normals = iter(body.first('LayerElementNormal').first('Normals').props[0])
                    self.assertTrue(all(.99 < x*x+y*y+z*z < 1.01 for x,y,z in zip(normals,normals,normals)))

    def test_unreal_packages_use_only_the_shared_tool_surface(self):
        for kind in BOUNDS:
            name = f'SM_{kind}_Ash_01'
            with self.subTest(name=name):
                path = PROJECT / 'Content/Dink/Kits/Stonebrook440' / (name + '.uasset')
                data = path.read_bytes()
                folder = b'/Game/Dink/Materials/Stonebrook440/'
                self.assertIn(folder + MATERIAL.encode(), data)
                self.assertNotIn(folder + ('MI_S440_' + name[3:]).encode(), data)

    def test_ground_poses_still_serve_the_yard(self):
        art = PROJECT / 'Content/Dink/Data/Art'
        families = json.loads((art / 'families.json').read_text())['families']
        for kind, origin in [('Pitchfork', 'S440_P21'), ('Scythe', 'S440_P22')]:
            row, = [f for f in families if f.get('family') == kind.lower()]
            self.assertIn(origin, row['offset_cm'])
            self.assertTrue(row['mesh'].endswith(f'.SM_{kind}_Field_01'))


if __name__ == '__main__':
    unittest.main()
