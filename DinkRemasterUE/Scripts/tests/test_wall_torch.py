"""Check the iron foot against the actual triangles of the nine exported wall tiles."""
import json
from math import cos, radians, sin
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

KIT = ROOT/'SourceAssets/Art/PhotorealPass/WallKits'
PROP = json.loads((ROOT/'Content/Dink/Data/Environment/environment.json').read_text())['indoor']['props']['wall_torch']


def triangles(name, lod):
    _, nodes = fbx.parse(str(KIT/(name+'.fbx')))
    objects = next(n for n in nodes if n.name == 'Objects')
    mesh, = (g for g in objects.find("Geometry") if g.props[1].startswith(f"{name}_LOD{lod}."))
    xyz = np.asarray(mesh.first('Vertices').props[0]).reshape(-1, 3) * [100, -100, 100]
    ids = np.asarray(mesh.first('PolygonVertexIndex').props[0])
    return xyz[np.where(ids < 0, ~ids, ids)].reshape(-1, 3, 3)


def depths(faces, x, y, yaw, height, lateral=(-3.5, 0, 3.5), levels=(5, 15, 27)):
    # Project onto the plate and interpolate signed depth along its outward normal.
    axis = np.array([cos(radians(yaw)), sin(radians(yaw))])
    xy = faces[:, :, :2] - [x, y]
    u = xy @ [-axis[1], axis[0]]
    z = faces[:, :, 2] - height
    du = u[:, 1:] - u[:, :1]
    dz = z[:, 1:] - z[:, :1]
    det = du[:, 0]*dz[:, 1] - du[:, 1]*dz[:, 0]
    det[abs(det) < 1e-8] = np.nan
    for across in lateral:
        for up in levels:
            a = ((across-u[:, 0])*dz[:, 1] - (up-z[:, 0])*du[:, 1])/det
            b = ((up-z[:, 0])*du[:, 0] - (across-u[:, 0])*dz[:, 0])/det
            weights = np.stack([1-a-b, a, b], axis=1)
            hits = (weights >= -1e-6).all(axis=1)
            yield ((xy[hits] @ axis)*weights[hits]).sum(axis=1).max()


class WallTorch(unittest.TestCase):
    def test_coverage(self):
        shapes = ['Half'] + ['Straight_'+i for i in 'ABCD'] + ['Curve_'+i for i in ('NE', 'NW', 'SE', 'SW')]
        self.assertEqual(set(PROP['wall_seats']), {'SM_Wall_Dungeon_'+shape for shape in shapes})

    def test_iron_meets_stone(self):
        for name, seats in PROP['wall_seats'].items():
            self.assertEqual(len(seats), 1 if 'Curve' in name else 2)
            if len(seats) == 2:
                self.assertEqual({seat[2] for seat in seats}, {-90, 90})
            for lod in (0, 1):
                faces = triangles(name, lod)
                for seat in seats:
                    with self.subTest(name=name, lod=lod, seat=seat):
                        offsets = list(depths(faces, *seat, PROP['mount_cm']))
                        # The forged plate is 8 mm thick. Keep the face exposed and
                        # allow for shallow joint relief across its 9 cm width.
                        self.assertLess(max(offsets), 0.45)
                        self.assertGreater(min(offsets), -0.45)
                        self.assertGreater(max(offsets), -0.08)

    def test_shield_clearance(self):
        for name, seats in PROP['wall_seats'].items():
            for lod in (0, 1):
                faces = triangles(name, lod)
                for seat in seats:
                    with self.subTest(name=name, lod=lod, seat=seat):
                        # The shield back is 12.2 mm forward of the mount. Rivet shafts
                        # extend 8.5 mm behind it and must bite into the masonry.
                        z = PROP['mount_cm']
                        highs = list(depths(faces, *seat, z, (-6, -3, 0, 3, 6), range(40, 96, 5)))
                        self.assertLess(max(highs), 1.22)
                        for x, up in ((4.55, 45.7), (4.0, 77.5)):
                            pins = list(depths(faces, *seat, z, (-x,x), (up,)))
                            self.assertGreater(min(pins), -.85)

    def test_torch_lods(self):
        source = ROOT/'SourceAssets/Art/PhotorealPass/Props/TorchIron'
        spec = json.loads((source/'art_manifest.json').read_text())
        row = spec['assets']['SM_Torch_Wall_Iron']
        self.assertEqual(PROP['mesh'].split('.')[0], row['content_path'])
        self.assertEqual(row['materials'], ['MI_Prop_Torch_Wall_01', 'MI_S440_WornIron'])
        self.assertEqual(len(row['lod_fbx']), 3)
        for f, count in zip(row['lod_fbx'], row['triangles_per_lod'], strict=True):
            _, nodes = fbx.parse(str(source/f))
            objects = next(n for n in nodes if n.name == 'Objects')
            mesh, = objects.find('Geometry')
            self.assertEqual(len(mesh.first('PolygonVertexIndex').props[0]), count*3)
            xyz = np.asarray(mesh.first('Vertices').props[0]).reshape(-1,3)*[100,-100,100]
            screen = xyz[(xyz[:,2] > 38) & (xyz[:,1] < 9)]
            self.assertAlmostEqual(screen[:,2].max(), 95.1, places=3)
            self.assertAlmostEqual(screen[:,1].min(), -.85, places=3)
            self.assertAlmostEqual(screen[screen[:,1] > 0,1].min(), 1.22, places=3)
            wick = np.array(PROP['socket_cm'])
            head = xyz[xyz[:,1] > 20]
            tip = head[head[:,2].argmax()]
            self.assertLess(np.linalg.norm(tip-wick), PROP['flame_cm'][1] * .08)
