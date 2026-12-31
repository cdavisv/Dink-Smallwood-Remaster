"""Regression tests for sequence 65 and its ground-cover meshes."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT/'Scripts/PhotorealQA'
sys.path.insert(0,str(QA))
import check_herb_exports as geometry
import check_roadside_herbs as game

VEG = ROOT/'SourceAssets/Art/PhotorealPass/Vegetation'


class HerbTests(unittest.TestCase):
    def test_plant_attachments_and_masked_silhouettes(self):
        assets = json.loads((VEG/'manifest.json').read_text())['assets']
        models = [row for row in assets if row['name'] in game.NEW]
        self.assertCountEqual([m['name'] for m in models],game.NEW)
        for row in models:
            name = row['name']
            counts,_,_,_ = geometry.validate(name)
            self.assertEqual(counts,[r['triangles'] for r in row['lods']])
            self.assertFalse(any(r['issues'] for r in row['lods']))
            self.assertEqual(counts[0],game.NEW[name])
            self.assertEqual(row['lod0_triangles'],counts[0])
            self.assertEqual(row['dimensions_m'],np.round(game.SIZE[name],3).tolist())

    def test_ground_cover_material(self):
        rows = json.loads((VEG/'manifest.json').read_text())['assets']
        for row in rows:
            name = row['name']
            if name not in game.NEW:
                continue
            self.assertEqual(row['source_blend'],'Blend/VEG_ground.blend')
            self.assertEqual(row['materials'],['MI_Veg_GroundCover'])
            self.assertEqual(row['two_sided'],row['materials'])
            self.assertEqual(row['families'],['weed_sprig' if name==game.NETTLE else 'weed_small'])
            data = (ROOT/'Content/Dink/Photoreal/Vegetation'/(name+'.uasset')).read_bytes()
            self.assertIn(b'/Game/Dink/Photoreal/Vegetation/MI_Veg_GroundCover\0',data)

    def test_detached_leaf_rejected(self):
        path = geometry.EXPORT/f'{game.NETTLE}_LOD2.fbx'
        xyz,faces = geometry.read_mesh(path)
        uv,wind = geometry.channels(path)
        # Translate one complete leaf into empty space within the cluster.
        xyz[:6,2] += .025
        with self.assertRaisesRegex(ValueError,'Detached blade'):
            geometry.check_mesh(game.NETTLE,xyz,faces,uv,wind)

    def test_moving_root_rejected(self):
        path = geometry.EXPORT/f'{game.DOCK}_LOD1.fbx'
        xyz,faces = geometry.read_mesh(path)
        uv,wind = geometry.channels(path)
        wind[:,:,2] = np.maximum(wind[:,:,2],.25)
        with self.assertRaisesRegex(ValueError,'ground anchor'):
            geometry.check_mesh(game.DOCK,xyz,faces,uv,wind)

    def test_one_branch_clearance_offset(self):
        families = json.loads((ROOT/'Content/Dink/Data/Art/families.json').read_text())['families']
        for family,models in [('weed_small',[game.PLANTAIN,game.DOCK]),('weed_sprig',[game.NETTLE])]:
            row, = [r for r in families if r['family']==family]
            self.assertEqual([p.split('.')[-1] for p in [row['mesh']]+row.get('variants',[])],models)
            self.assertEqual(row['fit'],'none')
            self.assertTrue(row['scripted'])
            self.assertFalse(row['yaw_from_sprite'])
            self.assertEqual(row.get('offset_cm',{}),{'S244_P35':[19,-50,0]} if family=='weed_small' else {})

    def test_bounds_comparison(self):
        box = np.array([-20,-20,0,20,20,25])
        game.compare('S244_P35',box+[19,-50,0]*2,box)
        with self.assertRaisesRegex(ValueError,'Unexpected movement'):
            game.compare('S244_P37',box+[19,-50,0]*2,box)

    def test_screen_coverage(self):
        s = game.survey()
        self.assertEqual(sum(sum(game.expected(n,ps,0).values()) for n,ps in s.items()),402)
        self.assertEqual(sum(bool(p['vision']) for ps in s.values() for p in ps),8)
        route = (QA/'roadside_herbs.txt').read_text().splitlines()
        self.assertEqual(sum(l.startswith('dink.SceneAudit') for l in route),118)
        for n,ps in s.items():
            self.assertIn(f'dink.SceneAudit <PROJECT>/Saved/Herbs/{n}.jsonl',route)
            if v:=max(p['vision'] for p in ps):
                self.assertIn(f'dink.Vision {n} {v}',route)
                self.assertIn(f'dink.SceneAudit <PROJECT>/Saved/Herbs/{n}_v.jsonl',route)

    def test_close_cameras(self):
        lines = (QA/'roadside_details.txt').read_text().splitlines()
        shots = [s.split('/')[-1] for s in lines if s.startswith('shot ')]
        self.assertEqual(len(set(shots)),56)
        for key in game.LEVELS:
            for lod in range(3):
                self.assertIn(f'{key}_L{lod}.png',shots)
        for key in game.WIND:
            self.assertIn(f'{key}_gust.png',shots)
        self.assertTrue({'fork.png','roots.png'}.issubset(shots))
        self.assertEqual(lines[-1],'quit')
