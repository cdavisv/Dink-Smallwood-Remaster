"""Secret pines are runtime state changes. A static pine or a single burnt mesh cannot cover them."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
from art_coverage import burnable_passages  # noqa: E402


class SecretPineTests(unittest.TestCase):
    def setUp(self):
        self.env = json.loads((ROOT / 'Content/Dink/Data/Environment/environment.json').read_text())
        self.config = self.env['burnable']
        self.rows = [dict(p, origin=p['id']) for p in json.loads((ROOT / 'ImportData/placements.json').read_text())['placements']
                     if p['class_id'] == 'tree_pine_large']
        self.actors = {p['id']: p['representation'] == 'actor' for p in self.rows}

    def result(self, missing=None, origins=(), screens=()):
        def resolve(path):
            return (path != missing and (ROOT / 'Content' / (path.split('.')[0].removeprefix('/Game/') + '.uasset')).is_file(), '')
        return set(burnable_passages(self.env, self.rows, self.actors, screens, origins, resolve))

    def test_only_three_secrets_change_picture(self):
        self.assertEqual(self.result(), {'S307_P13', 'S659_P06', 'S710_P14'})
        self.assertEqual(self.result(origins={'S710_P14'}, screens={307}), {'S659_P06'})
        self.actors['S710_P14'] = False
        self.config['scripts'].remove('s2-sec1')
        self.config['scripts'].append('s2-sec2')
        self.assertEqual(self.result(), {'S659_P06'})

    def test_all_stages_must_exist(self):
        for key in ('before_mesh', 'burnt_mesh', 'entrance_mesh', 'fire_material'):
            self.assertFalse(self.result(missing=self.config[key]))
        self.config['entrance_mesh'] = self.config['burnt_mesh']
        self.assertFalse(self.result())

    def test_wrong_animation_and_legacy_card_are_not_complete(self):
        self.config['burn_sequence'] = 21
        self.assertFalse(self.result())
        self.config['burn_sequence'] = 20
        self.config['show_card'] = True
        self.assertFalse(self.result())
