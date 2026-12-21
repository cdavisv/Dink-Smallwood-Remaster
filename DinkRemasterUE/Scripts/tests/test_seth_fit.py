"""Regression tests for the screen 86 entrance, costume and crossed-arm loop."""

import hashlib
import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT / 'SourceAssets/Art'
QA = ROOT / 'Scripts/PhotorealQA'
sys.path.insert(0, str(QA))
from check_seth import FRAMES, SLOTS, check_levels


class SethFit(unittest.TestCase):
    def test_mesh(self):
        folder = ART / 'PhotorealPass/Characters/NPC/Seth'
        data = json.loads((folder / 'manifest.json').read_text())
        self.assertEqual((data['bone_count'], data['root_bone']), (89, 'root'))
        self.assertEqual(set(data['material_slots']), SLOTS)
        self.assertEqual([int(f.split()[0]) for f in data['families']], [580, 581, 583, 587, 589])
        self.assertEqual(data['lods'], json.loads((folder / 'export_report.json').read_text())['lods'])
        self.assertEqual(len(data['lods']), 4)
        self.assertEqual(len(data['fbx']), 4)
        for i, cap in enumerate([66924, 33462, 19872, 11403]):
            mesh = data['lods'][i]
            file = folder / data['fbx'][i]
            self.assertTrue(file.is_file())
            self.assertEqual(mesh['mesh'], file.stem)
            self.assertEqual(file.stem, f'SK_Seth_Photoreal_LOD{i}')
            self.assertEqual(mesh['unweighted'], 0)
            self.assertLessEqual(mesh['max_influences'], 4)
            self.assertTrue(0 < mesh['triangles'] <= cap)
            if i:
                self.assertLess(mesh['triangles'], data['lods'][i - 1]['triangles'])

    def test_loop(self):
        folder = ART / 'Characters/Animations/AnimationPassV1'
        clip = json.loads((folder / 'animation_manifest.json').read_text())['clips']['Seth_Pose']
        self.assertTrue(clip['loop'])
        self.assertEqual((clip['frames'], clip['fps'], clip['loop_seam_m']), (241, 30, 0))
        self.assertEqual(hashlib.sha256((folder / clip['fbx']).read_bytes()).hexdigest(), clip['sha256'])
        self.assertTrue((ROOT / 'Content/Dink/Hero/Animations/Pass1/AN_Seth_Pose.uasset').is_file())

    def test_screen_86(self):
        rows = (QA / 'seth.txt').read_text().splitlines()
        start = rows.index('dink.Run s7-mil talk S086_P01')
        choice = rows.index('dink.Choose 1')
        self.assertLess(rows.index('dink.Goto 86 261 244'), start)
        self.assertEqual(rows[start:choice].count('dink.Skip'), 11)
        self.assertEqual(rows[choice : rows.index('dink.CalAnchor 263 -635')].count('dink.Skip'), 6)
        self.assertEqual(
            [r for r in rows if r.startswith('shot ')],
            [f'shot <PROJECT>/Saved/Seth/{name}.png' for name in FRAMES],
        )
        self.assertEqual(
            [r.split()[-1] for r in rows if r.startswith('r.SkeletalMeshLODBias ')], list('01230')
        )

    def test_coat(self):
        base = np.full((276, 490, 3), (35, 44, 65), dtype=np.uint8)
        base[110:200, 213:258] = (105, 18, 23)
        frames = {f'level{i}': base.copy() for i in range(4)}
        check_levels(frames)
        frames['level3'][130:160, 218:236] = (35, 44, 65)
        with self.assertRaisesRegex(ValueError, 'broken coat'):
            check_levels(frames)
        frames['level3'][:] = (105, 18, 23)
        with self.assertRaisesRegex(ValueError, 'lost mail sleeves'):
            check_levels(frames)
