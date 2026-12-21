"""Check story-gated structures and the bridge footing at Windemere."""
import copy
import json
import math
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
from art_coverage import town_house_cards  # noqa: E402
from export_landforms import windemere_bed  # noqa: E402
from export_import_bundle import windemere_channel  # noqa: E402

KIT = ROOT/'SourceAssets/Art/PhotorealPass/RiverBridge'
DATA = ROOT/'Content/Dink/Data'


class StoryStructures(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.art = json.loads((DATA/'Art/structure_sets.json').read_text())['screens']
        cls.actors = {r['id']:r for r in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']}
        cls.corners = {r['screen']:r['corners'] for r in json.loads((ROOT/'ImportData/screens.json').read_text())['screens']}
        cls.groups = {h['hide'][0]:h for n in (489,533,731) for h in cls.art[str(n)]['houses']}

    def world(self, n, x, y):
        c = self.corners[n]
        u,v = x/600.,y/400.
        return ((1-u)*complex(*c['nw'])+u*complex(*c['ne']))*(1-v)+((1-u)*complex(*c['sw'])+u*complex(*c['se']))*v

    def test_every_variant_has_one_real_owner(self):
        self.assertEqual(len(self.groups),12)
        for origin,h in self.groups.items():
            p = self.actors[origin]
            self.assertEqual(h['hide'],[origin])
            self.assertEqual((p['representation'],p['script'],p['vision']),('actor','',h['vision']))
            self.assertGreater(p['vision'],0)
            self.assertEqual(self.art[str(p['screen'])]['stands_for'][origin],h['id'])
            for m in h['modules']:
                self.assertTrue((ROOT/'Content'/(m['mesh'].removeprefix('/Game/')+'.uasset')).is_file())
        self.assertNotIn('S533_P24',self.groups)

    def test_incomplete_set_or_wrong_vision_keeps_the_picture(self):
        data = {'screens': {'489':copy.deepcopy(self.art['489'])}}
        actors = {'S489_P02':('489',1),'S489_P03':('489',1)}
        def result(skip='', owner='S489_P02'):
            return town_house_cards(data,lambda m:(not skip or skip not in m,''),actor_visions=actors)[owner][0]
        self.assertEqual(result(),'final')
        self.assertEqual(result('Lattice'),'placeholder')
        self.assertEqual(result('Hut'),'placeholder')
        actors['S489_P02']=('489',2)
        self.assertEqual(result(),'placeholder')
        actors['S489_P02']=('731',1)
        self.assertEqual(result(),'placeholder')
        del actors['S489_P02']
        self.assertEqual(result(),'placeholder')
        self.assertEqual(result(owner='S489_P03'),'final')

    def test_rail_lines_meet_on_the_sheared_beach(self):
        edges = []
        for origin,group in self.groups.items():
            if not origin.startswith('S731_'):
                continue
            for m in group['modules']:
                pt = self.world(731,*m['px'])
                yaw = math.radians(m['yaw'])
                d = complex(math.cos(yaw),math.sin(yaw))*2.2*m['scale'][0]
                edges.extend([pt-d,pt+d])
        self.assertEqual(len(edges),52)
        # One and only one other end should share each post. No overlapped runs.
        for pt in edges:
            self.assertEqual(sum(abs(pt-other)<.01 for other in edges),2)

    def test_break_matches_original_blocker(self):
        self.assertEqual(self.actors['S533_P24']['hardness']['rect'],[162,157,336,209])
        rows = json.loads((KIT/'manifest.json').read_text())['modules']
        for row in rows:
            self.assertEqual((row['open_edges'],row['collision_hulls']),(0,0))
            self.assertTrue((KIT/row['fbx']).exists() and (KIT/row['source_blend']).exists())
            a,b,c = (row[f'lod{i}_triangles'] for i in range(3))
            self.assertTrue(10000>=a>b>c>0)
        for idx,last in [(1,157),(25,209),(2,200),(3,200)]:
            h=self.groups[f'S533_P{idx:02d}']
            self.assertEqual(h['vision'],1 if idx in (1,25) else 2)
            length,width,z,rise,run = h['deck_cm']
            m=h['modules'][0]
            row=next(r for r in rows if m['mesh'].endswith('/'+r['name']))
            self.assertAlmostEqual(length,m['scale'][0]*row['deck_cm'][0],delta=.001)
            self.assertAlmostEqual(run,m['scale'][0]*row['deck_cm'][4],delta=.001)
            self.assertEqual((width,z+rise),(303,52))
            direction=math.radians(m['yaw'])
            end=self.world(533,*m['px'])+complex(math.cos(direction),math.sin(direction))*length*.01
            self.assertLess(abs(end-self.world(533,250,last)),.001)

    def test_no_land_dam_or_changes_to_the_seams(self):
        with Image.open(ROOT/'ImportData/ground_mask/SCR_533.png') as mask:
            alpha=np.asarray(mask)[:,:,3]/255.
        self.assertLess(alpha[30,40],.04)
        self.assertTrue(np.allclose(alpha,windemere_channel(alpha),atol=.5/255))
        grid=np.full((41,61),.13)
        revised=windemere_bed(grid)
        self.assertLess(revised[19,25],-.3)
        np.testing.assert_array_equal(revised[[0,-1]],grid[[0,-1]])
        np.testing.assert_array_equal(revised[:,[0,-1]],grid[:,[0,-1]])
        np.testing.assert_array_equal(revised,windemere_bed(revised))
        np.testing.assert_array_equal(windemere_channel(np.zeros_like(alpha)),np.zeros_like(alpha))

class PigpenRails(unittest.TestCase):
    def test_only_hidden_duplicates_over_a_real_rail_are_claimed(self):
        from art_coverage import pigpen_fence_copies

        pen = json.loads((DATA/'Art/pigpen.json').read_text())
        env = json.loads((DATA/'Environment/environment.json').read_text())
        rows = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
        actors = {p['id']:p['representation']=='actor' for p in rows}
        hidden = {o:'pigpen.json' for o in pen['hide_origins']}

        def copies(exclude=''):
            return pigpen_fence_copies(pen,rows,actors,hidden,env,
                                       lambda path: (not exclude or exclude not in path, 'missing'))
        self.assertEqual(set(copies()), {'S375_P02','S375_P03'})
        self.assertFalse(copies('SplitRail_4m_PR'))
        self.assertFalse(copies('SplitRail_4m_01'))
        actors['S407_P12']=False
        self.assertEqual(set(copies()), {'S375_P03'})
        actors['S407_P12']=True
        pen['elements'] = [e for e in pen['elements'] if not e['name'].startswith('PenWest')]
        self.assertEqual(set(copies()), {'S375_P03'})
        del hidden['S375_P03']
        self.assertFalse(copies())
