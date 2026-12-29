"""Check source exports, the player import report and screen 438 coverage."""

import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / 'Scripts/PhotorealQA'
HERO = ROOT / 'SourceAssets/Art/PhotorealPass/Characters/Dink'
sys.path.insert(0, str(QA))
from check_hero_pack import (
    FOLDER,
    FRAMES,
    SHAPES,
    SLOTS,
    check_flap,
    check_import,
    check_shadows,
)


class HeroPack(unittest.TestCase):
    def test_lods(self):
        manifest = json.loads((HERO / 'manifest.json').read_text())
        report = json.loads((HERO / 'export_report.json').read_text())
        builds = json.loads((HERO / 'physique_report.json').read_text())
        self.assertEqual(manifest['physique']['tape_cm'], builds['tape_cm'])
        self.assertEqual(manifest['lods'], report['lods'])
        self.assertEqual(set(manifest['material_slots']), SLOTS)
        self.assertEqual((manifest['root_bone'], manifest['bone_count']), ('root', 89))
        self.assertEqual(len(manifest['lods']), 4)
        self.assertEqual(len(manifest['fbx']), 4)
        for lod, fbx, cap in zip(manifest['lods'], manifest['fbx'], [70000, 31000, 18200, 10950]):    # 28 Dec 2026: room for the red armband (776 triangles on the second mesh)
            self.assertLessEqual(lod['triangles'], cap)
            self.assertTrue((HERO / fbx).is_file())
            self.assertTrue(set(SHAPES[:3]).issubset(lod['shape_keys']))

    def test_route(self):
        route = (QA / 'hero_pack.txt').read_text().splitlines()
        self.assertCountEqual([Path(s.split()[-1]).stem for s in route if s.startswith('shot ')], FRAMES)
        self.assertEqual(
            [s.split()[-1] for s in route if s.startswith('dink.HeroConfidence ')],
            ['0', '0.45', '1', '0.45', '-1'],
        )
        self.assertEqual(
            [s.split()[-1] for s in route if s.startswith('r.SkeletalMeshLODBias ')],
            ['0', '1', '2', '3', '0'],
        )
        self.assertIn('dink.Goto 438 300 200', route)
        self.assertIn('dink.TimeDilation 1', route[-7:])
        self.assertIn('dink.CalCam off', route[-7:])

    def test_lost_speech_shape(self):
        hero = {
            'mesh': FOLDER + 'SK_Dink_Photoreal.SK_Dink_Photoreal',
            'lods': 4,
            'bones': 89,
            'skeleton': '/Game/Characters/Mannequins/Meshes/SK_Mannequin.SK_Mannequin',
            'slots': {k: FOLDER + k + '.' + k for k in SLOTS},
            'shape_keys': {k: [15, 12, 8, 3] for k in SHAPES},
        }
        report = {'hero': hero, 'warnings': []}
        check_import(report)
        hero['shape_keys']['Speech_Wide'][3] = 0
        with self.assertRaisesRegex(ValueError, 'Speech_Wide'):
            check_import(report)

    def test_baked_shadows_stay_under_the_tabs(self):
        frame = np.full((276, 490, 3), 75, np.uint8)
        check_shadows(frame)
        for x in (257, 305):
            marked = frame.copy()
            marked[149:171, x : x + 6] = 45
            with self.assertRaisesRegex(ValueError, 'shadow'):
                check_shadows(marked)

    def test_both_studs_and_lip(self):
        frame = np.full((276, 490, 3), 75, np.uint8)
        frame[169, 193, 0] = 190
        frame[211:213, 206:230] = 126
        with self.assertRaisesRegex(ValueError, 'stud'):
            check_flap(frame)
        frame[169, 243, 0] = 190
        check_flap(frame)
        frame[211:213, 206:230] = 75
        with self.assertRaisesRegex(ValueError, 'edge'):
            check_flap(frame)
