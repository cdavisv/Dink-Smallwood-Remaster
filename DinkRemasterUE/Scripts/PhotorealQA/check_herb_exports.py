"""Check the silhouettes, attachments and wind weights of sequence 65 herbs."""
from pathlib import Path
import sys
import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
from check_bramble_exports import fbx, read_mesh, EXPORT

PLANTAIN = 'SM_Veg_Weed_Small_01'
DOCK = 'SM_Veg_Weed_Small_02'
NETTLE = 'SM_Veg_Weed_Sprig_01'
SIZE = {PLANTAIN:(.3728059,.44993948,.29114178),
        DOCK:(.53311456,.51713664,.255389),
        NETTLE:(.29615072,.25761256,.42640197)}
LEAVES = {PLANTAIN:11,DOCK:8,NETTLE:36}


def channels(path):
    _,nodes = fbx.parse(path)
    geom, = next(n for n in nodes if n.name=='Objects').find('Geometry')
    uv, = geom.find('LayerElementUV')
    wind, = geom.find('LayerElementColor')
    if wind.first('Name').props[0]!='Wind':
        raise ValueError('Missing wind data')

    def corners(layer,data,index,cols):
        raw = np.array(layer.first(data).props[0]).reshape(-1,cols)
        return raw[layer.first(index).props[0]].reshape(-1,3,cols)
    return corners(uv,'UV','UVIndex',2),corners(wind,'Colors','ColorIndex',4)


def check_mesh(name,xyz,faces,uv,wind):
    size = np.array(SIZE[name])
    if not np.allclose([xyz.min(0),xyz.max(0)],[size*[-.5,-.5,0],size*[.5,.5,1]],atol=1e-5):
        raise ValueError('Changed plant envelope')
    for data in (xyz[faces],uv,wind):
        if not np.isfinite(data).all():
            raise ValueError('Nonfinite FBX value')
    for data in (uv,wind):
        if data.min()<0 or data.max()>1:
            raise ValueError('Invalid atlas or wind data')
    tri = xyz[faces]
    normals = np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    if np.min(np.linalg.norm(normals,axis=1))<1e-9:
        raise ValueError('Collapsed triangle')
    is_leaf = uv[:,:,0].min(1)>.25
    groups = []
    # Blender writes each stalk and blade as one contiguous vertex range.
    end = 0
    for f in faces[np.argsort(faces.min(1))]:
        if min(f)>=end:
            groups.append(min(f))
        end = max(end,max(f)+1)
    labels = np.searchsorted(groups,faces[:,0],side='right')-1
    roots = []
    heads = 0
    for label in range(len(groups)):
        mask = labels==label
        colors = wind[mask].reshape(-1,4)
        vertices = np.unique(faces[mask])
        if np.ptp(colors[:,1])>1e-5 or colors[:,[0,3]].max()>0:
            raise ValueError('Inconsistent wind channel')
        if is_leaf[mask].all():
            if colors[:,2].max()<.25:
                raise ValueError('No flutter at blade tip')
            verts = tri[mask].reshape(-1,3)
            start = uv[mask].reshape(-1,2)[:,1]
            base = np.unique(verts[start==start.min()],axis=0).mean(0)
            roots.append((base,colors[:,1].min(),colors[:,2].min()))
        elif is_leaf[mask].any():
            raise ValueError('Mixed stem and leaf UVs')
        elif xyz[vertices,2].min()>.1:
            heads += 1
        elif colors[:,2].min()>.001:
            raise ValueError('Wind moves a ground anchor')
    if len(roots)!=LEAVES[name] or heads!=(2 if name==PLANTAIN else 0):
        raise ValueError('Missing leaf or seed head')
    stems = tri[~is_leaf].reshape(-1,3)
    weights = wind[~is_leaf].reshape(-1,4)
    for base,phase,weight in roots:
        match = (abs(weights[:,1]-phase)<1e-4) & (abs(weights[:,2]-weight)<.002)
        if not match.any():
            raise ValueError('Blade and stem do not move together')
        gap = np.linalg.norm(base-stems[match],axis=1).min()
        if gap>.007:
            raise ValueError(f'Detached blade base {gap:.4f}')


def sample(tri,uv,alpha):
    """Dense samples on triangle surfaces, keeping only opaque atlas texels."""
    longest = np.max(np.linalg.norm(tri-np.roll(tri,1,axis=1),axis=2),axis=1)
    steps = np.ceil(longest*450).astype(int).clip(3,96)
    result = []
    for n in np.unique(steps):
        mask = steps==n
        u,v = np.tril_indices(n+1)
        bary = np.column_stack((v,u-v,n-u))/n
        tex = bary@uv[mask]
        x,y = np.minimum(tex*alpha.shape[::-1],np.array(alpha.shape[::-1])-1).astype(int).transpose(2,0,1)
        result.append((bary@tri[mask])[alpha[y,x]>=85])
    return np.concatenate(result)


def project(points,yaw,tilt):
    c,s = np.cos(yaw),np.sin(yaw)
    a,b = np.sin(tilt),np.cos(tilt)
    uv = ((points-[0,0,.18])@np.array([[c,-s*a],[s,c*a],[0,b]]))*256+128
    x,y = uv.astype(int).T
    mask = np.zeros((256,256),np.uint8)
    mask[y,x] = 1
    return mask.reshape(32,8,32,8).mean(axis=(1,3))


def validate(name):
    with Image.open(EXPORT/'Textures/T_Veg_GroundCover_BC.png') as im:
        alpha = np.asarray(im.getchannel('A'))[::-1]
    clouds,counts = [],[]
    for level in range(3):
        path = EXPORT/f'{name}_LOD{level}.fbx'
        xyz,faces = read_mesh(path)
        uv,wind = channels(path)
        check_mesh(name,xyz,faces,uv,wind)
        counts.append(len(faces))
        clouds.append(sample(xyz[faces],uv,alpha))
    ratios,shifts = [],[]
    for yaw in np.arange(8)*np.pi/4:
        for tilt in np.deg2rad((12,35,72)):
            near,mid,far = [project(p,yaw,tilt) for p in clouds]
            for mask in (mid,far):
                ratios.append(mask.sum()/near.sum())
                shifts.append(abs(mask-near).sum()/(mask+near).sum())
    if not 1600>=counts[0]>counts[1]>counts[2] or counts[2]>300:
        raise ValueError(f'Check herb triangle budget {counts}')
    if max(abs(np.array(ratios)-1))>.08 or max(shifts)>.08:
        raise ValueError('Visible foliage changes at distance')
    return counts,float(min(ratios)),float(max(ratios)),float(max(shifts))


if __name__=='__main__':
    for name in SIZE:
        print(name,validate(name))
