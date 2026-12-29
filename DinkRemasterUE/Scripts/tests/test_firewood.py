"""Inspect the firewood as exported, independently of Blender and the settling solver."""
import importlib.util
import json
import struct
import unittest
from pathlib import Path

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / 'SourceAssets/Art/Stonebrook440'
PROP = KIT / 'Export/Game/Dink/Props/Stonebrook440'
NAME = 'SM_Woodpile_Split_01'


def components(level):
    spec = importlib.util.spec_from_file_location('fbxparse', ROOT.parent / 'tools/blender/dinkasset/fbxparse.py')
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    _, nodes = reader.parse(KIT / f'Export/LODs/{NAME}_LOD{level}.fbx')
    objects = next(n for n in nodes if n.name == 'Objects')
    mesh, = [g for g in objects.find('Geometry') if g.props[1].startswith(NAME)]
    points = np.asarray(mesh.first('Vertices').props[0]).reshape(-1, 3)
    faces = np.asarray(mesh.first('PolygonVertexIndex').props[0]).reshape(-1, 3)
    links = [set() for _ in points]
    for i, j, k in np.where(faces < 0, -faces - 1, faces):
        links[i].update((j, k))
        links[j].update((i, k))
        links[k].update((i, j))
    seen = set()
    for index in range(len(points)):
        if index in seen:
            continue
        group = set()
        todo = {index}
        while todo:
            i = todo.pop()
            group.add(i)
            todo.update(links[i] - group)
        seen.update(group)
        yield points[sorted(group)]


def separation(a, b):
    """Signed gap between two convex profiles on their best separating axis."""
    edges = np.concatenate([p - np.roll(p, 1, axis=0) for p in (a, b)])
    axes = np.stack((-edges[:, 1], edges[:, 0])) / np.linalg.norm(edges, axis=1)
    pa, pb = a @ axes, b @ axes
    return max((pa.min(0) - pb.max(0)).max(), (pb.min(0) - pa.max(0)).max())


class Firewood(unittest.TestCase):
    def test_rack(self):
        base = list(components(0))
        self.assertEqual(len(base), 4 + 102)
        ends = []
        for billet in base[4:]:
            cap = billet[:len(billet)//2]
            self.assertLess(np.ptp(cap[:, 1]), 1e-5)
            ends.append(cap[:, (0, 2)])
        # Rack interior is 2.036 m wide. The two bearer crowns sit at 90 mm.
        floor, tolerance = .09, .00015
        low = np.array([p.min(0) for p in ends])
        high = np.array([p.max(0) for p in ends])
        self.assertGreaterEqual(low[:, 1].min(), floor - tolerance)
        self.assertLessEqual(abs(np.vstack(ends)[:, 0]).max(), 1.018 + tolerance)
        area = 0
        for i, end in enumerate(ends):
            x, z = end.T
            area += abs(x @ np.roll(z, 1) - z @ np.roll(x, 1)) / 2
            supported = z.min() <= floor + tolerance
            nearby = ((low <= high[i] + tolerance) & (high >= low[i] - tolerance)).all(axis=1)
            for j in np.flatnonzero(nearby):
                if i == j:
                    continue
                gap = separation(end, ends[j])
                self.assertGreaterEqual(gap, -.0005, (i, j))
                if gap < tolerance and ends[j][:, 1].mean() < z.mean():
                    supported = True
            self.assertTrue(supported, f'Floating billet {i}')
        self.assertGreater(area / (2.036 * (high[:, 1].max() - floor)), .73)

    def test_lods_keep_the_same_stack(self):
        def centres(level):
            parts = list(components(level))
            self.assertEqual(len(parts), 106)
            return np.array([(p.min(0) + p.max(0)) / 2 for p in parts])
        original = centres(0)
        # Decimation may shave a corner, but must keep the same billet positions.
        np.testing.assert_allclose(centres(1), original, atol=.005)
        np.testing.assert_allclose(centres(2), original, atol=.020)

    def test_companion_textures(self):
        glb = (PROP / f'{NAME}.glb').read_bytes()
        size, = struct.unpack_from('<I', glb, 12)
        data = json.loads(glb[20:20+size])
        images = {i['name']: data['bufferViews'][i['bufferView']] for i in data['images']}
        self.assertEqual(set(images), {f'T_S440_{NAME[3:]}_{s}' for s in ('BC', 'N', 'ORM')})
        for name, view in images.items():
            start = 28 + size + view.get('byteOffset', 0)
            source = (KIT / 'Textures' / (name + '.png')).read_bytes()
            self.assertTrue(source == (PROP / 'Textures' / (name + '.png')).read_bytes(), name)
            self.assertTrue(source == glb[start:start+view['byteLength']], name)
