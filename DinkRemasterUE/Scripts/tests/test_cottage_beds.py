"""Check the exported bedstead, cloth, saved package and two screen 1 bindings."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'Scripts'), str(ROOT / 'Scripts/tests')]
import fit_cottage_beds as beds
from test_dining_oak import OLD, geometry, vertices

KIT = ROOT / 'SourceAssets/Art/Stonebrook/Refinements/CottageBeds'


class CottageBeds(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.record = json.loads((KIT / 'art_manifest.json').read_text())['assets'][beds.NAME]
        cls.meshes = geometry(KIT / cls.record['fbx'])
        cls.body = cls.meshes[beds.NAME]
        cls.room = json.loads((ROOT / 'Content/Dink/Data/Art/stonebrook.json').read_text())

    def test_envelope_and_collision(self):
        old = geometry(OLD / (beds.NAME + '.fbx'))
        self.assertEqual(old.keys(), self.meshes.keys())
        self.assertEqual(len(old), 14)
        self.assertEqual(self.record['collision_hulls'], 13)
        for name, previous in old.items():
            actual = vertices(self.meshes[name])
            if name == beds.NAME:
                for limit in (np.min, np.max):
                    np.testing.assert_allclose(limit(actual, 0), limit(vertices(previous), 0), atol=1e-6)
                np.testing.assert_allclose(np.ptp(actual, 0), [2.51, 1.37, 1.12], atol=1e-6)
            else:
                self.assertTrue(name.startswith('UCX_' + beds.NAME))
                np.testing.assert_array_equal(actual, vertices(previous))

    def test_exported_surfaces(self):
        g = self.body
        indices = np.array(g.first('PolygonVertexIndex').props[0]).reshape(-1, 3)
        self.assertTrue((indices[:, :2] >= 0).all() and (indices[:, 2] < 0).all())
        indices[:, 2] = ~indices[:, 2]
        self.assertEqual(len(indices), self.record['triangles'])
        self.assertLess(len(indices), 20000)
        points = vertices(g)[indices] * 100
        edges = points[:, 1:] - points[:, :1]
        self.assertGreater(np.linalg.norm(np.cross(edges[:, 0], edges[:, 1]), axis=1).min(), .0001)
        layer = g.first('LayerElementUV')
        coords = np.array(layer.first('UV').props[0]).reshape(-1, 2)
        uv = coords[np.asarray(layer.first('UVIndex').props[0]).reshape(-1, 3)]
        self.assertEqual(len(uv), len(points))
        self.assertGreater(np.abs(np.linalg.det(uv[:, 1:] - uv[:, :1])).min(), 1e-9)
        masks = np.asarray(g.first('LayerElementColor').first('Colors').props[0]).reshape(-1, 4)
        self.assertTrue((masks == [0, 0, 0, 1]).all())
        slots = np.asarray(g.first('LayerElementMaterial').first('Materials').props[0])
        self.assertEqual(set(slots), {0, 1, 2})
        self.assertLess(uv[slots == 0, :, 1].max()*2048, 1512)
        self.assertGreater(points[slots != 0, :, 2].min(), 37)
        # The stripe across the fold follows the green fabric down both sides.
        stripes = points[(slots == 1) & (points[:, :, 0].min(1) > -51) &
                         (points[:, :, 0].max(1) < -29)]
        self.assertGreater(np.ptp(stripes[:, :, 1]), 114)

    def test_installed_materials(self):
        expected = ['MI_Joinery_Oak', 'MI_Prop_Linen', 'MI_Stonebrook_Linen']
        self.assertEqual(self.record['materials'], expected)
        self.assertEqual(self.record['content_path'], beds.TARGET)
        package = ROOT / 'Content' / (beds.TARGET[6:] + '.uasset')
        payload = package.read_bytes()
        for name in expected:
            self.assertIn(name.encode(), payload)
        for source in ['Joinery', 'Terrain_Linen', 'Stonebrook_Linen']:
            edge = 1024 if source == 'Stonebrook_Linen' else 2048
            for suffix in ['BC', 'N', 'ORM']:
                name = f'T_{source}_{suffix}'
                tile = KIT / self.record['textures'][name]
                self.assertEqual(tile.stem, name)
                with tile.open('rb') as f:
                    self.assertEqual(struct.unpack('>II', f.read(24)[16:]), (edge, edge))

    def test_patch_only_changes_mesh_paths(self):
        previous = json.loads(json.dumps(self.room).replace(beds.BINDING, beds.PREVIOUS))
        self.assertEqual(json.dumps(previous).count(beds.PREVIOUS), 3)
        for _ in range(2):
            beds.install(previous)
            self.assertEqual(previous, self.room)

    def test_invalid_inputs_are_untouched(self):
        for case in ('screen', 'extra', 'wrong', 'missing', 'partial', 'size'):
            room = deepcopy(self.room)
            rows = room['replacements']
            bed = next(row for row in rows if row['origin'] == 'S001_P23')
            if case == 'screen':
                room['screen'] = 2
            elif case == 'extra':
                rows.append(dict(bed, origin='S001_P25'))
            elif case == 'wrong':
                bed['mesh'] = '/Game/Elsewhere/Bed.' + beds.NAME
            elif case == 'missing':
                rows.remove(bed)
            elif case == 'partial':
                bed['mesh'] = beds.PREVIOUS
            else:
                next(r for r in room['assets'] if r['mesh'] == bed['mesh'])['expected_size_cm'][2] += 1
            before = deepcopy(room)
            with self.subTest(case=case), self.assertRaises(ValueError):
                beds.install(room)
            self.assertEqual(before, room)
