"""Thin boards can collapse during reduction despite passing mesh bounds checks."""
import json
from math import ceil, floor
from pathlib import Path
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(SCRIPTS))
from props_fbxparse import parse  # noqa: E402

PROPS = SCRIPTS.parent / 'SourceAssets/Art/PhotorealPass/Props'


def face_cover(points, triangles, axis, sign):
    """Fraction of a 48 x 48 grid covered by front faces in the outer layer."""
    n = 48
    u, v = (axis + 1) % 3, (axis + 2) % 3
    edge = max(sign * p[axis] for p in points)
    # The floor is inset and the cleats stand proud of the lid. Keep
    # the side tolerance below a plank thickness to exclude the backing.
    depth = .035 if axis == 2 else .014
    low = [min(p[i] for p in points) for i in range(3)]
    step = [(max(p[i] for p in points) - low[i]) / n for i in range(3)]
    covered = set()
    for tri in triangles:
        if min(sign * p[axis] for p in tri) < edge - depth:
            continue
        xy = [((p[u] - low[u]) / step[u], (p[v] - low[v]) / step[v]) for p in tri]
        edges = [(a, b, c - a, d - b) for (a, b), (c, d) in zip(xy, xy[1:] + xy[:1])]
        xs, ys = zip(*xy)
        for x in range(floor(min(xs)), ceil(max(xs))):
            for y in range(floor(min(ys)), ceil(max(ys))):
                if all(sign * (dx * (y + .5 - b) - dy * (x + .5 - a)) >= 0 for a, b, dx, dy in edges):
                    covered.add((x, y))
    return len(covered) / (n * n)


class CrateLods(unittest.TestCase):
    def test_each_level_retains_lid_floor_and_all_four_sides(self):
        for size in ('Large', 'Small'):
            folder = PROPS / ('Crate_' + size)
            spec = json.loads((folder / 'manifest.json').read_text())
            fbx = folder / (spec['name'] + '.fbx')
            self.assertEqual(fbx.read_bytes(), (PROPS / '_build' / fbx.name).read_bytes())
            objects = next(n for n in parse(fbx)[1] if n.name == 'Objects')
            parts = {g.props[1].split(chr(0))[0].split('.')[0]: g for g in objects.find('Geometry')}
            for lod in range(3):
                with self.subTest(size=size, lod=lod):
                    mesh = parts[spec['name'] + '_LOD' + str(lod)]
                    coords = iter(mesh.first('Vertices').props[0])
                    pts = list(zip(coords, coords, coords, strict=True))
                    indices = mesh.first('PolygonVertexIndex').props[0]
                    self.assertEqual(len(indices), 3 * spec[f'lod{lod}_triangles'])
                    tris = [(pts[a], pts[b], pts[~c]) for a, b, c in zip(*[iter(indices)] * 3, strict=True)]
                    for axis in range(3):
                        for sign in (-1, 1):
                            coverage = face_cover(pts, tris, axis, sign)
                            self.assertGreater(coverage, .7, f'incomplete side {axis} sign {sign}')
