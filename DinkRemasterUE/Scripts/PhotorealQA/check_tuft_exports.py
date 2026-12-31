"""Check the placement, projected area, seed heads and wind of the meadow grass."""
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0,str(Path(__file__).resolve().parent))
from check_herb_exports import EXPORT, channels, fbx, read_mesh
from check_shore_plants import require

# Original extent in metres, blade groups and triangle budgets by level.
TUFTS = {'SM_Veg_Grass_Meadow_01':((.63759267,.50596690,.41301775),18,(668,192,63)),
         'SM_Veg_Grass_Meadow_02':((.86340356,.99846113,1.01713836),18,(982,234,93)),
         'SM_Veg_Grass_Meadow_03':((.56174153,.62397736,.27034113),20,(764,218,72))}


def inspect(name,level):
    path = EXPORT/f'{name}_LOD{level}.fbx'
    _,nodes = fbx.parse(path)
    obj, = next(n for n in nodes if n.name=='Objects').find('Model')
    require(obj.props[1].split('\x00')[0]==name,'Unexpected mesh in '+path.name)
    xyz,faces = read_mesh(path)
    uv,wind = channels(path)
    size,groups,counts = TUFTS[name]
    extent = np.asarray(size)
    require(len(faces)==counts[level],'Check blade count in '+path.name)
    require(np.allclose([xyz.min(0),xyz.max(0)],[extent*[-.5,-.5,0],extent*[.5,.5,1]],atol=1e-5),
            'Changed tuft extent in '+path.name)
    tri = xyz[faces]
    normals = np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    require(np.isfinite(normals).all() and np.linalg.norm(normals,axis=1).min()>1e-8,'Collapsed blade')
    require(np.all((uv>=0)&(uv<=1)) and np.all((wind>=0)&(wind<=1)),'Invalid atlas or wind data')
    u = uv[:,:,0]*1024
    require(u.max()<=253 and (np.ptp(u//64,axis=1)==0).all() and
            ((u%64>=3)&(u%64<=61)).all(),'Blade outside the four padded strips')
    colors = np.zeros((len(xyz),4))
    colors[faces] = wind
    require(np.allclose(colors[faces],wind) and np.all(colors[:,[0,3]]==0),'Split vertex wind data')
    phases = np.rint(colors[:,1]*64).astype(int)
    require(np.ptp(phases[faces],axis=1).max()==0,'Bridged plants')
    straw = set(range(28,40 if groups==20 else 36,level+1))
    if level==1:
        straw = {28,30,31,34} | ({36,37} if groups==20 else set())
    heads = set(range(48,54)) if name.endswith('02') else set()
    live = set(range(1,groups+1)) | heads
    require(set(phases)==live|straw,'Missing wind groups')
    require(np.all(colors[np.isin(phases,list(straw)),2]==0),'Moving ground litter')
    anchors = []
    for phase in sorted(live):
        mask = phases==phase
        root = mask & (colors[:,2]==0)
        tip = mask & (colors[:,2]==1)
        require(root.any() and xyz[root,2].max()<1e-5 and tip.any(),'Check anchors')
        # The first blade is the long one. Its neighbours simplify into it.
        base = xyz[root][:(3 if level==0 and phase not in heads else 2)].mean(0)
        anchors.extend([base,xyz[tip][0]])
        if phase in heads:
            require(mask.sum()==(81,9,7)[level] and xyz[tip,2].max()>.7,'Missing grain or awn')
            if level==0:
                # Each spike starts with the nine vertices of the stem and ear.
                # Each grain uses five vertices and its awn uses three.
                stem = xyz[mask][:9]
                ear = np.array([stem[4:6].mean(0),stem[-1]])
                grains = xyz[mask][9:].reshape(9,8,3)
                roots = grains[:,:2].mean(axis=1)
                t = (roots[:,2]-ear[0,2])/(ear[1,2]-ear[0,2])
                require(np.allclose(roots,ear[0]+t[:,None]*(ear[1]-ear[0]),atol=1e-6)
                        and np.all(np.diff(t)>0) and t.min()>0 and t.max()<1,'Detached grain')
                require(np.allclose(grains[:,4],grains[:,5:7].mean(axis=1),atol=1e-6),'Detached awn')
                weights = colors[mask,2][9:].reshape(9,8)
                require(np.max(abs(weights[:,0]-(.76+.24*t)))<.006 and
                        np.all(weights[:,4,None]==weights[:,5:7]),'Check wind on the ear')
    # Sum the projected areas of the two-sided strips before self-occlusion.
    views = [[np.cos(a)*np.cos(b),np.sin(a)*np.cos(b),np.sin(b)]
             for a in np.arange(8)*np.pi/4 for b in np.deg2rad([0,25,50])]
    return np.asarray(anchors),np.abs(normals@np.asarray(views).T).sum(0)/2


def validate(name):
    anchors,area = inspect(name,0)
    for level in (1,2):
        far,projected = inspect(name,level)
        shift = np.linalg.norm(anchors-far,axis=1).max()
        change = abs(projected/area-1).max()
        require(shift<1e-5 and change<.18,'Check blade alignment and coverage in '+name)
        print(name,level,'maximum root or tip shift (mm)',round(shift*1000,2),'area difference',round(change,3))


if __name__=='__main__':
    for name in TUFTS:
        validate(name)
