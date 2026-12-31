"""The six water variants of sequence 65 and their original dry controls."""
from collections import Counter
from pathlib import Path
import sys
import unittest

import numpy as np

QA = Path(__file__).resolve().parents[1]/'PhotorealQA'
sys.path.insert(0,str(QA))
import check_shore_plants as shore


class ShorePlants(unittest.TestCase):
    def test_family_bindings_and_origins(self):
        dry = shore.validate_bindings()
        self.assertEqual(dry['weed_small'],{'SM_Veg_Weed_Small_01','SM_Veg_Weed_Small_02'})
        self.assertEqual(dry['weed_sprig'],{'SM_Veg_Weed_Sprig_01'})
        self.assertEqual(dry['fern'],{'SM_Veg_Fern_01','SM_Veg_Fern_02'})
        self.assertEqual(dry['grass_tall'],{f'SM_Veg_Grass_Meadow_{k:02}' for k in range(1,4)})
        plants = shore.water_sites()
        rows = shore.records()
        self.assertEqual(len({rows[k]['screen'] for k in plants}),55)
        self.assertEqual(Counter(rows[k]['frame'] for k in plants),{1:35,2:47,3:33,4:53,5:45,6:36})
        self.assertEqual(sum(bool(rows[k]['vision']) for k in plants),9)
        self.assertEqual(sum(rows[k]['representation']=='instance' for k in plants),70)
        for k,model in plants.items():
            site = rows[k]
            self.assertFalse(site['script'])
            record = shore.stream_assets()[model]
            self.assertEqual(record['families'],[site['class_id']])
            self.assertEqual(record['reference_frames'],[site['frame']])
            self.assertEqual(record['collision_hulls'],0)
            self.assertEqual(record['content_path'],'/Game/Dink/Foliage/StonebrookFields/'+model)

    def test_dry_controls_and_authored_field(self):
        plants = shore.water_sites()
        # Exposed sand, an elevated bank and the custom field keep their bindings.
        for key in ['S244_P35','S533_P10','S533_P04','S604_P18','S471_P05','S471_P06','S471_P07']:
            self.assertIn(key,shore.records())
            self.assertNotIn(key,plants)
        self.assertEqual(plants['S507_P14'],'SM_StreamPlant_06')
        self.assertEqual(plants['S507_P10'],'SM_StreamPlant_02')

    def test_shore_mask_and_height_interpolation(self):
        grid = np.array([[0,100],[50,150]],np.uint8)
        self.assertEqual(shore.sample(grid,.5,.5),75)
        self.assertEqual(shore.sample(grid,-.5,1),50)
        self.assertEqual(shore.sample(grid,1.2,.5),125)

    def test_instances_use_origins_even_when_the_order_changes(self):
        choices = [p for p in shore.records().values()
                   if p['screen']==671 and p['frame']==3 and p['representation']=='instance']
        self.assertGreater(len(choices),5)
        for p in reversed(choices):
            pos = np.r_[shore.render_key(p),0.]
            self.assertEqual(shore.identify({'min':pos-20,'max':pos+20},choices),p['id'])
        with self.assertRaisesRegex(ValueError,'too far'):
            shore.identify({'min':[0,0,0],'max':[10,10,10]},choices)

    def test_stream_instances_stay_above_the_riverbed(self):
        self.assertEqual(shore.expected_root('S671_P14',-60.4),0.)
        self.assertEqual(shore.expected_root('S507_P15',-45.8),0.)
        self.assertEqual(shore.expected_root('S671_P58',3.1),3.1)
        self.assertEqual(shore.expected_root('S507_P10',.2),.2)
        self.assertEqual(shore.expected_root('S533_P10',-.3),-.3)

    def test_survey_route(self):
        route = (QA/'roadside_herbs.txt').read_text()+(QA/'shore_plants.txt').read_text()
        expected = {str(n)+('_v' if v else '')+'.jsonl' for n,v,_ in shore.groups()}
        self.assertEqual(len(expected),133)
        self.assertCountEqual([line.split('/')[-1] for line in route.splitlines()
                               if line.startswith('dink.SceneAudit ')],expected)
        for n,v,sites in shore.groups():
            if v:
                self.assertIn(f'dink.Vision {n} {v}',route)
            for key,p in sites.items():
                self.assertIn(p['vision'],(0,v))
        detail = (QA/'shore_detail.txt').read_text()
        self.assertEqual(detail.count('shot '),109)
        self.assertEqual({shore.records()[key]['frame'] for key in shore.LEVELS},set(range(1,7)))
        for key in shore.LEVELS:
            self.assertIn(key,shore.water_sites())
            for level in range(3):
                self.assertIn(f'/{key}_L{level}.png',detail)
        for key in shore.GUST:
            self.assertIn(f'/{key}_gust.png',detail)
