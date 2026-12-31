"""Check sequence 66 attachments, petal opacity and projected plant coverage."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
from check_herb_exports import EXPORT, channels, fbx, project, read_mesh, sample

DAISIES = 'SM_Veg_Flowers_01'
MIXED = 'SM_Veg_Flowers_02'
BED = 'SM_Veg_FlowerBed_Row_01'
SIZE = {DAISIES:(.69667798,.42729142,.32039988),
        MIXED:(.49767334,.52779222,.44300988),
        BED:(4.6,1.20075298,.28468215)}


def check_bed(tri,wind,soil):
    if not soil.any() or np.any(wind[soil]):
        raise ValueError('Missing or moving soil')
    leaves = tri[~soil]
    start = wind[~soil,:,2]==0
    # The vein is on the root of the blade. Group coincident points at the
    # lowest row of each leaf to find each seedling independent of topology.
    roots = leaves[start]
    # Each leaf has its own phase, which can coincide after quantisation.
    # Use connected groups in the sorted X positions of each planting row.
    ground = tri[soil]
    a,b,c = ground.transpose(1,0,2)
    for sign in [-1,1]:
        row = roots[sign*roots[:,1]>.18]
        row = row[np.argsort(row[:,0])]
        groups = np.split(row,1+np.flatnonzero(np.diff(row[:,0])>.16))
        if len(groups)!=12:
            raise ValueError('Expected twelve seedlings per row')
        for group in groups:
            root = (group.min(0)+group.max(0))*.5
            # Barycentric height of the actual exported soil triangle.
            matrix = np.stack(((b-a)[:,:2],(c-a)[:,:2]),axis=-1)
            u,v = np.linalg.solve(matrix,(root-a)[:,:2,None])[:,:,0].T
            inside = (u>=0)&(v>=0)&(u+v<=1)
            z = a[:,2]+u*(b-a)[:,2]+v*(c-a)[:,2]
            if not inside.any() or root[2]>z[inside].max():
                raise ValueError('Floating seedling')


def check_blooms(name,tri,uv,wind,alpha):
    stems = uv[:,:,0].max(1)<.25
    blooms = (uv[:,:,0].min(1)>.5)&(uv[:,:,1].max(1)<.5)
    x,y = (uv[blooms]*1024).astype(int).T
    if np.any(alpha[y,x]<85):
        raise ValueError('Petal outside the opaque ray')
    phases = np.unique(wind[stems,:,1])
    if len(phases)!=(9 if name==DAISIES else 8):
        raise ValueError('Missing stalk')
    tips = []
    for phase in phases:
        group = wind[:,0,1]==phase
        head = group&blooms
        stalk = group&stems
        if not head.any() or np.ptp(wind[head,:,2])>.001:
            raise ValueError('Missing or split flower head')
        weight = wind[head,0,2][0]
        colors = wind[stalk,:,2]
        if colors.min()>.001 or abs(colors.max()-weight)>.002:
            raise ValueError('Stalk and petals bend independently')
        tip = np.unique(tri[stalk][colors==colors.max()],axis=0).mean(0)
        if np.linalg.norm(tri[head]-tip,axis=2).min()>.009:
            raise ValueError('Detached flower')
        tips.append(tip)
    return np.array(tips)


def validate(name):
    with Image.open(EXPORT/'Textures/T_Veg_GroundCover_BC.png') as im:
        alpha = np.asarray(im.getchannel('A'))[::-1]
    clouds,counts,tips = [],[],[]
    size = np.array(SIZE[name])
    for level in range(3):
        path = EXPORT/f'{name}_LOD{level}.fbx'
        xyz,faces = read_mesh(path)
        tri = xyz[faces]
        uv,wind = channels(path)
        if not np.allclose([xyz.min(0),xyz.max(0)],[size*[-.5,-.5,0],size*[.5,.5,1]],atol=1e-5):
            raise ValueError('Changed bounds')
        counts.append(len(faces))
        if name==BED:
            _,nodes = fbx.parse(path)
            geom, = next(n for n in nodes if n.name=='Objects').find('Geometry')
            mat, = geom.find('LayerElementMaterial')
            soil = np.asarray(mat.first('Materials').props[0])==1
            check_bed(tri,wind,soil)
            tri,uv = tri[~soil],uv[~soil]
        else:
            tips.append(check_blooms(name,tri,uv,wind,alpha))
            if np.max(abs(tips[-1]-tips[0]))>.005:
                raise ValueError('Stalk tip moves over 5 mm')
        points = sample(tri,uv,alpha)
        # Fit both rows inside the metre-wide projection and keep the
        # vertical resolution to measure leaf coverage above the mound.
        clouds.append(points/[6,6,1] if name==BED else points)
    ratios,shifts = [],[]
    for yaw in np.arange(8)*np.pi/4:
        for tilt in np.deg2rad((12,35,72)):
            near,mid,far = [project(p,yaw,tilt) for p in clouds]
            for mask in (mid,far):
                ratios.append(mask.sum()/near.sum())
                shifts.append(abs(mask-near).sum()/(mask+near).sum())
    budget = (6000,850) if name==BED else (2700,550)
    if not budget[0]>=counts[0]>counts[1]>counts[2] or counts[2]>budget[1]:
        raise ValueError(f'Check flower triangle budget {counts}')
    if max(abs(np.array(ratios)-1))>.08 or max(shifts)>.08:
        raise ValueError('Visible foliage changes at distance')
    return counts,float(min(ratios)),float(max(ratios)),float(max(shifts))


if __name__=='__main__':
    for name in SIZE:
        print(name,validate(name))
