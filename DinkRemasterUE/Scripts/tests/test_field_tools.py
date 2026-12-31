"""Read the exported geometry independently of Blender and the Unreal importer."""
import json
from pathlib import Path
import sys
import unittest

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT/'Scripts'))
import barrel_fbxparse as fbx

SOURCE = PROJECT/'SourceAssets/Art/FieldTools'
MATERIAL = 'MI_S440_HandTools'
KINDS = ('Pitchfork', 'Rake', 'Scythe')


def hull_vertices(path):
    _, nodes = fbx.parse(path)
    objects = next(node for node in nodes if node.name == 'Objects')
    hull, = [geo for geo in objects.find('Geometry') if geo.props[1].startswith('UCX_')]
    values = iter(hull.first('Vertices').props[0])
    return sorted(zip(values, values, values))


class FieldTools(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads((SOURCE/'art_manifest.json').read_text())

    def test_lods_envelope_hull_and_trim_sheet(self):
        mat, = self.spec['materials'].items()
        self.assertEqual(mat, (MATERIAL, {'reuse_existing': True,
                                         'package': '/Game/Dink/Materials/Stonebrook440/'+MATERIAL}))
        for kind in KINDS:
            name = f'SM_{kind}_Field_01'
            original = SOURCE.parent/'PhotorealPass/Unclaimed'/kind.lower()/kind/f'SM_{kind}_PR.fbx'
            old, = [m for n,m in fbx.inspect(original)['models'].items() if n.startswith('SM_')]
            row = self.spec['assets'][name]
            self.assertEqual(row['class'], 'prop')
            self.assertEqual(row['expected_lods'], 3)
            self.assertEqual(len(row['lod_fbx']), 3)
            self.assertFalse(row['nanite'])
            self.assertEqual(row['materials'], [MATERIAL])
            self.assertEqual(row['tex_px'], 512)
            previous = 6001
            for level, relative in enumerate(row['lod_fbx']):
                path = SOURCE/relative
                with self.subTest(file=relative):
                    result = fbx.inspect(path)
                    self.assertEqual(result['unit_scale_factor'], 100)
                    key = f'{name}_LOD{level}'
                    self.assertEqual(set(result['models']), {key} if level else {key,'UCX_'+key+'_01'})
                    mesh = result['models'][key]
                    self.assertEqual(mesh['tris'], row['triangles_per_lod'][key])
                    self.assertTrue(0 < mesh['tris'] < previous)
                    previous = mesh['tris']
                    for bound in ('min','max'):
                        for a,b in zip(old[bound], mesh[bound]):
                            self.assertAlmostEqual(a,b,delta=.00001)
                    if not level:
                        self.assertEqual(hull_vertices(path), hull_vertices(original))
                    _, nodes = fbx.parse(path)
                    objects = next(n for n in nodes if n.name=='Objects')
                    self.assertEqual([m.props[1].split(chr(0))[0] for m in objects.find('Material')], [MATERIAL])
                    body, = [g for g in objects.find('Geometry') if not g.props[1].startswith('UCX_')]
                    uv = body.first('LayerElementUV').first('UV').props[0]
                    self.assertTrue(uv and all(0 < t < 1 for t in uv))
                    normals = iter(body.first('LayerElementNormal').first('Normals').props[0])
                    self.assertTrue(all(.99 < x*x+y*y+z*z < 1.01 for x,y,z in zip(normals,normals,normals)))

    def test_bindings_and_fence_clearances(self):
        art = PROJECT/'Content/Dink/Data/Art'
        rows = json.loads((art/'families.json').read_text())['families']
        offsets = {'pitchfork': {'S440_P21': [-24,-12,0], 'S762_P07': [0,-48,0]},
                   'rake': {'S409_P33': [0,-94,0]}, 'scythe': {'S440_P22': [0,-86,0]}}
        for kind in KINDS:
            row, = [r for r in rows if r.get('family') == kind.lower()]
            name = f'SM_{kind}_Field_01'
            pkg = self.spec['assets'][name]['content_path']
            self.assertEqual(row['mesh'], pkg+'.'+name)
            self.assertEqual(row['fit'], 'none')
            self.assertFalse(row['yaw_from_sprite'])
            self.assertEqual(row['offset_cm'], offsets[kind.lower()])
            package = PROJECT/'Content'/(pkg.removeprefix('/Game/')+'.uasset')
            self.assertIn(b'/Game/Dink/Materials/Stonebrook440/MI_S440_HandTools', package.read_bytes())
