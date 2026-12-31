"""Check the six stump exports at and above the ground plane."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_bramble_exports import inside, project, read_mesh, shells

ROOT = Path(__file__).resolve().parents[2]/'SourceAssets/Art/PhotorealPass/Vegetation/Export'
BOUNDS = {
    '01': ((-1.0571425, -1.254311, -.52), (1.241733, 1.363557, .5665534)),
    '02': ((-.700953, -.810700, -.52), (.667461, .855082, .4088397)),
}


def above_ground(triangles):
    """Clip intersecting triangles to z=0. Buried tips must not inflate coverage."""
    keep = triangles[:,:,2] >= 0
    visible = triangles[keep.all(axis=1)].tolist()
    for face in triangles[keep.any(axis=1) & ~keep.all(axis=1)]:
        polygon = []
        for j, end in enumerate(face):
            start = face[j-1]
            if (start[2]<0) != (end[2]<0):
                polygon.append(start - start[2]*(end-start)/(end[2]-start[2]))
            if end[2]>=0:
                polygon.append(end)
        for j in range(1,len(polygon)-1):
            visible.append([polygon[0],polygon[j],polygon[j+1]])
    points = np.asarray(visible).reshape(-1,3)
    return points, np.arange(len(points)).reshape(-1,3)


def check_solids(mesh, variant):
    xyz, faces = mesh
    if not np.allclose([xyz.min(0),xyz.max(0)],BOUNDS[variant],atol=1e-5):
        raise ValueError('Changed stump pivot or envelope')
    tri = xyz[faces]
    area = np.cross(tri[:,1]-tri[:,0], tri[:,2]-tri[:,0])
    if np.min(np.linalg.norm(area,axis=1)) < 1e-9:
        raise ValueError('Degenerate face')
    # The main cut and bark share vertices. A root follows the trunk, a
    # fork follows the corresponding root and the shelves come last.
    roots, shelves = (6,3) if variant=='01' else (5,2)
    groups = list(shells(faces))
    if len(groups)!=1+roots+3+shelves:
        raise ValueError('Missing root, fork or fungus, or the cut is detached')
    solids = [tri[np.isin(faces[:,0],group)] for group in groups]
    for section in solids:
        if np.sum(np.cross(section[:,1],section[:,2])*section[:,0]) <= 0:
            raise ValueError('Inverted shell')
    current = 1
    for i in range(roots):
        for j in range(2 if i%2==0 else 1):
            parent = solids[current-1 if j else 0]
            points = xyz[groups[current]]
            if not (points[:,2].min()<-.49 and points[:,2].max()>.01):
                raise ValueError('Root should pass into the ground')
            # The centre of the fan at the end is the last vertex of each
            # strand. Every triangle touching it belongs to the buried tip.
            tip = xyz[faces[np.any(faces==groups[current][-1],axis=1)]].reshape(-1,3)
            center = np.mean(BOUNDS[variant],axis=0)[:2]
            reach = np.linalg.norm(tip[:,:2]-center,axis=1).max()
            if tip[:,2].max()>-.47 or reach > (1.35 if variant=='01' else .88):
                raise ValueError('Root tip outside the surveyed soil envelope')
            if not any(inside(p,parent) for p in points):
                raise ValueError(f'Detached root {i}, fork {j}')
            current += 1
    for group in groups[current:]:
        if not any(inside(p,solids[0]) for p in xyz[group]):
            raise ValueError('Floating shelf fungus')
    return above_ground(tri)


def coverage(meshes):
    ratios, delta = [], []
    for angle in range(8):
        for elevation in (10,35,72):
            near, mid, far = [project(m, angle*np.pi/4, np.deg2rad(elevation)) for m in meshes]
            for mask in (mid,far):
                ratios.append(mask.sum()/near.sum())
                delta.append(np.abs(mask-near).sum()/near.sum())
    return min(ratios), max(ratios), max(delta)


def validate(variant, folder=ROOT):
    models = [read_mesh(folder/f'SM_Veg_Stump_{variant}_LOD{level}.fbx') for level in range(3)]
    counts = [len(faces) for _,faces in models]
    if not 6000 >= counts[0] > counts[1] > counts[2]:
        raise ValueError(f'Stump triangle budgets {counts}')
    lo,hi,error = coverage([check_solids(m,variant) for m in models])
    if lo < .94 or hi > 1.06 or error > .1:
        raise ValueError(f'Stump coverage {(lo,hi,error)}')
    return counts,lo,hi,error


if __name__ == '__main__':
    for variant in BOUNDS:
        counts,lo,hi,error = validate(variant)
        print(f'{variant}  {counts} triangles, visible area {lo:.2%} to {hi:.2%}, worst local difference {error:.2%}')
