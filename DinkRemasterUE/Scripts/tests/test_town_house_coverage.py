"""The audit rule for the town-house kit (family 33): Scripts/art_coverage.py town_house_cards()."""
import csv
import json
from pathlib import Path
import sys
import unittest

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'Scripts'))
from art_coverage import TOWN_KIT, town_house_cards  # noqa: E402
from PhotorealQA.check_town_entries import check_fit  # noqa: E402


def module(mesh):
    return {'mesh': mesh, 'px': [0, 0], 'offset_cm': [0, 0, 0], 'yaw': 0, 'scale': [1, 1, 1]}


def town():
    """Two screens: 506 has an assembled house, 474 above it only roof cards of the same building."""
    return {'schema': 'dink-town-houses/3',
            'buildings': [{'id': 'B1', 'screens': [474, 506], 'cards': 4, 'houses': ['S506_A1']}],
            'screens': {
                '506': {'houses': [{'id': 'S506_A1', 'modules': [module('SM_Town_Wall_Plain'), module('SM_Town_Roof_Slope')],
                                    'hide': ['S506_P01', 'S506_P02']}],
                        'stands_for': {'S506_P01': 'S506_A1', 'S506_P02': 'S506_A1'}},
                '474': {'houses': [{'id': 'S474_roofs_only', 'modules': [], 'hide': ['S474_P05', 'S474_P06']}],
                        'stands_for': {'S474_P05': 'S506_A1'}}}}


def all_exist(path):
    return (True, '')


class TownHouseCoverageTests(unittest.TestCase):
    def test_a_hidden_card_with_an_assembled_house_is_final_and_names_the_house(self):
        cards = town_house_cards(town(), all_exist)
        self.assertEqual(cards['S506_P01'][0], 'final')
        self.assertTrue(cards['S506_P01'][1].startswith('town-house: town_houses.json house S506_A1 of building B1 (2 modules of 2 kit meshes'))
        # a roof card on the screen above is stood for by the house of the screen below
        self.assertEqual(cards['S474_P05'][0], 'final')
        self.assertIn('house S506_A1', cards['S474_P05'][1])

    def test_a_hidden_card_nothing_stands_for_stays_placeholder(self):
        cards = town_house_cards(town(), all_exist)
        self.assertEqual(cards['S474_P06'][0], 'placeholder')
        self.assertIn('no assembled house stands for it', cards['S474_P06'][1])

    def test_a_card_that_is_not_hidden_on_its_own_screen_stays_placeholder(self):
        data = town()
        data['screens']['506']['houses'][0]['hide'].remove('S506_P02')
        cards = town_house_cards(data, all_exist)
        self.assertEqual(cards['S506_P02'][0], 'placeholder')
        self.assertIn('does not hide it', cards['S506_P02'][1])
        # hidden only by another screen's list: the runtime hides cards of the screen it applies, so this is not hidden
        data = town()
        data['screens']['506']['houses'][0]['hide'].remove('S506_P02')
        data['screens']['474']['houses'][0]['hide'].append('S506_P02')
        self.assertEqual(town_house_cards(data, all_exist)['S506_P02'][0], 'placeholder')

    def test_a_house_with_a_missing_kit_mesh_or_without_modules_is_not_final(self):
        missing_roof = lambda path: (not path.endswith('SM_Town_Roof_Slope'), 'missing')
        cards = town_house_cards(town(), missing_roof)
        self.assertEqual({cards[o][0] for o in ('S506_P01', 'S506_P02', 'S474_P05')}, {'placeholder'})
        self.assertIn('lacks kit mesh SM_Town_Roof_Slope', cards['S506_P01'][1])
        data = town()
        data['screens']['506']['houses'][0]['modules'] = []
        self.assertIn('has no modules', town_house_cards(data, all_exist)['S506_P01'][1])
        # the mesh name is looked up in the kit folder, a full path as it stands
        seen = []
        town_house_cards(town(), lambda path: (seen.append(path) or True, ''))
        self.assertIn(TOWN_KIT + 'SM_Town_Wall_Plain', seen)

    def test_a_house_that_failed_the_review_keeps_its_cards_placeholder_with_the_reason(self):
        data = town()
        data['screens']['506']['houses'][0]['review'] = {'state': 'placeholder', 'reason': 'roof floats above the wall'}
        cards = town_house_cards(data, all_exist)
        self.assertEqual(cards['S506_P01'][0], 'placeholder')
        self.assertIn('failed the in-game review: roof floats above the wall', cards['S506_P01'][1])
        self.assertEqual(cards['S474_P05'][0], 'placeholder')

    def test_a_hidden_card_no_house_body_covers_stays_placeholder_with_the_distance(self):
        data = town()
        data['screens']['474']['uncovered_m'] = {'S474_P05': 17.3}
        cards = town_house_cards(data, all_exist)
        self.assertEqual(cards['S474_P05'][0], 'placeholder')
        self.assertIn('no house body covers the ground this picture covered (nearest 17.3 m away)', cards['S474_P05'][1])
        self.assertEqual(cards['S506_P01'][0], 'final')   # the wall card of the same house is covered

    def test_unreadable_or_older_data_names_nothing(self):
        self.assertEqual(town_house_cards(None, all_exist), {})
        self.assertEqual(town_house_cards({'schema': 'dink-town-houses/2', 'screens': {'506': {'houses': [{'id': 'S506_A1', 'modules': [module('X')], 'hide': ['S506_P01']}]}}},
                                          all_exist)['S506_P01'][0], 'placeholder')

    def test_trade_signs_are_anchored_to_the_correct_door_and_clear_the_player(self):
        data = json.loads((PROJECT / 'Content/Dink/Data/Art/town_houses.json').read_text())
        kit = PROJECT / 'SourceAssets/Art/PhotorealPass/ShopSigns'
        modules = json.loads((kit / 'manifest.json').read_text())['modules']
        by_frame = {}
        for m in modules:
            self.assertEqual((m['open_edges'], m['collision_hulls']), (0, 0))
            self.assertLess(m['lod2_triangles'], m['lod1_triangles'])
            self.assertLess(m['lod1_triangles'], m['lod0_triangles'])
            self.assertLessEqual(m['lod0_triangles'], 6000)
            self.assertTrue((kit / m['fbx']).is_file())
            for asset in m['materials'] + [m['name']]:
                self.assertTrue((PROJECT / 'Content/Dink/Photoreal/Structures' / (asset + '.uasset')).is_file())
            for f in m['sprite_frames']:
                by_frame[f] = m['name']
        inputs = json.loads((PROJECT / 'ImportData/placements.json').read_text())['placements']
        signs = {p['id']: p for p in inputs if p['seq'] == 458 and p['vision'] == 0}
        actual = {}
        for row in data['screens'].values():
            for h in row['houses']:
                for i, m in enumerate(h['modules']):
                    if 'sign' not in m:
                        continue
                    leaf = h['modules'][i - 1]
                    self.assertEqual(leaf['mesh'], 'SM_Town_Door_Studded')
                    origin = m['sign']
                    self.assertNotIn(origin, actual)
                    self.assertEqual(m['mesh'].split('/')[-1], by_frame[signs[origin]['frame']])
                    self.assertGreaterEqual(m['offset_cm'][2] - 98, 205)
                    actual[origin] = leaf['origins'][0]
        self.assertEqual(set(actual), set(signs))
        self.assertEqual(actual['S498_P13'], 'S498_P11')
        self.assertEqual(actual['S498_P14'], 'S498_P10')

    def test_assembled_door_openings_meet_their_triggers(self):
        self.assertEqual(len(check_fit()), 16)

    def test_facades_have_single_owners_and_built_rear_wings(self):
        data = json.loads((PROJECT / 'Content/Dink/Data/Art/town_houses.json').read_text())
        hosts = {h['id']: h for row in data['screens'].values() for h in row['houses'] if h['modules']}
        self.assertCountEqual([hid for b in data['buildings'] for hid in b['houses']], list(hosts))
        self.assertEqual(sum(h['slant'] != 'R' for h in hosts.values()), 16)
        for row in data['screens'].values():
            for h in row['houses']:
                if not h['modules']:
                    continue
                parts = [item for item in row['footprints'] if item['house'] == h['id']]
                self.assertEqual(len(parts), len(h['houses']))
                if h['slant'] == 'R':
                    names = [m['mesh'] for m in h['modules']]
                    self.assertTrue(any(s.startswith('SM_Town_Roof_Slope') for s in names))
                    self.assertGreaterEqual(names.count('SM_Town_Wall_GableEnd'), 2)
                    self.assertIn('SM_Town_Roof_RidgeCap', names)

    def test_the_committed_file_accounts_for_every_family_33_placement(self):
        """Data integrity of the committed files: every placement of sequence 33 in the gameplay table is hidden on
        its own screen and stood for by a house that has modules, and the matching doors and signs are hidden on their own screen."""
        data = json.loads((PROJECT / 'Content/Dink/Data/Art/town_houses.json').read_text())
        with open(PROJECT / 'Content/Dink/Data/Gameplay/placements.csv', newline='', encoding='utf-8') as f:
            family = {r['origin'] for r in csv.DictReader(f) if r['seq'] == '33'}
        cards = town_house_cards(data, all_exist)
        # Fifteen bays have separate door pictures. One has two mutually
        # exclusive visions. No cottage or cabin door belongs to this kit.
        doors = {'S219_P10', 'S418_P16', 'S419_P02', 'S497_P13', 'S497_P15',
                 'S498_P10', 'S498_P11', 'S499_P07', 'S504_P15', 'S505_P01',
                 'S506_P20', 'S538_P21', 'S539_P12', 'S585_P13', 'S585_P14', 'S587_P12'}
        signs = {'S498_P13', 'S498_P14', 'S499_P13', 'S504_P17', 'S506_P16', 'S538_P22', 'S539_P05', 'S585_P17'}
        self.assertEqual(set(cards), family | doors | signs)
        leaves = [m for row in data['screens'].values() for h in row['houses']
                  for m in h['modules'] if m['mesh'] == 'SM_Town_Door_Studded']
        self.assertEqual(len(leaves), 15)
        self.assertCountEqual([o for m in leaves for o in m['origins']], doors)
        self.assertIn(['S497_P13', 'S497_P15'], [m['origins'] for m in leaves])
        for screen, row in data['screens'].items():
            self.assertCountEqual([o for h in row['houses'] for o in h['hide']],
                                  [o for o in cards if int(o[1:4]) == int(screen)])
        self.assertEqual(len(family), 218)
        failed = {h['id'] for row in data['screens'].values() for h in row['houses'] if h.get('review')}
        open_cards = {o for row in data['screens'].values() for o, hid in row['stands_for'].items()
                      if hid in failed or o in row['uncovered_m']}
        self.assertEqual({o for o, (state, _) in cards.items() if state != 'final'}, open_cards)
        # every wall card stands on its own house front, so none of them is uncovered
        with open(PROJECT / 'Content/Dink/Data/Gameplay/placements.csv', newline='', encoding='utf-8') as f:
            wall_frames = {r['origin'] for r in csv.DictReader(f) if r['seq'] == '33' and int(r['frame']) not in
                           (7, 8, 9, 10, 12, 13, 24, 25, 26, 27, 29, 30, 31, 32)}
        self.assertEqual(len(wall_frames), 95)
        self.assertEqual(open_cards, set())
        self.assertFalse(wall_frames & open_cards)
        for row in data['screens'].values():
            for origin in row['stands_for']:
                self.assertRegex(origin, r'^S\d{3}_P\d{2}$')
        self.assertEqual(sum(b['cards'] for b in data['buildings']), 218)


class StructureSetCoverageTests(unittest.TestCase):
    """structure_sets.json (Scripts/assemble_structures.py) goes through the same rule with its own name in the evidence."""

    def sets(self):
        fence = '/Game/Dink/Photoreal/Structures/SM_Fence_SplitRail_4m_PR.SM_Fence_SplitRail_4m_PR'
        return {'schema': 'dink-town-houses/3',
                'screens': {'441': {'houses': [{'id': 'S441_fence1', 'kind': 'fence', 'modules': [module(fence), module(fence)], 'hide': ['S441_P03', 'S441_P04']},
                                               {'id': 'S441_well1', 'kind': 'well', 'modules': [], 'hide': ['S441_P09']}],
                                    'stands_for': {'S441_P03': 'S441_fence1', 'S441_P04': 'S441_fence1', 'S441_P09': 'S441_well1'}}}}

    def cards(self, resolve=all_exist):
        return town_house_cards(self.sets(), resolve, source='structure_sets.json', label='structure-set', what='structure set')

    def test_a_card_a_run_stands_for_is_final_and_says_which_file(self):
        cards = self.cards()
        self.assertEqual(cards['S441_P03'][0], 'final')
        self.assertTrue(cards['S441_P03'][1].startswith('structure-set: structure_sets.json house S441_fence1 (2 modules of 1 kit meshes) stands for this card'))

    def test_a_set_without_modules_or_with_a_missing_mesh_is_not_final(self):
        self.assertEqual(self.cards()['S441_P09'][0], 'placeholder')
        missing = lambda path: (False, 'missing')
        cards = self.cards(missing)
        self.assertEqual(cards['S441_P03'][0], 'placeholder')

    def test_no_file_means_no_cards(self):
        self.assertEqual(town_house_cards(None, all_exist, source='structure_sets.json'), {})


if __name__ == '__main__':
    unittest.main()
