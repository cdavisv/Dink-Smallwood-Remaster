"""Verify the four authored stones and the actors that own them."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
import art_coverage  # noqa: E402


class WindemereStones(unittest.TestCase):
    def setUp(self):
        self.data = ROOT / 'Content/Dink/Data/Art'
        self.rows = json.loads((self.data / 'families.json').read_text())['families']
        self.kit = ROOT / 'SourceAssets/Art/PhotorealPass/Windemere'
        self.modules = {m['name']: m for m in json.loads((self.kit / 'manifest.json').read_text())['modules']}

    def test_models_are_on_placed_actors_only(self):
        places = {r['id']: r for r in json.loads((ROOT / 'ImportData/placements.json').read_text())['placements']}
        used = {}
        for family in self.rows:
            for origin, mesh in family.get('actor_meshes', {}).items():
                p = places[origin]
                self.assertEqual(p['representation'], 'actor', origin)
                if 'frame' in family:       # a row of one picture: '<sequence> <graphics path>' and its frame
                    self.assertEqual((str(p['seq']), p['frame']), (family['family'].split()[0], family['frame']), origin)
                else:
                    self.assertEqual(p['class_id'], family['family'], origin)
                self.assertTrue((ROOT / 'Content' / (mesh.split('.')[0].removeprefix('/Game/')+'.uasset')).is_file())
                if mesh.split('.')[-1] in self.modules:
                    self.assertIn(origin, family.get('offset_cm', {}))     # the stones need offsets; flasks and the like may sit on the sprite's own spot
                    used[origin] = mesh.split('.')[-1]
        self.assertEqual(used, {
            'S535_P12': 'SM_HeartSlab_PR', 'S536_P15': 'SM_OchreFault_PR', 'S536_P02': 'SM_OchreBank_PR',
            'S536_P34': 'SM_MarshStone_PR', 'S536_P70': 'SM_MarshStone_PR', 'S601_P08': 'SM_MarshStone_PR'})

    def test_three_complete_details_per_stone(self):
        self.assertEqual(len(self.modules), 4)
        for model in self.modules.values():
            self.assertTrue((self.kit / model['source_blend']).is_file())
            self.assertTrue((self.kit / model['fbx']).is_file())
            self.assertEqual((model['class'], model['collision_hulls'], model['open_edges']), ('prop', 0, 0))
            a,b,c = [model[f'lod{i}_triangles'] for i in range(3)]
            self.assertTrue(6000 >= a > b > c > 0)

    def test_actor_model_cannot_borrow_default_coverage(self):
        class Assets:
            def resolve(self, path):
                return ('OchreFault' not in path, 'unavailable')
        notes = []
        rows, _, _ = art_coverage.load_families(Assets(), notes)
        red = next(row for row in rows if row['family'] == 'boulder_red')
        self.assertIsNone(red['actor_meshes']['S536_P15'])
        self.assertIn('OchreBank', red['actor_meshes']['S536_P02'])
        self.assertTrue(any('S536_P15' in n and 'unavailable' in n for n in notes))
