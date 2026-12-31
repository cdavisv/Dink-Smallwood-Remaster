"""Test screen 1 against both the installed packages and the source exports."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
from barrel_fbxparse import parse
import fit_dining_oak as dining

KIT = ROOT / 'SourceAssets/Art/Stonebrook/Refinements/DiningOak'
OLD = KIT.parent / 'PhotorealPropsV1/Export/Game/Dink/Props/Stonebrook/PhotorealPropsV1'


def geometry(path):
    _, nodes = parse(path)
    objects = next(n for n in nodes if n.name == 'Objects')
    connections = next(n for n in nodes if n.name == 'Connections')
    models = {m.props[0]: m.props[1].split(chr(0))[0] for m in objects.find('Model')}
    linked = {c.props[1]: models[c.props[2]] for c in connections.find('C')
              if c.props[0] == 'OO' and c.props[2] in models}
    return {linked[g.props[0]]: g for g in objects.find('Geometry')}


def vertices(g):
    return np.asarray(g.first('Vertices').props[0]).reshape(-1, 3)


class DiningOak(unittest.TestCase):
    def setUp(self):
        self.room = json.loads((ROOT / 'Content/Dink/Data/Art/stonebrook.json').read_text())
        self.assets = json.loads((KIT / 'art_manifest.json').read_text())['assets']

    def test_bodies_and_blockers(self):
        for name, count in [(dining.CHAIR, 16), (dining.TABLE, 18)]:
            row = self.assets[name]
            old = geometry(OLD / (name + '.fbx'))
            new = geometry(KIT / row['fbx'])
            body, donor = vertices(new.pop(name)), vertices(old.pop(name))
            np.testing.assert_allclose(body.min(0), donor.min(0), atol=1e-5)
            np.testing.assert_allclose(body.max(0), donor.max(0), atol=1e-5)
            np.testing.assert_allclose(np.ptp(body, 0) * 100, dining.SIZES[name], atol=.001)
            self.assertEqual(len(new), count)
            self.assertEqual(old.keys(), new.keys())
            for hull in old:
                self.assertTrue(hull.startswith('UCX_' + name))
                np.testing.assert_array_equal(vertices(new[hull]), vertices(old[hull]))
            if name == dining.TABLE:
                top = body[body[:, 2] > .8]
                self.assertLessEqual(np.abs(top[:, :2]).sum(1).max(), 1.85401)

    def test_triangle_and_uv_area(self):
        for name, row in self.assets.items():
            g = geometry(KIT / row['fbx'])[name]
            indices = np.array(g.first('PolygonVertexIndex').props[0]).reshape(-1, 3)
            self.assertTrue((indices[:, :2] >= 0).all() and (indices[:, 2] < 0).all())
            indices[:, 2] = ~indices[:, 2]
            self.assertEqual(len(indices), row['triangles'])
            self.assertLess(len(indices), 20000)
            points = vertices(g)[indices] * 100
            edges = points[:, 1:] - points[:, :1]
            area = np.linalg.norm(np.cross(edges[:, 0], edges[:, 1]), axis=1)
            self.assertGreater(area.min(), .0001)
            layer = g.first('LayerElementUV')
            coords = np.array(layer.first('UV').props[0]).reshape(-1, 2)
            uv = coords[np.asarray(layer.first('UVIndex').props[0]).reshape(-1, 3)]
            self.assertEqual(len(uv), len(points))
            self.assertGreater(np.abs(np.linalg.det(uv[:, 1:] - uv[:, :1])).min(), 1e-9)

    def test_shared_oak_atlas(self):
        expected = {'T_Joinery_' + suffix for suffix in ('BC', 'N', 'ORM')}
        for name, row in self.assets.items():
            self.assertEqual(set(row['textures']), expected)
            for key, path in row['textures'].items():
                self.assertEqual(Path(path).stem, key)
                with (KIT / path).open('rb') as file:
                    self.assertEqual(struct.unpack('>II', file.read(24)[16:]), (2048, 2048))
            layer = geometry(KIT / row['fbx'])[name].first('LayerElementUV')
            uv = np.asarray(layer.first('UV').props[0]).reshape(-1, 2) * 2048
            self.assertGreaterEqual(uv.min(), 0)
            self.assertLessEqual(uv[:, 0].max(), 2048)
            # Cut ends stop below the iron and slipware strips in ShopShelves/joinery.py.
            self.assertLess(uv[:, 1].max(), 1512)

    def test_installed_packages_and_binding(self):
        for name, row in self.assets.items():
            self.assertEqual(row['content_path'], dining.DEST + name)
            asset = ROOT / 'Content' / (row['content_path'][6:] + '.uasset')
            self.assertIn(b'/Game/Dink/Materials/ShopShelves/MI_Joinery_Oak', asset.read_bytes())
        previous = json.loads(json.dumps(self.room).replace(dining.DEST, dining.BASE))
        table = next(r for r in previous['assets'] if r['mesh'].endswith('.' + dining.TABLE))
        table['expected_size_cm'][2] = 90.6
        for _ in range(2):
            dining.install(previous)
            self.assertEqual(previous, self.room)

    def test_reject_drift_before_any_edit(self):
        for problem in ('missing', 'extra', 'unknown', 'size', 'screen'):
            doc = json.loads(json.dumps(self.room).replace(dining.DEST, dining.BASE))
            chair = next(r for r in doc['elements'] if r['name'] == 'Chair2')
            if problem == 'missing':
                doc['elements'].remove(chair)
            elif problem == 'extra':
                doc['elements'].append(dict(chair, name='Chair3'))
            elif problem == 'unknown':
                chair['mesh'] = chair['mesh'].replace(dining.BASE, '/Game/Elsewhere/')
            elif problem == 'size':
                next(r for r in doc['assets'] if r['mesh'] == chair['mesh'])['expected_size_cm'][0] += 1
            else:
                doc['screen'] = 2
            before = deepcopy(doc)
            with self.subTest(problem=problem), self.assertRaises(ValueError):
                dining.install(doc)
            self.assertEqual(doc, before)
