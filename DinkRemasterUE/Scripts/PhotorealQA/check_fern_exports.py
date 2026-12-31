"""Verify the two fern crowns and compare alpha coverage at all three distances."""
from pathlib import Path
import sys

import numpy as np
from PIL import Image

sys.path.insert(0,str(Path(__file__).resolve().parent))
from check_herb_exports import EXPORT, channels, fbx, read_mesh, sample

FERNS = {'SM_Veg_Fern_01': (13,(1.47265888,1.36127174,.57835996)),
         'SM_Veg_Fern_02': (9,(.99118156,1.18444848,.35392332))}
GRIDS = ((12,4),(8,2),(4,2))


def require(ok,message):
    if not ok:
        raise ValueError(message)


def inspect(name,level):
    path = EXPORT/f'{name}_LOD{level}.fbx'
    _,nodes = fbx.parse(path)
    obj, = next(n for n in nodes if n.name=='Objects').find('Model')
    require(obj.props[1].split('\x00')[0]==name,'Unexpected FBX node in '+path.name)
    count,size = FERNS[name]
    rows,cols = GRIDS[level]
    xyz,faces = read_mesh(path)
    uv,wind = channels(path)
    for channel in (xyz,uv,wind):
        require(np.isfinite(channel).all(),'Nonfinite data in '+path.name)
    extent = np.array(size)
    require(np.allclose([xyz.min(0),xyz.max(0)],[extent*[-.5,-.5,0],extent*[.5,.5,1]],atol=1e-5),
            'Changed base-centre bounds on '+path.name)
    require(len(faces)==count*rows*cols*2,'Incorrect frond count')
    tri = xyz[faces]
    require(np.linalg.norm(np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0]),axis=1).min()>1e-7,
            'Degenerate triangle')
    n = (rows+1)*(cols+1)
    require(np.array_equal(faces//n,np.broadcast_to((faces[:,0]//n)[:,None],faces.shape)),
            'Fronds bridged across their stems')
    require(len(np.unique(faces))==count*n,'Incomplete frond')
    grid = xyz.reshape(count,rows+1,cols+1,3)
    require(abs(grid[:,0,:,2]).max()<1e-6 and grid[:,-1,:,2].min()>.02,'Check root or tip height')
    require(np.linalg.norm(grid[:,0,cols//2,:2],axis=1).max()<.10,'Loose stem')
    require(grid[:,:,:,2].max(axis=(1,2)).min()>.10,'Flattened blade')
    colour = np.zeros((len(xyz),4))
    colour[faces] = wind
    require(np.allclose(colour[faces],wind),'Split vertex colour')
    colour = colour.reshape(count,rows+1,cols+1,4)
    require(np.all(colour[:,:,:,[0,3]]==0) and np.min(colour)>=0 and np.max(colour)<=1,'Invalid wind')
    require(np.ptp(colour[:,:,:,1],axis=(1,2)).max()<1e-6 and len(np.unique(colour[:,0,0,1]))==count,
            'Missing or mixed wind phases')
    require(np.all(colour[:,0,:,2]==0) and np.all(colour[:,-1,:,2]==1)
            and np.all(np.diff(colour[:,:,:,2],axis=1)>0),'Check wind anchors')
    coords = np.zeros((len(xyz),2))
    coords[faces] = uv
    require(np.allclose(coords[faces],uv),'Split texture coordinates')
    coords = coords.reshape(count,rows+1,cols+1,2)
    pad = 3./2048
    for strip in coords:
        x,y = strip[:,:,0],strip[:,:,1]
        origin = 0. if x.min()<.5 else .5
        require(np.allclose(x,np.linspace(origin+pad,origin+.5-pad,rows+1)[:,None])
                and np.allclose(np.sort(y,axis=1),np.linspace(.5+pad,.75-pad,cols+1)),
                'Check fern atlas rectangle')
    # Every fourth of the frond retains its centre, both edges, UV and wind.
    common = np.concatenate((grid,coords,colour),axis=-1)[:,::rows//4,::cols//2]
    return common,tri,uv


def project(points,yaw,tilt):
    c,s = np.cos(yaw),np.sin(yaw)
    a,b = np.sin(tilt),np.cos(tilt)
    xy = ((points-[0,0,.29])@np.array([[c,-s*a],[s,c*a],[0,b]]))*112+128
    x,y = xy.astype(int).T
    image = np.zeros((256,256),np.uint8)
    image[y,x] = 1
    return image.reshape(32,8,32,8).mean(axis=(1,3))


def validate(name):
    with Image.open(EXPORT/'Textures/T_Veg_Understory_BC.png') as im:
        alpha = np.asarray(im.getchannel('A'))[::-1]
    clouds = []
    for level in range(3):
        points,tri,uv = inspect(name,level)
        if not level:
            near = points
        else:
            require(np.allclose(near,points,atol=1e-5),'Moved frond or changed wind phase')
        clouds.append(sample(tri,uv,alpha))
    areas,errors = [],[]
    for yaw in np.arange(8)*np.pi/4:
        for tilt in np.deg2rad([12,35,72]):
            a,b,c = [project(cloud,yaw,tilt) for cloud in clouds]
            for side in (b,c):
                areas.append(abs(side.sum()/a.sum()-1))
                errors.append(abs(a-side).sum()/(a+side).sum())
    print(name,'max area difference',round(max(areas),4),'max local difference',round(max(errors),4))
    require(max(areas)<.08 and max(errors)<.08,'Check projected fern coverage')


if __name__=='__main__':
    for name in FERNS:
        validate(name)
