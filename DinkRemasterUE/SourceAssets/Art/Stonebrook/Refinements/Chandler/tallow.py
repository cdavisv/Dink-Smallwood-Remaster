"""Dipped tallow trim. U wraps, V runs up the candle to the well and burnt yarn."""
import bpy
import numpy as np

N = 1024
MAPS = {k: 'Textures/T_Chandler_Tallow_' + k + '.png' for k in ('BC', 'N', 'ORM')}


def maps():
    y, x = np.mgrid[:N, :N] / N
    rng = np.random.default_rng(452)

    def noise(w, h):
        grid = rng.normal(size=(h, w))
        u, v = x*w, y*h
        i, j = u.astype(int), v.astype(int)
        a, b = u-i, v-j
        a, b = a*a*(3-2*a), b*b*(3-2*b)
        def sample(d):
            return grid[(j+d) % h, i]*(1-a) + grid[(j+d) % h, (i+1) % w]*a
        return sample(0)*(1-b) + sample(1)*b

    folds = noise(9, 6)
    dip = np.sin(560*y + 1.5*folds + .35*noise(4,33))
    fat = noise(24, 18)
    fleck = noise(150, 162)
    pits = np.clip((noise(240,205) - 1.87)*1.45,0,1)
    grain = rng.normal(size=x.shape)
    # Cooled, layered wax gives way to a glossier, translucent amber pool.
    pool = np.clip((y-.685)*12,0,1)
    honey = np.exp(-np.square((y-.641)/.074))
    base = np.exp(-np.square((y-.052)/.05))
    gold = np.clip(.28 + .095*folds + .04*fat + .004*dip + .013*fleck
                   + .14*base + .35*honey + .65*pool,0,1)
    colour = np.array([.91,.852,.73]) - gold[:,:,None]*np.array([.14,.276,.35])
    colour -= ((.03*pits + .05*base + .006*grain) * (1-pool))[:,:,None]
    wick = y > .853
    twist = np.sin(2*np.pi*(x*6+y*53))
    ash = .065 + .016*twist + .035*fat + .035*fleck + .013*grain
    colour[wick] = ash[wick,None] + np.array([.053,.022,.014])
    relief = (.013*dip + .12*fat + .04*fleck - .12*pits + .009*grain)*(1-pool)
    relief[wick] = (.72*twist + .26*fleck)[wick]
    normal = np.stack([np.roll(relief,1,i)-np.roll(relief,-1,i) for i in (1,0)]
                      + [np.full_like(x,2.)],axis=2)
    normal /= np.linalg.norm(normal,axis=2,keepdims=True)
    rough = np.where(wick,.8,.445 + .032*folds + .021*fleck - .22*pool)
    yield 'BC', colour
    yield 'N', normal*.5+.5
    yield 'ORM', np.stack([1-.15*pits-.11*base,rough,np.zeros_like(x)],axis=2)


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
