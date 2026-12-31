"""Validate the geometry of sequence 91 at every authored detail level."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_bramble_exports import inside, project, read_mesh, shells

ROOT = Path(__file__).resolve().parents[2]/'SourceAssets/Art/PhotorealPass/Vegetation/Export'
LOG = 'SM_Veg_FallenLog_01'
BRANCH = 'SM_Veg_FallenBranch_Forked_01'
TWIG = 'SM_Veg_TwigCluster_01'
BOUNDS = {
    LOG: (1.55491602, .41339156, .57935524),
    BRANCH: (1.07445121, .41731569, .19121744),
    TWIG: (.41980478, .34342194, .21720402),
}
# In export order, each section starts in the indicated parent, or on soil.
PARENTS = {
    LOG: (None,0,0,0,3),
    BRANCH: (None,0,0,0,1,1,2,0,0),
    TWIG: (None,0,0,None,3,None,5,None,7,None),
}


def check_solids(mesh, model):
    xyz, faces = mesh
    high = np.array(BOUNDS[model])
    if not np.allclose([xyz.min(0),xyz.max(0)],[high*[-1,-1,0],high],atol=1e-5):
        raise ValueError('Changed pivot or envelope')
    tri = xyz[faces]
    normal = np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    if np.min(np.linalg.norm(normal,axis=1))<1e-9:
        raise ValueError('Degenerate face')
    groups = list(shells(faces))
    if len(groups)!=len(PARENTS[model]):
        raise ValueError('Missing or detached section')
    sections = []
    for i,(group,parent) in enumerate(zip(groups,PARENTS[model])):
        section = tri[np.isin(faces[:,0],group)]
        if np.sum(np.cross(section[:,1],section[:,2])*section[:,0])<=0:
            raise ValueError('Inverted section')
        points = xyz[group]
        if parent is None:
            if points[:,2].min()>.003:
                raise ValueError(f'Stick {i} above placement plane')
        elif not any(inside(p,sections[parent]) for p in points[:18]):
            raise ValueError(f'Detached offshoot {i}')
        sections.append(section)
    if model==LOG:
        # Inside the void at the mouth, then in the solid core past the pocket.
        if inside([-1.4,-.05,.18],sections[0]) or not inside([-.85,-.05,.18],sections[0]):
            raise ValueError('Lost the hollow or its back wall')


def validate(model):
    meshes = [read_mesh(ROOT/f'{model}_LOD{i}.fbx') for i in range(3)]
    for mesh in meshes:
        check_solids(mesh, model)
    counts = [len(f) for _,f in meshes]
    if not 6000>=counts[0]>counts[1]>counts[2]:
        raise ValueError('Check triangle budgets')
    ratios, shifts = [], []
    for yaw in np.arange(8)*np.pi/4:
        for tilt in np.deg2rad((10,35,72)):
            near, mid, far = [project(mesh,yaw,tilt) for mesh in meshes]
            for mask in (mid,far):
                ratios.append(mask.sum()/near.sum())
                shifts.append(abs(mask-near).sum()/(mask+near).sum())
    if max(abs(np.array(ratios)-1))>{LOG:.04,BRANCH:.07,TWIG:.10}[model] or max(shifts)>.075:
        raise ValueError('Silhouette changes at distance')
    return counts, min(ratios), max(ratios), max(shifts)


if __name__ == '__main__':
    for name in BOUNDS:
        counts, low, high, shift = validate(name)
        print(name,counts,f'coverage {low:.3f} to {high:.3f}, worst change {shift:.3f}')
