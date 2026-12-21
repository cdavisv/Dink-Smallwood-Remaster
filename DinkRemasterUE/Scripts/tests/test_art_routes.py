"""Placement, aperture and audit checks for the art routes."""
import json
from pathlib import Path
import sys
import unittest

SCRIPTS = Path(__file__).resolve().parents[1]
PROJECT = SCRIPTS.parent
sys.path.insert(0, str(SCRIPTS))
from art_standard_check import Asset, harvest  # noqa: E402
from PhotorealQA.visual_sweep_report import flat_overlaps  # noqa: E402


class ArtRouteTests(unittest.TestCase):
    def test_instance_overlap(self):
        def piece(x, z=0):
            return {'min': [x, 0, z], 'max': [x + 60, 60, z + 2]}

        group = dict(piece(0), cn='group')
        group['max'][0] = 1000
        group['is'] = [piece(0), piece(940)]
        middle = dict(piece(500), cn='middle')
        self.assertEqual(list(flat_overlaps([group, middle])), [])
        group['is'].extend([piece(505), piece(505, 1)])
        self.assertEqual(len(list(flat_overlaps([group, middle]))), 1)
        group['is'].append(piece(950))
        self.assertEqual(len(list(flat_overlaps([group]))), 1)

    def test_cave_kit_and_lanterns(self):
        data = PROJECT / 'Content/Dink/Data'
        kit = PROJECT / 'SourceAssets/Art/PhotorealPass/Caverns'
        modules = json.loads((kit / 'manifest.json').read_text())['modules']
        for module in modules:
            name = module['name']
            self.assertTrue((kit / module['fbx']).is_file(), name)
            self.assertTrue((PROJECT / 'Content/Dink/Photoreal/Structures' / (name + '.uasset')).is_file(), name)
            self.assertEqual(module['open_edges'], 0)
            self.assertLess(module['lod2_triangles'], module['lod1_triangles'])
            self.assertLess(module['lod1_triangles'], module['lod0_triangles'])
            self.assertLessEqual(module['lod0_triangles'], 8000)
        classes = json.loads((data / 'Environment/ground_classes.json').read_text())['screens']
        caves = {key for key, row in classes.items() if 'cave_wall' in row['classes']}
        sets = json.loads((data / 'Art/structure_sets.json').read_text())['screens']
        env = json.loads((data / 'Environment/environment.json').read_text())['indoor']['dungeon']
        self.assertEqual(set(env['lanterns_px']), caves - {'229'})  # cellar has its own lighting
        self.assertTrue(caves.issubset(set(map(str, env['ceiling_screens']))))
        for key in caves:
            gallery, = [s for s in sets[key]['houses'] if s['kind'] == 'cave']
            self.assertEqual(gallery['hide'], [])
            self.assertGreater(sum('SM_Cave_Shale_' in m['mesh'] for m in gallery['modules']), 0)
            for x, y in env['lanterns_px'].get(key, []):
                self.assertTrue(0 < x < 600 and 0 < y < 400)

    def test_rock_openings(self):
        data = PROJECT / 'Content/Dink/Data'
        kit = PROJECT / 'SourceAssets/Art/PhotorealPass/Sinkhole'
        module, = json.loads((kit / 'manifest.json').read_text())['modules']
        asset = Asset('PhotorealPass', module['name'])
        harvest(module, asset.name, 0, asset, kit)
        self.assertEqual(asset.tris, module['lod0_triangles'])
        self.assertLessEqual(asset.tris, 4000)
        self.assertLess(module['lod2_triangles'], module['lod1_triangles'])
        self.assertLess(module['lod1_triangles'], asset.tris)
        self.assertEqual((module['open_edges'], module['collision_hulls']), (0, 0))
        for name in module['materials'] + [module['name']]:
            self.assertTrue((PROJECT / 'Content/Dink/Photoreal/Structures' / (name + '.uasset')).is_file(), name)
        rows = json.loads((data / 'Art/families.json').read_text())['families']
        pit, = [row for row in rows if row['family'] == 'ground_hole_dark']
        self.assertTrue(pit['mesh'].endswith('.' + asset.name))
        self.assertTrue(pit['placements_only'])
        placements = json.loads((PROJECT / 'ImportData/placements.json').read_text())['placements']
        ids = {p['id'] for p in placements if (p['seq'], p['frame']) == (89, 9)}
        self.assertEqual(ids, set(pit['offset_cm']))
        cuts = json.loads((data / 'Environment/landform_holes.json').read_text())['holes']
        self.assertFalse(ids.intersection(h['id'] for h in cuts))

    def test_shaft_rims(self):
        data = PROJECT / 'Content/Dink/Data'
        sets = json.loads((data / 'Art/structure_sets.json').read_text())['screens']
        rows = json.loads((data / 'Environment/landform_holes.json').read_text())['holes']
        holes = {h['id']: h for h in rows}
        ps = json.loads((PROJECT / 'ImportData/placements.json').read_text())['placements']
        for p in ps:
            if (p['seq'], p['frame'], p['vision']) != (89, 10, 0):
                continue
            with self.subTest(origin=p['id']):
                screen = p['screen']
                owner, = [h for h in sets[str(screen)]['houses'] if p['id'] in h['hide']]
                shaft, = [m for m in owner['modules'] if m['mesh'].endswith('/SM_Cave_Hole_PR')]
                if screen == 85:
                    self.assertNotIn(p['id'], holes)
                    self.assertGreater(shaft['offset_cm'][2] - 136 * shaft['scale'][2], 0)
                    continue
                hole = holes[p['id']]
                self.assertEqual(screen, hole['screen'])
                self.assertNotIn('floor_cm', hole)
                for corner in hole['polygon_px']:
                    for axis, (inner, outer, metres) in enumerate(((.85, 1.01, p['scale_x']), (.65, .81, p['scale_y']))):
                        self.assertEqual(corner[axis] % 10, 0)
                        radius = abs(corner[axis] - shaft['px'][axis]) * metres / shaft['scale'][axis]
                        self.assertLess(inner, radius)
                        self.assertLess(radius, outer)
                if p['is_warp']:
                    rect = p['hardness']['rect']
                    for axis, (outer, metres) in enumerate(((1.01, p['scale_x']), (.81, p['scale_y']))):
                        reach = outer * shaft['scale'][axis] / metres
                        self.assertLessEqual(max(abs(c - shaft['px'][axis]) for c in rect[axis::2]), reach)
                else:
                    self.assertTrue(any(m['mesh'].endswith('/SM_Bridge_Wood_Deck_PR') for m in owner['modules']))


if __name__ == '__main__':
    unittest.main()
