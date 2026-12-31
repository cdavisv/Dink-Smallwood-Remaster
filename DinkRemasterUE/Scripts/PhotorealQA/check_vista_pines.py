"""Check the actual exported pine, ground and cottage triangles using Blender's BVH."""
import json
import math
from pathlib import Path
import sys

from mathutils.bvhtree import BVHTree
import numpy as np

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'Scripts'))
import barrel_fbxparse as fbx

ART = PROJECT / 'SourceAssets/Art'
DATA = PROJECT / 'Content/Dink/Data'
TILES = ART / 'Stonebrook/InteriorVistaV3/Export/Game/Dink/Kits/Stonebrook/InteriorVista'
PINE = '/Game/Dink/Foliage/StonebrookFields/Refinements/SM_Pine_Stonebrook_V3'


def triangles(path):
    _, nodes = fbx.parse(path)
    for obj in next(n for n in nodes if n.name == 'Objects').find('Geometry'):
        if not obj.first('Vertices') or obj.props[1].startswith('UCX_'):
            continue
        # The three exports bake scale in metres. Convert to Unreal cm and flip Y.
        points = np.array(obj.first('Vertices').props[0]).reshape(-1, 3) * [100, -100, 100]
        indices = np.array(obj.first('PolygonVertexIndex').props[0]).reshape(-1, 3)
        if not (indices[:, 2] < 0).all() or (indices[:, :2] < 0).any():
            raise ValueError('Expected triangles in ' + path.name)
        indices[:, 2] = -1 - indices[:, 2]
        yield points[indices.ravel()]


def place(vertices, row, origin):
    pitch, yaw, roll = row['rotation_deg']
    if pitch or roll:
        raise ValueError('Expected upright placement ' + row['name'])
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    return (vertices * row['scale']) @ [[c, s, 0], [-s, c, 0], [0, 0, 1]] + (row['world_cm'] - origin)


def bvh(vertices):
    indices = np.arange(len(vertices)).reshape(-1, 3)
    return BVHTree.FromPolygons(vertices.tolist(), indices.tolist(), all_triangles=True)


def check(path):
    data = json.loads(path.read_text())
    rows = data['elements']
    pines = [r for r in rows if r['mesh'].split('.')[0] == PINE]
    houses = [r for r in rows if r['mesh'].endswith('.SM_Cottage_Stonebrook_PR')]
    trees = pines + [r for r in rows if r['mesh'].endswith('.SM_Oak_Stonebrook_01')]
    if len(pines) != 26 or len(houses) != 2 or len(trees) != 31:
        raise ValueError('Expected 26 pines, 5 oaks and two neighbours')
    choices = json.loads((DATA / 'Environment/environment.json').read_text())['mesh_swaps'][PINE]
    variants = sorted({m.split('.')[-1] for m in choices})
    if variants != ['SM_Veg_Pine_Large_01', 'SM_Veg_Pine_Medium_01']:
        raise ValueError('Review the new pine variants')
    screens = json.loads((PROJECT / 'ImportData/screens.json').read_text())['screens']
    numbers = [s['screen'] for s in screens]
    if len(set(numbers)) != 644:
        raise ValueError('Expected all 644 screens in the import bundle')
    corners = 100 * np.array([list(s['corners'].values()) for s in screens])[:, :, :2]
    # Local coordinates avoid single precision loss in the BVH far from world zero.
    origin = np.append(corners[numbers.index(1)].min(0), 0)
    low, high = corners.min(1) - origin[:2], corners.max(1) - origin[:2]
    terrain = []
    for row in rows:
        if '/SM_VistaGround_' in row['mesh']:
            tile, = triangles(TILES / (row['mesh'].split('.')[-1] + '.fbx'))
            terrain.append(place(tile, row, origin))
    ground = bvh(np.vstack(terrain))
    cottage = list(triangles(ART / 'PhotorealPass/Structures/Stonebrook/SM_Cottage_Stonebrook_PR.fbx'))
    if len(cottage) != 3:
        raise ValueError('Check all three cottage LODs')
    buildings = [bvh(place(t, row, origin)) for row in houses for t in cottage]
    failures = set()
    spacing = min(math.dist(p['world_cm'][:2], other['world_cm'][:2])
                  for p in pines for other in trees if p is not other)
    if spacing < 350:
        failures.add(f'Tree origins only {spacing:.1f} cm apart')
    cover = math.inf
    for name in variants:
        for lod in range(3):
            model, = triangles(ART / f'PhotorealPass/Vegetation/Export/{name}_LOD{lod}.fbx')
            # Bottom rings of the buttress roots must stay buried on the downhill side too.
            feet = np.unique(model[model[:, 2] < -17.99], axis=0)
            if len(feet) < 3:
                raise ValueError(f'No buried base ring on {name} LOD{lod}')
            for row in pines:
                label = row['name']
                xyz = place(model, row, origin)
                # Even the full crown bounds must stay outside playable screen footprints.
                hits = ((xyz[:, :2].max(0) >= low) & (xyz[:, :2].min(0) <= high)).all(axis=1)
                for index in np.flatnonzero(hits):
                    failures.add(f'{label} reaches screen {numbers[index]}')
                crown = bvh(xyz)
                if any(crown.overlap(house) for house in buildings):
                    failures.add(label + ' intersects the cottage')
                for x, y, z in place(feet, row, origin):
                    point = ground.ray_cast((x, y, 1000), (0, 0, -1))[0]
                    if point is None or point.z - z < 1:
                        failures.add(label + ' has exposed roots')
                    if point is not None:
                        cover = min(cover, point.z - z)
    if failures:
        raise ValueError('\n'.join(sorted(failures)))
    print(f'VISTA PINES OK: 26 trees, both variants, 3 LODs, {spacing:.1f} cm minimum spacing, '
          f'{cover:.1f} cm minimum base cover')


if __name__ == '__main__':
    check(Path(sys.argv[sys.argv.index('--') + 1]) if '--' in sys.argv
          else DATA / 'Art/stonebrook_vista_v4.json')
