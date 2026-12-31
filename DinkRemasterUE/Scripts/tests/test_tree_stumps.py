"""Geometry, material bindings and runtime survey for sequence 32/11–13."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT/'Scripts/PhotorealQA'
sys.path.insert(0,str(QA))
import check_stump_exports as geometry
import check_tree_stumps as game
import barrel_fbxparse as fbx

VEG = ROOT/'SourceAssets/Art/PhotorealPass/Vegetation'


class StumpTests(unittest.TestCase):
    def test_closed_surfaces_and_distance_models(self):
        manifest = json.loads((VEG/'manifest.json').read_text())
        for asset in manifest['assets']:
            if asset['name'] in game.COUNTS:
                counts,_,_,_ = geometry.validate(asset['name'][-2:])
                self.assertEqual(counts,[row['triangles'] for row in asset['lods']])
                self.assertEqual(counts[0],game.COUNTS[asset['name']])
                self.assertEqual(counts[0],asset['lod0_triangles'])
                self.assertFalse(any(row['issues'] for row in asset['lods']))

    def test_both_stumps_share_the_bark_and_cut_wood(self):
        rows = json.loads((VEG/'manifest.json').read_text())['assets']
        self.assertCountEqual([a['name'] for a in rows if 'Stump' in a['name']], game.COUNTS.keys())
        for asset in rows:
            name = asset['name']
            if name not in game.COUNTS:
                continue
            self.assertEqual(asset['materials'],['MI_Veg_Deadwood','MI_Veg_DeadwoodEnd'])
            self.assertEqual(asset['families'],['tree_stump'])
            self.assertEqual(asset['source_blend'],'Blend/VEG_deadwood.blend')
            package = (ROOT/'Content/Dink/Photoreal/Vegetation'/(name+'.uasset')).read_bytes()
            for slot in asset['materials']:
                self.assertIn(('/Game/Dink/Photoreal/Vegetation/'+slot).encode()+b'\0',package)

    def test_bark_and_cut_uvs(self):
        for name in game.COUNTS:
            for level in range(3):
                _, nodes = fbx.parse(VEG/'Export'/f'{name}_LOD{level}.fbx')
                obj = next(n for n in nodes if n.name=='Objects')
                geom, = obj.find('Geometry')
                surface, mask = geom.find('LayerElementUV')
                self.assertEqual(mask.first('Name').props[0], 'UVMask')
                uv = np.array(surface.first('UV').props[0]).reshape(-1,2)
                self.assertGreaterEqual(uv.min(),0)
                self.assertLessEqual(uv.max(),1)
                faces = uv[np.array(surface.first('UVIndex').props[0])].reshape(-1,3,2)
                x,y = (faces[:,1]-faces[:,0]).T
                u,v = (faces[:,2]-faces[:,0]).T
                self.assertGreater(abs(x*v-y*u).min(),1e-8)

    def test_live_placement_and_pivot(self):
        rows = json.loads((ROOT/'Content/Dink/Data/Art/families.json').read_text())['families']
        row, = [r for r in rows if r['family']=='tree_stump']
        self.assertEqual(row['ground'],'pivot')
        self.assertEqual(row['fit'],'none')
        self.assertEqual([p.split('.')[-1] for p in [row['mesh']]+row['variants']],list(game.COUNTS))

    def test_capture_sites_and_forced_levels(self):
        route = (QA/'tree_stumps.txt').read_text().splitlines()
        shots = [s.split('/')[-1] for s in route if s.startswith('shot ')]
        expected = []
        for screen,sites in game.survey().items():
            expected.append(f'play{screen}.png')
            for site in sites:
                expected.append(site+'.png')
                self.assertEqual(route.count('dink.CalAnchorOrigin '+site),int(site not in game.INSTANCES))
        for site in game.SLOPES:
            expected.extend(site+'_'+suffix+'.png' for suffix in ('toe','away'))
        for site in game.LEVELS:
            expected.extend(site+'_'+suffix+'.png' for suffix in ('L0','L1','L2','cap'))
        self.assertCountEqual(shots,expected)
        self.assertEqual(route.count('r.ForceLOD -1'),len(game.LEVELS))
