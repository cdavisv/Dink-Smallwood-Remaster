"""Inspect the firewood as exported, independently of Blender and the settling solver."""
import hashlib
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


def exported(level):
    spec = importlib.util.spec_from_file_location('fbxparse', ROOT.parent / 'tools/blender/dinkasset/fbxparse.py')
    reader = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(reader)
    _, nodes = reader.parse(KIT / f'Export/LODs/{NAME}_LOD{level}.fbx')
    objects = next(n for n in nodes if n.name == 'Objects')
    mesh, = [g for g in objects.find('Geometry') if g.props[1].startswith(NAME)]
    points = np.asarray(mesh.first('Vertices').props[0]).reshape(-1, 3)
    faces = np.asarray(mesh.first('PolygonVertexIndex').props[0]).reshape(-1, 3)
    return objects, mesh, points, np.where(faces < 0, -faces - 1, faces)


def components(level):
    _, _, points, faces = exported(level)
    links = [set() for _ in points]
    for i, j, k in faces:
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
        for level in range(3):
            with self.subTest(level=level):
                self.check_contacts(level)

    def check_contacts(self, level):
        base = list(components(level))
        self.assertEqual(len(base), 4 + 102)
        ends = []
        for billet in base[4:]:
            # The full bearing profile runs between the rolled rims.
            cap = billet[:len(billet)//(3 if level == 0 else 2)]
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
        fill = area / (2.036 * (high[:, 1].max() - floor))
        self.assertGreater(fill, .73)

    def test_lods_keep_the_same_stack(self):
        def centres(level):
            parts = list(components(level))
            self.assertEqual(len(parts), 106)
            return np.array([(p.min(0) + p.max(0)) / 2 for p in parts])
        original = centres(0)
        # Decimation may shave a corner, but must keep the same billet positions.
        np.testing.assert_allclose(centres(1), original, atol=.005)
        np.testing.assert_allclose(centres(2), original, atol=.020)

    def test_rolled_edges(self):
        for i, (part, body) in enumerate(zip(components(0), components(1), strict=True)):
            axis = 0 if i < 2 else 2 if i < 4 else 1
            ends = 2 if i < 4 else 1
            n = len(body)//2
            self.assertEqual(len(part), (2+ends)*n)
            if ends == 1:
                np.testing.assert_allclose(part[2*n:], body[n:], atol=1e-6)
            for k in range(ends):
                section = body[k*n:(k+1)*n]
                rim, face = np.split(part[2*k*n:2*(k+1)*n], 2)
                self.assertLess(np.ptp(face[:, axis]), 1e-6)
                np.testing.assert_allclose(section[:, axis], face[:, axis], atol=1e-6)
                depth = abs(rim[0, axis]-face[0, axis])
                self.assertTrue(.003 < depth < .009)
                outer = np.delete(rim, axis, axis=1)
                inner = np.delete(face, axis, axis=1)
                np.testing.assert_allclose(outer, np.delete(section, axis, axis=1), atol=1e-6)
                ratios = np.ptp(inner, axis=0) / np.ptp(outer, axis=0)
                self.assertTrue(((ratios > .90) & (ratios < .97)).all())

    def test_wood_surfaces_at_every_level(self):
        record = json.loads((KIT/'art_manifest.json').read_text())
        asset = record['assets'][NAME]
        self.assertEqual(asset['materials'], ['MI_S440_Cordwood', 'MI_S440_CutEnds'])
        self.assertNotIn('bake', asset)
        self.assertNotIn('MI_S440_Woodpile_Split_01', record['materials'])
        self.assertIs(asset['nanite'], False)
        last = 6001
        for level in range(3):
            objects, mesh, points, faces = exported(level)
            self.assertEqual([m.props[1].split('\0')[0] for m in objects.find('Material')],
                             asset['materials'])
            self.assertEqual(asset['triangles_per_lod'][f'{NAME}_LOD{level}'], len(faces))
            self.assertLess(len(faces), last)
            last = len(faces)
            a, b, c = points[faces].transpose(1, 0, 2)
            self.assertGreater(np.linalg.norm(np.cross(b-a, c-a), axis=1).min(), 2e-8)
            material = np.asarray(mesh.first('LayerElementMaterial').first('Materials').props[0])
            self.assertEqual(set(material), {0, 1})
            uv, wear = mesh.find('LayerElementUV')
            def coords(layer):
                values = np.asarray(layer.first('UV').props[0]).reshape(-1, 2)
                indices = np.asarray(layer.first('UVIndex').props[0])
                return values[indices].reshape(-1, 3, 2)
            cells = np.floor(coords(uv)*18).astype(int)
            cell = cells[:,:,0] + 18*cells[:,:,1]
            self.assertTrue((cell == cell[:, :1]).all())
            self.assertEqual(set(cell[:,0]), set(range(106*3)))
            np.testing.assert_array_equal(cell[:,0] % 3 != 0, material)
            self.assertGreater(np.ptp(coords(wear)[:,:,0]), .6)

    def test_companion_textures(self):
        source = json.loads((KIT/'art_manifest.json').read_text())
        exported_row, = [e for e in json.loads((KIT/'Export/manifest.json').read_text())['assets']
                         if e['name'] == NAME]
        self.assertEqual(exported_row['material_slots'], source['assets'][NAME]['materials'])
        self.assertIs(exported_row['nanite'], False)
        self.assertEqual(exported_row['lod_count'], 3)
        paths = {}
        for name, shared in zip(exported_row['material_slots'], ('MI_Veg_Deadwood', 'MI_Veg_DeadwoodEnd')):
            m = source['materials'][name]
            self.assertEqual(m['textures'], source['materials'][shared]['textures'])
            self.assertIs(m['wear_uv1'], True)
            self.assertEqual(m['uv_scale'], 18)
            self.assertEqual(m['library_textures'], '/Game/Dink/Photoreal/Vegetation/Textures')
            for role in ('BC', 'N', 'ORM'):
                path = KIT / m['textures'][role]
                paths[path.stem] = path
                self.assertTrue((ROOT/'Content/Dink/Photoreal/Vegetation/Textures'/
                                 (path.stem+'.uasset')).is_file())
        self.assertEqual({i['name']: i['sha256'] for i in exported_row['textures']},
                         {k: hashlib.sha256(p.read_bytes()).hexdigest() for k,p in paths.items()})
        glb = (PROP / f'{NAME}.glb').read_bytes()
        size, = struct.unpack_from('<I', glb, 12)
        data = json.loads(glb[20:20+size])
        for mat in data['materials']:
            pbr = mat['pbrMetallicRoughness']
            for slot in (mat['normalTexture'], pbr['baseColorTexture'], pbr['metallicRoughnessTexture']):
                self.assertEqual(slot['extensions']['KHR_texture_transform']['scale'], [18, 18])
        images = {i['name']: data['bufferViews'][i['bufferView']] for i in data['images']}
        self.assertEqual(set(images), set(paths))
        for name, view in images.items():
            start = 28 + size + view.get('byteOffset', 0)
            self.assertTrue(paths[name].read_bytes() == glb[start:start+view['byteLength']], name)
