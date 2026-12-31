"""Joppa's visual standards and the paired editor / packaged gate audit."""
import csv
import json
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts/PhotorealQA'))
from check_joppa import validate_standard, validate_walls  # noqa: E402

KIT = ROOT/'SourceAssets/Art/PhotorealPass/Standards'
NATIVE = ROOT/'Content/Dink/Photoreal/Structures'


class Standards(unittest.TestCase):
    def test_standard_exposure_and_pattern(self):
        field, gold = (96, 8, 12), (170, 124, 50)
        panel = np.full((40, 60, 3), field, dtype=float)
        panel[10:30] = gold
        for light in (.65, 1., 1.25):
            validate_standard(panel * light)
        for bad in (panel * .15, np.full_like(panel, field), np.full_like(panel, gold),
                    np.roll(panel, 20, axis=0), panel[:, :, ::-1]):
            with self.assertRaises(ValueError):
                validate_standard(bad)

    def test_fit_and_materials(self):
        kit = json.loads((KIT/'manifest.json').read_text())
        self.assertEqual({row['name'] for row in kit['modules']}, {'SM_Standard_Dragon_L', 'SM_Standard_Dragon_R'})
        for row in kit['modules']:
            self.assertEqual((row['collision_hulls'], row['open_edges']), (0, 0))
            self.assertTrue(6000 >= row['lod0_triangles'] > row['lod1_triangles'] > row['lod2_triangles'] > 0)
            self.assertEqual(row['families'], ['dungeon_wall_stone', 'dungeon_wall_stone_arch'])
            self.assertEqual(row['materials'], ['MI_Linen_Madder', 'MI_ShopSign_Oak'])
            self.assertTrue((KIT/row['fbx']).is_file())
            self.assertTrue((KIT/row['source_blend']).is_file())
            for name in [row['name'], *row['materials']]:
                self.assertTrue((NATIVE/(name+'.uasset')).is_file(), name)
        files = kit['integration']['materials']['MI_Linen_Madder']['files']
        self.assertEqual(set(files), {'BC','N','ORM','H','Macro'})
        for role, path in files.items():
            self.assertEqual(path, '/Game/Dink/Photoreal/Props/Textures/T_Terrain_Linen_'+role)

    def test_only_the_four_gate_hangings(self):
        screens = json.loads((ROOT/'Content/Dink/Data/Art/structure_sets.json').read_text())['screens']
        found = []
        for n, row in screens.items():
            for house in row['houses']:
                for m in house['modules']:
                    if 'SM_Standard_Dragon_' not in m['mesh']:
                        continue
                    self.assertEqual((n, house['kind']), ('451', 'seawall'))
                    self.assertNotIn('player_hulls_cm', m)
                    self.assertEqual(m['scale'], [1,1,1])
                    found.append((*m['px'], m['yaw'], m['mesh'][-1]))
        self.assertCountEqual(found, [(211,234.,0,'R'), (289,234.,0,'L'),
                                      (211,316.,180,'L'), (289,316.,180,'R')])


    def test_town_side_channels(self):
        kit = json.loads((KIT.parent/'Drainage/manifest.json').read_text())
        names = {row['name'] for row in kit['modules']}
        self.assertEqual(names, {'SM_Drainage_Channel_A','SM_Drainage_Channel_B','SM_Drainage_Grate'})
        for row in kit['modules']:
            self.assertEqual(row['families'], ['dungeon_wall_stone', 'dungeon_wall_stone_side'])
            self.assertEqual((row['collision_hulls'], row['open_edges']), (0,0))
            self.assertLess(row['dimensions_m'][2], .27)
            self.assertTrue(6000 >= row['lod0_triangles'] > row['lod1_triangles'] > row['lod2_triangles'] > 0)
            self.assertTrue((NATIVE/(row['name']+'.uasset')).is_file())
        rows = json.loads((ROOT/'Content/Dink/Data/Art/structure_sets.json').read_text())['screens']
        count = grates = 0
        seen = set()
        for screen, row in rows.items():
            for house in row['houses']:
                piers = [m['px'][0] for m in house['modules'] if m['mesh'].endswith('Wall_Dungeon_Half')]
                for m in house['modules']:
                    name = m['mesh'].split('/')[-1]
                    if name not in names:
                        continue
                    self.assertEqual(house['kind'], 'seawall')
                    self.assertNotIn('player_hulls_cm', m)
                    count += 1
                    seen.add(int(screen))
                    x = m['px'][0] + m['offset_cm'][0]/11.5
                    length = 400*m['scale'][0]/11.5
                    if screen == '451':
                        self.assertEqual(m['yaw'], 0)
                        self.assertTrue(x + length < 230 or x > 270)
                    if name.endswith('_Grate'):
                        grates += 1
                        if m['yaw'] == 180:
                            for pier in piers:
                                self.assertGreater(abs(pier-(x-length/2))*11.5, 90)
        self.assertEqual(seen, {385,386,387,388,417,420,449,450,451,452})
        self.assertEqual((count, grates), (156,31))


class GateProof(unittest.TestCase):
    """A cooked arch box is insufficient evidence in either direction."""
    def write_audit(self, directory, cooked, *, moved=False, depth=0, mask='26800F'):
        fields = ('screen mesh centre_x centre_y ground_z size_x_cm size_y_cm height_cm '
                  'cell_cm depth_cm deepest_px_x deepest_px_y bounds_only').split()
        for batch, start in [('north_wall',385), ('centre',417), ('south',449)]:
            folder = directory/batch
            folder.mkdir(parents=True, exist_ok=True)
            with (folder/'walk_mask.csv').open('w') as f:
                f.write('screen,step,mask\n')
                for n in range(start, start+4):
                    f.write(f'{n},3,{mask}\n')
            with (folder/'walk_audit.csv').open('w') as f:
                audit = csv.writer(f)
                audit.writerow(fields)
                for i in range(4 if start == 449 else 2):
                    arch = start == 449 and i >= 2
                    mesh = '/Game/Dink/Photoreal/WallKits/SM_Wall_Dungeon_'+('Arch' if arch else 'Curve')
                    audit.writerow([451 if arch else start, mesh, i*300+int(moved), 0, 0, 250, 84, 290,
                                    5, 40 if cooked else depth, 0, 0, int(cooked)])

    def test_matching_triangle_evidence(self):
        with tempfile.TemporaryDirectory() as d:
            game, editor = Path(d)/'game', Path(d)/'editor'
            self.write_audit(game, True)
            self.write_audit(editor, False)
            self.assertEqual(validate_walls(game, editor), 8)
            self.assertEqual(validate_walls(editor, None), 8)
            with self.assertRaisesRegex(ValueError, 'editor-reference'):
                validate_walls(game, None)
            with self.assertRaisesRegex(ValueError, 'triangle measurements'):
                validate_walls(game, game)
            for change, message in [({'depth':20}, 'Walk into'), ({'moved':True}, 'transforms'),
                                    ({'mask':'26799F1B'}, 'Walk mask changed')]:
                with self.subTest(change=change), self.assertRaisesRegex(ValueError, message):
                    self.write_audit(editor, False, **change)
                    validate_walls(game, editor)
