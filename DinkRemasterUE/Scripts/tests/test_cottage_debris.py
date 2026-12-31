"""The six original damage marks own the fire story. Keep the extra wood visual only."""

import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
import art_standard_check
import barrel_fbxparse

KIT = ROOT / 'SourceAssets/Art/CottageDebris'
DATA = ROOT / 'Content/Dink'
SPEC = json.loads((KIT/'art_manifest.json').read_text())
ENV = json.loads((DATA/'Data/Environment/environment.json').read_text())
DETAILS = ENV['cottage_fire']['details']


class CottageDebris(unittest.TestCase):
    def test_shared_timber(self):
        material, = SPEC['materials'].values()
        self.assertTrue(material['reuse_existing'])
        self.assertEqual(material['package'], '/Game/Dink/Materials/StonebrookRuins/MI_Ruin_Timber')
        self.assertTrue((DATA/'Materials/StonebrookRuins/MI_Ruin_Timber.uasset').is_file())
        self.assertTrue((DATA/'Textures/StonebrookRuins/T_Ruin_AshEmber_BC.uasset').is_file())

    def test_delivery(self):
        deliveries = art_standard_check.load_deliveries()[0]
        names = {d['mesh'].split('.')[-1] for d in DETAILS}
        self.assertEqual(names, set(SPEC['assets']))
        self.assertEqual(len(names), 3)
        self.assertEqual(len(DETAILS), 15)
        for name, item in SPEC['assets'].items():
            self.assertEqual(item['families'], ['burn_hole_decal'])
            self.assertEqual(item['materials'], ['MI_Ruin_Timber'])
            self.assertEqual(deliveries[item['content_path']], {'environment.json'})
            self.assertTrue((DATA/'Kits/CottageDebris'/(name+'.uasset')).is_file())

    def test_damage_locations(self):
        # Coordinates of S001_P44..P49 relative to the room centre, in cm.
        sites = [(-445,-530),(-785,49),(155,265),(659,-155),(-516,-50),(-535,715)]
        nearby = set()
        for d in DETAILS:
            x, y, z = d['offset_cm']
            self.assertTrue(0 <= z <= .2)
            asset = SPEC['assets'][d['mesh'].split('.')[-1]]
            width, depth, height = (s * 100 * d['scale'] for s in asset['dimensions_m'])
            self.assertLess(height, 16)
            r = math.radians(d['yaw_deg'])
            dx = (abs(width*math.cos(r)) + abs(depth*math.sin(r)))/2
            dy = (abs(width*math.sin(r)) + abs(depth*math.cos(r)))/2
            self.assertLess(abs(x)+dx, 850)
            self.assertLess(abs(y)+dy, 750)
            if y > 0:
                self.assertGreater(abs(x)-dx, 108, 'Debris intrudes on the approach to the kitchen')
            site = min(sites, key=lambda pt: math.dist(pt,(x,y)))
            self.assertLess(math.dist(site,(x,y)), 145)
            nearby.add(site)
        self.assertEqual(nearby, set(sites))

    def test_exported_levels(self):
        for name, item in SPEC['assets'].items():
            self.assertEqual(len(item['lod_fbx']), 3)
            limit = 3001
            for i, rel in enumerate(item['lod_fbx']):
                scene = barrel_fbxparse.inspect(KIT/rel)
                self.assertEqual(scene['unit_scale_factor'], 100)
                key = f'{name}_LOD{i}'
                mesh = scene['models'][key]
                self.assertEqual(mesh['tris'], item['triangles_per_lod'][key])
                self.assertTrue(0 < mesh['tris'] < limit)
                self.assertAlmostEqual(mesh['min'][2], 0, delta=.0001)
                limit = mesh['tris']
