"""Guard the cottage swap, active asset selection, clear threshold and exported LODs."""

import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
import barrel_fbxparse as fbx
import art_standard_check as standard

RUINS = ROOT / 'SourceAssets/Art/StonebrookRuins'
HOUSE = ROOT / 'SourceAssets/Art/PhotorealPass/Structures/Stonebrook'
DATA = ROOT / 'Content/Dink'
ASSETS = json.loads((RUINS / 'ruins_manifest.json').read_text())['assets']
SWAPS = json.loads((DATA / 'Data/Environment/environment.json').read_text())['state_swaps']
BURNT, = [s for s in SWAPS if (s['screen'], s['vision']) == (439, 2)]
PIECES = BURNT['details']


class CottageRuins(unittest.TestCase):
    def test_only_after_fire(self):
        self.assertTrue(BURNT['to'].endswith('.SM_Cottage_Stonebrook_PR_Burnt'))
        for swap in SWAPS:
            if swap is not BURNT:
                self.assertFalse(any('/StonebrookRuins/' in d['mesh'] for d in swap.get('details', [])))
        self.assertEqual(len(PIECES), 16)
        self.assertEqual(sum('Fallen' in d['mesh'] for d in PIECES), 1)
        self.assertEqual(sum('AshPile' in d['mesh'] for d in PIECES), 6)
        self.assertEqual(sum('Scorch_Ground' in d['mesh'] for d in PIECES), 9)

    def test_swap_deliveries(self):
        delivered = standard.load_deliveries()[0]
        for path in [BURNT['to'], *(d['mesh'] for d in PIECES)]:
            self.assertIn('environment.json', delivered[path.split('.')[0]])
        for piece in PIECES:
            self.assertIn('cottage_thatched_long', ASSETS[piece['mesh'].split('.')[-1]]['families'])

    def test_entrance(self):
        for d in PIECES:
            x, y, z = d['offset_cm']
            scale = d['scale']
            self.assertGreater(scale, 0)
            if 'Scorch_Ground' in d['mesh']:
                self.assertTrue(0 < z < 3.1)
                continue
            # Door and piles are bottom centred. Reserve the 1.5 m opening
            # plus 50 cm on both sides all the way down the front path.
            a = math.radians(d['yaw_deg'])
            w, h, _ = ASSETS[d['mesh'].split('.')[-1]]['dimensions_m']
            half_width = 50 * scale * (w * abs(math.cos(a)) + h * abs(math.sin(a)))
            if y > 400:
                self.assertGreater(abs(x - 530) - half_width, 125)
            self.assertLessEqual(abs(z), 1)

    def test_debris_library(self):
        names = {p['mesh'].split('.')[-1] for p in PIECES}
        self.assertEqual(len(names), 7)
        materials = set()
        for name in names:
            self.assertTrue((DATA / 'Kits/StonebrookRuins' / (name+'.uasset')).is_file())
            spec = ASSETS[name]
            materials.update(spec['materials'])
            self.assertEqual(len(spec['lod_fbx']), 3)
            last = math.inf
            for level, rel in enumerate(spec['lod_fbx']):
                parts = fbx.inspect(RUINS / rel)
                self.assertEqual(parts['unit_scale_factor'], 100)
                obj = parts['models'][f'{name}_LOD{level}']
                self.assertTrue(0 < obj['tris'] < last)
                last = obj['tris']
        self.assertEqual(materials, {'MI_Ruin_Timber', 'MI_Ruin_Thatch', 'MI_Ruin_AshEmber', 'MI_Ruin_ScorchGround'})
        for mat in materials:
            self.assertTrue((DATA / 'Materials/StonebrookRuins' / (mat+'.uasset')).is_file())
            for suffix in ('BC', 'N', 'ORM'):
                tex = f'T_{mat[3:]}_{suffix}.uasset'
                self.assertTrue((DATA / 'Textures/StonebrookRuins' / tex).is_file(), tex)

    def test_cottage_export(self):
        model, = json.loads((HOUSE / 'modules_burnt.json').read_text())
        manifest = json.loads((HOUSE / 'manifest.json').read_text())
        row, = [m for m in manifest['modules'] if m['name'] == model['name']]
        self.assertEqual(model, {key: row[key] for key in model})
        self.assertNotIn('MI_Town_DoorPlanks', row['materials'])
        self.assertEqual(row['open_edges'], 0)
        parts = fbx.inspect(HOUSE / row['fbx'])['models']
        self.assertEqual(sum(name.startswith('UCX_') for name in parts), 4)
        for level in range(3):
            part = parts[f"{row['name']}_LOD{level}"]
            self.assertEqual(part['tris'], row[f'lod{level}_triangles'])
