"""Check tiling, channel conventions and delivered granite material files."""
from pathlib import Path
import json
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT/'SourceAssets/Art/PhotorealPass'


class GraniteScree(unittest.TestCase):
    def test_texture_set(self):
        terrain = SOURCE/'Terrain'
        cat = json.loads((SOURCE/'Environment/terrain_layers.json').read_text())
        layer = cat['classes']['rock_mass']
        self.assertEqual(layer,'GraniteScree')
        self.assertEqual(cat['layers'][layer]['set'],layer)
        entry, = [r for r in json.loads((terrain/'manifest.json').read_text())['sets'] if r['name']==layer]
        self.assertEqual(entry,json.loads((terrain/layer/'set.json').read_text()))
        self.assertEqual(set(entry['files']),{'BC','N','H','ORM','Macro'})
        for name,file in entry['files'].items():
            asset = ROOT/'Content/Dink/Textures/Environment'/f'T_Env_{layer}_{name}.uasset'
            self.assertTrue(asset.stat().st_size>1024)
            with Image.open(terrain/file) as im:
                edge = 512 if name=='Macro' else 2048
                self.assertEqual(im.size,(edge,edge))
                a = np.asarray(im,dtype=np.float32)
            # Compare the wrapped edge with adjacent interior samples. A bright
            # seam in roughness can be invisible in an albedo contact sheet.
            for axis in (0,1):
                delta = np.abs(a-np.roll(a,1,axis))
                steps = delta.mean(axis=tuple(i for i in range(a.ndim) if i!=axis))
                self.assertGreater(np.median(steps),0.)
                self.assertLess(steps[0],1.4*np.median(steps),(name,axis))
            if name=='H':
                self.assertEqual((a.min(),a.max()),(0,65535))
            if name=='ORM':
                self.assertEqual(a[:,:,2].max(),0,'Ice gloss leaked into ordinary rock')
            if name=='N':
                length = np.linalg.norm(a/127.5-1.,axis=-1)
                self.assertLess(np.max(np.abs(1.-length)),.008)
