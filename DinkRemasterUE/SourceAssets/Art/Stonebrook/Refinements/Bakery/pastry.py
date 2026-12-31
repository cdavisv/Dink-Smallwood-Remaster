"""Shared trim for shortcrust, fruit preserves and toasted edges.

Pure procedural surfaces in Blender. U wraps at each end of the rolling pin.
V 0–.48 is open pastry, .5–.74 is the folded edge and .76–1 is fruit.
"""
import bpy
import numpy as np

N = 1024
MAPS = {k: 'Textures/T_Bakery_Pastry_' + k + '.png' for k in ('BC', 'N', 'ORM')}


def maps():
    y, x = np.mgrid[:N, :N] / N
    rng = np.random.default_rng(42111)

    def noise(w, h):
        grid = rng.normal(size=(h, w))
        u, v = x*w, y*h
        i, j = u.astype(int), v.astype(int)
        a, b = u-i, v-j
        a, b = a*a*(3-2*a), b*b*(3-2*b)
        def sample(d):
            return grid[(j+d) % h, i]*(1-a) + grid[(j+d) % h, (i+1) % w]*a
        return sample(0)*(1-b) + sample(1)*b

    oven = noise(11, 14)
    roll = noise(23, 80)
    crumb = noise(130, 175)
    grains = rng.normal(size=x.shape)
    pores = np.clip((noise(290, 335) - 1.22)*1.7, 0, 1)
    flour = np.clip(crumb + .42*grains + .43*oven - 1.48, 0, 1)
    ridge = np.exp(-np.square((y-.644)/.036))
    crease = np.exp(-np.square((y-.536)/.042))
    toast = np.clip(.48 + .18*oven + .14*roll + .1*crumb + .06*grains
                    + .31*ridge + .37*crease + .31*pores, 0, 1)
    colour = np.array([.99,.816,.494]) - toast[:,:,None]*np.array([.34,.56,.43])
    colour += ((.22*flour-.093*pores-.045*crease)[:,:,None])
    glaze = noise(68, 23)
    fruit = y > .75
    juice = np.clip(.47 + .2*oven + .24*glaze + .105*crumb, 0, 1)
    colour[fruit] = np.array([.145,.013,.025]) + juice[fruit,None]*np.array([.53,.14,.115])
    height = .19*roll + .21*crumb + .065*grains - .46*pores + .16*flour
    height[fruit] = (.74*glaze + .19*crumb + .04*grains)[fruit]
    normal = np.stack([np.roll(height,1,i)-np.roll(height,-1,i) for i in (1,0)]
                      + [np.full_like(x,2.)],axis=2)
    normal /= np.linalg.norm(normal,axis=2,keepdims=True)
    rough = np.where(fruit,.295+.058*glaze,.58-.19*toast+.08*flour+.035*roll)
    yield 'BC', colour
    yield 'N', normal*.5+.5
    yield 'ORM', np.stack([1-.22*pores-.16*crease,rough,np.zeros_like(x)],axis=2)


def bake(folder):
    (folder/'Textures').mkdir(exist_ok=True)
    for key, pixels in maps():
        image = bpy.data.images.new(key,N,N,alpha=False)
        image.colorspace_settings.name = 'Non-Color'
        rgba = np.ones((N,N,4), dtype=np.float32)
        rgba[:,:,:3] = pixels.clip(0,1)
        image.pixels.foreach_set(rgba.ravel())
        image.file_format = 'PNG'
        image.filepath_raw = str(folder/MAPS[key])
        image.save()
        bpy.data.images.remove(image)
