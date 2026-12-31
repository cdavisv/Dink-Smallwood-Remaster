"""Inspect closed stems, junctions, leaf anchors and wall orientation in the vine FBXs."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from check_bramble_exports import inside, shells
from check_herb_exports import EXPORT, channels, fbx, read_mesh
from check_shore_plants import require

NAMES = tuple(f'SM_Veg_HangingVines_{i:02}' for i in range(1,7))
COUNTS = {n:((4852,2022,858) if i<4 else (4472,1962,866)) for i,n in enumerate(NAMES)}
# Outward normals in Unreal XY, after FBX import.
FRONT = ((0,1),(0,-1),(1,0),(-1,0))


def inspect(name,level):
    path = EXPORT/f'{name}_LOD{level}.fbx'
    xyz,faces = read_mesh(path)
    uv,wind = channels(path)
    _,nodes = fbx.parse(path)
    obj = next(n for n in nodes if n.name=='Objects')
    model, = obj.find('Model')
    require(model.props[1].split('\x00')[0]==name,'Unexpected FBX object')
    geo, = obj.find('Geometry')
    layer, = geo.find('LayerElementMaterial')
    slots = np.asarray(layer.first('Materials').props[0])
    require(len(faces)==len(slots)==COUNTS[name][level] and set(slots)=={0,1},'Check material sections')
    require(np.allclose(xyz.min(0)[:2],-xyz.max(0)[:2],atol=1e-5) and abs(xyz[:,2].min())<1e-5,
            'Check vine pivot')
    tri = xyz[faces]
    cross = np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    require(np.isfinite(xyz).all() and np.linalg.norm(cross,axis=1).min()>1e-7,'Collapsed face')
    for layer in uv,wind:
        require(np.all((layer>=0)&(layer<=1)),'Invalid UV or wind channel')
    require(np.all(wind[:,:,[0,3]]==0) and np.all(wind[slots==0,:,2]==0),'Loose vine stems')
    bark = faces[slots==0]
    branches = list(shells(bark))
    variant = NAMES.index(name)
    wall = variant<4
    require(len(branches)==(13 if wall else 17),'Missing cane')
    roots = np.array([xyz[g[-1]] for g in branches])
    ends = np.array([xyz[g[-2]] for g in branches])
    # Blender writes each tube before its children. The two centre
    # vertices of the caps are the final entries in each closed shell.
    wood = []
    for group,origin in zip(branches,roots):
        if wood:
            require(any(inside(origin,t) for t in wood),'Unattached cane in '+path.name)
        wood.append(xyz[bark[np.isin(bark[:,0],group)]])
    if wall:
        into = np.dot(roots[0,:2]*[1,-1],FRONT[variant])
        require(into<-.23 and roots[0,2]>2,'Reversed wall anchor')
    else:
        require(len(roots)>=5 and roots[0,2]<.04 and np.sum(ends[:,2]<.15)>=4,'Check buried root ends')
    ids = np.unique(faces[slots==1])
    require(not np.intersect1d(ids,bark).size,'Bark and leaf share vertices')
    colors = np.zeros((len(xyz),4))
    colors[faces] = wind
    require(np.allclose(colors[faces],wind),'Split wind phase')
    n = 72 if wall else 57
    rows,cols = (5,3,2)[level],(3,2,2)[level]
    tips = xyz[ids].reshape(n,rows,cols,3)[:,[0,-1]].mean(axis=2)
    leaves = colors[ids].reshape(n,rows,cols,4)
    require(np.max(np.ptp(leaves[:,:,:,1],axis=(1,2)))<1e-6,'Split leaf wind phase')
    require(np.all(leaves[:,0,:,2]==0) and np.all(leaves[:,-1,:,2]>.5),'Check leaf weights')
    atlas = uv[slots==1]
    require(atlas.min()>.5 and np.ptp(np.floor(atlas[:,:,0]*4),axis=1).max()==0,'Mixed atlas tiles')
    for base in np.unique(tips[:,0].round(6),axis=0):
        require(any(inside(base,t) for t in wood),'Detached leaf in '+path.name)
    return np.vstack((roots,ends,tips[:,0],tips[:,1])),leaves[:,0,0,1]


def validate(name):
    near,phases = inspect(name,0)
    for level in (1,2):
        points,wind = inspect(name,level)
        gap = np.max(np.linalg.norm(near-points,axis=1))
        require(gap<.011 and np.array_equal(phases,wind),'Moved branch or changed leaf phase')
        print(name,level,'maximum anchor or tip shift (mm)',round(1000*gap,2))


if __name__=='__main__':
    for name in NAMES:
        validate(name)
