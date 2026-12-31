"""Resting shape, coverage, movement and placement checks for sequence 65/1."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT/'Scripts/PhotorealQA'
sys.path.insert(0,str(QA))
import check_tuft_exports as export
import check_tufts as game
import check_shore_plants as shore

VEG = ROOT/'SourceAssets/Art/PhotorealPass/Vegetation'


class TuftTests(unittest.TestCase):
    def test_all_nine_exports(self):
        for key in export.TUFTS:
            with self.subTest(tuft=key):
                export.validate(key)

    def test_manifest_and_material(self):
        rows = json.loads((VEG/'manifest.json').read_text())['assets']
        found = [r for r in rows if r['name'] in game.NEW]
        self.assertCountEqual([r['name'] for r in found],game.NEW)
        for r in found:
            key = r['name']
            extent,_,counts = export.TUFTS[key]
            self.assertEqual(r['lod0_triangles'],game.NEW[key])
            self.assertEqual(r['dimensions_m'],np.round(extent,3).tolist())
            self.assertEqual(r['materials'],['MI_Veg_GroundCover'])
            self.assertEqual(r['families'],['grass_tall'])
            self.assertEqual(r['pivot'],'base_center')
            self.assertEqual([s['lod'] for s in r['lods']],[0,1,2])
            for lod,count in zip(r['lods'],counts):
                self.assertEqual(lod['triangles'],count)
                xyz,_ = export.read_mesh(VEG/lod['fbx'])
                self.assertEqual(lod['vertices'],len(xyz))
                self.assertEqual(lod['fbx'],f"Export/{key}_LOD{lod['lod']}.fbx")
                self.assertFalse(lod['issues'])
            data = (ROOT/f'Content/Dink/Photoreal/Vegetation/{key}.uasset').read_bytes()
            self.assertIn(b'/Game/Dink/Photoreal/Vegetation/MI_Veg_GroundCover\0',data)

    def test_dry_and_stream_placements(self):
        sites = game.placed()
        self.assertEqual(len(sites),59)
        self.assertEqual(len({p['screen'] for p in sites.values()}),39)
        self.assertEqual(sum(k=='SM_StreamPlant_01' for k in shore.water_sites().values()),35)
        self.assertEqual({k for k,p in sites.items() if p['representation']=='instance'},
                         {'S244_P42','S274_P04','S315_P09','S350_P03'})
        self.assertFalse(any(p['script'] or p['vision'] for p in sites.values()))
        self.assertEqual(shore.validate_bindings()['grass_tall'],set(export.TUFTS))

    def test_ground_corrections(self):
        sites = game.placed()
        self.assertEqual(len(shore.GRASS_OFFSETS),16)
        for key,offset in shore.GRASS_OFFSETS.items():
            self.assertEqual(sites[key]['representation'],'actor')
            self.assertEqual(offset[:2],[0,0])
            if key=='S602_P01':
                self.assertAlmostEqual(game.exposed_bank(),-24.3,places=1)
                self.assertAlmostEqual(offset[2]-game.exposed_bank(),-2.2,places=1)
            else:
                self.assertLessEqual(abs(offset[2]),11)
            group = (key,'grass')
            root = np.arange(6,dtype=float)
            game.compare({group:[root+offset*2]},{group:[root]})
            with self.assertRaisesRegex(ValueError,'Changed placement'):
                game.compare({group:[root]},{group:[root]})

    def test_compare_instances(self):
        a,b = np.arange(6,dtype=float),np.arange(6,dtype=float)+20
        old = {'grass':[a,b,a]}
        game.compare({'grass':[a,a,b+.1]},old)
        for wrong in ([a,b],[a,b,b],[a,b,a+.3]):
            with self.assertRaises(ValueError):
                game.compare({'grass':wrong},old)

    def test_route(self):
        route = (QA/'tufts.txt').read_text()
        keys = [Path(l.split()[-1]).stem for l in route.splitlines() if l.startswith('shot ')]
        self.assertEqual(len(keys),94)
        self.assertEqual(len(set(keys)),94)
        self.assertEqual({k for k in keys if k.startswith('S') and k.count('_')==1},set(game.placed()))
        self.assertEqual({k for k in keys if k.endswith('_gust')},{k+'_gust' for k in game.WIND})
        for lod in range(3):
            self.assertEqual({k for k in keys if k.endswith('_L'+str(lod))},
                             {k+'_L'+str(lod) for k in game.LEVELS})
        self.assertEqual(route.count('dink.SceneAudit '),39)
