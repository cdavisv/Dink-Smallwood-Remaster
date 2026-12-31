"""Woven cloth, rag rug and window-pane textures of the room furnishings. All procedural, no source images.
  python3 -I textures.py        writes Textures/T_Room_*_{BC,N,ORM}.png (normals OpenGL, green up)"""
import os
import numpy as np
from PIL import Image

OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'Textures')
rng = np.random.default_rng(1997)


def noise(h, w, cells, seed, octaves=4):
    r = np.random.default_rng(seed); out = np.zeros((h, w)); amp = 1.0; total = 0.0
    for o in range(octaves):
        c = cells * 2 ** o; g = r.uniform(-1, 1, (c + 1, c + 1))
        y = np.linspace(0, c, h, endpoint=False); x = np.linspace(0, c, w, endpoint=False)
        yi, xi = y.astype(int), x.astype(int); fy, fx = y - yi, x - xi
        fy = (fy * fy * (3 - 2 * fy))[:, None]; fx = (fx * fx * (3 - 2 * fx))[None, :]
        a = g[np.ix_(yi, xi)]; b = g[np.ix_(yi, xi + 1)]; c_ = g[np.ix_(yi + 1, xi)]; d = g[np.ix_(yi + 1, xi + 1)]
        out += amp * ((a * (1 - fx) + b * fx) * (1 - fy) + (c_ * (1 - fx) + d * fx) * fy); total += amp; amp *= 0.5
    return out / total


def save(name, rgb, height, rough, strength):
    h, w = height.shape
    gy, gx = np.gradient(height); gx, gy = gx * strength, gy * strength
    n = np.stack([-gx, gy, np.ones_like(gx)], -1); n /= np.linalg.norm(n, axis=-1, keepdims=True)
    lo = np.percentile(height, 2); hi = np.percentile(height, 98); ao = np.clip(0.55 + 0.45 * (height - lo) / (hi - lo + 1e-6), 0, 1)
    to8 = lambda a: (np.clip(a, 0, 1) * 255 + 0.5).astype(np.uint8)
    Image.fromarray(to8(rgb)).save(f'{OUT}/T_Room_{name}_BC.png', optimize=True)
    Image.fromarray(to8(n * 0.5 + 0.5)).save(f'{OUT}/T_Room_{name}_N.png', optimize=True)
    Image.fromarray(to8(np.stack([ao, rough, np.zeros_like(ao)], -1))).save(f'{OUT}/T_Room_{name}_ORM.png', optimize=True)


# sRGB plant dyes on wool: madder, weld, woad, walnut, undyed
MADDER, WELD, WOAD, WALNUT, CREAM, GREEN = [np.array(c) / 255 for c in ((122, 44, 32), (168, 128, 58), (52, 68, 92), (66, 46, 34), (186, 170, 136), (78, 86, 50))]


def weave(h, w, warp, weft, seed):
    """weft-faced tapestry weave: rows of rounded weft beats over a hidden warp"""
    y, x = np.mgrid[0:h, 0:w]
    row = y / weft; col = x / warp; r = row.astype(int); c = col.astype(int)
    beat = np.sin(np.pi * (row % 1)); over = 0.5 + 0.5 * np.cos(2 * np.pi * (col + 0.5 * (r % 2)))
    height = beat ** 0.7 * (0.55 + 0.45 * over)
    jitter = np.random.default_rng(seed).normal(0, 1, (r.max() + 1, 1))[r[:, 0]] * 0.045
    return height, jitter


def wear(rgb, seed, fade=0.35, dirt=0.35):
    h, w, _ = rgb.shape
    f = np.clip(noise(h, w, 3, seed) * 0.9 + 0.4, 0, 1)[..., None] * fade; lum = rgb.mean(-1, keepdims=True)
    rgb = rgb * (1 - f) + (0.45 * rgb + 0.55 * (lum * np.array([1.12, 1.0, 0.82]) + 0.05)) * f
    d = np.clip(noise(h, w, 5, seed + 1) * 1.2 - 0.05, 0, 1)[..., None] * dirt
    return rgb * (1 - d * np.array([0.45, 0.52, 0.62]))


def tapestry(kind, seed):
    h, w = 1024, 768; gw, gh = 96, 128; fine = 3          # drawn on a 96 x 128 cartoon, woven at three stitches to the square
    y, x = np.mgrid[0:gh * fine, 0:gw * fine] / fine
    ground = MADDER if kind == 'A' else WOAD
    g = np.zeros((gh * fine, gw * fine, 3)) + ground
    e = np.floor(np.minimum(np.minimum(x, gw - 0.34 - x), np.minimum(y, gh - 0.34 - y)))
    along = np.where((np.minimum(x, gw - 1 - x) <= np.minimum(y, gh - 1 - y)), y, x)
    g[e < 13] = WALNUT; tri = np.abs((along % 12) - 5.5)
    g[(e >= 3) & (e < 10) & (np.abs(e - 6) < 5.5 - tri)] = WELD
    g[(e >= 5) & (e < 8) & (np.abs(e - 6) < 2.5 - tri)] = MADDER if kind == 'B' else CREAM
    g[(e == 12) | (e == 1)] = CREAM
    if kind == 'A':                                         # two stags and a tree of life
        cx = gw / 2
        trunk = (np.abs(x - cx) < 1.6) & (y > 34) & (y < 104); g[trunk] = WALNUT
        for k in range(7):
            yy = 40 + k * 8; reach = 9 + 3.2 * k * (1 if k < 5 else 0.55)
            d = np.abs(x - cx); br = (np.abs(y - (yy - d * 0.42)) < 1.1) & (d < reach); g[br] = WALNUT
            for s in (-1, 1):
                for t in np.linspace(0.35, 1, 3 + k // 2):
                    lx, ly = cx + s * reach * t, yy - reach * t * 0.42 - 2.4
                    g[((x - lx) / 2.3) ** 2 + ((y - ly) / 2.0) ** 2 < 1] = GREEN if (k + int(t * 9)) % 3 else WELD
        for s in (-1, 1):
            X = (x - cx) * s; body = ((X - 25) / 8.5) ** 2 + ((y - 88) / 4.6) ** 2 < 1; neck = (np.abs(X - 17 - (88 - y) * -0.25) < 2.1) & (y > 74) & (y < 88)
            head = ((X - 12.5) / 4.0) ** 2 + ((y - 74) / 2.2) ** 2 < 1; legs = (y >= 90) & (y < 104) & ((np.abs(X - 19) < 0.9) | (np.abs(X - 22) < 0.9) | (np.abs(X - 29) < 0.9) | (np.abs(X - 32) < 0.9))
            horn = ((np.abs(X - 15 - (72 - y) * 0.35) < 0.8) & (y > 58) & (y < 73)) | ((np.abs(y - 65 + (X - 17)) < 0.9) & (X > 14) & (X < 21))
            g[body | neck | head | legs] = CREAM; g[horn] = WELD
        g[(y >= 104) & (y < 108) & (e > 12)] = GREEN
    else:                                                   # lozenge field with eight-pointed stars
        a = (x - gw / 2 + 240) % 24 - 11.5; b = (y - gh / 2 + 320) % 32 - 15.5; d = np.abs(a) / 12 + np.abs(b) / 16
        m = e > 12
        g[m & (d > 0.86)] = WELD; g[m & (d < 0.62)] = MADDER; g[m & (np.maximum(np.abs(a), np.abs(b)) < 3.6)] = CREAM; g[m & (np.abs(a) + np.abs(b) < 5)] = CREAM; g[m & (np.abs(a) + np.abs(b) < 2)] = WOAD
    height, jit = weave(h, w, 8, 4, seed)
    rgb = g[(np.arange(h) * gh * fine // h)][:, (np.arange(w) * gw * fine // w)]
    rgb = rgb * (1 + jit[..., None]) * (0.72 + 0.34 * height[..., None]); rgb = wear(rgb, seed)
    save('Tapestry_' + kind, rgb, height + 0.6 * noise(h, w, 8, seed + 3), 0.92 - 0.05 * height, 2.6)


def rag_rug():
    """a coiled, plaited rag rug seen from above; u, v 0..1 over its bounding box (oval)"""
    n = 1024; y, x = np.mgrid[0:n, 0:n]; X = (x + 0.5) / n * 2 - 1; Y = (y + 0.5) / n * 2 - 1
    # rings of a stadium oval: distance to a short centre line, in ring widths
    ax = 0.30; dx = np.maximum(np.abs(X) - ax, 0) / (1 - ax); r = np.sqrt(dx ** 2 + Y ** 2); rings = 21; ring = r * rings; k = np.minimum(ring.astype(int), rings)
    th = np.arctan2(np.abs(Y), dx) * np.sign(X) * np.sign(Y); s = np.where(np.abs(X) < ax, X * 1.4, np.sign(X) * (ax * 1.4) + 0) + th * r
    plait = s * rings * 1.15; q = plait + 0.5 * (ring % 1) + k * 0.37
    strand = np.sin(np.pi * (ring % 1)) ** 0.6 * (0.62 + 0.38 * np.abs(np.sin(np.pi * q)))
    pal = np.stack([WALNUT * 1.25, CREAM, MADDER, WOAD * 1.1, WELD, CREAM * 0.85, GREEN]); seq = [1, 0, 2, 2, 1, 3, 3, 0, 4, 1, 2, 0, 5, 5, 3, 1, 2, 2, 0, 4, 0, 0]
    base = pal[np.array(seq)[k]]; pick = rng.uniform(0, 1, (rings + 1, 400)); m = pick[k, (np.abs(q.astype(int)) % 400)]
    alt = pal[(np.array(seq)[k] + 1 + (m * 3).astype(int)) % len(pal)]; rgb = np.where((m > 0.68)[..., None], alt, base)
    rgb = rgb * (0.86 + 0.28 * m[..., None]) * (0.55 + 0.5 * strand[..., None]); rgb = wear(rgb, 71, 0.45, 0.5)
    save('RagRug', rgb, strand * 2.2 + 0.4 * noise(n, n, 24, 72), 0.95 - 0.05 * strand, 3.0)


def runner():
    h, w = 1024, 512; gh = 160; r = np.random.default_rng(5); cols = [MADDER, WALNUT, CREAM, WOAD, MADDER, WELD, WALNUT]
    rows = np.zeros((gh, 3)); i = 0; k = 0; half = []
    while len(half) < gh // 2:
        half += [cols[k % 7]] * int(r.choice([2, 3, 6, 9])); k += 1
    half = np.array(half[:gh // 2]); rows = np.concatenate([half, half[::-1]])
    rgb = np.repeat(rows[(np.arange(h) * gh // h)][:, None], w, 1).copy()
    y, x = np.mgrid[0:h, 0:w]; gy = y * gh // h; gx = x * 80 // w
    for c0 in (24, 80, 135):                                # bands of small stepped lozenges
        d = np.abs((gx % 16) - 7.5) + np.abs(gy - c0); rgb[d < 6.5] = CREAM; rgb[d < 3] = MADDER
    height, jit = weave(h, w, 7, 4, 81); rgb = rgb * (1 + jit[..., None]) * (0.7 + 0.36 * height[..., None])
    save('Runner', wear(rgb, 82, 0.45, 0.5), height + 0.6 * noise(h, w, 10, 83), 0.93 - 0.04 * height, 2.6)


def pane():
    """daylight through old window glass: hedge below, bright sky above, every quarrel a little different"""
    h, w = 768, 512; y, x = np.mgrid[0:h, 0:w]; u, v = x / w, y / h
    nq = 6; a = (u * nq + v * nq * 1.5) ; b = (u * nq - v * nq * 1.5); q = (np.floor(a).astype(int) * 31 + np.floor(b).astype(int) * 17) % 97
    r = np.random.default_rng(9); tilt = r.normal(0, 1, (97, 3))[q]
    vv = v + 0.035 * tilt[..., 0] + 0.03 * noise(h, w, 9, 91); uu = np.clip(u + 0.02 * tilt[..., 1], 0, 1)
    blur = noise(h, w, 6, 92); hedge = 0.60 + 0.10 * np.interp(uu.ravel(), np.linspace(0, 1, 12), r.normal(0, 1, 12)).reshape(h, w)
    t = np.clip((vv - hedge) / 0.16 + 0.5, 0, 1)[..., None]
    sky = np.array([0.80, 0.87, 0.92]) * (1.0 - 0.16 * vv[..., None]) + 0.05 * blur[..., None]; land = np.array([0.36, 0.43, 0.24]) * (0.95 + 0.4 * blur[..., None])
    rgb = (sky * (1 - t) + land * t) * (1 + 0.055 * tilt[..., 2:3]) * np.array([0.98, 1.0, 0.93])
    edge = np.minimum(np.abs(a - np.round(a)), np.abs(b - np.round(b))); rgb = rgb * np.clip(0.62 + edge * 4.5, 0, 1)[..., None]          # dirt along the leads
    Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8)).save(f'{OUT}/T_Room_Pane_BC.png', optimize=True)


os.makedirs(OUT, exist_ok=True)
tapestry('A', 11); tapestry('B', 21); rag_rug(); runner(); pane()
