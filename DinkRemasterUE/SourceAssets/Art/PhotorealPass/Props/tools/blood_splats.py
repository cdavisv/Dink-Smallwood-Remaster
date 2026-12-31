"""The four blood splats every hit leaves (T_Decal_BloodSplat, 2 x 2 atlas, 2048 px; one cell is about 0.9 m).

Blood that fell or was flung on soil: a small torn pool that broke up as it landed, secondary spatter thrown out of it (many
fine drops, few large ones, the longer the further they flew), satellite drops round the large ones, and a stain where the
ground drank it. The first set was a smooth lobed blob with curled tails and a mirror finish: it read as a red sticker.
Cells: 0 and 3 fell straight down, 1 and 2 were flung (longer to one side).    python3 -I decals.py writes them.

pool() is the same blood in quantity, for the ground under the dead: puddles that ran together, a torn rim with fingers, standing
blood dark in the hollows, thin and brighter where it spread, a stain in the soil round it, thrown drops out to twice its width.
    python3 -I blood_splats.py   writes the pools of the pillbug, the burst and the severed-head puddle (corpse_blood.py the others)
"""
import os
import numpy as np
from PIL import Image

C = 1024


def field(rng, n, beta, lo=1.0):
    """Noise with a power-law spectrum, 0 mean, unit deviation; tiles."""
    f = np.hypot(np.fft.fftfreq(n)[:, None], np.fft.rfftfreq(n)[None]) * n; s = np.where(f < lo, 0, np.maximum(f, 1.0) ** (-beta / 2))
    a = np.fft.irfft2(np.fft.rfft2(rng.standard_normal((n, n))) * s, (n, n)); return ((a - a.mean()) / a.std()).astype(np.float32)


def ss(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def blur(a, r):
    f2 = np.fft.fftfreq(a.shape[0])[:, None] ** 2 + np.fft.rfftfreq(a.shape[1])[None] ** 2
    return np.fft.irfft2(np.fft.rfft2(a) * np.exp(-2 * (np.pi * r) ** 2 * f2), a.shape).astype(np.float32)


def splat(rng, flung):
    """Film thickness of one splat, 0..1 and a little over in the pool."""
    h = np.zeros((C, C), np.float32); wob = [field(rng, C, 3.4, 9) for _ in range(2)]; fine = field(rng, C, 3.0, 40)
    y, x = np.mgrid[0:C, 0:C].astype(np.float32); X, Y = x + 6 * wob[0] + 1.4 * fine, y + 6 * wob[1] - 1.4 * fine      # surface tension is never even
    c0 = np.array([C / 2, C / 2]) + rng.uniform(-20, 20, 2); aim = rng.uniform(0, 2 * np.pi); ax = np.array([np.cos(aim), np.sin(aim)])
    if flung: c0 = c0 - ax * 130

    def drop(p, r, ang, stretch, thick, tail=0.0):
        """One drop: an ellipse along its flight, blunt where it hit and drawn out where it slid on."""
        R = int(r * stretch * (1 + tail) * 1.6 + 26); i0, i1, j0, j1 = int(max(0, p[1] - R)), int(min(C, p[1] + R)), int(max(0, p[0] - R)), int(min(C, p[0] + R))
        if i1 <= i0 or j1 <= j0: return
        dx, dy = X[i0:i1, j0:j1] - p[0], Y[i0:i1, j0:j1] - p[1]; u = dx * np.cos(ang) + dy * np.sin(ang); v = -dx * np.sin(ang) + dy * np.cos(ang)
        L = r * stretch; back = np.where(u > 0, L * (1 + tail), L * .8); w = r * np.where(u > 0, np.clip(1 - .55 * tail * np.clip(u / np.maximum(L * (1 + tail), 1), 0, 1), .15, 1), 1)
        q = 1 - np.sqrt((u / back) ** 2 + (v / w) ** 2); np.maximum(h[i0:i1, j0:j1], thick * ss(q * r, -.8, max(2.0, .55 * r)), out=h[i0:i1, j0:j1])

    # the pool: overlapping puddles of unlike size, torn at the rim, with dry ground left standing in it
    size = rng.uniform(118, 142) * (.82 if flung else 1.0); q = np.full((C, C), -1e3, np.float32)
    for k in range(int(rng.integers(6, 9))):
        a = rng.uniform(0, 2 * np.pi); d = 0 if k == 0 else size * rng.uniform(.45, 1.15); o = c0 + d * np.array([np.cos(a), np.sin(a)]) + (ax * d * rng.uniform(.1, .7) if flung else 0)
        r = size * (1.0 if k == 0 else rng.uniform(.28, .62)); e = rng.uniform(.75, 1.3); t = rng.uniform(0, np.pi)
        dx, dy = X - o[0], Y - o[1]; u, v = dx * np.cos(t) + dy * np.sin(t), -dx * np.sin(t) + dy * np.cos(t); s = r - np.sqrt((u * e) ** 2 + (v / e) ** 2)
        k_ = 16.0; m = np.clip(.5 + .5 * (s - q) / k_, 0, 1); q = q * (1 - m) + s * m + k_ * m * (1 - m)
    q += 15 * field(rng, C, 3.0, 8) + 4 * fine; h = np.maximum(h, 1.05 * ss(q, -1.5, 26))

    # spatter: count falls and drops lengthen with the distance; most are specks
    n = 420 if flung else 340
    for _ in range(n):
        d = size * (.95 + rng.gamma(1.6, .45)); a = aim + rng.normal(0, .42) if flung and rng.random() < .8 else rng.uniform(0, 2 * np.pi)
        if flung: d *= 1.35 if abs(np.angle(np.exp(1j * (a - aim)))) < 1 else .75
        r = float(np.clip(1.6 + rng.pareto(1.5) * 2.2, 1.6, 22)) * (1.15 - .25 * min(1, d / (4 * size))); p = c0 + d * np.array([np.cos(a), np.sin(a)])
        if not (r * 3 + 16 < p[0] < C - r * 3 - 16 and r * 3 + 16 < p[1] < C - r * 3 - 16): continue
        st = 1 + min(1.6, .32 * d / size * rng.uniform(.3, 1.4)); drop(p, r, a + rng.normal(0, .16), st, rng.uniform(.45, .85) if r < 5 else rng.uniform(.7, 1), tail=rng.uniform(0, .7) if r > 3 else 0)
        if r > 6:
            for _ in range(int(rng.integers(3, 9))):
                b = a + rng.normal(0, .9); e = r * rng.uniform(1.5, 3.4); drop(p + e * np.array([np.cos(b), np.sin(b)]), rng.uniform(1.1, 2.6), b, rng.uniform(1, 1.8), .55)
    # jets: blood squeezed out of the pool ran in broken lines, never in one smooth tail
    for _ in range(int(rng.integers(7, 12))):
        a = aim + rng.normal(0, .5) if flung and rng.random() < .75 else rng.uniform(0, 2 * np.pi); d = size * rng.uniform(.8, 1.05); r = rng.uniform(6, 13)
        for _ in range(int(rng.integers(3, 8))):
            p = c0 + d * np.array([np.cos(a), np.sin(a)]) + rng.normal(0, 2.5, 2)
            if 40 < p[0] < C - 40 and 40 < p[1] < C - 40: drop(p, r, a, rng.uniform(1.5, 3.2), .85, tail=.6)
            d += r * rng.uniform(2.2, 6); r *= rng.uniform(.62, .95)
            if r < 1.4: break
    edge = ss(np.minimum(np.minimum(x, C - 1 - x), np.minimum(y, C - 1 - y)), 3, 24); return h * edge, edge


def paint(seed=825):
    """(colour linear, alpha, normal 0..1, occlusion/roughness/metal) of the atlas."""
    rng = np.random.default_rng(seed); n = 2 * C; H = np.zeros((n, n), np.float32); S = np.zeros_like(H)
    for k in range(4):
        i, j = (k % 2) * C, (k // 2) * C; h, edge = splat(rng, k in (1, 2)); H[j:j + C, i:i + C] = h
        S[j:j + C, i:i + C] = np.clip(blur(np.clip(h, 0, 1), 9) * 1.15, 0, 1) * edge                        # what the ground drank
    big, mid, grain = field(rng, n, 2.4, 8), field(rng, n, 2.0, 40), field(rng, n, .8, 160)
    T = np.clip(H * (1 + .16 * big + .05 * mid), 0, 1.3); film = ss(H, .10, .42); soak = ss(S + .07 * mid + .04 * grain, .10, .62) * (S > .02)
    thin, body, deep, dry = (np.array(c) for c in ((.150, .0085, .0060), (.082, .0040, .0034), (.030, .0022, .0020), (.052, .0095, .0060)))
    m = ss(T, .15, .65)[..., None]; col = thin + (body - thin) * m; col = col + (deep - col) * ss(T, .62, 1.12)[..., None]
    rim = np.clip(film - ss(H, .42, .8), 0, 1); col = col + (dry - col) * (np.clip(.45 * rim + .35 * ss(mid, .6, 1.8), 0, 1) * (1 - .6 * ss(T, .8, 1.1)))[..., None]     # dries from the rim in
    col = dry + (col - dry) * film[..., None]; col = col * np.clip(1 + .10 * mid + .10 * grain, .6, 1.4)[..., None]
    alpha = np.clip(np.maximum(film * (.86 + .12 * ss(T, .3, .8)), .55 * soak), 0, 1)
    rough = .74 - .30 * ss(T, .45, 1.0) + .05 * mid + .04 * grain; rough = np.clip(np.where(film > .02, rough, .85), .38, .92)                                     # damp, not lacquer
    hh = blur(ss(H, .05, .9), 1.6) + .012 * mid; gy, gx = np.gradient(hh); N = np.stack([-gx * 7, gy * 7, np.ones_like(hh)], -1); N /= np.linalg.norm(N, axis=2)[..., None]
    return col, alpha, N * .5 + .5, np.stack([np.ones_like(rough), rough, np.zeros_like(rough)], -1)


def pool(seed, n=2048, stretch=1.25, reach=.40, drops=900, jets=34, long=1.5):
    """RGBA sRGB float picture (n x n) of a pool under a body, +X along it. stretch = width / height of the decal it is shown on
    (the picture is squeezed by it), reach = half length of the pool as a share of the width, long = its length / breadth."""
    rng = np.random.default_rng(seed * 7 + 3); W = int(round(n * stretch)); H = n; y, x = np.mgrid[0:H, 0:W].astype(np.float32); s = W / 2560.0
    F = lambda beta, lo: field(rng, W, beta, lo)[:H, :W]                                                    # noqa: E731
    big, mid, fine, grain = F(3.4, 5), F(3.4, 14), F(3.0, 60), F(.8, 260); X, Y = x + 16 * s * big + 5 * s * mid + 1.2 * s * fine, y + 16 * s * F(3.4, 5) - 5 * s * mid + 1.2 * s * F(2.8, 60)
    c = np.array([W / 2, H / 2]); L = reach * W; q = np.full((H, W), -1e4, np.float32)
    spots = [(0, 0, .60)] + [(np.cos(a) * d, np.sin(a) * d, r) for a, d, r in zip(np.arange(11) * 2.399963 + rng.uniform(0, 6.28), rng.uniform(.42, .80, 11), rng.uniform(.17, .36, 11))]
    for u0, v0, r in spots:                                                                             # puddles run together where they touch
        e = rng.uniform(.85, 1.2); d = r * L - np.sqrt(((X - c[0] - u0 * L) * e) ** 2 + (((Y - c[1]) * long - v0 * L) / e) ** 2); k = .07 * L
        m = np.clip(.5 + .5 * (d - q) / k, 0, 1); q = q * (1 - m) + d * m + k * m * (1 - m)
    q += .050 * L * big + .026 * L * mid + .005 * L * fine; film = ss(q, -1.2 * s, 3.5 * s); depth = np.clip(q / (.30 * L), 0, 1)
    h = np.zeros((H, W), np.float32)

    def drop(px, py, r, a, st, tail):
        R = int(r * st * (1 + tail) * 1.5 + 34 * s); i0, i1, j0, j1 = int(max(0, py - R)), int(min(H, py + R)), int(max(0, px - R)), int(min(W, px + R))
        if i1 <= i0 or j1 <= j0: return
        g = min(1.0, r / (22 * s)); dx = x[i0:i1, j0:j1] + g * (X[i0:i1, j0:j1] - x[i0:i1, j0:j1] - ox) - px; dy = y[i0:i1, j0:j1] + g * (Y[i0:i1, j0:j1] - y[i0:i1, j0:j1] - oy) - py
        u = dx * np.cos(a) + dy * np.sin(a); v = -dx * np.sin(a) + dy * np.cos(a); B = r * st; t = np.clip(u / (B * (1 + tail)), 0, 1)
        d = 1 - np.sqrt((u / np.where(u > 0, B * (1 + tail), B * .8)) ** 2 + (v / (r * (1 - .6 * tail * t))) ** 2); np.maximum(h[i0:i1, j0:j1], ss(d * r, -.7, max(1.6, .4 * r)), out=h[i0:i1, j0:j1])

    def rim(a):                                                                                         # where the pool ends along a ray
        t = np.linspace(.2, 1.35, 140) * L; i = np.clip((c[1] + np.sin(a) * t / long).astype(int), 0, H - 1); j = np.clip((c[0] + np.cos(a) * t).astype(int), 0, W - 1); w = np.nonzero(q[i, j] > 0)[0]
        return t[w[-1]] if len(w) else .5 * L
    lim = lambda px, py, r: r * 4 < px < W - r * 4 and r * 4 < py < H - r * 4                                 # noqa: E731
    for k in range(drops):
        a = rng.uniform(0, 2 * np.pi); e = rim(a) + L * (.02 + rng.gamma(1.25, .15)); r = float(np.clip(1.5 + rng.pareto(1.45) * 2.6, 1.5, 24)) * s
        px, py = c[0] + np.cos(a) * e, c[1] + np.sin(a) * e / long; f = np.arctan2(np.sin(a) / long, np.cos(a)) + rng.normal(0, .15)
        i, j = int(np.clip(py, 0, H - 1)), int(np.clip(px, 0, W - 1)); ox, oy = X[i, j] - x[i, j], Y[i, j] - y[i, j]
        if lim(px, py, r): drop(px, py, r, f, 1 + rng.gamma(1.2, .35), rng.uniform(0, .8) if r > 4 * s else 0)
    for k in range(jets):                                                                               # fingers that broke up into beads as they ran out
        a = rng.uniform(0, 2 * np.pi); e = rim(a) - .02 * L; r = rng.uniform(8, 20) * s; f = np.arctan2(np.sin(a) / long, np.cos(a))
        for _ in range(int(rng.integers(3, 9))):
            px, py = c[0] + np.cos(a) * e + rng.normal(0, 3 * s), c[1] + np.sin(a) * e / long + rng.normal(0, 3 * s); i, j = int(np.clip(py, 0, H - 1)), int(np.clip(px, 0, W - 1)); ox, oy = X[i, j] - x[i, j], Y[i, j] - y[i, j]
            if lim(px, py, r): drop(px, py, r, f, rng.uniform(1.4, 3), .5)
            e += r * rng.uniform(1.6, 5.5); r *= rng.uniform(.6, .92)
            if r < 1.6 * s: break
    cover = np.maximum(film, h * (.80 + .15 * ss(mid, -1, 1))); wet = np.maximum(film, h)
    S = np.zeros((W, W), np.float32); S[:H] = wet; stain = np.clip(1.3 * blur(S, 15 * s)[:H] + .06 * mid + .05 * grain - .10, 0, 1) * ss(blur(S, 26 * s)[:H], .015, .10)
    thin, body, deep, dry = (np.array(v) for v in ((.150, .0085, .0060), (.090, .0042, .0036), (.026, .0021, .0019), (.052, .0095, .0060)))
    t = np.clip(.16 + depth * 1.05 + .10 * big + .05 * mid, 0, 1.3) * film + .35 * h * (1 - film)
    col = thin + (body - thin) * ss(t, .05, .36)[..., None]; col = col + (deep - col) * .92 * ss(t, .30, 1.12)[..., None]
    edge = ss(q, -2 * s, 4 * s) * (1 - ss(q, 6 * s, 26 * s)); col = col + (dry - col) * np.clip(.65 * edge + .30 * ss(mid, .7, 1.9) * film * (1 - ss(t, .6, 1)), 0, 1)[..., None]
    col = dry + (col - dry) * ss(wet, .1, .6)[..., None]; col = col * np.clip(1 + .10 * mid + .07 * fine + .08 * grain, .55, 1.5)[..., None]
    alpha = np.clip(np.maximum(cover * (.88 + .10 * ss(t, .2, .7)), .55 * stain), 0, 1) * ss(np.minimum(np.minimum(x, W - 1 - x), np.minimum(y, H - 1 - y)), 2, 30)
    rgb = np.where(col <= .0031308, col * 12.92, 1.055 * np.clip(col, 1e-7, 1) ** (1 / 2.4) - .055); out = np.dstack([rgb, alpha]).astype(np.float32)
    if W != n: out = np.dstack([np.asarray(Image.fromarray(out[..., k]).resize((n, n), Image.BOX if W > n else Image.BICUBIC)) for k in range(4)])
    return np.clip(out, 0, 1)


def write(a, path):
    Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8), 'RGBA').save(path, optimize=True); print(os.path.basename(path), a.shape[1], 'px, covers %.0f%%' % (100 * float((a[..., 3] > .5).mean())))


if __name__ == '__main__':
    P = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__)))) + '/Creatures/'
    write(pool(164, 1024, 1.0, .20, 1500, 60, 1.05), P + 'Gore/Textures/T_BloodBurst_BC.png'); write(pool(121, 1024, 1.0, .30, 160, 12, 1.1), P + 'Gore/Textures/T_BloodPuddle_BC.png')
    # the pillbug: pillbug.py renders its guts from above into the picture; they stay (pale: green over a quarter of the red), the blood round them is this one
    f = P + 'Pillbug/Textures/T_Pillbug_BloodPool_BC.png'; b = pool(141, 2048, 1.0, .33, 900, 34, 1.15)
    old = np.asarray(Image.open(f).convert('RGBA').resize((2048, 2048), Image.LANCZOS), np.float32) / 255; g = blur(((old[..., 1] > .26) & (old[..., 1] > .38 * old[..., 0]) & (old[..., 3] > .8)).astype(np.float32), 2.2)
    g = ss(g, .25, .7)[..., None]; b[..., :3] += (old[..., :3] * .8 - b[..., :3]) * g; b[..., 3:] = np.maximum(b[..., 3:], g); write(b, f)
