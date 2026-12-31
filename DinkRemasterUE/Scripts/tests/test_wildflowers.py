"""Sequence 66 plant export, material and scene survey regressions."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts/PhotorealQA'))
import check_flower_exports as export
import check_wildflowers as game

VEG = ROOT/'SourceAssets/Art/PhotorealPass/Vegetation'


class FlowerTests(unittest.TestCase):
    def test_export_and_manifest(self):
        rows = json.loads((VEG/'manifest.json').read_text())['assets']
        models = [m for m in rows if m['name'] in game.NEW]
        self.assertCountEqual([m['name'] for m in models],game.NEW)
        for model in models:
            name = model['name']
            bed = name==game.BED
            counts,_,_,_ = export.validate(name)
            self.assertEqual(counts,[row['triangles'] for row in model['lods']])
            self.assertFalse(any(row['issues'] for row in model['lods']))
            self.assertEqual(model['lod0_triangles'],counts[0])
            self.assertEqual(counts[0],game.NEW[name])
            self.assertEqual(model['dimensions_m'],np.round(game.SIZE[name],3).tolist())
            self.assertEqual(model['families'],['flower_bed_row' if bed else 'flower_small'])
            slots = ['MI_Veg_GroundCover']
            if bed:
                slots.append('MI_Terrain_TransitionDirt_Tilled')
            self.assertEqual(model['materials'],slots)
            data = (ROOT/f'Content/Dink/Photoreal/Vegetation/{name}.uasset').read_bytes()
            for slot in slots:
                self.assertIn(('/Game/Dink/Photoreal/Vegetation/'+slot+'\0').encode(),data)

    def test_transparent_petals_rejected(self):
        path = export.EXPORT/f'{game.MIXED}_LOD1.fbx'
        xyz,faces = export.read_mesh(path)
        uv,wind = export.channels(path)
        with Image.open(export.EXPORT/'Textures/T_Veg_GroundCover_BC.png') as im:
            alpha = np.asarray(im.getchannel('A'))[::-1]
        uv[uv[:,:,1].max(1)<.5] = [.502,.499]
        with self.assertRaisesRegex(ValueError,'opaque ray'):
            export.check_blooms(game.MIXED,xyz[faces],uv,wind,alpha)

    def test_moving_soil_rejected(self):
        path = export.EXPORT/f'{game.BED}_LOD2.fbx'
        xyz,faces = export.read_mesh(path)
        _,wind = export.channels(path)
        soil = (wind==0).all(axis=(1,2))
        wind[soil,:,2] = .1
        with self.assertRaisesRegex(ValueError,'moving soil'):
            export.check_bed(xyz[faces],wind,soil)

    def test_family_bindings(self):
        rows = json.loads((ROOT/'Content/Dink/Data/Art/families.json').read_text())['families']
        for key,names in [('flower_small',[game.DAISIES,game.MIXED]),('flower_bed_row',[game.BED])]:
            row, = [r for r in rows if r['family']==key]
            self.assertEqual([i.split('.')[-1] for i in [row['mesh']]+row.get('variants',[])],names)
            self.assertEqual(row['fit'],'none')
            self.assertEqual(row['yaw_from_sprite'],key=='flower_bed_row')
            offsets = {}
            if key=='flower_small':
                offsets = game.BANKS | {k:[0,0,v] for k,v in game.OFFSETS.items()}
            self.assertEqual(row.get('offset_cm',{}),offsets)

    def test_shot_list(self):
        self.assertEqual(len(game.views()),64)
        self.assertEqual(sum(p['frame']==1 for ps in game.survey().values() for p in ps),7)
