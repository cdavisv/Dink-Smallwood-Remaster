"""Maiden character, costume bindings and close-up regression route."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
NPC = ROOT/'SourceAssets/Art/PhotorealPass/Characters/NPC'
QA = ROOT/'Scripts/PhotorealQA'
sys.path.insert(0, str(QA))
from check_villagers import check_cloth, PEOPLE  # noqa: E402


class VillagerFit(unittest.TestCase):
    def test_rig_and_levels(self):
        source = NPC/'Maiden'
        data = json.loads((source/'manifest.json').read_text())
        self.assertEqual((data['bone_count'], data['root_bone'], data['animation_set']), (89, 'root', 'NpcF'))
        self.assertEqual(len(data['lods']), 4)
        self.assertEqual(len(data['fbx']), 4)
        self.assertEqual(set(data['material_slots']), {'MI_Maiden_PR_'+slot
                         for slot in ('Eyes', 'Outfit', 'Gear', 'Skin', 'Hair')})
        limit = 35001
        for level, (lod, model) in enumerate(zip(data['lods'], data['fbx'])):
            self.assertEqual(lod['mesh'], f'SK_Maiden_Photoreal_LOD{level}')
            self.assertEqual(Path(model).stem, lod['mesh'])
            self.assertTrue((source/model).is_file())
            self.assertLessEqual(lod['max_influences'], 4)
            self.assertEqual(lod['unweighted'], 0)
            self.assertTrue(0 < lod['triangles'] < limit)
            limit = lod['triangles']

    def test_all_costumes_have_a_live_route(self):
        variants = json.loads((NPC/'variants.json').read_text())['variants']
        names = {key for key, row in variants.items() if row['base'] == 'NPC/Maiden'}
        self.assertEqual(names, {'Maiden'+colour for _, colour, _ in PEOPLE})
        route = (QA/'villagers.txt').read_text().splitlines()
        self.assertLess(route.index('dink.Vision 410 1'), route.index('dink.Goto 410 364 310'))
        for name, colour, origin in PEOPLE:
            row = variants['Maiden'+colour]
            self.assertEqual((row['animation_set'], row['placement_scale']), ('NpcF', .9))
            self.assertTrue((NPC/row['materials']['MI_Maiden_PR_Outfit']['textures']['BC']).is_file())
            self.assertEqual(route.count('dink.CalAnchorOrigin '+origin), 10)
            for tag in ('s','w','n','e','near','front','move0','move1','move2','move3'):
                self.assertIn(f'shot <PROJECT>/Saved/Villagers/{name}-{tag}.png', route)

    def test_outdoor_baked_shadow(self):
        image = np.full((720,1280,3), (63,44,33), dtype=np.uint8)
        self.assertEqual(check_cloth(image, 'maidenbrown'), 0)
        image[440:488,613:702] = (22,13,12)
        with self.assertRaisesRegex(ValueError, 'dark blocks'):
            check_cloth(image, 'maidenbrown')

    def test_waist_detection_excludes_sleeve_band(self):
        image = np.full((720,1280,3), (91,43,29), dtype=np.uint8)
        image[10:128] = 175
        image[421:435,760:796] = 112  # belt stitching
        self.assertEqual(check_cloth(image, 'clean'), 0)
        image[430:435,495:501] = (124,116,123)
        with self.assertRaisesRegex(ValueError, 'pale patch'):
            check_cloth(image, 'damaged')
        image[430:435,495:501] = (91,43,29)
        image[464:476,775:784] = 117
        with self.assertRaisesRegex(ValueError, 'pale patch'):
            check_cloth(image, 'other side')
