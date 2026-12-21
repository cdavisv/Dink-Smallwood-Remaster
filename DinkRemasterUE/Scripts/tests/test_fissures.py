"""Fissure meshes and vision-gated damage on the Stonebrook exterior."""
import csv
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import art_coverage  # noqa: E402

DATA = ROOT/'Content/Dink/Data'
KIT = ROOT/'SourceAssets/Art/PhotorealPass/Fissures'


def resolve(path):
    stem = path.split('.')[0].removeprefix('/Game/')
    return (ROOT/'Content'/(stem+'.uasset')).is_file(), 'unavailable'


class GroundFissures(unittest.TestCase):
    def test_models_follow_the_floor(self):
        rows = json.loads((DATA/'Art/families.json').read_text())['families']
        row = next(r for r in rows if r['family']=='ground_crack')
        places = {p['id']:p for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
                  if p['class_id']=='ground_crack'}
        self.assertTrue(row['placements_only'])
        self.assertEqual(set(row['offset_cm']), set(places)-{'S154_P44'})
        self.assertNotIn('S154_P44', row['instance_meshes'])
        self.assertTrue(resolve(row['mesh'])[0])
        self.assertIn('SM_SplitFloor_PR',row['mesh'])
        for origin in row['offset_cm']:
            p = places[origin]
            if p['screen']!=154:
                self.assertNotIn(origin, row['instance_meshes'])
                continue
            self.assertEqual(p['representation'],'instance')
            target = row['instance_meshes'][origin]
            self.assertTrue(resolve(target)[0])
            self.assertIn('SM_Fissure'+{1:'Short',2:'Fork',3:'Deep',4:'Rift'}[p['frame']],target)
        self.assertIsNone(places['S154_P04']['hardness'])

    def test_models_are_closed_and_have_three_detail_levels(self):
        modules = json.loads((KIT/'manifest.json').read_text())['modules']
        self.assertEqual(len(modules),5)
        for entry in modules:
            self.assertTrue((KIT/entry['source_blend']).is_file() and (KIT/entry['fbx']).is_file())
            self.assertEqual((entry['open_edges'],entry['collision_hulls']),(0,0))
            self.assertEqual(entry['materials'][1],'M_Fissure_Depth')
            a,b,c = [entry[f'lod{i}_triangles'] for i in range(3)]
            self.assertTrue(4000 >= a > b > c > 0)

    def test_missing_rock_does_not_fall_back_to_wood(self):
        class Assets:
            def resolve(self, path):
                return 'FissureShort' not in path, 'unavailable'
        rows, _, _ = art_coverage.load_families(Assets(), [])
        row = next(r for r in rows if r['family']=='ground_crack')
        self.assertIsNone(row['instance_meshes']['S154_P04'])
        self.assertIsNone(row['instance_meshes']['S154_P06'])
        self.assertIn('FissureRift',row['instance_meshes']['S154_P09'])


class CottageDamage(unittest.TestCase):
    def setUp(self):
        self.env = json.loads((DATA/'Environment/environment.json').read_text())
        self.ext = json.loads((DATA/'Art/stonebrook_exterior.json').read_text())
        with (DATA/'Gameplay/placements.csv').open() as stream:
            self.rows = [p for p in csv.DictReader(stream) if p['screen']=='439']
        self.actors = {}
        for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']:
            if p['screen']==439:
                self.actors[p['id']] = p['representation']=='actor'
                for row in self.rows:
                    if row['origin']==p['id']:
                        row['class_id'] = p['class_id']

    def covered(self, lookup=resolve):
        return art_coverage.cottage_damage_cards(self.env,self.ext,self.rows,self.actors,lookup)

    def test_vision_and_mesh_both_required(self):
        self.assertEqual(len(self.covered()),13)
        self.assertEqual({o for o,v in self.covered().items() if '_Burning' in v},{'S439_P29','S439_P46'})
        self.assertEqual(len(self.covered(lambda path: ('_Burnt' not in path,''))),2)
        self.actors['S439_P29']=False
        next(p for p in self.rows if p['origin']=='S439_P46')['vision']='0'
        self.assertEqual(len(self.covered()),11)
        self.ext['elements']=[]
        self.assertFalse(self.covered())

    def test_no_house_no_coverage(self):
        self.env['mesh_swap_only_tag']={}
        self.assertFalse(self.covered())
