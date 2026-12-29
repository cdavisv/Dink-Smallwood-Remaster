"""Check the shared Milder armour, costume bindings and review cameras."""

import json
import sys
import unittest
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
CHARACTERS = ROOT / 'SourceAssets/Art/PhotorealPass/Characters'
QA = ROOT / 'Scripts/PhotorealQA'
sys.path.insert(0, str(QA))
from check_armour import FRAMES, check_framing, check_front, wardrobe


class Harness(unittest.TestCase):
    def test_mesh(self):
        source = CHARACTERS / 'Milder'
        data = json.loads((source / 'manifest.json').read_text())
        self.assertEqual((data['bone_count'], data['root_bone']), (89, 'root'))
        self.assertEqual(set(data['material_slots']), set(wardrobe('Milder')))
        self.assertEqual(len(data['lods']), 4)
        self.assertEqual(len(data['fbx']), 4)
        limit = 38001    # 28 Dec 2026: the grown strand hair took the finest mesh from 34,900 to 37,175; the next one is 21,106
        for level, (lod, file) in enumerate(zip(data['lods'], data['fbx'])):
            self.assertEqual(lod['mesh'], f'SK_Milder_Photoreal_LOD{level}')
            self.assertEqual(lod['mesh'], Path(file).stem)
            self.assertTrue((source / file).is_file())
            self.assertEqual(lod['unweighted'], 0)
            self.assertLessEqual(lod['max_influences'], 4)
            self.assertTrue(0 < lod['triangles'] < limit)
            limit = lod['triangles']
        errors = {key for severity, key, _ in data['validator_findings'] if severity == 'error'}
        self.assertFalse(errors - {'UV_OVERLAP'}, errors)
        report = json.loads((source / 'export_report.json').read_text())
        self.assertEqual(report['lods'], data['lods'])
        for slot in ('Skin', 'Outfit'):
            self.assertEqual(report['uv_per_slot']['MI_Milder_PR_' + slot]['texels_overlapping_1k'], 0)

    def test_installed_twins(self):
        soldier = json.loads((CHARACTERS / 'NPC/variants.json').read_text())['variants']['Soldier']
        self.assertEqual(soldier['base'], 'Milder')
        self.assertEqual({k for k, v in wardrobe('Soldier').items() if k != v}, set(soldier['materials']))
        base = ROOT / 'Content/Dink/Photoreal/Characters'
        for path in ('Milder', 'NPC/Soldier'):
            self.assertTrue((base / path / f'SK_{Path(path).name}_Photoreal.uasset').is_file())

    def test_cameras(self):
        for name, route, anchor in [('soldier', 'armour', 'Origin S410_P07'), ('milder', 'milder', 'Npc 0')]:
            rows = (QA / f'{route}.txt').read_text().splitlines()
            self.assertEqual(rows.count(f'dink.CalAnchor{anchor}'), len(FRAMES))
            if name == 'milder':
                self.assertLess(rows.index('dink.Run item-pig use'), rows.index('dink.CalAnchorNpc 0'))
            self.assertEqual(
                [row for row in rows if row.startswith('shot ')],
                [f'shot <PROJECT>/Saved/Armour/{name}-{key}.png' for key in FRAMES],
            )
            self.assertEqual(
                [row.split()[-1] for row in rows if row.startswith('r.SkeletalMeshLODBias ')],
                ['0', '1', '2', '3', '0'],
            )

    def test_actor_leaving_frame(self):
        frame = np.full((276, 490, 3), (83, 106, 38), dtype=np.uint8)
        with self.assertRaisesRegex(ValueError, 'missing blue cowl'):
            check_framing(frame)
        frame[66:130, 200:300] = (50, 45, 66)
        check_framing(frame)

    def test_interrupted_steel_and_cowl(self):
        frame = np.full((276, 490, 3), (35, 43, 61), dtype=np.uint8)
        for name in ('soldier', 'milder'):
            check_front(name, frame)
        frame[125:136, 100:150] = (227, 162, 99)
        with self.assertRaisesRegex(ValueError, 'arm between plates'):
            check_front('soldier', frame)
        frame[66:142, 111:124] = (114, 64, 39)
        with self.assertRaisesRegex(ValueError, 'strap breaks'):
            check_front('milder', frame)
