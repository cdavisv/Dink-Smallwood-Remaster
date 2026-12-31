"""Screen 440 keeps the loose hand tools at their original map coordinates."""
import hashlib
import importlib.util
import json
import struct
import unittest
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / 'SourceAssets/Art/Stonebrook440'


TOOLS = {'Axe_Felling': (6000, 2), 'Tongs_Iron': (1500, 1), 'Hatchet': (1500, 1)}


class StonebrookFarm(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        path = ROOT / 'Scripts/PhotorealQA/check_stonebrook_farm.py'
        spec = importlib.util.spec_from_file_location('check_farm', path)
        farm = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(farm)
        cls.farm = farm

    def test_tools_clear_their_own_turf(self):
        art = json.loads((ROOT/'Content/Dink/Data/Art/structure_sets.json').read_text())
        screen = art['screens']['440']
        placements = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
        source = {item['id']: item for item in placements}
        cottage, = [h for h in screen['houses'] if h['kind'] == 'cottage']
        tools = {m['mesh'].split('/')[-1]: m for m in cottage['modules'] if m.get('clear_grass')}
        self.assertEqual(len(tools), 3)
        for number, name in enumerate(('Axe_Felling', 'Tongs_Iron', 'Hatchet'), 23):
            origin = f'S440_P{number}'
            tool = tools[f'SM_{name}_01']
            self.assertIn(origin, cottage['hide'])
            self.assertEqual(screen['stands_for'][origin], cottage['id'])
            self.assertEqual(tool['px'], [source[origin]['map_x'], source[origin]['map_y']])
            self.assertEqual(tool['offset_cm'], [0., 0., 0.])

    def test_installed_farm_maps(self):
        record = json.loads((KIT/'art_manifest.json').read_text())
        for prop in TOOLS:
            with self.subTest(prop=prop):
                asset = record['assets'][f'SM_{prop}_01']
                material_name = 'HandTools'
                self.assertEqual(asset['materials'], [f'MI_S440_{material_name}'])
                material = record['materials'][asset['materials'][0]]
                self.assertEqual(set(material['textures']), {'BC', 'N', 'ORM'})
                self.assertTrue(material['normal_flip_green'])
                for kind, path in material['textures'].items():
                    self.assertEqual(path, f'Textures/T_S440_{material_name}_{kind}.png')
                    with Image.open(KIT/path) as image:
                        self.assertEqual(image.size, (asset['tex_px'],)*2)
                        image.verify()
                    package = ROOT/'Content/Dink/Textures/Stonebrook440'/Path(path).with_suffix('.uasset').name
                    self.assertTrue(package.is_file(), package)

    def test_chopping_block_shared_surfaces(self):
        name = 'SM_ChoppingBlock_Axe_01'
        source = json.loads((KIT/'art_manifest.json').read_text())
        asset = source['assets'][name]
        self.assertEqual(asset['materials'], ['MI_S440_HandTools', 'MI_Veg_Deadwood', 'MI_Veg_DeadwoodEnd'])
        self.assertNotIn('bake', asset)
        self.assertEqual(asset['tex_px'], 2048)
        self.assertEqual(asset['collision_hulls'], 1)
        self.assertIs(asset['nanite'], False)
        exported, = [e for e in json.loads((KIT/'Export/manifest.json').read_text())['assets']
                     if e['name'] == name]
        self.assertEqual(exported['material_slots'], asset['materials'])
        self.assertIs(exported['nanite'], False)
        self.assertEqual(exported['lod_count'], 3)
        self.assertNotIn('MI_S440_ChoppingBlock_Axe_01', source['materials'])
        sizes = []
        paths = {}
        for material in asset['materials']:
            entry = source['materials'][material]
            self.assertEqual(set(entry['textures']), {'BC', 'N', 'ORM'})
            self.assertTrue(entry['normal_flip_green'])
            if material.startswith('MI_Veg'):
                self.assertTrue(entry['reuse_existing'])
                self.assertEqual(entry['package'], '/Game/Dink/Photoreal/Vegetation/' + material)
                self.assertTrue((ROOT/'Content/Dink/Photoreal/Vegetation'/f'{material}.uasset').is_file())
            for channel, file in entry['textures'].items():
                texture = KIT / file
                self.assertEqual(texture.stem, f'T_{material[3:]}_{channel}')
                paths[texture.stem] = texture
                with Image.open(texture) as image:
                    if channel == 'BC':
                        sizes.append(image.size)
                    image.verify()
        self.assertEqual(sizes, [(512, 512), (1024, 2048), (1024, 1024)])
        self.assertEqual({entry['name'] for entry in exported['textures']}, set(paths))
        for entry in exported['textures']:
            path = paths[entry['name']]
            self.assertEqual((KIT/'Export'/entry['file']).resolve(), path.resolve())
            self.assertEqual(entry['sha256'], hashlib.sha256(path.read_bytes()).hexdigest())
            with Image.open(path) as image:
                self.assertEqual(entry['size'], list(image.size))
        glb = (KIT/asset['fbx']).with_suffix('.glb').read_bytes()
        size, = struct.unpack_from('<I', glb, 12)
        data = json.loads(glb[20:20+size])
        self.assertEqual([m['name'] for m in data['materials']], asset['materials'])
        self.assertEqual({i['name'] for i in data['images']}, set(paths))
        for image in data['images']:
            view = data['bufferViews'][image['bufferView']]
            start = 28 + size + view.get('byteOffset', 0)
            self.assertTrue(paths[image['name']].read_bytes() == glb[start:start+view['byteLength']], image['name'])

        spec = importlib.util.spec_from_file_location('fbxparse', ROOT.parent/'tools/blender/dinkasset/fbxparse.py')
        reader = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(reader)

        def area(tris):
            a, b, c = tris.transpose(1, 0, 2)
            return np.linalg.norm(np.cross(b-a, c-a), axis=1).sum()/2

        last = 6001
        self.assertEqual(len(asset['lod_fbx']), 3)
        for i, file in enumerate(asset['lod_fbx']):
            _, nodes = reader.parse(KIT/file)
            objects = next(n for n in nodes if n.name == 'Objects')
            slots = [m.props[1].split('\x00')[0] for m in objects.find('Material')]
            self.assertEqual(slots, asset['materials'])
            mesh, = [g for g in objects.find('Geometry') if g.props[1].startswith(name)]
            points = np.asarray(mesh.first('Vertices').props[0]).reshape(-1, 3)
            np.testing.assert_allclose(points.min(axis=0), [-.458978, -.289600, 0], atol=.00001)
            np.testing.assert_allclose(points.max(axis=0), [.458978, .289600, .845934], atol=.00001)
            faces = np.asarray(mesh.first('PolygonVertexIndex').props[0]).reshape(-1, 3).copy()
            faces[:, 2] = ~faces[:, 2]
            self.assertEqual(len(faces), asset['triangles_per_lod'][f'{name}_LOD{i}'])
            self.assertLess(len(faces), last)
            last = len(faces)
            material = np.asarray(mesh.first('LayerElementMaterial').first('Materials').props[0])
            uv = mesh.first('LayerElementUV')
            coords = np.asarray(uv.first('UV').props[0]).reshape(-1, 2)
            tex = coords[np.asarray(uv.first('UVIndex').props[0]).reshape(-1, 3)]
            self.assertTrue(np.all((tex >= 0) & (tex <= 1)))
            # The kit validator assumes one square map. Measure each physical sheet.
            for index, resolution in enumerate(sizes):
                skin = material == index
                texels = area(np.pad(tex[skin]*resolution, ((0, 0), (0, 0), (0, 1))))
                density = np.sqrt(texels / area(points[faces[skin]]))
                self.assertTrue(256 <= density <= 1024, (index, density))
            blade = points[faces[material == 0]].reshape(-1, 3)
            top = points[faces[material == 2]].reshape(-1, 3)
            bite = top[:, 2].max() - blade[:, 2].min()
            self.assertTrue(.035 < bite < .055)
            self.assertLess(np.linalg.norm(blade[blade[:, 2].argmin(), :2] - [.16, .01]), .15)

    def test_shared_yard_surfaces_after_import(self):
        for name, surfaces in self.farm.YARD_SURFACES.items():
            with self.subTest(name=name):
                self.check_surface_change(name, surfaces)

    def check_surface_change(self, name, surfaces):
        original = f'/Game/Dink/Materials/Stonebrook440/MI_S440_{name}.MI_S440_{name}'
        item = {'inst': 1, 'mats': [{'m': original}]}
        self.farm.check_material(item, name, reference=True)
        with self.assertRaises(ValueError):
            self.farm.check_material(item, name)
        item['mats'] = [{'m': m} for m in surfaces]
        self.farm.check_material(item, name)
        item['mats'][0]['badtex'] = True
        with self.assertRaises(ValueError):
            self.farm.check_material(item, name)
        item['mats'].pop()
        with self.assertRaises(ValueError):
            self.farm.check_material(item, name)

    def test_tool_source_and_export(self):
        source = json.loads((KIT / 'art_manifest.json').read_text())
        exports = json.loads((KIT / 'Export/manifest.json').read_text())['assets']
        lods = json.loads((KIT / 'fbx_lod_export.json').read_text())['files']
        for tool, (budget, hulls) in TOOLS.items():
            with self.subTest(tool=tool):
                name = f'SM_{tool}_01'
                asset = source['assets'][name]
                exported, = [a for a in exports if a['name'] == name]
                self.assertEqual(exported['material_slots'], ['MI_S440_HandTools'])
                self.assertEqual(len(exported['collision']), hulls)
                self.assertEqual(asset['tex_px'], 512)
                self.assertEqual({t['role'] for t in exported['textures']}, {'BC', 'N', 'ORM'})
                for texture in exported['textures']:
                    path = KIT / 'Export' / texture['file']
                    self.assertEqual(texture['size'], [512, 512])
                    self.assertEqual(path.name, f"T_S440_HandTools_{texture['role']}.png")
                    self.assertEqual(path.read_bytes(), (KIT / 'Textures' / path.name).read_bytes())
                # The Blender glTF exporter can warn about an optional encoder.
                # Check the companion file and all its embedded maps directly.
                glb = (KIT / 'Export' / exported['files']['glb']).read_bytes()
                magic, version, length, size, chunk = struct.unpack_from('<4sIII4s', glb)
                self.assertEqual((magic, version, length, chunk), (b'glTF', 2, len(glb), b'JSON'))
                scene = json.loads(glb[20:20 + size])
                self.assertEqual([m['name'] for m in scene['materials']], ['MI_S440_HandTools'])
                self.assertEqual({i['name'] for i in scene['images']},
                                 {t['name'] for t in exported['textures']})
                self.assertTrue(all('bufferView' in i for i in scene['images']))
                self.assertEqual(exported['lod_count'], 3)
                counts = [exported['tris'][f'LOD{i}'] for i in range(3)]
                self.assertTrue(budget >= counts[0] > counts[1] > counts[2] > 0)
                for level, count in enumerate(counts):
                    self.assertEqual(asset['triangles_per_lod'][f'{name}_LOD{level}'], count)
                    fb, = [x for x in lods if x['file'] == asset['lod_fbx'][level]]
                    self.assertTrue((KIT / fb['file']).is_file())
                    self.assertEqual(fb['zero_normals'], 0)
                    self.assertGreater(fb['normal_count'], 0)
                    self.assertEqual(fb['triangles'], count)
                    self.assertEqual(fb['collision_hulls'], hulls if level == 0 else 0)
                    self.assertTrue(fb['ok'])

    def test_straw_slot_and_stack(self):
        def slot(name):
            return {'m': f'/Game/Dink/Materials/Stonebrook440/{name}.{name}'}

        item = {'inst': 3, 'mats': [slot('MI_S440_HayBale_01')],
                'is': [{'min': [0., 0., z]} for z in (36., 0., 0.)]}
        self.farm.check_bales(item, reference=True)
        with self.assertRaises(ValueError):
            self.farm.check_bales(item)
        item['mats'] = [slot('MI_S440_FieldStraw')]
        self.farm.check_bales(item)
        for flag in ('default', 'badtex'):
            with self.assertRaises(ValueError):
                self.farm.check_bales(dict(item, mats=[dict(item['mats'][0], **{flag: True})]))
        item['is'][0]['min'][2] = 46.
        with self.assertRaises(ValueError):
            self.farm.check_bales(item)

    def test_yard_rejects_private_bakes_and_incomplete_slots(self):
        for key, names in self.farm.YARD_SURFACES.items():
            previous = 'MI_S440_' + key
            item = {'inst': 1, 'mats': [{'m': f'/Game/Dink/Materials/Stonebrook440/{previous}.{previous}'}]}
            self.farm.check_material(item, key, reference=True)
            with self.assertRaises(ValueError):
                self.farm.check_material(item, key)
            item['mats'] = [{'m': name} for name in sorted(names)]
            self.farm.check_material(item, key)
            item['mats'][0]['badtex'] = True
            with self.assertRaises(ValueError):
                self.farm.check_material(item, key)
            item['mats'].pop(0)
            with self.assertRaises(ValueError):
                self.farm.check_material(item, key)

    def test_old_material_only_allowed_in_reference_capture(self):
        for tool in TOOLS:
            key = tool + '_01'
            prefix = '/Game/Dink/Materials/Stonebrook440/MI_S440_'
            slot = {'m': f'{prefix}{key}.MI_S440_{key}'}
            item = {'inst': 1, 'mats': [slot]}
            self.farm.check_material(item, key, reference=True)
            with self.assertRaises(ValueError):
                self.farm.check_material(item, key)
            slot['m'] = prefix + 'HandTools.MI_S440_HandTools'
            self.farm.check_material(item, key)
            for flag in ('badtex', 'default'):
                slot[flag] = True
                with self.assertRaises(ValueError):
                    self.farm.check_material(item, key, reference=True)
                del slot[flag]

    def test_turf_rejects_smears_and_flat_colour(self):
        blank = Image.new('L', (1280, 720), 98)
        with self.assertRaises(ValueError):
            self.farm.check_turf(blank)
        stripes = Image.new('L', (1, 720))
        stripes.putdata([70 if row % 4 < 2 else 150 for row in range(720)])
        with self.assertRaises(ValueError):
            self.farm.check_turf(stripes.resize((1280, 720), Image.Resampling.NEAREST))
        self.farm.check_turf(Image.effect_noise((1280, 720), 25))

    def test_scythe_clears_the_fence_only_on_440(self):
        data = ROOT / 'Content/Dink/Data/Art'
        families = json.loads((data / 'families.json').read_text())['families']
        scythe, = [f for f in families if f.get('family') == 'scythe']
        self.assertEqual(scythe['offset_cm'], {'S440_P22': [0, -86, 0]})
        blockers = json.loads((data / 'player_blockers.json').read_text())['meshes']
        self.assertNotIn(scythe['mesh'], {m['mesh'] for m in blockers})
        screen = json.loads((data / 'structure_sets.json').read_text())['screens']['440']
        self.assertNotIn('S440_P22', screen['stands_for'])
