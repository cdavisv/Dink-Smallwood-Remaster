"""Measure the wheel, trough and tied straw on the farm kit’s exported meshes."""
import hashlib
import importlib.util
import json
from pathlib import Path
import struct
import unittest

import numpy as np


ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / 'SourceAssets/Art/Stonebrook440'
TROUGH = 'SM_WaterTrough_Oak_01'
BARROW = 'SM_Wheelbarrow_Oak_01'
BALE = 'SM_HayBale_01'
spec = importlib.util.spec_from_file_location('fbxparse', ROOT.parent/'tools/blender/dinkasset/fbxparse.py')
fbx = importlib.util.module_from_spec(spec)
spec.loader.exec_module(fbx)


def read_lod(name, i):
    _, nodes = fbx.parse(KIT / f'Export/LODs/{name}_LOD{i}.fbx')
    objects = next(n for n in nodes if n.name == 'Objects')
    slots = [m.props[1].split('\x00')[0] for m in objects.find('Material')]
    body, = [g for g in objects.find('Geometry') if g.props[1].startswith(name)]
    pos = np.asarray(body.first('Vertices').props[0]).reshape(-1, 3)*1000
    faces = np.asarray(body.first('PolygonVertexIndex').props[0]).reshape(-1, 3).copy()
    faces[:, 2] = ~faces[:, 2]
    mat = np.asarray(body.first('LayerElementMaterial').first('Materials').props[0])
    _, wear = body.find('LayerElementUV')
    mask = np.asarray(wear.first('UV').props[0]).reshape(-1, 2)
    indices = np.asarray(wear.first('UVIndex').props[0]).reshape(-1, 3)
    return slots, pos, faces, mat, mask[indices, 0]


def radial_clearance(tris, centre):
    # Project the tray onto the plane of the wheel. The closest point can
    # be midway along a raked board even when both corners clear the tyre.
    start = tris[:, :, 1:] - centre
    edges = np.roll(start, -1, axis=1)-start
    length2 = (edges*edges).sum(axis=2)
    t = -(start*edges).sum(axis=2)/np.maximum(length2, 1.e-10)
    points = start+edges*np.clip(t, 0, 1)[:, :, None]
    return np.linalg.norm(points, axis=2).min()


class YardJoinery(unittest.TestCase):
    def test_existing_position_and_shared_surfaces(self):
        kit = json.loads((KIT/'art_manifest.json').read_text())
        export = json.loads((KIT/'Export/manifest.json').read_text())['assets']
        for name, size, hulls in [(BARROW, (653.082, 1693.269, 769.826), 3), (TROUGH, (1500, 660, 505), 1)]:
            source = kit['assets'][name]
            asset, = [a for a in export if a['name'] == name]
            self.assertEqual(len(asset['collision']), hulls)
            slots = ['MI_S440_WorkedOak', 'MI_S440_WornIron']
            if name == TROUGH:
                slots.append('MI_Fields_StreamWater')
            self.assertEqual(asset['material_slots'], slots)
            self.assertEqual(source['materials'], slots)
            self.assertNotIn('bake', source)
            self.assertNotIn('MI_S440_' + name[3:], kit['materials'])
            self.assertEqual(asset['lod_count'], 3)
            last = 6001
            for i in range(3):
                with self.subTest(name=name, level=i):
                    actual, pos, faces, mat, wear = read_lod(name, i)
                    self.assertEqual(slots, actual)
                    self.assertEqual(set(mat), set(range(len(slots))))
                    # UV1.U carries dark stains and handled wood. A generated
                    # lightmap or a missing mask would bleach entire boards.
                    self.assertLess(wear[mat == 0].min(), .5)
                    self.assertGreater(wear[mat == 0].max(), .86)
                    np.testing.assert_allclose(wear[mat != 0], 1.)
                    self.assertLess(len(faces), last)
                    self.assertEqual(asset['tris'][f'LOD{i}'], len(faces))
                    self.assertEqual(source['triangles_per_lod'][f'{name}_LOD{i}'], len(faces))
                    last = len(faces)
                    np.testing.assert_allclose(np.ptp(pos, axis=0), size, atol=.002)
                    np.testing.assert_allclose(pos[:, :2].max(axis=0)+pos[:, :2].min(axis=0), 0, atol=.002)
                    self.assertAlmostEqual(pos[:, 2].min(), 0, places=3)

    def test_installed_library_maps(self):
        kit = json.loads((KIT/'art_manifest.json').read_text())
        for slot in kit['assets'][TROUGH]['materials'] + kit['assets'][BALE]['materials']:
            with self.subTest(slot=slot):
                entry = kit['materials'][slot]
                folder = entry['library_textures']
                self.assertTrue(folder.startswith('/Game/Dink/'))
                self.assertEqual(set(entry['textures']), {'BC', 'N', 'ORM'})
                for file in entry['textures'].values():
                    package = ROOT/'Content'/folder.removeprefix('/Game/')/(Path(file).stem + '.uasset')
                    self.assertTrue(package.is_file(), package)
                material = ROOT/'Content/Dink/Materials/Stonebrook440'/(slot + '.uasset')
                self.assertTrue(material.is_file(), material)

    def test_companion_maps(self):
        manifest = json.loads((KIT/'Export/manifest.json').read_text())['assets']
        for name in (TROUGH, BARROW, BALE):
            asset, = [a for a in manifest if a['name'] == name]
            maps = {t['name']: t for t in asset['textures']}
            glb = (KIT/'Export'/asset['files']['glb']).read_bytes()
            size, = struct.unpack_from('<I', glb, 12)
            scene = json.loads(glb[20:20+size])
            self.assertEqual([m['name'] for m in scene['materials']], asset['material_slots'])
            materials = json.loads((KIT/'art_manifest.json').read_text())['materials']
            self.assertEqual(set(maps), {Path(path).stem for m in asset['material_slots']
                                         for path in materials[m]['textures'].values()})
            self.assertEqual({i['name'] for i in scene['images']}, set(maps))
            for image in scene['images']:
                record = maps[image['name']]
                view = scene['bufferViews'][image['bufferView']]
                start = 28 + size + view.get('byteOffset', 0)
                source = (KIT/'Export'/record['file']).read_bytes()
                self.assertEqual(record['sha256'], hashlib.sha256(source).hexdigest())
                self.assertTrue(glb[start:start+view['byteLength']] == source, image['name'])

    def test_wheel_and_both_legs_on_turf(self):
        for level in range(3):
            with self.subTest(level=level):
                _, pos, faces, mat, _ = read_lod(BARROW, level)
                # Iron in the centre of the front assembly is the tyre.
                steel = pos[np.unique(faces[mat == 1])]
                tyre = steel[(abs(steel[:, 0]) < 32) & (steel[:, 1] < -390)]
                centre = (tyre[:, 1:].max(axis=0) + tyre[:, 1:].min(axis=0))/2
                radius = np.linalg.norm(tyre[:, 1:]-centre, axis=1).max()
                self.assertTrue(221 < radius < 224)
                self.assertAlmostEqual(centre[1], radius, delta=.01)
                self.assertAlmostEqual(tyre[:, 2].min(), 0, places=3)
                self.assertAlmostEqual(np.ptp(tyre[:, 1]), np.ptp(tyre[:, 2]), delta=.01)
                feet = pos[(pos[:, 2] < .01) & (pos[:, 1] > 300)]
                for side in (-1, 1):
                    self.assertGreaterEqual(len(feet[feet[:, 0]*side > 230]), 4)
                wood = pos[faces[mat == 0]]
                # Keep the raked front wall as well as the floor. The wheel
                # rim and spokes fit inside a 72 mm wide strip on centre.
                tray = wood[(wood[:, :, 0].min(axis=1) < 32) & (wood[:, :, 0].max(axis=1) > -32)
                            & (wood[:, :, 2].min(axis=1) > 290) & (np.abs(wood[:, :, 0]).max(axis=1) > 36)]
                self.assertLess(tray[:, :, 1].min(), -570)
                self.assertGreater(radial_clearance(tray, centre) - radius, 5)

    def test_basin_wave_scale_and_waterline(self):
        source = json.loads((KIT/'art_manifest.json').read_text())
        record = source['assets'][TROUGH]
        export, = [a for a in json.loads((KIT/'Export/manifest.json').read_text())['assets']
                   if a['name'] == TROUGH]
        self.assertIs(record['nanite'], False)
        self.assertIs(export['nanite'], False)
        water = source['materials']['MI_Fields_StreamWater']
        params = water['basin']
        self.assertEqual(params['normal_map'], '/Game/Dink/Textures/Environment/T_Env_WaterNormal')
        self.assertTrue((ROOT/'Content/Dink/Textures/Environment/T_Env_WaterNormal.uasset').is_file())
        self.assertEqual(len(params['waves']), 2)
        rates = np.asarray(params['waves'])
        self.assertTrue(np.isfinite(rates).all())
        self.assertLess(rates[0, 0], rates[1, 0])
        self.assertGreater(abs(np.linalg.det(rates[:, 1:])), .0001)
        for key in ('scatter', 'absorb'):
            self.assertEqual(len(params[key]), 3)
            self.assertTrue(all(0 < x < .1 for x in params[key]))

        for level in range(3):
            # The shader damps ripples near the rim in metres. Check the
            # actual packed UVs including the FBX to Unreal V-axis flip.
            _, pos, faces, mat, _ = read_lod(TROUGH, level)
            top = (mat == 2) & (pos[faces][:,:,2].min(axis=1) > 404.9)
            self.assertEqual(int(top.sum()), 2)
            _, nodes = fbx.parse(KIT/record['lod_fbx'][level])
            objects = next(n for n in nodes if n.name == 'Objects')
            mesh, = [g for g in objects.find('Geometry') if g.props[1].startswith(TROUGH)]
            uv = mesh.first('LayerElementUV')
            uv0 = np.asarray(uv.first('UV').props[0]).reshape(-1, 2)
            corners = np.asarray(uv.first('UVIndex').props[0]).reshape(-1, 3)
            chart = uv0[corners[top]] * [1., -1.] + [0., 1.]
            offset_mm = (chart - [.20023, .36288])*3475.
            # The distant mesh drops its 1 mm bevel but reuses the near
            # chart origin. Both chart edges must remain inside the oak.
            limits = np.array([225., 701.5])
            actual = -pos[faces[top]][:,:,[1, 0]]
            self.assertTrue((offset_mm*np.sign(actual) > limits).all())
            self.assertTrue((abs(offset_mm) <= limits+2.6).all())
            np.testing.assert_allclose(offset_mm, actual, atol=1.1 if level == 2 else .05)

    def test_trough_reaches_all_four_walls(self):
        for level in range(3):
            _, pos, faces, mat, _ = read_lod(TROUGH, level)
            top = pos[np.unique(faces[mat == 2])]
            self.assertAlmostEqual(top[:, 2].max(), 405, delta=.01)
            walls = pos[np.unique(faces[mat == 0])]
            for i in (0, 1):
                for s in (-1, 1):
                    # Water just enters the four walls. Its edge cannot
                    # float clear or reach the outside face of any board.
                    end = (top[:, i]*s).max()
                    inside = 701.5 if i == 0 else 225
                    self.assertTrue(inside < end < inside+4)
                    edge = walls[(walls[:, i]*s >= inside-.01) & (walls[:, 2] > 400)]
                    self.assertGreater(len(edge), 0)
                    self.assertGreater((edge[:, i]*s).max()-end, 38)

def components(faces):
    """Connected vertex indices, largest shell first. The FBXs are indexed triangles."""
    neighbours = {}
    for face in faces:
        for index in face:
            neighbours.setdefault(index, set()).update(face)
    parts = []
    while neighbours:
        pending = [next(iter(neighbours))]
        group = set()
        while pending:
            index = pending.pop()
            if index not in group:
                group.add(index)
                pending.extend(neighbours.pop(index) - group)
        parts.append(sorted(group))
    return sorted(parts, key=len, reverse=True)


class StrawStack(unittest.TestCase):
    def test_bearing_surfaces_and_closed_ties(self):
        manifest = json.loads((KIT/'art_manifest.json').read_text())
        asset = manifest['assets'][BALE]
        exported = json.loads((KIT/'Export/manifest.json').read_text())['assets']
        entry, = [a for a in exported if a['name'] == BALE]
        self.assertEqual(len(entry['collision']), 1)
        self.assertEqual(asset['materials'], ['MI_S440_FieldStraw'])
        self.assertNotIn('MI_S440_HayBale_01', manifest['materials'])
        self.assertNotIn('bake', asset)
        surface = manifest['materials']['MI_S440_FieldStraw']
        self.assertTrue(surface['wear_uv1'])
        self.assertTrue(asset['import_normals'])
        self.assertEqual(surface['library_textures'], '/Game/Dink/Photoreal/Structures/Textures')
        for kind, path in surface['textures'].items():
            self.assertEqual(path, f'../PhotorealPass/Structures/Sets/Thatch/T_Terrain_Thatch_{kind}.png')
        previous = 6001
        retained = None
        for level in range(3):
            with self.subTest(level=level):
                slots, pos, tris, _, light = read_lod(BALE, level)
                self.assertEqual(slots, asset['materials'])
                self.assertLess(len(tris), previous)
                previous = len(tris)
                self.assertEqual(entry['tris'][f'LOD{level}'], len(tris))
                self.assertEqual(asset['triangles_per_lod'][f'{BALE}_LOD{level}'], len(tris))
                np.testing.assert_allclose(np.ptp(pos, axis=0), [1118.514, 692.917, 460.690], atol=.002)
                np.testing.assert_allclose(pos.min(axis=0), [-559.257, -346.459, 0.], atol=.002)
                # The old flat stem tips produced <0.2 sq mm faces and Unreal
                # reported nearly zero tangents. Test all three exported levels.
                a, b, c = pos[tris].transpose(1, 0, 2)
                self.assertGreater(np.linalg.norm(np.cross(b-a, c-a), axis=1).min()/2, .5)
                body, first, second, *stems = components(tris)
                # Loose tips can project above the stack. Only the compressed
                # core and twine need to fit inside the placement pitch.
                core = pos[body]
                for bearing in (0., 360.):
                    patch = core[abs(core[:, 2]-bearing) < .01]
                    self.assertGreater(np.ptp(patch[:, 0]), 400)
                    self.assertGreater(np.ptp(patch[:, 1]), 150)
                np.testing.assert_allclose([core[:, 2].min(), core[:, 2].max()], [0., 360.], atol=.002)
                self.assertLess(light.min(), .5)
                for y, ids in zip((-119, 119), sorted((first, second), key=lambda g: pos[g, 1].mean())):
                    rope = pos[ids]
                    np.testing.assert_allclose(rope[:, 1].mean(), y, atol=.01)
                    self.assertGreater(np.ptp(rope[:, 0]), 930)
                    self.assertGreater(np.ptp(rope[:, 2]), 358)
                    self.assertGreaterEqual(rope[:, 2].min(), 0.)
                    self.assertLessEqual(rope[:, 2].max(), 360.01)
                    match = np.isin(tris[:, 0], ids)
                    self.assertLess(light[match].max(), .35)
                    # Closed tubular loop, no end caps and no slit along the UV seam.
                    edges = np.stack([tris[match], np.roll(tris[match], 1, axis=1)], axis=2)
                    unique, counts = np.unique(np.sort(edges.reshape(-1, 2)), axis=0, return_counts=True)
                    self.assertTrue((counts == 2).all())
                    self.assertEqual(len(ids) - len(unique) + match.sum(), 0)
                tips = {tuple(v) for ids in stems for v in pos[ids]}
                if retained is not None:
                    self.assertTrue(tips < retained)
                retained = tips
