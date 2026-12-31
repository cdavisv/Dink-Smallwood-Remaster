"""Family and capture checks for the merchant and farmer."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
NPC = ROOT/'SourceAssets/Art/PhotorealPass/Characters/NPC'
QA = ROOT/'Scripts/PhotorealQA'
sys.path.insert(0, str(QA))
from check_tailors import ANGLES, COSTUMES, IDLE, PEOPLE, check_collar, check_front, check_markers, materials  # noqa: E402


class TownClothing(unittest.TestCase):
    def test_fitted_sources(self):
        for base in ('Merchant', 'Peasant'):
            source = NPC/base
            data = json.loads((source/'manifest.json').read_text())
            self.assertEqual((data['bone_count'], data['root_bone'], data['animation_set']), (89, 'root', 'NpcM'))
            self.assertEqual(set(data['material_slots']), set(materials(base)))
            self.assertEqual(len(data['lods']), 4)
            self.assertEqual(len(data['fbx']), 4)
            limit = {'Merchant': 57001, 'Peasant': 38001}[base]    # 28 Dec 2026: grown hair on both; 30 Dec: the merchant's draped coat, shawl and boots (about 50,000 in the finest mesh only)
            for index, (level, file) in enumerate(zip(data['lods'], data['fbx'])):
                self.assertEqual(level['mesh'], f'SK_{base}_Photoreal_LOD{index}')
                self.assertEqual(Path(file).stem, level['mesh'])
                self.assertTrue((source/file).is_file())
                self.assertLessEqual(level['max_influences'], 4)
                self.assertEqual(level['unweighted'], 0)
                self.assertTrue(0 < level['triangles'] < limit)
                limit = level['triangles']

    def test_all_costumes(self):
        rows = json.loads((NPC/'variants.json').read_text())['variants']
        twins = {key for key, row in rows.items() if row['base'] == 'NPC/Merchant'}
        self.assertEqual(twins | {'Merchant', 'Peasant'}, COSTUMES)
        for name in COSTUMES:
            folder = ROOT/'Content/Dink/Photoreal/Characters/NPC'/name
            self.assertTrue((folder/f'SK_{name}_Photoreal.uasset').is_file())
            if name in twins:
                slots = {k for k, v in materials(name).items() if k != v}
                self.assertEqual(slots, set(rows[name]['materials']))
                self.assertEqual(rows[name]['animation_set'], 'NpcM')

    def test_capture_route(self):
        lines = (QA/'tailors.txt').read_text().splitlines()
        self.assertLess(lines.index('dink.Vision 374 1'), lines.index('dink.Goto 374 365 192'))
        for actor, (_, origin) in PEOPLE.items():
            tags = list(ANGLES)
            if actor in IDLE:
                tags.extend(f'move{i}' for i in range(4))
            self.assertEqual(lines.count(f'dink.CalAnchorOrigin {origin}'), len(tags))
            for tag in tags:
                self.assertIn(f'shot <PROJECT>/Saved/Tailors/{actor}-{tag}.png', lines)

    def test_exposed_skin_below_collar(self):
        frame = np.full((720, 1280, 3), (29, 12, 9), dtype=np.uint8)
        frame[180:227, 550:590] = (167, 95, 53)
        check_collar('wine', frame)
        frame[264:302, 522:610] = (167, 95, 53)
        with self.assertRaisesRegex(ValueError, 'exposed throat'):
            check_collar('wine', frame)

    def test_scripted_costumes(self):
        route = (QA/'tailors_tavern.txt').read_text().splitlines()
        self.assertNotIn('dink.ScreenScripts 0', route)
        self.assertIn('dink.Goto 34 112 297', route)
        for name, colour in [('keeper', (54, 20, 44)), ('patron', (100, 21, 17))]:
            for side in ('sw', 'ne', 'se', 'nw', 'e', 'w'):
                self.assertIn(f'shot <PROJECT>/Saved/Tailors/{name}-{side}.png', route)
            frame = np.full((360, 640, 3), (49, 19, 8), dtype=np.uint8)
            frame[250:330] = colour
            check_front(name, frame)
            with self.assertRaisesRegex(ValueError, 'coat'):
                check_front('patron' if name == 'keeper' else 'keeper', frame)
            frame[146:157, 305:335] = (172, 96, 48)
            with self.assertRaisesRegex(ValueError, 'exposed throat'):
                check_front(name, frame)

    def test_only_reject_markers_on_dressed_scripts(self):
        body = dict(a='DinkScriptSpriteActor', n='bar', cn='body', mesh='/SK_MerchantPurple')
        marker = dict(a='DinkScriptSpriteActor', n='unbound', cn='Marker', mesh='/Cylinder')
        check_markers([body, marker])
        with self.assertRaisesRegex(ValueError, '1 visible marker'):
            check_markers([body, marker, dict(marker, n='bar')])

    def test_missing_scarf_end(self):
        frame = np.full((720, 1280, 3), (255, 220, 187), dtype=np.uint8)
        check_collar('farmer', frame)
        frame[365:425, 549:614] = (77, 28, 14)
        with self.assertRaisesRegex(ValueError, 'missing scarf'):
            check_collar('farmer', frame)
