"""Protect the scope of the placed burns, gate fires, thorn hazard and duck remains."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
import art_coverage as coverage  # noqa: E402


class FieldArt(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.placed = {p['id']: p for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']}
        cls.rows, _, _ = coverage.load_families(coverage.Assets(), [])
        cls.raw = json.loads((ROOT/'Content/Dink/Data/Art/families.json').read_text())['families']

    def row(self, origin):
        p = self.placed[origin]
        row = coverage.family_binding(self.rows, p['seq'], p['class_id'], p['frame'])
        self.assertIsNotNone(row)
        self.assertTrue(coverage.family_row_dresses_script(row, p['script']))
        return row

    def test_north_wall_only(self):
        for frame, origin in [(2, 'S066_P23'), (3, 'S066_P24')]:
            r = self.row(origin)
            self.assertEqual(r['key'], ('seqframe', 158, frame))
            self.assertEqual(r['effect_origins'], {origin})
            self.assertIn('MI_Decal_BurnHole', r['mesh'])
            self.assertEqual(r['scripted_scripts'], {'box-e'})
            self.assertFalse(coverage.family_row_dresses_script(r, 'box1-e'))

    def test_gate_is_separate_from_hellfire(self):
        r = self.row('S366_P09')
        self.assertIs(r, self.row('S366_P14'))
        self.assertEqual(r['effect_origins'], {'S366_P09', 'S366_P14'})
        self.assertIn('MI_FX_Hearth', r['mesh'])
        missile = next(r for r in self.raw if r['family'].startswith('512 '))
        self.assertIn('MI_FX_Hellfire_Front', missile['effect'])
        self.assertFalse(missile.get('effect_placed'))

    def test_landed_heads(self):
        head = next(r for r in self.raw if r['family'] == 'duck_head')
        remains = next(r for r in self.raw if r['family'] == 'duck_corpse')
        self.assertTrue(remains['placements_only'])
        self.assertEqual(remains['scale'], head['scale'])
        for origin in ('S100_P27', 'S521_P05'):
            self.assertEqual(self.row(origin)['mesh'], head['mesh'])

    def test_briar_keeps_original_touch(self):
        thorn = self.row('S192_P05')
        self.assertEqual(thorn['scripted_scripts'], {'thorn'})
        self.assertFalse(coverage.family_row_dresses_script(thorn, 'other'))
        self.assertNotIn('S192_P06', thorn['actor_meshes'])
        kit = ROOT/'SourceAssets/Art/PhotorealPass/Briar'
        model, = json.loads((kit/'manifest.json').read_text())['modules']
        self.assertEqual(thorn['actor_meshes']['S192_P05'].split('.')[-1], model['name'])
        self.assertEqual((model['class'], model['collision_hulls'], model['open_edges']), ('prop', 0, 0))
        a, b, c = (model[f'lod{i}_triangles'] for i in range(3))
        self.assertTrue(6000 >= a > b > c > 0)
        for asset in [model['name'], *model['materials']]:
            self.assertTrue((ROOT/'Content/Dink/Photoreal/Structures'/f'{asset}.uasset').is_file())
        for key in ('source_blend', 'fbx'):
            self.assertTrue((kit/model[key]).is_file())
