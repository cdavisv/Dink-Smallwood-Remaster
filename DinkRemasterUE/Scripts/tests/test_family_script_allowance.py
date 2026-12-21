"""families.json `scripted_scripts` as Scripts/art_coverage.py reads it (the mirror of DinkArtFamily::Decide).

A row that keeps scripted placements as cards may still dress the placements whose DinkC script is listed: its picture must stay
fixed. Only the pushable boulder may translate its owning actor. The shipped lists are checked against the scripts in bin/dink/story.
"""
import json
import os
import re
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPTS = Path(__file__).resolve().parents[1]
PROJECT = SCRIPTS.parent
STORY = PROJECT.parent / 'bin' / 'dink' / 'story'
sys.path.insert(0, str(SCRIPTS))

import art_coverage  # noqa: E402


class _Assets:
    def resolve(self, _path):
        return True, 'ok'


def rows_from(families):
    with tempfile.TemporaryDirectory() as root:
        art = Path(root, 'Content', 'Dink', 'Data', 'Art')
        art.mkdir(parents=True)
        (art / 'families.json').write_text(json.dumps({'schema': 'dink-art-families/1', 'families': families}))
        saved = art_coverage.PROJECT
        art_coverage.PROJECT = root
        try:
            rows, _origins, _screens = art_coverage.load_families(_Assets(), [])
        finally:
            art_coverage.PROJECT = saved
    return {r['family']: r for r in rows}


class ScriptAllowance(unittest.TestCase):
    def setUp(self):
        self.rows = rows_from([
            {'family': 'tree_pine_large', 'mesh': '/Game/A/SM_Pine', 'scripted_scripts': ['s2-sec2', ' Big ', '', 3]},
            {'family': 'cabinet_wood', 'mesh': '/Game/A/SM_Cabinet'},
            {'family': 'bush', 'mesh': '/Game/A/SM_Bush', 'scripted': True},
        ])

    def test_row_parse(self):
        self.assertEqual(self.rows['tree_pine_large']['scripted_scripts'], frozenset({'s2-sec2', 'big'}))
        self.assertFalse(self.rows['tree_pine_large']['scripted'])
        self.assertEqual(self.rows['cabinet_wood']['scripted_scripts'], frozenset())

    def test_decision(self):
        dresses = art_coverage.family_row_dresses_script
        pine, cabinet, bush = self.rows['tree_pine_large'], self.rows['cabinet_wood'], self.rows['bush']
        self.assertTrue(dresses(pine, 's2-sec2'), 'a listed script is dressed')
        self.assertTrue(dresses(pine, 'S2-SEC2'), 'names match without case, like FName')
        self.assertTrue(dresses(pine, 'big'), 'a trimmed listed name matches')
        self.assertFalse(dresses(pine, 's2-sec1'), 'the burnable pine keeps its card')
        self.assertFalse(dresses(cabinet, 's2-sec2'), 'a list opens only its own row')
        self.assertTrue(dresses(cabinet, ''), 'unscripted placements are dressed as before')
        self.assertTrue(dresses(cabinet, None), 'a placement missing from placements.csv counts as unscripted')
        self.assertTrue(dresses(bush, 'anything'), '`scripted` true still allows every script')


# Catch changes to the sprite itself. Spells, movement and pickup scripts may target the player.
PICTURE_CALLS = re.compile(r'\b(sp_pseq|sp_pframe|sp_seq|sp_frame|sp_kill|sp_nodraw|sp_brain|sp_x|sp_y|move|move_stop|sp_size)\s*\(\s*&current_sprite\b', re.I)


class ShippedLists(unittest.TestCase):
    def setUp(self):
        data = json.loads((PROJECT / 'Content/Dink/Data/Art/families.json').read_text())
        self.lists = {r['family']: r['scripted_scripts'] for r in data['families'] if 'scripted_scripts' in r}

    def test_a202_rows(self):
        self.assertEqual(self.lists.get('tree_pine_large'), ['s2-sec2'])
        self.assertEqual(self.lists.get('tree_willow_large'), ['s1-ntree', 'big'])
        # The parked willow can be inspected with dink.ParkedPlacements 0.
        # The allowance must never silently opt in a second tree or a live script.
        places = json.loads((PROJECT/'ImportData/placements.json').read_text())['placements']
        parked, = [p for p in places if p['class_id']=='tree_willow_large' and p['script'].lower()=='big']
        self.assertEqual((parked['id'],parked['map_x'],parked['map_y']), ('S149_P02',753,128))
        if STORY.is_dir():
            self.assertFalse(any(path.name.lower() in ('big.c','big.d') for path in STORY.iterdir()))
        self.assertEqual(self.lists.get('tree_oak_large'), ['s4-tree'])
        self.assertEqual(self.lists.get('tree_willow'), ['s1-h1-4'])
        self.assertEqual(self.lists.get('ground_hole_dark'), ['s1-hole', 's1-hole3', 's6-hole', 's6-hole2'])
        self.assertEqual(self.lists.get('boulder_large'), ['s3-rock', 's1-roc'])
        self.assertEqual(self.lists.get('boulder_red'), ['s3-rock', 's4-rock'])
        self.assertEqual(self.lists.get('boulder_flat'), ['s3-rock', 's4-sec1'])
        self.assertEqual(self.lists.get('boulder_grey_tall'), ['s1-roc'])
        for family in ('boulder_white_pair', 'ore_rock_blue'):
            self.assertEqual(self.lists.get(family), ['s3-rock'])
        # the two scripted tables of SCR_003 are dressed by #194's sequence-and-frame rows (87 frames 1 and 7, the oak table)
        self.assertNotIn('cabinet_wood', self.lists)
        for family, names in self.lists.items():
            if family != 'boulder_red':
                self.assertNotIn('s4-rock', names)
            if family != 'boulder_flat':
                self.assertNotIn('s4-sec1', names)
            if family not in ('boulder_large', 'boulder_grey_tall'):
                self.assertNotIn('s1-roc', names)
            for script in ('s2-sec1', 's2-sec3', 's3-sec1', 's2-fgate'):
                self.assertNotIn(script, names, '%s: %s must retain its original picture handling' % (family, script))

    @unittest.skipUnless(STORY.is_dir(), 'bin/dink/story not present')
    def test_listed_scripts_leave_their_sprite_alone(self):
        for family, names in self.lists.items():
            for name in names:
                source = STORY / (name + '.c')
                if not source.exists():
                    # 1997 load_script finds neither .c nor .d: nothing runs
                    self.assertFalse((STORY / (name + '.d')).exists(), name)
                    continue
                text = source.read_text(errors='replace')
                if name in ('s4-rock', 's4-sec1'):
                    self.assertIn('compare_sprite_script(&missle_source, "dam-bomn")', text)
                    self.assertIn('sp_active(&current_sprite, 0)', text)
                    if name == 's4-rock':
                        for part in ('sp(16)', 'sp(26)', '&s4-duck = 1'):
                            self.assertIn(part, text)
                    else:
                        self.assertIn('external("make", "gheart")', text)
                        self.assertIn('editor_type(&hold, 1)', text)
                    for read in ('sp_x(&current_sprite, -1)', 'sp_y(&current_sprite, -1)'):
                        text = text.replace(read, '')
                if name == 's1-roc':
                    # Both S277_P03 and S601_P08 carry their own child mesh.
                    for call in ('sp_x(&current_sprite, 350)', 'move_stop(&current_sprite, 6, 350, 1)',
                                 'move_stop(&current_sprite, 4, 285, 1)'):
                        self.assertEqual(text.count(call), 1)
                        text = text.replace(call, '')
                self.assertIsNone(PICTURE_CALLS.search(text), '%s: %s changes its own sprite' % (family, name))
                self.assertNotIn('missile_target', text.lower(), '%s: %s acts on the missile target' % (family, name))


if __name__ == '__main__':
    unittest.main()
