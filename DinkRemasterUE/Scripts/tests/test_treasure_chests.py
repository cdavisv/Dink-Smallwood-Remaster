"""The moving lid shares its iron finish with the closed Props chest."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
from PhotorealQA import check_treasure_chests as survey

SOURCE = ROOT/'SourceAssets/Art/PhotorealPass'
GAME = ROOT/'Content/Dink/Photoreal'
PARENT = '/Game/Dink/Photoreal/Props/M_Struct_Baked_ChestIron'


class ChestIron(unittest.TestCase):
    def test_only_the_two_chest_materials_use_the_finish(self):
        for kit, slot in [('Props', 'MI_Chest_Small'), ('FableF', 'MI_Chest_Small_Open')]:
            materials = json.loads((SOURCE/kit/'manifest.json').read_text())['integration']['materials']
            self.assertEqual([k for k,v in materials.items() if v.get('kind') == 'chest_iron'], [slot])
            self.assertEqual(set(materials[slot]['files']), {'BC', 'N', 'ORM'})
            self.assertTrue(materials[slot]['baked'])
            for role in ['N', 'ORM']:
                self.assertEqual(Path(materials[slot]['files'][role]).stem, 'T_Chest_Small_PR_'+role)

    def test_material_instances_share_the_parent_but_keep_their_own_colour(self):
        for kit, slot, colour in [('Props', 'MI_Chest_Small', 'T_Chest_Small_PR_BC'),
                                  ('FableF', 'MI_Chest_Small_Open', 'T_Chest_Open_PR_BC')]:
            instance = (GAME/kit/(slot+'.uasset')).read_bytes()
            self.assertIn(PARENT.encode(), instance)
            self.assertIn(f'/Game/Dink/Photoreal/{kit}/Textures/{colour}'.encode(), instance)
        parent = (GAME/'Props/M_Struct_Baked_ChestIron.uasset').read_bytes()
        for role in ('BC','N','ORM'):
            self.assertIn(f'/Game/Dink/Photoreal/Props/Textures/T_Chest_Small_PR_{role}'.encode(), parent)

    def test_all_five_poses_publish_the_same_finish(self):
        poses = list((SOURCE/'FableF/chest_states').glob('*/manifest.json'))
        self.assertEqual(len(poses), 5)
        for path in poses:
            self.assertEqual(json.loads(path.read_text())['material_kind'], 'chest_iron')

    def test_route_visits_every_chest_and_triggers_its_own_script(self):
        route = (ROOT/'Scripts/PhotorealQA/treasure_chests.txt').read_text().splitlines()
        rows = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
        sites = {p['id']: p for p in rows if p['seq'] in [175,176,177]}
        self.assertEqual(len(sites), 18)
        for site in sites:
            self.assertIn(f'dink.SceneAudit <PROJECT>/Saved/Chests/{site}.jsonl', route)
        for site in survey.ACTIONS:
            self.assertIn(f"dink.Run {sites[site]['script']} hit {site}", route)
        self.assertEqual(sum(s.startswith('shot ') for s in route), 52)

    def test_skipped_and_out_of_order_angles_fail(self):
        events = [f'Family art: S284_P04 follows its animation to 177/{frame} (/path.SM_Chest_Small_Lid{angle:03d}_PR)'
                  for frame, angle in enumerate([13,44,74,96,110], 2)]
        survey.check_animation('\n'.join(events), 'S284_P04', 177)
        for broken in (events[1:], events[::-1], events + events):
            with self.assertRaises(ValueError):
                survey.check_animation('\n'.join(broken), 'S284_P04', 177)
