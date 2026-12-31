"""Geometry, material bindings and runtime survey for sequence 91."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT/'Scripts/PhotorealQA'
sys.path.insert(0,str(QA))
import check_fallen_wood_exports as geometry
import check_fallen_wood as game
import barrel_fbxparse as fbx

VEG = ROOT/'SourceAssets/Art/PhotorealPass/Vegetation'


class FallenWoodTests(unittest.TestCase):
    def test_closed_surfaces_and_distance_models(self):
        manifest = json.loads((VEG/'manifest.json').read_text())
        for asset in manifest['assets']:
            if asset['name'] in game.COUNTS:
                counts,_,_,_ = geometry.validate(asset['name'])
                self.assertEqual(counts,[row['triangles'] for row in asset['lods']])
                self.assertEqual(counts[0],game.COUNTS[asset['name']])
                self.assertEqual(counts[0],asset['lod0_triangles'])
                self.assertFalse(any(row['issues'] for row in asset['lods']))

    def test_open_shell_rejected(self):
        v,f = geometry.read_mesh(geometry.ROOT/f'{game.LOG}_LOD2.fbx')
        with self.assertRaisesRegex(ValueError,'Open or inconsistently wound'):
            geometry.check_solids((v,f[1:]), game.LOG)

    def test_lifted_stick_rejected(self):
        v,f = geometry.read_mesh(geometry.ROOT/f'{game.TWIG}_LOD2.fbx')
        last = list(geometry.shells(f))[-1]
        v[last,2] += .015
        with self.assertRaisesRegex(ValueError,'above placement plane'):
            geometry.check_solids((v,f), game.TWIG)

    def test_bark_and_cut_materials(self):
        families = {game.LOG:'fallen_log', game.BRANCH:'fallen_branch_forked', game.TWIG:'twig'}
        rows = json.loads((VEG/'manifest.json').read_text())['assets']
        self.assertCountEqual([a['name'] for a in rows if a['name'] in geometry.BOUNDS], game.COUNTS.keys())
        for asset in rows:
            name = asset['name']
            if name not in game.COUNTS:
                continue
            self.assertEqual(asset['materials'],['MI_Veg_Deadwood','MI_Veg_DeadwoodEnd'])
            self.assertEqual(asset['families'],[families[name]])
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
        for model,family in ((game.LOG,'fallen_log'),(game.BRANCH,'fallen_branch_forked'),(game.TWIG,'twig')):
            row, = [r for r in rows if r['family']==family]
            self.assertEqual(row['mesh'].split('.')[-1],model)
            self.assertEqual(row['fit'],'none')
            self.assertFalse(row['yaw_from_sprite'])
            self.assertNotEqual(row.get('ground'),'pivot')
            if model==game.LOG:
                self.assertEqual(row['anchor'],'hardbox')

    def test_route(self):
        route = (QA/'fallen_wood.txt').read_text().splitlines()
        shots = [s.split('/')[-1] for s in route if s.startswith('shot ')]
        expected = [key+'.png' for key in game.DETAILS]
        for screen,sites in game.survey().items():
            expected.append(f'play{screen}.png')
            self.assertIn(f'dink.SceneAudit <PROJECT>/Saved/Deadwood/{screen}.jsonl',route)
            expected.extend(site+'.png' for site in sites)
        for site in game.LEVELS:
            expected.extend(f'{site}_L{i}.png' for i in range(3))
        self.assertCountEqual(shots,expected)
        self.assertEqual(route.count('r.ForceLOD -1'),len(game.LEVELS))
