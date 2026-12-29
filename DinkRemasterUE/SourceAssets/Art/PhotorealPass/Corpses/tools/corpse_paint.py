"""Repaint a drenched corpse so blood, skin, cloth and char read as different matter. The bake of build_gore.py gave the two
mothers one even glossy red from hair to hem (red plastic in the game). She stays red from head to foot as her 1997 picture;
the red is now thick and nearly black where it pools and round the wounds, a thin smeared film over pale skin on the face and
arms, dull and dark where the wool drank it, and (burnt house) charred at the hem. Works in the body's own space, so no seam
follows the UV islands. Maps only: BC and ORM; the mesh, its UVs and the normal map are untouched.
usage: corpse_paint.py <parts.npz> <BC in> <ORM in> <BC out> <ORM out> <seed> <char 0..1>"""
import sys, numpy as np
from PIL import Image
npz, bci, ormi, bco, ormo, seed, charred = sys.argv[1:8]; seed = int(seed); charred = float(charred)
d = np.load(npz); V, I, UV, part, NR = d['V'], d['I'], d['uv'], d['part'], d['N']
bc = np.asarray(Image.open(bci).convert('RGB'), np.float32) / 255; orm = np.asarray(Image.open(ormi).convert('RGB'), np.float32) / 255; S = bc.shape[0]
# ---- what each loose part is
tri = {k: (part[I[:, 0]] == k).sum() for k in np.unique(part[I[:, 0]])}
FLESH, SKIN, CLOTH, HAIR, SHOE = range(5); kind = {k: FLESH for k in tri}
for k, n in tri.items():
    q = V[part == k]; lo, hi = q.min(0), q.max(0)
    if n > 8000 or 1880 < n < 1960: kind[k] = SKIN
    elif n in (2248, 1508): kind[k] = HAIR
    elif n > 3000 or 690 < n < 720 or 430 < n < 460 and lo[0] > -.3: kind[k] = CLOTH
    elif 570 < n < 590 or n == 192: kind[k] = SHOE
    elif hi[0] < -.6: kind[k] = HAIR if n > 100 else SKIN
eyes = {k for k, n in tri.items() if n in (438, 436)}
# ---- position, normal and kind per texel
P = np.zeros((S, S, 3), np.float32); Nn = np.zeros((S, S, 3), np.float32); K = np.full((S, S), -1, np.int8)
for t, uv in zip(I, UV):
    k = part[t[0]]
    if k in eyes: continue
    x = uv[:, 0] * S - .5; y = (1 - uv[:, 1]) * S - .5
    x0, x1 = max(int(x.min()) - 1, 0), min(int(x.max()) + 2, S - 1); y0, y1 = max(int(y.min()) - 1, 0), min(int(y.max()) + 2, S - 1)
    gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1)); den = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
    if abs(den) < 1e-9: continue
    a = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / den; b = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / den; c = 1 - a - b
    m = (a > -.02) & (b > -.02) & (c > -.02)
    if not m.any(): continue
    w = np.stack([a[m], b[m], c[m]], 1).astype(np.float32); yy, xx = gy[m], gx[m]
    P[yy, xx] = w @ V[t]; Nn[yy, xx] = w @ NR[t]; K[yy, xx] = kind[k]
for _ in range(5):                                          # bleed past the island edges
    e = K < 0
    for ax, s in ((0, 1), (0, -1), (1, 1), (1, -1)):
        kk = np.roll(K, s, ax); m = e & (kk >= 0) & (K < 0); K[m] = kk[m]; P[m] = np.roll(P, s, ax)[m]; Nn[m] = np.roll(Nn, s, ax)[m]
M = K >= 0; p = P[M]; k = K[M]; NR_ = Nn[M]; up = NR_[:, 2]; src = bc[M]; so = orm[M]
# ---- solid noise
def vnoise(q, f, s):
    q = q * f + 100 + s * 7.31; i = np.floor(q).astype(np.int64); u = q - i; u = u * u * (3 - 2 * u); r = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = ((i[:, 0] + dx) * 73856093 ^ (i[:, 1] + dy) * 19349663 ^ (i[:, 2] + dz) * 83492791 ^ (seed * 2654435 + s * 9176)) & 0x7fffffff
                h = (h * 1103515245 + 12345) & 0x7fffffff; h = ((h >> 7) * 48271) & 0x7fffffff
                r = r + (h % 65536 / 65535.) * (u[:, 0] if dx else 1 - u[:, 0]) * (u[:, 1] if dy else 1 - u[:, 1]) * (u[:, 2] if dz else 1 - u[:, 2])
    return r.astype(np.float32)
def fbm(f, s, o=4): return sum(vnoise(p, f * 2.03 ** i, s + i) * .5 ** i for i in range(o)) / sum(.5 ** i for i in range(o))
def sm(a, b, t): t = np.clip((t - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
big, mid, fine = fbm(5, 1), fbm(16, 11), fbm(70, 21)
g = [i for i in tri if tri[i] == 188]; wc = np.concatenate([V[part == i] for i in g]) if g else V; c0 = wc.mean(0)     # the entrails lie round the wound
wound = np.exp(-(((p[:, :2] - c0[:2]) / .17) ** 2).sum(1)); low = 1 - sm(.0, .11, p[:, 2])
lum = src @ np.array([.3, .59, .11], np.float32)
det = np.clip(lum / max(np.median(lum), 1e-3), .72, 1.28)[:, None] ** .8                    # weave, pores and creases of the bake
c = lambda *v: np.array(v, np.float32) / 255
thick, clot, film = c(70, 7, 6), c(34, 7, 6), c(112, 24, 18)
cover = np.clip(.50 + 1.7 * (big - .5) + 1.1 * (mid - .5) + .55 * wound + .42 * low, 0, 1)      # how much blood lies there
out = src.copy(); rough = so[:, 1].copy()
def lay(m, base, wetbase, tr, r_dry, r_film, r_thick, open_):
    """blood on `base`: bare -> smeared film -> thick -> clotted"""
    cv = cover[m] - open_; f = sm(.10, .34, cv + .5 * (fine[m] - .5)); t = sm(.42, .72, cv + .35 * (fine[m] - .5)); q = sm(.80, 1.0, cv + .5 * (mid[m] - .5))
    col = base * (1 - f[:, None]) + wetbase * f[:, None]; col = col * (1 - t[:, None]) + tr * t[:, None]; col = col * (1 - q[:, None]) + clot * q[:, None]
    out[m] = col * det[m]; r = r_dry * (1 - f) + r_film * f; r = r * (1 - t) + r_thick * t; rough[m] = np.clip(r + .30 * q * (1 - .6 * low[m]) + .16 * (mid[m] - .5) + .12 * (fine[m] - .5), .12, .95)
m = k == SKIN
pale = c(196, 158, 138) * (1 + .10 * (big[m] - .5))[:, None]; lay(m, pale, np.minimum(pale * np.array([.64, .22, .17], np.float32), film + .05), thick * 1.1, .55, .42, .26, .06)
scalp = (k == SKIN) & (p[:, 0] < -.665) & (NR_[:, 0] < .25) if len(p) else m       # what shows of the scalp between the locks is hair, not skin
lay(scalp, c(74, 50, 32), c(54, 20, 14), c(36, 7, 6), .62, .48, .34, .10)
m = k == HAIR; lay(m, c(96, 70, 46), c(66, 24, 17), c(40, 6, 6), .55, .42, .30, .10)
m = k == CLOTH; lay(m, c(98, 28, 24), c(74, 15, 13), c(48, 9, 8), .88, .70, .54, .02)
m = k == SHOE; lay(m, c(70, 46, 30), c(62, 18, 13), c(44, 6, 6), .6, .42, .28, .12)
m = k == FLESH                                              # wound walls, ribs, entrails: keep their own colours, wet but not lacquered
out[m] = src[m] * (.86 + .4 * (mid[m] - .5))[:, None]; rough[m] = np.clip(so[m, 1] * .5 + .17 + .22 * (fine[m] - .5), .16, .6)
if charred:                                                 # the burnt house: hem, cuffs and hair scorched
    hem = sm(.35, .82, p[:, 0]); ch = sm(.60, .74, .36 * hem + .55 * big + .35 * mid + .10 * (charred - .22)) * (k != FLESH) * (.9 if charred else 0)
    ch = ch * np.where(k == SKIN, .55, 1); ash = sm(.62, .80, fine) * .10
    out = out * (1 - ch[:, None]) + (c(20, 16, 14) + ash[:, None]) * ch[:, None]; rough = rough * (1 - ch) + .88 * ch
B = bc.copy(); B[M] = np.clip(out, 0, 1); O = orm.copy(); O[..., 1][M] = rough; O[..., 2][M] = 0
Image.fromarray((B * 255 + .5).astype(np.uint8)).save(bco); Image.fromarray((O * 255 + .5).astype(np.uint8)).save(ormo)
print('corpse_paint', bco.split('/')[-1], {n: round(float((k == i).mean()), 2) for i, n in enumerate(('flesh', 'skin', 'cloth', 'hair', 'shoe'))}, 'rough', rough.min().round(2), rough.mean().round(2))
