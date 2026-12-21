"""Verify family evidence kept alongside the original Blender export records."""
import csv
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
from remaster_paths import default_data_repo

ART = ROOT/'SourceAssets/Art'
REPO = default_data_repo(ROOT)


def read(file):
    return json.loads(file.read_text())


class SourceFamilies(unittest.TestCase):
    def test_sources_are_installed_and_every_example_matches_its_picture(self):
        placements = {p['id']:p for p in read(ROOT/'ImportData/placements.json')['placements']}
        seen = set()
        for path in ART.rglob('family_manifest.json'):
            for mesh,row in read(path)['assets'].items():
                asset = row['content_path']
                self.assertEqual(mesh,asset.rsplit('/',1)[-1])
                self.assertTrue(asset.startswith('/Game/Dink/'))
                self.assertTrue((ROOT/'Content'/(asset.removeprefix('/Game/')+'.uasset')).is_file(),asset)
                self.assertNotIn(asset,seen)
                seen.add(asset)
                self.assertTrue(row['families'])
                sequences = {int(f.split()[0]) for f in row['families'] if f[0].isdigit()}
                for origin in row.get('example_origins',[]):
                    item = placements[origin]
                    self.assertTrue(item['class_id'] in row['families'] or item['seq'] in sequences,origin)
        self.assertIn('/Game/Dink/Hero/Refinements/SK_Dink_Hands',seen)

    def test_names_match_the_data_and_script_loaded_sequences(self):
        csv_file = REPO/'tools/data/sprite_classes.csv'
        if not csv_file.is_file():
            self.skipTest('Requires the sprite catalogue')
        with csv_file.open() as stream:
            names = {row['class_id'] for row in csv.DictReader(stream)}
        sequences = read(REPO/'tools/dinkex/out/sequences.json')['sequences']
        names.update(str(s['seq'])+' '+s['path'].removeprefix('graphics/') for s in sequences)
        for path in ART.rglob('family_manifest.json'):
            for mesh,row in read(path)['assets'].items():
                self.assertFalse(set(row['families'])-names,mesh)
        # Seth is loaded over the usual 58x pictures by this scene.
        scene = (REPO/'bin/dink/story/s7-mil.c').read_text(encoding='latin1')
        loaded = re.findall(r'load_sequence_now graphics\\(effects\\magic\\\w+) (58\d) ',scene)
        expected = {num+' '+path.replace('\\','/') for path,num in loaded}
        self.assertEqual(len(expected),5)
        self.assertEqual(set(read(ART/'PhotorealPass/Characters/NPC/Seth/manifest.json')['families']),expected)
