"""The ferryman of Hell (s7-hell.c, sequence 426) has a rowed boat, not his 1997 picture."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
from art_coverage import creature_class_rows  # noqa: E402


class FerrymanTests(unittest.TestCase):
    def test_the_script_made_boatman_is_bound(self):
        rows = json.loads((ROOT / 'Content/Dink/Data/Art/creatures.json').read_text())
        row = next(v for v in rows['classes'] if v['class'] == 'ferryman')

        def resolve(path):
            return (ROOT / 'Content' / (path.split('.')[0].removeprefix('/Game/') + '.uasset')).is_file(), 'missing'
        self.assertIn('ferryman', creature_class_rows({'schema': rows['schema'], 'classes': [row]}, resolve, []))
        self.assertEqual(row['roles']['walk']['sequences'], [426])
        clips = {row['locomotion']['idle'], *(g['clip'] for g in row['locomotion']['gaits'])}
        self.assertEqual(len(clips), 1, 'he rows whether the boat moves or waits')
        script = ROOT.parent / 'bin/dink/story/s7-hell.c'
        if script.is_file():
            self.assertIn('sp_seq(&boat, 426)', script.read_text())


if __name__ == '__main__':
    unittest.main()
