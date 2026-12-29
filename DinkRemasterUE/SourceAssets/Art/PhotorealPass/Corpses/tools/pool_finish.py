"""Finish a blood pool's sheet (BC with alpha, N, ORM): the cut-out pools lay on the ground like discs of brown vinyl, with a pale
raised lip, a smooth outline and a mirror surface. Blood on earth or boards has a ragged edge that soaks in, no bright lip, and
a skin that is wet in the deep middle and dull where it is thin. Always run from the originals.
usage: pool_finish.py <in dir> <out dir> <Name> <size m> <seed> [soak=.07] [red=0]"""
import sys, numpy as np
from PIL import Image, ImageFilter
src, dst, name, size, seed = sys.argv[1:6]; size = float(size); kv = dict(a.split('=') for a in sys.argv[6:]); soak = float(kv.get('soak', .07))
rd = lambda r: np.asarray(Image.open(f'{src}/T_{name}_Pool_{r}.png').convert('RGBA' if r == 'BC' else 'RGB'), np.float32) / 255
BC, NM, OR = rd('BC'), rd('N'), rd('ORM'); S = BC.shape[0]; px = S / size; rng = np.random.default_rng(int(seed))
def noise(cell_m, oct_=4):
    out = 0; amp = 1; tot = 0
    for i in range(oct_):
        n = max(int(round(size / cell_m * 2 ** i)), 2); n = min(n, S); g = rng.random((n, n)).astype(np.float32)
        out = out + amp * np.asarray(Image.fromarray(np.tile(g, (1, 1))).resize((S, S), Image.BICUBIC)); tot += amp; amp *= .55
    return np.clip(out / tot, 0, 1)
def blur(a, r_m): 
    r = r_m * px; f = max(int(r / 6), 1); im = Image.fromarray((np.clip(a, 0, 1) * 65535).astype(np.uint16).astype(np.float32))
    if f > 1: im = im.resize((S // f, S // f), Image.BOX)
    A = np.asarray(im, np.float32) / 65535; k = r / f; w = max(int(round(k)), 1)
    for _ in range(3):
        for ax in (0, 1):
            c = np.cumsum(np.pad(A, [(w + 1, w) if i == ax else (0, 0) for i in (0, 1)], mode='edge'), ax); n = A.shape[ax]
            A = (np.take(c, np.arange(2 * w + 1, 2 * w + 1 + n), ax) - np.take(c, np.arange(0, n), ax)) / (2 * w + 1)
    return A if f == 1 else np.asarray(Image.fromarray(A).resize((S, S), Image.BICUBIC))
def sm(a, b, t): t = np.clip((t - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
# ---- the outline follows the grain of the ground: two scales of warp
yy, xx = np.mgrid[0:S, 0:S].astype(np.float32); wx = (noise(.05, 3) - .5) * .030 * px + (noise(.012, 2) - .5) * .010 * px; wy = (noise(.05, 3) - .5) * .030 * px + (noise(.012, 2) - .5) * .010 * px
X = np.clip(xx + wx, 0, S - 1).astype(np.int32); Y = np.clip(yy + wy, 0, S - 1).astype(np.int32)
BC, NM, OR = BC[Y, X], NM[Y, X], OR[Y, X]
old = BC[..., 3] > .9; old &= ~((OR[..., 1] > .85) & (BC[..., 3] > .5))        # the liquid itself, without a stain an earlier sheet carries
liquid = blur(old.astype(np.float32), .0025); core = sm(.35, .65, liquid); near = blur(old.astype(np.float32), .022); deep = blur(old.astype(np.float32), .055)
g1, g2, g3 = noise(.09), noise(.02), noise(.006, 3)
# ---- the soak: a thin dark stain round it, ragged, gone within `soak` metres
halo = np.maximum(blur(old.astype(np.float32), soak * .45), .85 * near); stain = sm(.10, .62, halo * (.55 + .9 * g2) + .30 * (g1 - .5) * sm(0, .25, halo)) * sm(.02, .12, halo)
alpha = np.maximum(core, stain * (.40 + .45 * g3))
# ---- colour: the bake's own red inside, no pale lip; darker and browner where it is thin and drying
rgb = BC[..., :3].copy(); w = np.where(old, 1., 0.)[..., None]; fill = np.stack([blur(np.where(old, BC[..., i], 0), .03) for i in range(3)], -1) / np.maximum(blur(old.astype(np.float32), .03), 1e-3)[..., None]
if float(kv.get('red', 0)):                                   # the older sheets were nearly black (tar on the ground): red where thin, dark where deep, as the 1997 pictures
    q = np.clip(sm(.55, 1., deep) + .5 * (g1 - .5) + .35 * (g2 - .5), 0, 1)[..., None]; rgb = np.array([112, 13, 9], np.float32) / 255 * (1 - q) + np.array([50, 5, 4], np.float32) / 255 * q; fill = rgb; old = old | True
rgb = np.where(old[..., None], rgb, np.clip(fill, 0, 1)); lip = core * (1 - sm(.55, .92, near)); dry = np.clip(lip * (.55 + .7 * (g2 - .5)), 0, 1)[..., None]
brown = np.array([58, 11, 8], np.float32) / 255; rgb = rgb * (1 - dry) + (fill * .45 + brown * .5) * dry
rgb = rgb * (.88 + .28 * (g2 - .35))[..., None]; earth = np.array([47, 15, 10], np.float32) / 255 * (.8 + .5 * g3)[..., None]
rgb = rgb * core[..., None] + earth * (1 - core[..., None])
# ---- surface: wet in the deep, a tacky skin towards the rim, matt in the soak; small ripples instead of a lip
wet = sm(.62, .98, deep); r = .52 - .24 * wet + .20 * (g2 - .5) * (1 - .5 * wet) + .14 * (g1 - .5) + .10 * dry[..., 0]; r = np.where(True, r, 0); r = r * core + .93 * (1 - core)
h = (g2 * .0011 + g1 * .0016) * core + .0009 * sm(.2, .9, near) * core; gy, gx = np.gradient(blur(h * 100, .003) / 100, 1 / px); nn = np.stack([-gx, gy, np.ones_like(gx)], -1); nn /= np.linalg.norm(nn, axis=-1, keepdims=True)
b0 = NM * 2 - 1; b0[..., :2] *= .35; nn[..., :2] += b0[..., :2]; nn /= np.linalg.norm(nn, axis=-1, keepdims=True)
edge = np.minimum.reduce([xx, yy, S - 1 - xx, S - 1 - yy]) / (.02 * S); alpha *= np.clip(edge, 0, 1)
sv = lambda a, r: Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(f'{dst}/T_{name}_Pool_{r}.png')
sv(np.dstack([rgb, alpha]), 'BC'); sv(nn * .5 + .5, 'N'); OR[..., 1] = r; OR[..., 2] = 0; OR[..., 0] = 1; sv(OR, 'ORM')
print('pool_finish', name, 'liquid %.1f%% stain %.1f%% rough %.2f' % (core.mean() * 100, ((alpha > .05) & (core < .5)).mean() * 100, r[core > .9].mean()))
