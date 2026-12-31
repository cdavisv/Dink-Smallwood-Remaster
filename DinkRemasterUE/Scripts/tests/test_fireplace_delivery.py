"""Cross-check the starting-house hearth and its roof continuation against native delivery."""
import json
from pathlib import Path
import sys
import unittest

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'Scripts'))
import art_standard_check as standard
import barrel_fbxparse as fbx

DELIVERY = PROJECT / 'SourceAssets/Art/Stonebrook/Refinements/FireplaceFiredClayV4NativeDelivery'
EVIDENCE = PROJECT / 'Docs/Verification/FireplaceV4Delivery'


def read(path):
    return json.loads(path.read_text())


class FireplaceDelivery(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.delivery = read(DELIVERY / 'manifest.json')
        cls.sources = {a['name']: a for a in read(DELIVERY / cls.delivery['source'])['assets']}
        cls.chimney, cls.hearth = sorted(cls.delivery['assets'], key=lambda row: row['name'])

    def test_installed_materials_and_levels_of_detail(self):
        native = read(EVIDENCE / 'PACKAGE_INVENTORY.json')['native']
        references = read(EVIDENCE / 'OFFLINE_PACKAGE_CHECK.json')['native_namespace_strings']
        roles = read(DELIVERY / self.delivery['shared_bindings'])['material_roles']
        maps = {r['material']: r['textures'] for r in roles.values()}
        meshes = {v['package']: k for k, v in native.items() if v['kind'] == 'native_mesh'}
        self.assertCountEqual(meshes, [self.chimney['content_path'], self.hearth['content_path']])
        self.assertCountEqual(self.sources, self.chimney['source_meshes'] + self.hearth['source_meshes'])
        for row in self.delivery['assets']:
            with self.subTest(mesh=row['name']):
                self.assertEqual(row['name'], Path(row['content_path']).name)
                lods = [self.sources[name] for name in row['source_meshes']]
                self.assertEqual(row['class'], lods[0]['class'])
                self.assertEqual(row['dimensions_m'], lods[0]['dimensions_m'])
                self.assertEqual(row['tris_per_lod'], {f'LOD{i}': s['triangles'] for i, s in enumerate(lods)})
                # Several Blender slots have no triangles and were omitted on import.
                installed = references[meshes[row['content_path']]]
                self.assertCountEqual(row['materials'], [Path(ref).name for ref in installed])
                self.assertCountEqual(row['materials'], [t['library_material'] for t in row['textures']])
                for texture in row['textures']:
                    textures = maps[texture['library_material']]
                    self.assertEqual(set(textures), {'BC', 'N', 'ORM'})
                    for channel in textures.values():
                        self.assertEqual(texture['size'], channel['size'])

    def test_only_chimney_extends_the_roof_without_a_sprite(self):
        origin = self.delivery['assembly_origin']
        source = self.sources[self.chimney['source_meshes'][0]]
        self.assertIsNone(source['identity']['sprite_counterpart'])
        self.assertEqual(source['identity']['assembly_origin'], origin)
        for lod in self.hearth['source_meshes']:
            self.assertEqual(self.sources[lod]['origin_identity']['origin'], origin)
            self.assertEqual(self.hearth['families'], self.sources[lod]['families'])
        screen = read(PROJECT / 'Content/Dink/Data/Art/stonebrook_refinement_fireplace_v2.json')
        replacement, = screen['replacements']
        self.assertEqual((screen['screen'], replacement['origin']), (1, origin))
        self.assertEqual(replacement['mesh'].split('.')[0], self.hearth['content_path'])
        mesh = standard.Asset(DELIVERY.name, self.chimney['name'])
        standard.harvest(self.chimney, mesh.name, 0, mesh, str(DELIVERY))
        uses = standard.architecture_runtime_uses()
        path = self.chimney['content_path']
        self.assertEqual(len(uses[path]), 1)
        self.assertTrue(standard.authored_architecture_exempt(mesh, {path}, uses))

    def test_camera_box_covers_the_mantel_at_every_detail_level(self):
        row, = read(PROJECT / 'Content/Dink/Data/Art/stonebrook_refinement_fireplace_v2.json')['replacements']
        box = row['camera_box_cm']
        # The local FBX axes can flip at import. The guard is centered in plan,
        # so the absolute distances from the hearth pivot stay the same.
        self.assertEqual(box['center'][:2], [0, 0])
        top = box['center'][2] + box['extent'][2]
        self.assertAlmostEqual(box['center'][2] - box['extent'][2], 18)  # raised hearth slab
        source = (DELIVERY / self.delivery['source']).parent
        for name in self.hearth['source_meshes']:
            with self.subTest(lod=name):
                _, nodes = fbx.parse(source / self.sources[name]['fbx'])
                objects = next(n for n in nodes if n.name == 'Objects')
                mesh, = [g for g in objects.find('Geometry') if g.first('LayerElementMaterial')]
                coords = iter(mesh.first('Vertices').props[0])
                shelf = [(abs(x)*100, abs(y)*100, z*100) for x, y, z in zip(coords, coords, coords)
                         if 1.47 <= z <= 1.68]
                self.assertTrue(shelf)
                for limit, axis in zip([*box['extent'][:2], top], zip(*shelf)):
                    margin = limit - max(axis)
                    self.assertGreaterEqual(margin, 0)
                    self.assertLess(margin, 2, 'Camera pulls in before the shelf')

    def test_fitted_parts_follow_the_fireplace_when_the_room_resizes(self):
        import world_scale_convert_art as scale

        placement, = [r for r in read(PROJECT / 'ImportData/placements.json')['placements']
                      if r['id'] == self.delivery['assembly_origin']]
        self.assertEqual((placement['map_x'], placement['map_y']), scale.HEARTH_PIXEL)
        screen, = [s for s in read(PROJECT / 'ImportData/screens.json')['screens'] if s['screen'] == 1]
        room = read(PROJECT / 'Content/Dink/Data/Art/stonebrook.json')
        fireplace, = read(PROJECT / 'Content/Dink/Data/Art/stonebrook_refinement_fireplace_v2.json')['replacements']
        # The FBX uses a room-centred pivot for the stack and a local pivot for the hearth.
        def check_fit(corners):
            pixel = scale.generator_world(corners, scale.HEARTH_PIXEL, 0)
            origin = [p + o for p, o in zip(pixel, fireplace['offset_cm'])]
            elements = {e['name']: e for e in room['elements']}
            offsets = {'Chimney_Stonebrook_V8': [45.9375, 597.1875, 350],
                       'Chimney_Flashing_01': [-24.0625, 3.5, 414],
                       'Candle2': [-79.8, 38.5, 166.5]}
            for name, delta in offsets.items():
                item = elements[name]
                self.assertEqual(item['scale'], [1, 1, 1])
                for p, o, d in zip(item['world_cm'], origin, delta):
                    self.assertAlmostEqual(p - o, d, places=4, msg=name)

        check_fit(screen['corners'])
        smaller = {'nw': [40, 50], 'ne': [66.25, 50], 'se': [66.25, 67.5], 'sw': [40, 67.5]}
        report = dict(space=0, object=0, lights=0, warp_overrides=0, postprocess=0, ratio=[])
        scale.convert_manifest(room, {1: screen}, {1: {'corners': smaller}}, report)
        check_fit(smaller)

    def test_flashing_covers_the_roof_cutout_without_collision(self):
        room = read(PROJECT / 'Content/Dink/Data/Art/stonebrook.json')
        elements = {e['name']: e for e in room['elements']}
        sheet = elements['Chimney_Flashing_01']
        for flag in ('collision', 'camera_occluder', 'can_affect_navigation'):
            self.assertIs(sheet[flag], False)
        asset, = read(DELIVERY.parent / 'HearthFlashingV1/manifest.json')['assets']
        self.assertEqual(sheet['mesh'].split('.')[0], asset['content_path'])
        self.assertEqual(asset['materials'], ['MI_Shared_IronLead2m'])
        # Extents measured on the inside edges of the north-west roof's boards
        # in SM_IndoorRoof_WN_01.fbx, converted to Unreal local centimetres.
        roof = elements['IndoorRoof_WN_01']
        for axis, limits in enumerate([(-123, -17), (-626.69, -560.69)]):
            half = 50 * asset['dimensions_m'][axis] * sheet['scale'][axis]
            for edge in limits:
                position = roof['world_cm'][axis] + edge * roof['scale'][axis]
                self.assertLess(abs(position - sheet['world_cm'][axis]), half - 5)
