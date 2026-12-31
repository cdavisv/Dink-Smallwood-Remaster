"""Regression checks for sequence 80 frames 21 and 22."""
from pathlib import Path
import sys
import unittest

import numpy as np

QA = Path(__file__).resolve().parents[1]/'PhotorealQA'
sys.path.insert(0, str(QA))
import check_vines as vines
from check_vine_exports import validate


class VineTests(unittest.TestCase):
    def test_roster(self):
        rows = vines.records()
        self.assertEqual(len(rows), 15)
        self.assertEqual({p['screen'] for p in rows.values()}, {73, 105, 106, 137, 169, 202, 244})
        self.assertEqual({p['frame'] for p in rows.values()}, {21, 22})

    def test_family(self):
        data = vines.read(vines.ROOT/'Content/Dink/Data/Art/families.json')
        family, = [r for r in data['families'] if r.get('family') == 'hanging_vines']
        paths = [f'/Game/Dink/Photoreal/Vegetation/{n}.{n}' for n in vines.NAMES]
        self.assertEqual([family['mesh'], *family['variants']], paths)
        self.assertEqual(family['fit'], 'none')
        self.assertTrue(family['yaw_from_sprite'])
        for key, instance in [('actor_meshes', False), ('instance_meshes', True)]:
            self.assertEqual(family[key], {k: paths[i-1] for k, (i, *_) in vines.PLAN.items()
                                           if (i >= 5) == instance})
        self.assertEqual(family['offset_cm'], {k: list(v[1:]) for k, v in vines.PLAN.items()})

    def test_delivery(self):
        assets = vines.read(vines.EXPORT.parent/'manifest.json')['assets']
        rows = [a for a in assets if a['name'].startswith('SM_Veg_HangingVines_')]
        self.assertEqual([a['name'] for a in rows], list(vines.NAMES))
        for row in rows:
            name = row['name']
            self.assertEqual(row['materials'], [slot for slot, _ in vines.MATERIALS])
            self.assertEqual(row['lod0_triangles'], vines.COUNTS[name][0])
            package = vines.ROOT/'Content/Dink/Photoreal/Vegetation'/f'{name}.uasset'
            with package.open('rb') as f:
                self.assertEqual(f.read(4), bytes.fromhex('c1832a9e'))
            self.assertEqual([lod['lod'] for lod in row['lods']], [0, 1, 2])
            for i, lod in enumerate(row['lods']):
                self.assertEqual(lod['triangles'], vines.COUNTS[name][i])
                self.assertFalse(lod['issues'])
                self.assertEqual(lod['fbx'], f'Export/{name}_LOD{i}.fbx')

    def test_junctions_and_wind(self):
        for name in vines.NAMES:
            with self.subTest(mesh=name):
                validate(name)

    def test_floating_anchor_is_outside(self):
        wall = dict(mesh='SM_Wall_Dungeon_Straight_A', min=[-10, 0, 0], max=[100, 80, 300])
        self.assertLess(vines.depth('S073_P18', [wall], np.array([25, 85, 230])), 0)
        self.assertEqual(vines.depth('S073_P18', [wall], np.array([25, 65, 230])), 15)

    def test_every_runner_root_is_buried(self):
        for k, p in vines.records().items():
            if p['screen'] != 244:
                continue
            i, x, y, z, scale = vines.PLAN[k]
            xy = vines.render_key(p) + [x, y]
            theta = np.deg2rad(p['rot_deg'])
            s, c = np.sin(theta), np.cos(theta)
            points = scale*vines.anchors(vines.NAMES[i-1]) @ [[c, s, 0], [-s, c, 0], [0, 0, 1]]
            points += [*xy, vines.ridge_height(xy)+z]
            self.assertEqual(len(points), 15)
            self.assertGreater(min(vines.depth(k, [], point) for point in points), 2, k)

    def test_route(self):
        lines = (QA/'vines.txt').read_text().splitlines()
        views = [Path(line.split()[1]).stem for line in lines if line.startswith('shot ')]
        self.assertEqual(len(set(views)), 58)
        self.assertEqual(len(views), 58)
        for key in vines.PLAN:
            self.assertIn(key, views)
            self.assertIn(key+'_side', views)
        for level in range(3):
            self.assertEqual({vines.PLAN[k[:-3]][0] for k in views if k.endswith(f'_L{level}')},
                             set(range(1, 7)))
        self.assertEqual(lines.count('r.ForceLOD -1'), 6)
        self.assertEqual(lines.count('dink.World.Wind 1'), 2)
        self.assertEqual(lines[-1], 'quit')
