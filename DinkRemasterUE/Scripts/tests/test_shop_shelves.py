"""Check shelf selection, query hulls and runtime dimensions at the FBX boundary."""

import json
import struct
import sys
import unittest
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'Scripts'))
import barrel_fbxparse as fbx

SOURCE = PROJECT / 'SourceAssets/Art/ShopShelves'
FAMILIES = json.loads((PROJECT / 'Content/Dink/Data/Art/families.json').read_text())['families']
SPEC = json.loads((SOURCE / 'art_manifest.json').read_text())


class ShopShelves(unittest.TestCase):
    def test_frame_selection(self):
        expected = {
            (64, 1): 'Apothecary',
            (459, 1): 'Display',
            (459, 2): 'Aisle',
            (459, 3): 'Aisle',
            (459, 4): 'Open',
        }
        for (seq, frame), kind in expected.items():
            (row,) = [r for r in FAMILIES if r['family'].startswith(f'{seq} ') and r.get('frame') == frame]
            name = f'SM_Shelf_{kind}_01'
            a = SPEC['assets'][name]
            self.assertEqual(row['mesh'], a['content_path'] + '.' + name)
            self.assertIn(frame, a['frames'])
            self.assertIn(row['family'], a['families'])
            self.assertTrue(row['yaw_from_sprite'])
            self.assertTrue(row['class_blocker'])
            self.assertEqual(row.get('yaw_offset', 0), {2: -42, 3: 42}.get(frame, 0))
            self.assertEqual(row['fit'], 'none')
            self.assertEqual(row.get('scripted', False), seq == 64)
            self.assertTrue((PROJECT / 'Content' / a['content_path'][6:]).with_suffix('.uasset').is_file())

    def test_original_blockers(self):
        for key in ('shelf_bottles', 'shelf_empty'):
            (row,) = [r for r in FAMILIES if r['family'] == key]
            self.assertEqual(row['mesh'].split('.')[-1], 'SM_Shelf_Bottles_PR')
            self.assertTrue(row['yaw_from_sprite'])
            self.assertEqual(row['fit'], 'none')

    def test_joppa_stock(self):
        (row,) = [r for r in FAMILIES if r['family'].startswith('420 ') and r.get('frame') == 1 and not r.get('script_only')]
        self.assertTrue(row['placements_only'])
        self.assertEqual(set(row['offset_cm']), {'S228_P40', 'S228_P41', 'S228_P42'})
        self.assertEqual({p[2] for p in row['offset_cm'].values()}, {102})

    def test_shelf_tools(self):
        placed = {
            p['id']: p for p in json.loads((PROJECT / 'ImportData/placements.json').read_text())['placements']
        }
        stock = {}
        for row in FAMILIES:
            if not row['family'].startswith('447 '):
                continue
            for origin, offset in row.get('offset_cm', {}).items():
                if not origin.startswith(('S228_', 'S229_')):
                    continue
                p = placed[origin]
                self.assertEqual((p['seq'], p['frame']), (447, row['frame']))
                self.assertFalse(p['script'])
                self.assertIn(len(offset), (3, 4))
                stock[origin] = offset[2]
        self.assertEqual(
            stock,
            {
                'S228_P25': 209,
                'S228_P26': 209,
                'S228_P27': 156,
                'S228_P28': 14.3,
                'S228_P29': 14.3,
                'S229_P14': 77.2,
            },
        )

    def test_textures(self):
        self.assertEqual(list(SPEC['materials']), ['MI_Joinery_Oak'])
        textures = SPEC['materials']['MI_Joinery_Oak']['textures']
        self.assertEqual(set(textures), {'BC', 'N', 'ORM'})
        for path in textures.values():
            with (SOURCE / path).open('rb') as f:
                self.assertEqual(struct.unpack('>II', f.read(24)[16:]), (2048, 2048))
            self.assertTrue(
                (PROJECT / 'Content/Dink/Textures/ShopShelves' / Path(path).stem)
                .with_suffix('.uasset')
                .is_file()
            )

    def test_models(self):
        self.assertEqual(len(SPEC['assets']), 4)
        for name, a in SPEC['assets'].items():
            limit = 20001
            self.assertEqual(a['materials'], ['MI_Joinery_Oak'])
            self.assertEqual(a['collision_mode'], 'simple')
            self.assertEqual(len(a['lod_fbx']), 3)
            for lod, file in enumerate(a['lod_fbx']):
                key = f'{name}_LOD{lod}'
                info = fbx.inspect(SOURCE / file)
                self.assertEqual(info['unit_scale_factor'], 100)
                self.assertEqual(set(info['models']), {key} if lod else {key, 'UCX_' + key + '_00'})
                model = info['models'][key]
                self.assertAlmostEqual(model['min'][2], 0, delta=0.0001)
                self.assertLess(model['max'][2], 2.64)
                self.assertTrue(0 < model['tris'] < limit)
                self.assertEqual(model['tris'], a['triangles_per_lod'][key])
                limit = model['tris']
