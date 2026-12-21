"""Keep the northern ledge decorative and its two guard poses distinct from live actors."""
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import art_coverage as coverage  # noqa: E402

KIT = ROOT/'SourceAssets/Art/PhotorealPass/SnowLedge'
ART = ROOT/'Content/Dink/Data/Art'


class SnowLedge(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.places = {p['id']:p for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']}
        cls.kit = {p['name']:p for p in json.loads((KIT/'manifest.json').read_text())['modules']}
        cls.rows, _, _ = coverage.load_families(coverage.Assets(), [])

    def test_one_building_no_warp(self):
        screen = json.loads((ART/'structure_sets.json').read_text())['screens']['149']
        lodge, = [h for h in screen['houses'] if h['kind']=='snow_house']
        scenery = [h for h in screen['houses'] if h is not lodge]
        self.assertCountEqual([h['kind'] for h in scenery], ['outcrops','headlands','scarps'])
        for h in scenery:
            self.assertFalse(h['hide'])
            if h['kind']!='outcrops':
                name = {'headlands':'SM_Headland_149','scarps':'SM_Scarp_149'}[h['kind']]
                self.assertEqual([m['mesh'] for m in h['modules']], ['/Game/Dink/Photoreal/Structures/'+name])
        self.assertEqual(lodge['kind'], 'snow_house')
        pieces = {p['id'] for p in self.places.values() if p['screen']==149 and p['seq']==96}
        self.assertEqual(len(pieces),4)
        self.assertEqual(set(lodge['hide']), pieces)
        self.assertEqual(screen['stands_for'], {o:lodge['id'] for o in pieces})
        self.assertFalse(any(self.places[o]['is_warp'] for o in pieces))
        self.assertCountEqual([m['mesh'].split('/')[-1] for m in lodge['modules']],
                              ['SM_Snow_House_Lower_PR', 'SM_Snow_House_Timber_PR', 'SM_Snow_House_Roof_PR',
                               'SM_Door_Snow_House_PR', 'SM_Door_Snow_House_PR', 'SM_LedgeRoof_Snow_PR'])

    def test_knights_belong_to_individual_background_pictures(self):
        families = json.loads((ART/'families.json').read_text())['families']
        for origin, direction in [('S149_P05','SouthEast'), ('S149_P09','NorthEast')]:
            p = self.places[origin]
            self.assertEqual(p['representation'],'instance')
            row = coverage.family_binding(self.rows,p['seq'],p['class_id'],p['frame'])
            self.assertEqual(row['key'], ('seqframe',p['seq'],p['frame']))
            self.assertTrue(row['mesh'].endswith(f'.SM_LedgeGuard_{direction}_PR'))
            raw, = [m for m in families if m.get('mesh') == row['mesh']]
            self.assertTrue(raw['placements_only'])
            self.assertFalse(coverage.family_row_dresses_script(row,'s1-rob2'))

    def test_willow_stays_offscreen(self):
        p = self.places['S149_P02']
        row = coverage.family_binding(self.rows,p['seq'],p['class_id'],p['frame'])
        self.assertTrue(coverage.family_row_dresses_script(row,p['script']))
        self.assertIn('Willow_Large',row['mesh'])
        self.assertGreater(p['map_x']+(p['card']['offset_x_m']-p['card']['width_m']/2)/p['scale_x'],600)

    def test_kit(self):
        self.assertEqual(len(self.kit),7)
        for name, m in self.kit.items():
            for field in ('fbx','source_blend'):
                path = m[field]
                self.assertTrue(((ROOT.parent if path.startswith('DinkRemasterUE/') else KIT)/path).is_file(),path)
            for asset in [name,*m['materials']]:
                self.assertTrue((ROOT/'Content/Dink/Photoreal/SnowLedge'/f'{asset}.uasset').is_file(),asset)
            if name.startswith('SM_Ledge'):
                a,b,c = (m[f'lod{i}_triangles'] for i in range(3))
                target = 3000 if m['class']=='kit_piece' else 20000
                self.assertTrue(target >= a > b > c > 0)
                self.assertEqual(m['collision_hulls'],0)
