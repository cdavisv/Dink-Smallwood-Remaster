"""Keep the species, original placement and collision independent on screen 438."""
import ast
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
FIELDS = ROOT / 'SourceAssets/Art/StonebrookFields'
ART = ROOT / 'Content/Dink/Data/Art'


def load(path):
    return json.loads(path.read_text())


def tree(data):
    row, = [r for r in data['elements'] if r['name'] == 'S438_P01_Tree']
    return row


class PondWillow(unittest.TestCase):
    def test_species_and_proxy(self):
        inventory = load(FIELDS / 'inventory_438.json')
        card, = [p for p in inventory['placements'] if p['id'] == 'S438_P01']
        self.assertEqual((card['seq'], card['frame'], card['class_id']), (32, 3, 'tree_willow'))
        family, = [r for r in load(ART / 'families.json')['families'] if r['family'] == card['class_id']]
        manifest = load(ART / 'stonebrook_fields_438.json')
        row = tree(manifest)
        self.assertEqual(row['visual_mesh'], family['mesh'])
        self.assertTrue(row['mesh'].endswith('.SM_Oak_Stonebrook_01'))
        self.assertTrue(row['collision'])
        self.assertEqual(manifest['authored_collision_screens'], [438])
        self.assertEqual(manifest['preserve_low_collision_screens'], [438])
        self.assertEqual(manifest['hide_origins'], [card['id']])
        self.assertEqual(len(inventory['protected_actor_ids']), 6)
        self.assertEqual([r for r in manifest['elements'] if 'visual_mesh' in r], [row])

    def test_reimport(self):
        layout = load(FIELDS / 'fields_438_layout.json')
        source = tree(layout)
        self.assertEqual(source, tree(load(FIELDS / 'RuntimeVariants/fields_438_pine_v3_layout.json')))
        self.assertEqual(source['source_pixel'], [236, 197])
        # Exercise the editor's pure element conversion without importing unreal.
        path = ROOT / 'Scripts/import_stonebrook_art.py'
        module = ast.parse(path.read_text())
        module.body = [fn for fn in module.body if isinstance(fn, ast.FunctionDef)
                       and fn.name == 'runtime_element']
        env = dict(SPEC={'assets': {}}, LAYOUT_SCREEN=438, world_pixel=lambda xy, *_: xy)
        exec(compile(module, str(path), 'exec'), env)
        live = tree(load(ART / 'stonebrook_fields_438.json'))
        converted = env['runtime_element'](source, layout['asset_paths'][source['mesh']])
        for key in ('name', 'mesh', 'visual_mesh', 'collision', 'scale', 'rotation_deg'):
            self.assertEqual(converted[key], live[key])
        ordinary = source.copy()
        ordinary.pop('visual_mesh')
        self.assertNotIn('visual_mesh', env['runtime_element'](ordinary, live['mesh']))
