"""Regression checks on the meadow export and its rendered coverage test."""

import importlib.util
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory

import numpy as np
from PIL import Image

SCRIPTS = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location('check_meadow', SCRIPTS / 'PhotorealQA/check_meadow.py')
meadow = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(meadow)


class Meadow(unittest.TestCase):
    def test_export(self):
        rows = json.loads((meadow.VEGETATION / 'manifest.json').read_text())['assets']
        patches = {a['name']: a for a in rows if a['source_blend'] == 'Blend/VEG_meadow.blend'}
        self.assertEqual(len(patches), 6)
        for name, item in patches.items():
            with self.subTest(name=name):
                self.assertEqual(item['materials'], ['MI_Veg_MeadowGrass'])
                self.assertEqual(item['two_sided'], item['materials'])
                self.assertEqual({t['role'] for t in item['textures']}, {'BC', 'N', 'ORM', 'SSS'})
                self.assertEqual(
                    [lod['triangles'] for lod in item['lods']], [36 if '_Short_' in name else 68, 16, 8]
                )
                for i, lod in enumerate(item['lods']):
                    self.assertEqual(lod['lod'], i)
                    self.assertFalse(lod['issues'])
                    self.assertEqual(lod['fbx'], f'Export/{name}_LOD{i}.fbx')
                    with (meadow.VEGETATION / lod['fbx']).open('rb') as f:
                        self.assertTrue(f.read(24).startswith(b'Kaydara FBX Binary'))

    def test_turf_distinguishes_dark_rows_from_fine_blades(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'house.png'
            for period, expected in [(1, True), (42, False)]:
                with self.subTest(period=period):
                    samples = (65 + 90 * (np.arange(1280) // period % 2)).astype(np.uint8)
                    Image.fromarray(np.tile(samples, (720, 1))).save(path)
                    self.assertEqual(bool(meadow.clear_turf(*meadow.turf(path))), expected)
            Image.new('L', (1280, 720), 112).save(path)
            self.assertFalse(meadow.clear_turf(*meadow.turf(path)))
