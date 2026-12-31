"""Resting shape, coverage, movement and placement checks for sequence 65/3."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT/'Scripts/PhotorealQA'
sys.path.insert(0,str(QA))
import check_fern_exports as export
import check_ferns as game
import check_shore_plants as shore

VEG = ROOT/'SourceAssets/Art/PhotorealPass/Vegetation'


class FernTests(unittest.TestCase):
    def test_all_six_exports(self):
        for key in export.FERNS:
            with self.subTest(fern=key):
                export.validate(key)

    def test_manifest_and_material(self):
        rows = json.loads((VEG/'manifest.json').read_text())['assets']
        found = [r for r in rows if r['name'] in game.NEW]
        self.assertCountEqual([r['name'] for r in found],game.NEW)
        for r in found:
            key = r['name']
            fronds,extent = export.FERNS[key]
            self.assertEqual(r['lod0_triangles'],game.NEW[key])
            self.assertEqual(r['dimensions_m'],np.round(extent,3).tolist())
            self.assertEqual(r['materials'],['MI_Veg_Understory'])
            self.assertEqual(r['families'],['fern'])
            self.assertEqual(r['pivot'],'base_center')
            self.assertEqual([s['lod'] for s in r['lods']],[0,1,2])
            for lod,(rows,columns) in zip(r['lods'],export.GRIDS):
                self.assertEqual(lod['triangles'],fronds*2*rows*columns)
                self.assertEqual(lod['vertices'],fronds*(rows+1)*(columns+1))
                self.assertEqual(lod['fbx'],f"Export/{key}_LOD{lod['lod']}.fbx")
                self.assertFalse(lod['issues'])
            data = (ROOT/f'Content/Dink/Photoreal/Vegetation/{key}.uasset').read_bytes()
            self.assertIn(b'/Game/Dink/Photoreal/Vegetation/MI_Veg_Understory\0',data)

    def test_dry_and_stream_placements(self):
        sites = game.placed()
        self.assertEqual(len(sites),18)
        self.assertEqual(len({p['screen'] for p in sites.values()}),16)
        self.assertEqual(sum(k=='SM_StreamPlant_03' for k in shore.water_sites().values()),33)
        self.assertEqual({k for k,p in sites.items() if p['vision']},{'S409_P02'})
        self.assertEqual({k for k,p in sites.items() if p['representation']=='instance'},{'S617_P10'})
        self.assertFalse(any(p['script'] for p in sites.values()))
        self.assertEqual(shore.validate_bindings()['fern'],set(export.FERNS))
        glade = shore.read(shore.ART/'structure_sets.json')['screens']['134']
        names = Counter(m['mesh'].split('/')[-1] for h in glade['houses'] for m in h['modules']
                        if m['mesh'].split('/')[-1] in export.FERNS)
        self.assertEqual(names,{'SM_Veg_Fern_01':50,'SM_Veg_Fern_02':48})

    def test_only_three_visual_offsets(self):
        self.assertEqual(set(shore.FERN_OFFSETS),{'S274_P09','S409_P24','S617_P10'})
        for key,p in game.placed().items():
            offset = np.array(shore.FERN_OFFSETS.get(key,[0,0,0]))
            np.testing.assert_allclose(shore.render_key(p)-shore.render_key(p,True),offset[:2],atol=1e-5)
            before = {('FamilyArt',key):[[1,2,3,4,5,6]]}
            moved = np.array([1,2,3,4,5,6])+np.tile(offset,2)
            game.compare({('FamilyArt',key):[moved]},before)
            with self.assertRaisesRegex(ValueError,'Changed placement'):
                game.compare({('FamilyArt',key):[moved+1]},before)

    def test_route(self):
        route = (QA/'ferns.txt').read_text()
        keys = [Path(l.split()[-1]).stem for l in route.splitlines() if l.startswith('shot ')]
        self.assertEqual(len(keys),70)
        self.assertEqual(len(set(keys)),70)
        self.assertEqual({k for k in keys if k.startswith('S') and k.count('_')==1},set(game.placed()))
        self.assertEqual({k for k in keys if k.endswith('_gust')},{k+'_gust' for k in game.WIND})
        for lod in range(3):
            self.assertEqual({k for k in keys if k.endswith('_L'+str(lod))},
                             {k+'_L'+str(lod) for k in game.LEVELS})
        self.assertEqual(route.count('dink.SceneAudit '),22)
        self.assertIn('dink.Vision 409 1',route)
        self.assertLess(route.index('dink.Vision 409 1'),route.index('S409_P02.png'))
