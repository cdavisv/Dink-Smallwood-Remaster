"""Every picture a story script makes with create_sprite has art of its own: no 1997 card is left in the running game.

The families.json rows are resolved here as DinkArtFamily::ResolveScriptSprite does it (script_only rows first, then the picture's
row, then its class row). What another system draws is listed below with the system's name, so a new script picture without art
fails this test instead of showing up as a flat card.
"""
import json
import re
import unittest
from collections import defaultdict
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
STORY = PROJECT.parent / 'bin' / 'dink' / 'story'
ART = PROJECT / 'Content' / 'Dink' / 'Data' / 'Art'

# sequence -> who draws it (people, creatures, magic and the title are not families)
OTHER = {
    21: 'creatures.json: duck', 24: 'creatures.json: duck',
    221: 'people: the pig farmer', 231: 'people', 257: 'people', 331: 'people: guard', 341: 'people', 373: 'people', 381: 'people',
    411: 'people', 426: 'people: the boatman', 563: 'people: the wizard gnome', 580: 'people: Milder',
    430: 'creatures.json: the pig feed (food_mesh)', 431: 'creatures.json: the pig feed (food_mesh)',
    74: 'title', 193: 'title', 194: 'title', 195: 'title', 196: 'title', 197: 'title', 198: 'title', 199: 'title', 200: 'title',
}


def created_pictures():
    """{(sequence, frame): {script, ...}} of every create_sprite with a fixed picture."""
    found = defaultdict(set)
    for path in sorted(STORY.iterdir()):
        if path.suffix.lower() != '.c':
            continue
        for line in path.read_text(errors='replace').splitlines():
            for call in re.finditer(r'\bcreate_sprite\s*\(([^;]*?)\)', line.split('//')[0], re.I):
                values = [v.strip() for v in call.group(1).split(',')]
                if len(values) >= 5 and values[3].isdigit() and values[4].isdigit() and int(values[3]):
                    found[int(values[3]), int(values[4])].add(path.name.lower())
    return found


def classes():
    """The class of a picture, learned from the placements like UDinkArtFamilySubsystem: exact picture, or the sequence if it has one."""
    exact, whole = {}, defaultdict(set)
    for place in json.loads((PROJECT / 'ImportData' / 'placements.json').read_text())['placements']:
        if place.get('class_id') and place.get('seq') and place.get('frame'):
            exact[place['seq'], place['frame']] = place['class_id']
            whole[place['seq']].add(place['class_id'])
    return exact, {seq: next(iter(ids)) for seq, ids in whole.items() if len(ids) == 1}


def leading(row):
    number = re.match(r'\d+', row['family'])
    return int(number.group()) if number else None


class ScriptPictures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.rows = json.loads((ART / 'families.json').read_text())['families']

    def resolve(self, seq, frame, exact, whole):
        own = [r for r in self.rows if r.get('script_only') and leading(r) == seq]
        for row in [r for r in own if r.get('frame') == frame] + [r for r in own if not r.get('frame')]:
            return row
        usual = [r for r in self.rows if not r.get('script_only') and not r.get('placements_only') and not r.get('effect_placed')]
        class_id = exact.get((seq, frame)) or whole.get(seq)
        for wanted in (lambda r: leading(r) == seq and r.get('frame') == frame,
                       lambda r: class_id and r['family'] == class_id,
                       lambda r: leading(r) == seq and not r.get('frame')):
            for row in usual:
                if wanted(row):
                    return row
        return None

    @unittest.skipUnless(STORY.is_dir(), 'bin/dink/story not present')
    def test_every_created_picture_has_art(self):
        exact, whole = classes()
        pictures = created_pictures()
        self.assertGreater(len(pictures), 60)
        bare = {'%d frame %d' % key: sorted(names) for key, names in sorted(pictures.items())
                if key[0] not in OTHER and not self.resolve(*key, exact, whole)}
        self.assertEqual(bare, {}, 'script pictures that would stay flat 1997 cards')

    @unittest.skipUnless(STORY.is_dir(), 'bin/dink/story not present')
    def test_the_list_of_other_systems_is_not_stale(self):
        used = {seq for seq, _ in created_pictures()}
        self.assertEqual(sorted(set(OTHER) - used), [])

    def test_script_rows_are_well_formed(self):
        seen = set()
        for row in self.rows:
            if not row.get('script_only'):
                continue
            key = leading(row), row.get('frame', 0)
            self.assertIsNotNone(key[0], '%s: a script row is keyed by its sequence' % row['family'])
            self.assertNotIn(key, seen, row['family'])
            seen.add(key)
            drawn = [field for field in ('mesh', 'effect', 'script_draws_nothing') if row.get(field)]
            self.assertEqual(len(drawn), 1, '%s: one of a mesh, an effect or nothing' % row['family'])
            for field in ('mesh', 'effect'):
                if row.get(field):
                    asset = PROJECT / 'Content' / (row[field].split('.')[0].removeprefix('/Game/') + '.uasset')
                    self.assertTrue(asset.is_file(), '%s: %s' % (row['family'], asset.name))


if __name__ == '__main__':
    unittest.main()
