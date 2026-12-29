"""Break the even lacquer of the blood on a corpse (all bodies but the two mothers, who are repainted by corpse_paint.py): where the
bake is blood it gets thick dark runs, thinner brighter smears and dry matt skins, in the body's own space. Skin, cloth and gear
that carry no blood are untouched. Always from the originals.
usage: corpse_wet.py <parts.npz> <BC in> <ORM in> <BC out> <ORM out> <seed>"""
import sys, numpy as np
from PIL import Image
npz, bci, ormi, bco, ormo, seed = sys.argv[1:7]; seed = int(seed)
d = np.load(npz); V, I, UV = d['V'], d['I'], d['uv']; bim = Image.open(bci); al = bim.getchannel('A') if bim.mode == 'RGBA' else None
bc = np.asarray(bim.convert('RGB'), np.float32) / 255; orm = np.asarray(Image.open(ormi).convert('RGB'), np.float32) / 255; S = bc.shape[0]; assert orm.shape[0] == S
P = np.zeros((S, S, 3), np.float32); K = np.zeros((S, S), bool)
for t, uv in zip(I, UV):
    x = uv[:, 0] * S - .5; y = (1 - uv[:, 1]) * S - .5; x0, x1 = max(int(x.min()) - 1, 0), min(int(x.max()) + 2, S - 1); y0, y1 = max(int(y.min()) - 1, 0), min(int(y.max()) + 2, S - 1)
    if x1 < x0 or y1 < y0: continue
    gx, gy = np.meshgrid(np.arange(x0, x1 + 1), np.arange(y0, y1 + 1)); den = (y[1] - y[2]) * (x[0] - x[2]) + (x[2] - x[1]) * (y[0] - y[2])
    if abs(den) < 1e-9: continue
    a = ((y[1] - y[2]) * (gx - x[2]) + (x[2] - x[1]) * (gy - y[2])) / den; b = ((y[2] - y[0]) * (gx - x[2]) + (x[0] - x[2]) * (gy - y[2])) / den; c = 1 - a - b; m = (a > -.02) & (b > -.02) & (c > -.02)
    if m.any(): P[gy[m], gx[m]] = np.stack([a[m], b[m], c[m]], 1).astype(np.float32) @ V[t]; K[gy[m], gx[m]] = True
for _ in range(5):
    e = ~K; new = K.copy()
    for ax, s in ((0, 1), (0, -1), (1, 1), (1, -1)):
        kk = np.roll(K, s, ax); m = e & kk & ~new; P[m] = np.roll(P, s, ax)[m]; new |= m
    K = new
p = P[K]; src = bc[K]
def vnoise(q, f, s):
    q = q * f + 100 + s * 7.31; i = np.floor(q).astype(np.int64); u = q - i; u = u * u * (3 - 2 * u); r = 0
    for dx in (0, 1):
        for dy in (0, 1):
            for dz in (0, 1):
                h = ((i[:, 0] + dx) * 73856093 ^ (i[:, 1] + dy) * 19349663 ^ (i[:, 2] + dz) * 83492791 ^ (seed * 2654435 + s * 9176)) & 0x7fffffff
                h = (h * 1103515245 + 12345) & 0x7fffffff; h = ((h >> 7) * 48271) & 0x7fffffff
                r = r + (h % 65536 / 65535.) * (u[:, 0] if dx else 1 - u[:, 0]) * (u[:, 1] if dy else 1 - u[:, 1]) * (u[:, 2] if dz else 1 - u[:, 2])
    return r.astype(np.float32)
fbm = lambda f, s, o=4: sum(vnoise(p, f * 2.03 ** i, s + i) * .5 ** i for i in range(o)) / sum(.5 ** i for i in range(o))
def sm(a, b, t): t = np.clip((t - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)
mx, mn = src.max(1), src.min(1); sat = (mx - mn) / np.maximum(mx, 1e-3)
blood = sm(.55, .75, sat) * (src[:, 0] >= mx - 1e-4) * (1 - sm(.55, .75, mx)) * (1 - sm(.05, .14, np.abs(src[:, 1] - src[:, 2]))) * sm(.0, .12, 1 - src[:, 1] / np.maximum(src[:, 0], 1e-3) - .45)
big, mid, fine = fbm(7, 1), fbm(22, 11), fbm(80, 21); t = np.clip(.5 + 1.9 * (big - .5) + 1.2 * (mid - .5) + .5 * (fine - .5), 0, 1)      # 0 thin smear .. 1 thick, clotted
thin = np.minimum(src * np.array([1.55, 1.9, 1.7], np.float32) + np.array([.07, .025, .018], np.float32), .52); clot = src * np.array([.55, .7, .75], np.float32)
col = src + (thin - src) * (1 - sm(.18, .50, t))[:, None]; col = col + (clot - col) * sm(.58, .86, t)[:, None]
out = src + (col - src) * blood[:, None]; r = orm[K][:, 1]; rb = np.clip(.46 - .20 * sm(.30, .62, t) + .26 * sm(.74, .95, t) + .20 * (fine - .5) + .12 * (mid - .5), .16, .8)
R = r + (np.maximum(rb, r) - r) * blood
B = bc.copy(); B[K] = np.clip(out, 0, 1); O = orm.copy(); O[..., 1][K] = R; im = Image.fromarray((B * 255 + .5).astype(np.uint8))
if al: im.putalpha(al)
im.save(bco); Image.fromarray((O * 255 + .5).astype(np.uint8)).save(ormo); print('corpse_wet', bco.split('/')[-1], 'blood %.0f%% rough %.2f -> %.2f' % (blood.mean() * 100, (r * blood).sum() / blood.sum(), (R * blood).sum() / blood.sum()))
