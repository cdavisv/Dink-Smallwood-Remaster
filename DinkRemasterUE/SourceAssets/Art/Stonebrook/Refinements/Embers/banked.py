"""Blender surface generator for heated masonry, coal and split wood. U wraps."""
import bpy
import numpy as np

N = 2048
MAPS = {k: 'Textures/T_Embers_BankedFire_' + k + '.png' for k in ('BC','N','ORM')}
HEAT = [1.32, .085, .004]


def surfaces():
    y,x = np.mgrid[:N,:N].astype(np.float32)/N
    rng = np.random.default_rng(6405)

    def field(w,h):
        grid = rng.standard_normal((h,w),dtype=np.float32)
        u,v = x*w,y*h
        i,j = u.astype('i'),v.astype('i')
        a,b = u-i,v-j
        a,b = a.astype('f'),b.astype('f')
        a,b = a*a*(3-2*a),b*b*(3-2*b)
        def row(d):
            return grid[(j+d)%h,i]*(1-a) + grid[(j+d)%h,(i+1)%w]*a
        return row(0)*(1-b)+row(1)*b

    def unit(a):
        return a.clip(0,1)

    plume,coal = field(11,4),field(25,25)
    grime,grit = field(112,170),field(550,560)
    fine = rng.standard_normal(y.shape,dtype=np.float32)
    # 10 stretchers per repeat. Worn arrises and recessed joints under carbon.
    course = (y-.01)*14/.48 + .018*coal + .012*grime + .008*grit
    across = x*10 + .5*(np.floor(course)%2) + .009*coal + .004*grime
    row = np.floor(course).astype('i')
    block = rng.standard_normal((40,10),dtype=np.float32)[row%40,np.floor(across).astype('i')%10]
    gap = np.minimum(.5-np.abs(across%1-.5), (.5-np.abs(course%1-.5))*.34)
    joint = unit((.021-gap)*135)
    edge = unit((gap-.006)*32)
    ash = unit(.23+.14*coal+.1*plume+.1*grime+.06*grit)
    wash = unit(.48+.235*plume+.11*coal+.047*grime+.54*np.sin(y*3.75)-.04*block)
    tile = np.array([.39,.227,.143],dtype='f') + (.027*block+.025*grime+.028*grit+.017*fine)[:,:,None]
    tile = tile*(1-joint[:,:,None]) + (.27+.052*grit)[:,:,None]*joint[:,:,None]
    tile *= 1-.923*wash[:,:,None]
    relief = 1.5*edge+.41*grime+.27*grit+.092*fine
    rough = .79+.058*grime+.06*grit
    ao = .73+.27*edge
    # Long split lines with short transverse checks. Patchy white scale covers
    # the cold outer faces while the interior is visible through the fissures.
    long = field(19,174)
    split = field(33,73)
    drift = field(35,260)
    # Staggered cleavage planes break into a mosaic on hot split wood.
    row = (y*105+.18*coal+.074*long+.043*grime+.015*grit)
    check = x*16 + .07*split + .03*grime + .019*grit
    column = check + rng.uniform(0,1,120).astype('f')[np.floor(row).astype('i')%120]
    grain = .5-np.abs(row%1-.5)
    end = .5-np.abs(column%1-.5)
    crack = np.maximum(unit((.078-grain)*15),unit((.058-end)*33))
    hot = unit(.46+.29*coal+.19*split+.21*plume+.091*grit)
    ember = crack*hot**2*unit(.51+.48*grime+.16*fine+.21*drift)
    bank = y>.815
    ember[bank] = 0
    c = unit(.097+.046*drift+.032*grit+.016*fine+.26*ash**2+.026*grime)
    c[bank] = (.102+.43*ash+.06*grit+.054*fine+.05*coal)[bank]
    wood = c[:,:,None]*np.array([1.,.906,.834],dtype='f')
    wood += ember[:,:,None]*np.array([.53,.103,.017],dtype='f')
    wood[bank] *= np.array([.91,1.,1.1])
    cut = y>.505
    tile[cut] = wood[cut]
    ember[~cut] = 0
    relief[cut] = (.55*drift+.17*grit+.31*grime+.085*fine-1.48*crack)[cut]
    rough[cut] = .947+.036*grit[cut]
    relief[bank] = (.55*grime+.38*grit+.21*fine)[bank]
    ao[cut] = (1-.46*crack)[cut]
    ao[bank] = unit(.88+.09*grit)[bank]
    normal = np.stack([np.roll(relief,1,i)-np.roll(relief,-1,i) for i in (1,0)]
                      + [np.full_like(x,2.4)],axis=2)
    normal /= np.linalg.norm(normal,axis=2,keepdims=True)
    yield 'BC',tile
    yield 'N',normal*.5+.5
    yield 'ORM',np.stack([ao,rough,np.zeros_like(y),ember],axis=2)


def bake(folder):
    (folder/'Textures').mkdir(exist_ok=True)
    for key,data in surfaces():
        alpha = key=='ORM'
        image = bpy.data.images.new(key,N,N,alpha=alpha)
        image.colorspace_settings.name = 'Non-Color'
        image.alpha_mode = 'CHANNEL_PACKED'
        rgba = np.ones((N,N,4),dtype=np.float32)
        rgba[:,:,:data.shape[2]] = data.clip(0,1)
        image.pixels.foreach_set(rgba.ravel())
        image.file_format = 'PNG'
        image.filepath_raw = str(folder/MAPS[key])
        image.save()
        bpy.data.images.remove(image)
