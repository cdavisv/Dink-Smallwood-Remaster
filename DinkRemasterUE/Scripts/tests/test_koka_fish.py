"""Scripted fish activity, shoreline data and distance geometry."""
import copy
import hashlib
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
from art_coverage import creature_class_rows  # noqa: E402
from export_import_bundle import koka_tidepool  # noqa: E402
from export_landforms import koka_bed  # noqa: E402

ART = ROOT / 'Content/Dink/Data/Art'
ENV = ART.parent / 'Environment'


class TroutTests(unittest.TestCase):
    def setUp(self):
        self.fish = next(v for v in json.loads((ART/'creatures.json').read_text())['classes'] if v['class']=='fish')

    def binds(self, row, exclude=''):
        def resolve(path):
            f = ROOT / 'Content' / (path.split('.')[0].removeprefix('/Game/')+'.uasset')
            return (f.is_file() and (not exclude or exclude not in path), 'missing')
        manifest = {'schema':'dink-creatures/1', 'classes':[row]}
        return 'fish' in creature_class_rows(manifest, resolve, [])

    def test_breach_needs_one_visible_sequence_and_a_landing(self):
        self.assertTrue(self.binds(self.fish))
        self.assertFalse(self.binds(self.fish, 'AN_Fish_Breach'))
        for bad in (None, {}, {'duration_s':0,'dx_px':-30}, {'duration_s':.7}):
            self.assertFalse(self.binds(dict(self.fish, breach=bad)))
        for change in ({'loop': True}, {'sequences':[434,433]}, {'clip':''}):
            row = copy.deepcopy(self.fish)
            row['roles']['breach'].update(change)
            self.assertFalse(self.binds(row))
        del self.fish['breach']
        self.assertFalse(self.binds(self.fish))

    def test_positions_and_timing_match_fish1(self):
        self.assertEqual(self.fish['breach'], {'duration_s':.7,'dx_px':-30,'dy_px':1})
        self.assertEqual(self.fish['roles']['breach']['sequences'], [434])
        story = ROOT.parent / 'bin/dink/story/fish1.c'
        if story.is_file():
            script = story.read_text()
            for token in ('wait(700)', 'sp_seq(&current_sprite, 434)', '&save_x -= 30',
                          '&save_y += 1', 'sp_seq(&splash, 433)', 'sp_nohit(&current_sprite, 1)'):
                self.assertIn(token, script)
        rows = json.loads((ART/'families.json').read_text())['families']
        foam = [r for r in rows if r['family'].startswith('433 ')]
        # The first script call carries frame zero until the brain selects picture 1.
        self.assertEqual([row.get('frame', 0) for row in foam], [0,2,3])
        for i, row in enumerate(foam, 1):
            self.assertTrue(row['mesh'].endswith(f'.SM_TroutSplash_{i}_PR'))
        beached = [r for r in rows if 'SM_Trout_' in r.get('mesh','')]
        self.assertEqual(len(beached), 3)
        self.assertTrue(all(r['placements_only'] for r in beached))

    def test_koka_causeway_keeps_all_four_seams(self):
        dry = np.ones((64,96))
        alpha = koka_tidepool(dry)
        self.assertTrue(np.array_equal(koka_tidepool(alpha), alpha))
        wet = dry*.05
        self.assertTrue(np.array_equal(koka_tidepool(wet), wet))
        high = np.full((41,61), .140)
        bed = koka_bed(high)
        for after, before in [(alpha,dry),(bed,high)]:
            self.assertTrue(np.array_equal(after[[0,-1],:], before[[0,-1],:]))
            self.assertTrue(np.array_equal(after[:,[0,-1]], before[:,[0,-1]]))
        self.assertGreater(bed.min(), -.25)
        self.assertLess(bed[37,18], -.12)
        self.assertTrue(np.all(alpha[59,29:35] < .4))
        self.assertTrue(np.all(alpha[:,40:] == 1.))

    def test_loaded_bed_sits_below_the_surface(self):
        info = json.loads((ENV/'landforms.json').read_text())
        file = ENV/info['atlas']
        self.assertEqual(hashlib.sha1(file.read_bytes()).hexdigest(), info['atlas_sha1'])
        row = next(r for r in info['screens'] if r['screen']==727)
        x,y = row['atlas']
        with Image.open(file) as data:
            h = np.asarray(data)[y:y+41, x:x+61].astype(int)-32768
        self.assertTrue(row['wade'])
        self.assertTrue(np.all(h[37,18:22] < -90))

    def test_baked_pose_exports(self):
        kit = ROOT/'SourceAssets/Art/PhotorealPass/Unclaimed/fish/Fish/Export'
        spec = json.loads((kit/'manifest.json').read_text())
        self.assertEqual((spec['clip']['frames']-1)/spec['clip']['fps'], self.fish['breach']['duration_s'])
        self.assertEqual(len(spec['spray']), 3)
        for body in spec['props']:
            self.assertEqual(body['triangles_per_lod'], [1800,900,450])
            self.assertLess(body['dimensions_m'][2], .10)
            self.assertTrue(all((kit/f).is_file() for f in body['lod_fbx']))
