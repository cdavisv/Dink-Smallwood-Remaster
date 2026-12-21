"""The scattered field stone shares its 1K bake and the original collision hull across all uses."""
import json
from pathlib import Path
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT/'SourceAssets/Art/PhotorealPass/Structures'
NAME = 'SM_Boulder_Field_A_PR'


def read(path):
    return json.loads(path.read_text())


class FieldStone(unittest.TestCase):
    def test_surface_sets(self):
        stonebrook = KIT/'Stonebrook'
        whole = read(KIT/'manifest.json')
        local = read(stonebrook/'manifest.json')
        rows = read(stonebrook/'modules_boulders.json')
        material = local['integration']['materials']['MI_Boulder_Field_A_PR']
        self.assertEqual(material, whole['integration']['materials']['MI_Boulder_Field_A_PR'])
        self.assertTrue(material['baked'])
        self.assertEqual(material['texture_px'], 1024)
        self.assertEqual(set(material['files']), {'BC','N','ORM'})
        for modules in (local['modules'], whole['kits']['Stonebrook']['modules'], rows):
            row, = [m for m in modules if m['name']==NAME]
            self.assertEqual(row['texture_px'], 1024)
            self.assertEqual(row['collision_hulls'], 1)
            self.assertEqual([row[f'lod{i}_triangles'] for i in range(3)], [5600,2520,1120])
            for key,path in material['files'].items():
                self.assertEqual(stonebrook/row['textures'][key], ROOT.parent/path)
        for key,path in material['files'].items():
            with Image.open(ROOT.parent/path) as tex:
                self.assertEqual(tex.size, (1024,1024))
                rgb = np.asarray(tex.convert('RGB'))
            self.assertGreater(rgb.std(), 10, key)
            if key == 'ORM':
                # Ignore empty UV space and check that the AO pass saw no other LOD.
                self.assertGreater(np.mean(rgb[:,:,0][rgb[:,:,1]>0]>64), .95)
                self.assertFalse(rgb[:,:,2].any())

    def test_field_stone_is_still_an_installed_variant(self):
        data = ROOT/'Content/Dink/Data/Art'
        family, = [r for r in read(data/'families.json')['families'] if r['family']=='boulder_large']
        self.assertIn('/Game/Dink/Photoreal/Structures/'+NAME+'.'+NAME, family['variants'])
        self.assertIn('s3-rock',family['scripted_scripts'])
