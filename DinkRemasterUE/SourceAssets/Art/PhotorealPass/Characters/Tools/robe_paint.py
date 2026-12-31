"""Colour, normal and packed (occlusion, roughness, metal) map of a simulated garment from its bake maps."""
import numpy as np, sys, os
from PIL import Image
A = sys.argv[1:]; NAME = A[0]; C = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W = os.environ.get('DINK_ROBE_WORK') or os.path.join(C, '../../../../Saved/RobeWork'); os.makedirs(W, exist_ok=True); OUT = A[1] if len(A) > 1 else f'{W}/tex'; os.makedirs(OUT, exist_ok=True)
L = lambda k: np.load(f'{W}/maps/{NAME}_{k}.npy'); N, AO, POS, INF = (L(k).astype(np.float32) for k in ('N', 'AO', 'pos', 'inf')); ppm = float(L('ppm')[0]); SZ = N.shape[0]
LOOK = dict(OldMan=dict(cloth=(.150, .088, .050), hood=(.150, .088, .050), rope=(.44, .33, .19), fade=(.255, .175, .118), mud=(.105, .080, .058), dirt=.9, seed=7,
    patches=[('f', (.135, .47), (.058, .068), .13, (.115, .078, .055)), ('f', (-.115, .74), (.040, .046), -.2, (.175, .105, .06)), ('b', (-.13, .60), (.055, .05), .1, (.12, .07, .042)), ('s', (.375, 1.20), (.040, .055), .1, (.118, .08, .056))]))[NAME]
mask = N[..., 3] > .5; mask &= POS[..., 3] > .5; ii = np.nonzero(mask); P = POS[ii][:, :3]; dist = INF[ii][:, 0]; part = np.rint(INF[ii][:, 1]).astype(int); zz = INF[ii][:, 2]; rng = np.random.default_rng(LOOK['seed'])
print('texels', len(P), 'ppm', ppm)
sst = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
def vn(p, s, seed):      # value noise in the pattern's own space: no seams
    r = np.random.default_rng(seed); T = r.random((32, 32, 32)).astype(np.float32); q = p / s + 100.3 * (seed % 7 + 1); i = np.floor(q).astype(int); f = (q - i).astype(np.float32); f = f * f * (3 - 2 * f); o = 0
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1): o = o + (f[:, 0] if a else 1 - f[:, 0]) * (f[:, 1] if b else 1 - f[:, 1]) * (f[:, 2] if c else 1 - f[:, 2]) * T[(i[:, 0] + a) % 32, (i[:, 1] + b) % 32, (i[:, 2] + c) % 32]
    return o * 2 - 1
fbm = lambda s, seed, k=3: sum(vn(P, s / 2 ** i, seed + i) * .5 ** i for i in range(k)) / sum(.5 ** i for i in range(k))
def full(v, fill=0.): a = np.full((SZ, SZ) + v.shape[1:], fill, np.float32); a[ii] = v; return a
def blur(a, s):      # masked gaussian by boxes
    m = mask.astype(np.float32); m = m[..., None] if a.ndim == 3 else m; a = a * m
    def box(x, r):
        for ax in (0, 1): c = np.cumsum(np.concatenate([np.zeros_like(np.take(x, [0], ax)), x], ax), ax); n = x.shape[ax]; hi = np.minimum(np.arange(n) + r + 1, n); lo = np.maximum(np.arange(n) - r, 0); x = (np.take(c, hi, ax) - np.take(c, lo, ax)) / (2 * r + 1)
        return x
    r = max(1, int(s)); x, y = a.astype(np.float64), m.astype(np.float64)
    for _ in range(3): x, y = box(x, r), box(y, r)
    return (x / np.maximum(y, 1e-4)).astype(np.float32)
rope = part >= 3; cane = part == 4
# ---- normal of the folds; a texel that looks into the cloth is a bake through a fold: flat again
n = N[..., :3] * 2 - 1; bad = (n[..., 2] < .25) & mask; print('bad normals', int(bad.sum())); g = np.zeros((SZ, SZ), np.float32)
b4 = blur(bad.astype(np.float32), 3) > .02; n[b4 & mask] = [0, 0, 1]; n = np.where(b4[..., None], blur(n, 4), n); n[~mask] = [0, 0, 1]
# ---- wool: fuzz, slubs along the grain, a trace of the weave
tex = np.random.default_rng(5); fz = tex.normal(size=(SZ, SZ)).astype(np.float32); im = lambda a: np.asarray(a, np.float32)
def smear(a, ky, kx):
    c = np.zeros((SZ, SZ), np.float32); c[:ky, :kx] = 1 / (ky * kx); o = np.fft.irfft2(np.fft.rfft2(a) * np.fft.rfft2(c), s=a.shape); return im(o / o.std())
warp = smear(fz, 34, 2); weft = smear(tex.normal(size=(SZ, SZ)), 2, 26); fuzz = smear(tex.normal(size=(SZ, SZ)), 2, 2); clump = smear(tex.normal(size=(SZ, SZ)), 9, 7)
wool = (.42 * warp + .36 * weft + .5 * fuzz + .45 * clump)[ii]; h = np.where(rope, .10 * fuzz[ii], .075 * wool)      # millimetres
# ---- colour
C = lambda c: np.array(c, np.float32)[None]; base = np.where((part == 2)[:, None], C(LOOK['hood']), C(LOOK['cloth'])); base = np.where(rope[:, None], C(LOOK['rope']), base)
big = fbm(.33, 11); mid = fbm(.06, 21); col = base * (1 + .20 * big + .10 * mid + .055 * wool)[:, None]
nz = blur(n[..., :2], 6); div = (np.gradient(nz[..., 0], axis=1) - np.gradient(nz[..., 1], axis=0)); ridge = blur(div, 5)[ii]; ridge = ridge / (np.abs(ridge).std() + 1e-6); cloth = ~rope
fade = np.clip(.16 + .30 * big + .24 * np.clip(ridge, -1, 2) + .35 * sst(1.25, 1.55, zz) + .25 * (part == 2), 0, .85) * cloth
col = col * (1 - .62 * fade[:, None]) + .62 * fade[:, None] * C(LOOK['fade']) * (1 + .06 * wool[:, None])
rough = .90 + .03 * mid - .02 * fade
# patches with whip stitches
for side, (cx, cz), (rx, rz), ang, pc in LOOK['patches']:
    sel = cloth & (part == 0) & ((P[:, 1] < -.10) if side == 'f' else (P[:, 1] > .07) if side == 'b' else (P[:, 1] > .0)); q = np.stack([P[:, 0] - cx, P[:, 2] - cz], 1); ca, sa = np.cos(ang), np.sin(ang); q = q @ np.array([[ca, -sa], [sa, ca]]); wob = .004 * vn(P, .03, 77)
    e = np.maximum(np.abs(q[:, 0]) - rx, np.abs(q[:, 1]) - rz) + wob; ins = sel & (e < 0); col[ins] = (C(pc) * (1 + .16 * mid[:, None] + .08 * wool[:, None]))[ins]; h[sel] += (.9 * sst(.0006, -.0018, e))[sel]; col[sel] *= (1 - .45 * np.exp(-((e - .001) / .0022) ** 2))[sel, None]
    al = np.where(np.abs(q[:, 0]) - rx > np.abs(q[:, 1]) - rz, q[:, 1], q[:, 0]); ph = np.abs(((al / .0105 + .25 * np.sin(al * 90)) % 1) - .5); st = np.exp(-(ph / .13) ** 4) * sst(.0052, .0036, np.abs(e + .0008)); col[sel] = (col * (1 - st[:, None]) + st[:, None] * C((.21, .165, .11)))[sel]; h[sel] += (.55 * st)[sel]
# hem: turned up and sewn, worn at the very edge
hem = cloth & (part < 2) & (dist < .05); w_ = np.where(part == 1, .016, .022); ln = np.exp(-((dist - w_) / .0016) ** 2); along = (P[:, 0] * np.cos(3) + np.arctan2(P[:, 1] + .03, P[:, 0]) * .27); dash = (np.abs((along / .0085) % 1 - .5) < .30)
h[hem] += (.75 * sst(w_ + .002, w_ - .001, dist) - .55 * ln)[hem]; col[hem] *= (1 - .30 * ln - .12 * sst(w_, w_ - .004, dist) * 0)[hem, None]; sd = (ln * dash)[:, None] * .5; col[hem] = (col * (1 - sd) + sd * C((.20, .15, .10)))[hem]; h[hem] += (.45 * ln * dash)[hem]
edge = np.exp(-dist / .0035) * (.6 + .4 * vn(P, .012, 31)) * (part < 2) * cloth; col = col * (1 - .5 * edge[:, None]) + .5 * edge[:, None] * C(LOOK['fade'])
# dirt of the road at the hem, grease on the cuffs and at the belly
d_ = LOOK['dirt']; mud = d_ * (part == 0) * np.clip(sst(.52, .12, P[:, 2] + .13 * fbm(.10, 41, 4)) * 1.15, 0, 1) * (np.abs(P[:, 0]) < .40); spl = d_ * (part == 0) * sst(.35, .62, vn(P, .011, 51)) * sst(.62, .2, P[:, 2]) * .7; m_ = np.clip(np.maximum(mud * (.72 + .28 * vn(P, .02, 53)), spl), 0, .92)[:, None]
col = col * (1 - m_) + m_ * C(LOOK['mud']) * (1 + .25 * vn(P, .008, 57)[:, None]); h += .14 * m_[:, 0] * vn(P, .004, 59); rough = rough * (1 - .3 * m_[:, 0]) + .3 * m_[:, 0] * .97
cuff = (part == 0) * (np.abs(P[:, 0]) > .33) * np.exp(-dist / .035); col *= (1 - .38 * cuff)[:, None]; rough -= .10 * cuff
col[rope] *= (1 + .10 * fuzz[ii][rope] + .18 * vn(P, .05, 61)[rope])[:, None]
if cane.any():      # ash wood with the bark off, dark in its grooves, polished by the hand, an iron shoe at the foot
    zc = zz; ring = np.sin(P[:, 0] * 900 + 6 * vn(P, .02, 71)); wood = C((.215, .135, .072)) * (1 + .22 * vn(P, .012, 73) + .16 * vn(P * [1, 1, .15], .0022, 75) + .10 * vn(P, .05, 77))[:, None]; gl = np.clip(-ridge, 0, 2)[:, None]; col = np.where(cane[:, None], wood * (1 - .28 * gl), col); rough = np.where(cane, .62 + .10 * vn(P, .02, 79), rough); h = np.where(cane, .10 * vn(P * [1, 1, .15], .0016, 81), h)
ao = AO[..., 0]; aos = blur(ao, 2)[ii]; ao_ = np.clip(.42 + .58 * np.clip(aos * 1.25, 0, 1), 0, 1); col *= (.62 + .38 * np.clip(aos * 1.3, 0, 1))[:, None]      # the gathers hold a little dirt and shade of their own
H = full(h) / 1000 * ppm; H = np.where(mask, H, blur(H, 3)); dx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) / 2; dy = (np.roll(H, 1, 0) - np.roll(H, -1, 0)) / 2      # rows run down, v runs up
gm = blur(mask.astype(np.float32), 1); n2 = np.stack([n[..., 0] / np.maximum(n[..., 2], .2) - dx, n[..., 1] / np.maximum(n[..., 2], .2) - dy, np.ones_like(dx)], -1); n2 /= np.linalg.norm(n2, axis=-1, keepdims=True)
def gutter(a):      # colours grow over the empty part of the sheet
    o = a.copy(); k = mask.copy()
    for s in (1, 1, 1, 1, 2, 2, 4, 4, 8, 16, 32, 64, 128):
        for dy_, dx_ in ((0, s), (0, -s), (s, 0), (-s, 0)): r = np.roll(k, (dy_, dx_), (0, 1)) & ~k; o[r] = np.roll(o, (dy_, dx_), (0, 1))[r]; k |= r
    return o
srgb = lambda x: np.where(x <= .0031308, 12.92 * x, 1.055 * np.clip(x, 1e-6, 1) ** (1 / 2.4) - .055)
def save(k, a): Image.fromarray((np.clip(gutter(a), 0, 1) * 255 + .5).astype(np.uint8)).save(f'{OUT}/T_{NAME}_PR_Outfit_{k}.png', optimize=True)
save('BC', srgb(full(np.clip(col, .004, .9)))); save('N', n2 * .5 + .5); save('ORM', full(np.stack([ao_, np.clip(rough, .5, 1), np.zeros_like(ao_)], 1))); print('painted', col.mean(0))
