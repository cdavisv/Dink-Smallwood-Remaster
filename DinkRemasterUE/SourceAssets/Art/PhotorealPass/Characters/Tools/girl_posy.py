"""The girl's bunch of ox-eye daisies and her willow basket (28 Dec 2026; 1997 pictures 331-339: white flowers in one hand, a basket on the
other). Modelled here; until now both were the low-poly pieces of the Unclaimed child (petals like shards, a basket of ten sides).

    python3 -I girl_posy.py tex      paints the right half of T_Girl_PR_Gear_* (run_girl.sh, after `girl_build.py gear`)
    basket(level), posy(level)       -> (points, faces, uvs per corner), metres on the rig, for girl_props.py

basket: origin at the top of the handle, z up, x along the handle. posy: origin where the fist holds it, z along the stems to the heads."""
import math, sys
from pathlib import Path
import numpy as np

HERE = Path(__file__).resolve().parent.parent / 'NPC/Girl'; S = 2048
# pieces of the right half in pixels of the 2048 sheet: x0, y0, x1, y1 (y down)
BOX = dict(weave=(1032, 8, 2040, 392), braid=(1032, 408, 2040, 488), handle=(1032, 504, 2040, 584), cloth=(1032, 604, 1540, 1112),
           petal0=(1564, 604, 1704, 1000), petal1=(1720, 604, 1860, 1000), petal2=(1876, 604, 2016, 1000), disc=(1564, 1020, 1804, 1260), leaf=(1824, 1020, 1924, 1400), stem=(1944, 1020, 2024, 1400))


def uv(name, a, b):
    """a, b in 0..1 inside a piece (b up) -> uv of the sheet"""
    x0, y0, x1, y1 = BOX[name]; return ((x0 + a * (x1 - x0)) / S, 1 - (y1 - b * (y1 - y0)) / S)


class Shape:
    def __init__(self): self.p, self.f, self.t = [], [], []
    def grid(self, P, T, close=False, flip=False):
        """P[i][j] points, T[i][j] uvs (one more column than P when closed)"""
        n, m = len(P), len(P[0]); base = len(self.p); self.p += [tuple(q) for row in P for q in row]
        for i in range(n - 1):
            for j in range(m if close else m - 1):
                k = (j + 1) % m; c = [(i, j, j), (i, k, j + 1), (i + 1, k, j + 1), (i + 1, j, j)]
                if flip: c = c[::-1]
                self.f.append([base + a * m + b for a, b, _ in c]); self.t.append([T[a][d] for a, _, d in c])
    def out(self): return np.array(self.p, float), self.f, self.t


def tube(sh, C, rad, sides, box, reps=1.0, ripple=None):
    """a tube round the centre line C; its length runs along the piece's x, round it along y; ripple(i, angle) -> factor on the radius"""
    C = np.asarray(C, float); n = len(C); T = np.gradient(C, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]
    ref = np.eye(3)[int(np.argmin(abs(T).max(axis=0)))]; P, UV = [], []
    for i in range(n):
        a = np.cross(T[i], ref); a /= np.linalg.norm(a); b = np.cross(T[i], a); r = rad[i] if np.ndim(rad) else rad
        ring = [2 * math.pi * j / sides for j in range(sides)]; P.append([C[i] + r * (ripple(i, t) if ripple else 1) * (math.cos(t) * a + math.sin(t) * b) for t in ring])
        s = reps * i / (n - 1); UV.append([uv(box, s % 1 if s % 1 or not i else 1.0, j / sides) for j in range(sides + 1)])
    sh.grid(P, UV, close=True)


def basket(level):
    sh = Shape(); na = (40, 28, 20, 14)[level]; nr = (7, 5, 3, 2)[level]; RIM, DEEP = -.150, .118
    def oval(t, off=0.0):      # t 0 bottom .. 1 rim
        s = t ** .75; belly = .008 * math.sin(math.pi * min(1, t * 1.1)); return .112 + .036 * s + belly + off, .080 + .030 * s + belly + off
    def ring(t, z, off=0.0): a, b = oval(t, off); return [(a * math.cos(2 * math.pi * j / na), b * math.sin(2 * math.pi * j / na), z) for j in range(na)]
    half = lambda j: 2 * j / na      # the sheet goes twice round: mirrored on the second half, so there is no seam
    fold = lambda s: s if s <= 1 else 2 - s
    rows = [k / nr for k in range(nr + 1)]
    sh.grid([ring(t, RIM - DEEP * (1 - t)) for t in rows], [[uv('weave', fold(half(j)), .02 + .96 * t) for j in range(na + 1)] for t in rows], close=True)
    # bottom (a disc) and the inside of the wall down to the cloth
    a, b = oval(0); cen = [(0.0, 0.0, RIM - DEEP + .006)] * na
    sh.grid([cen, ring(0, RIM - DEEP)], [[uv('weave', fold(half(j)), .02) for j in range(na + 1)], [uv('weave', fold(half(j)), .5) for j in range(na + 1)]], close=True)
    sh.grid([ring(1, RIM, -.007), ring(.66, RIM - DEEP * .34, -.007)], [[uv('weave', fold(half(j)), v) for j in range(na + 1)] for v in (.98, .66)], close=True)
    # rim and foot: a rope of two rods
    for t, z, r, n_ in ((1, RIM + .002, .0085, 72), (0, RIM - DEEP + .003, .0062, 44)):
        if t == 0 and level > 1: continue
        n = max(12, int(n_ * (1, .5, .25, .15)[level])); aa, bb = oval(t, -.002); C = [(aa * math.cos(2 * math.pi * i / n), bb * math.sin(2 * math.pi * i / n), z) for i in range(n + 1)]
        amp = .14 if level == 0 else 0; tw = 2 * math.pi * 18
        tube(sh, C, r, (6, 5, 4, 3)[level], 'braid', 4, (lambda i, a_: 1 + amp * math.cos(2 * a_ - tw * i / n)) if amp else None)
    # the handle: a hoop stuck into the wall, wrapped with split willow; flattened a little where the hand holds it
    n = (22, 14, 10, 7)[level]; C = []
    for i in range(n + 1):
        u = math.pi * i / n; c = math.cos(u); C.append((.146 * math.copysign(abs(c) ** .82, c), 0.0, RIM - .035 + (-RIM + .035) * max(0.0, math.sin(u)) ** .72))
    tube(sh, C, .0072, (7, 5, 4, 3)[level], 'handle', 2)
    # the cloth over what she carries: a soft mound with folds, and one corner hanging over the edge
    rng = np.random.default_rng(7); ph = rng.uniform(0, 6.28, 6); nc = (28, 20, 14, 10)[level]; rr = ((0, .22, .45, .68, .88, 1.0), (0, .35, .7, 1.0), (0, .55, 1.0), (0, 1.0))[level]
    def mound(r, th):
        a, b = oval(.93, -.009); fold_ = .0065 * r * r * (1.15 - r) * 4 * (math.sin(3 * th + ph[0] + 2.2 * r) * .6 + math.sin(7 * th + ph[1] - 3 * r) * .4)
        return (a * r * math.cos(th), b * r * math.sin(th), RIM - .008 + .046 * (1 - r ** 2.2) * (1 + .16 * min(1, 2 * r) * math.sin(th + ph[2])) + fold_)
    ang = [2 * math.pi * j / nc for j in range(nc)]
    sh.grid([[mound(r, t) for t in ang] for r in rr], [[uv('cloth', .5 + .40 * r * math.cos(2 * math.pi * j / nc), .5 + .40 * r * math.sin(2 * math.pi * j / nc)) for j in range(nc + 1)] for r in rr], close=True, flip=False)
    for mid in (-math.pi / 2 - .25, math.pi / 2 + .3):      # a corner on either long side
        m = (12, 8, 5, 3)[level]; L = (0.0, .06, .16, .45, .75, 1.0) if level < 2 else (0.0, .2, 1.0); P = [[] for _ in L]; T = [[] for _ in L]
        for j in range(m + 1):
            q = j / m * 2 - 1; th = mid + q * .62; drop = .072 * (1 - abs(q)) ** .8 + .004; wav = .0035 * math.sin(5.5 * q + 1.0)
            for i, l in enumerate(L):
                if i == 0: a, b = oval(.93, -.012); z = RIM - .006
                elif i == 1: a, b = oval(1, -.002); z = RIM + .0140
                elif i == 2 and level < 2: a, b = oval(1, .0125); z = RIM + .0065
                else: a, b = oval(1 - .55 * l * drop / .118, .0135 + wav * l); z = RIM + .009 - drop * l
                P[i].append((a * math.cos(th), b * math.sin(th), z)); T[i].append(uv('cloth', .5 + .26 * q, .30 - .28 * (l * (1 - abs(q)))))
        sh.grid(P, T)
    return sh.out()


def posy(level):
    sh = Shape(); rng = np.random.default_rng(1997)
    heads = [(0.00, .012, .325, 1.0), (.052, .030, .300, 1.05), (-.046, .036, .285, .95), (.020, -.050, .305, 1.0), (-.036, -.040, .262, 1.08), (.078, -.018, .262, .9), (-.082, .000, .250, .92), (.036, .076, .248, .98), (-.010, .078, .225, .82)]
    npet = (17, 13, 9, 7)[level]; seg = ((0, .28, .68, 1), (0, .45, 1), (0, 1), (0, 1))[level]
    for hi, (hx, hy, hz, size) in enumerate(heads):
        e = np.array([hx, hy, hz]); foot = np.array([hx * -.22, hy * -.22, -.105 + rng.uniform(-.02, .02)]); grip = np.array([hx * .10, hy * .10, 0.0])
        n = (7, 5, 3, 3)[level]; C = []
        for i in range(n + 1):
            t = i / n
            if t < .3: q = foot + (grip - foot) * (t / .3)
            else: s = (t - .3) / .7; q = grip + (e - grip) * np.array([s ** 1.7, s ** 1.7, s])
            C.append(q)
        tube(sh, C, .0021 * size, (5, 4, 3, 3)[level], 'stem')
        ax = C[-1] - C[-2]; ax = ax / np.linalg.norm(ax) + np.array([hx * 3.2, hy * 3.2, .25]) + rng.normal(0, .14, 3); ax /= np.linalg.norm(ax)
        s1 = np.cross(ax, [0.3, 1, 0.1]); s1 /= np.linalg.norm(s1); s2 = np.cross(ax, s1); W = lambda r, a_, h: e + size * (r * (math.cos(a_) * s1 + math.sin(a_) * s2) + h * ax)
        # disc: a low dome with the dimple of a daisy; green cup under it
        nd = (12, 9, 7, 5)[level]; prof = ((.0098, .0008), (.0085, .0044), (.0045, .0056), (0, .0046)) if level < 2 else ((.0098, .0008), (0, .0056))
        sh.grid([[W(r, 2 * math.pi * j / nd, h) for j in range(nd)] for r, h in prof], [[uv('disc', .5 + 46 * r * math.cos(2 * math.pi * j / nd), .5 + 46 * r * math.sin(2 * math.pi * j / nd)) for j in range(nd + 1)] for r, h in prof], close=True)
        sh.grid([[W(r, 2 * math.pi * j / nd, h) for j in range(nd)] for r, h in ((.0012, -.0085), (.0088, -.0040), (.0105, .0004))], [[uv('leaf', .1 + .8 * j / nd, v) for j in range(nd + 1)] for v in (.05, .3, .5)], close=True)
        # petals in two loose rows, each with its own droop, twist and length
        cup = rng.uniform(-.05, .22)
        for k in range(npet):
            a_ = 2 * math.pi * (k + rng.uniform(-.18, .18)) / npet; lng = .0265 * rng.uniform(.86, 1.08); wid = .0062 * rng.uniform(.88, 1.1) * (17 / npet) ** .85; up = cup + rng.normal(0, .10) + (.10 if k % 2 else -.03); tw = rng.normal(0, .22); pt = 'petal%d' % (k % 3)
            tang = -math.sin(a_) * s1 + math.cos(a_) * s2; top, tex = [], []
            for t in seg:
                r = .0080 + lng * t; h = .0012 + (k % 2) * .0006 + lng * (up * t - .42 * t * t * (1 if cup > .05 else .6)); w = wid * np.interp(t, (0, .28, .68, 1), (.52, .90, 1.0, .62)); c = W(r, a_, h); v = tang * math.cos(tw * t) + ax * math.sin(tw * t)
                top.append([c - v * w * size, c + v * w * size]); tex.append([uv(pt, .5 - .47 * w / wid, .03 + .94 * t), uv(pt, .5 + .47 * w / wid, .03 + .94 * t)])
            sh.grid(top, tex); sh.grid([[(q - ax * .0004) for q in row] for row in top], tex, flip=True)
        # a narrow leaf on some of the stems
        if hi % 2 == 0 and level < 3:
            i = max(1, int(n * .62)); q = C[i]; o = np.array([hx, hy, 0.0]); o = o / np.linalg.norm(o) if np.linalg.norm(o) > .02 else np.array([1.0, 0, 0]); side = np.cross(o, [0, 0, 1.0]); L = ((0, .25, .6, 1), (0, .5, 1), (0, 1))[level]; top, tex = [], []
            for t in L:
                c = q + o * .045 * t + np.array([0, 0, .035 * t - .03 * t * t]); w = .0068 * math.sin(math.pi * (.12 + .86 * t)) + .0006; top.append([c - side * w, c + side * w]); tex.append([uv('leaf', .04, .02 + .96 * t), uv('leaf', .96, .02 + .96 * t)])
            sh.grid(top, tex); sh.grid([[(r_ - np.array([0, 0, .0004])) for r_ in row] for row in top], tex, flip=True)
    return sh.out()


def paint():
    from PIL import Image
    rng = np.random.default_rng(331); im = {r: np.asarray(Image.open(HERE / f'Textures/T_Girl_PR_Gear_{r}.png').convert('RGB'), np.float32).copy() / 255 for r in ('BC', 'N', 'ORM')}
    assert im['BC'].shape[0] == S
    for r, c in (('BC', (.30, .24, .15)), ('N', (.5, .5, 1)), ('ORM', (1, .8, 0))): im[r][:, S // 2:] = c
    lin = lambda c: np.where(np.asarray(c, float) <= .04045, np.asarray(c, float) / 12.92, ((np.asarray(c, float) + .055) / 1.055) ** 2.4)
    srgb = lambda c: np.where(c <= .0031308, c * 12.92, 1.055 * np.power(np.clip(c, 1e-9, None), 1 / 2.4) - .055)
    def soft(h, w, cell, amp): return np.asarray(Image.fromarray(rng.normal(0, 1, (h // cell + 3, w // cell + 3)).astype(np.float32)).resize((w, h), Image.BICUBIC)) * amp
    def put(name, col, height, k, ao, rough):
        """colour (linear), height in pixels, occlusion, roughness; the piece's edge is grown 8 px outward"""
        x0, y0, x1, y1 = BOX[name]; g = lambda A: np.pad(A, ((8, 8), (8, 8)) + ((0, 0),) * (A.ndim - 2), mode='edge'); sl = np.s_[y0 - 8:y1 + 8, x0 - 8:x1 + 8]
        gy, gx = np.gradient(height); n = np.dstack([-gx * k, gy * k, np.ones_like(gx)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
        im['BC'][sl] = g(np.clip(srgb(col), 0, 1)); im['N'][sl] = g(n * .5 + .5); im['ORM'][sl] = g(np.dstack([np.clip(ao, 0, 1), np.clip(rough, 0, 1), np.zeros_like(ao)]))
    def mesh(name): x0, y0, x1, y1 = BOX[name]; w, h = x1 - x0, y1 - y0; yy, xx = np.mgrid[0:h, 0:w].astype(np.float32); return w, h, xx + .5, yy + .5
    pale, tan, dark = lin((.80, .67, .45)), lin((.62, .46, .26)), lin((.30, .20, .11))
    # willow weave: rods going over and under upright stakes, every rod with its own tone, sunk where it dives behind
    w, h, xx, yy = mesh('weave'); rows, st = 22, 28; ry = h / rows; sx = w / st; row = np.minimum((yy / ry).astype(int), rows - 1); fy = (yy / ry) % 1 * 2 - 1
    phase = np.cos(math.pi * (xx / sx - .5) + math.pi * (row % 2)); body = np.sqrt(np.clip(1 - fy ** 2, 0, 1)); hgt = body * (6 + 5.5 * phase); stake = np.sqrt(np.clip(1 - (((xx / sx) % 1 - .5) * 2 / .62) ** 2, 0, 1)) * 6.5; top = hgt >= stake; H = np.maximum(hgt, stake)
    tone = rng.uniform(0, 1, rows)[row] * .6 + soft(h, w, 90, .16) + .3; grain = np.repeat(rng.normal(0, .05, (h, 1)), w, 1) + soft(h, w, 5, .05); mix = np.clip(np.where(top, tone, .25) + grain, 0, 1)[..., None]
    occ = np.clip((H - 1.0) / 8.5, 0, 1) ** .7; col = (tan * (1 - mix) + pale * mix) * (.30 + .70 * occ)[..., None] + dark * .10 * (1 - occ)[..., None]
    knots = rng.random((h // 8 + 1, w // 8 + 1)) < .012; col *= (1 - .35 * np.asarray(Image.fromarray(knots.astype(np.float32)).resize((w, h), Image.BICUBIC)).clip(0, 1))[..., None]; put('weave', col, H, .55, .35 + .65 * occ, .62 + .2 * (1 - occ) + grain)
    # rope of the rim: slanting strands (tiles along x)
    for name, per, slope, w_ in (('braid', 12, 1.0, .8), ('handle', 34, .35, .5)):
        w, h, xx, yy = mesh(name); s = xx / w * per + slope * yy / h; f = s % 1 * 2 - 1; b = np.sqrt(np.clip(1 - f ** 2, 0, 1)); idx = np.floor(s).astype(int) % per; mix = np.clip(rng.uniform(.1, .9, per)[idx] + soft(h, w, 6, .10), 0, 1)[..., None]; occ = np.clip(b * 1.25, 0, 1) ** w_
        put(name, (tan * (1 - mix) + pale * mix) * (.35 + .65 * occ)[..., None], b * (w / per) * .22, .9, .45 + .55 * occ, .60 + .15 * (1 - occ))
    # the cloth: old-rose linen with thin cream stripes, faded by washing
    w, h, xx, yy = mesh('cloth'); pit = 3.4; ix, iy = (xx / pit).astype(int), (yy / pit).astype(int); over = (ix + iy) % 2; bx, by = np.sin(math.pi * (xx / pit % 1)), np.sin(math.pi * (yy / pit % 1)); hh = np.where(over == 1, bx, by); band = lambda q: 1 - ((np.abs(q % 127 - 60) < 5) | (np.abs(q % 127 - 76) < 2.6)).astype(float)
    a, b = band(xx), band(yy); cream, rose = lin((.90, .84, .74)), lin((.70, .36, .37)); m = (.5 * (a + b))[..., None]; m = np.where(over == 1, a, b)[..., None] * .55 + m * .45
    col = (cream * (1 - m) + rose * m) * ((.72 + .30 * hh) * (1 + soft(h, w, 40, .06)) * (1 + np.where(over == 1, rng.normal(0, .06, ix.max() + 1)[ix], rng.normal(0, .06, iy.max() + 1)[iy])))[..., None]; put('cloth', col, hh, .8, .75 + .25 * hh, .88 + .05 * (1 - hh))
    # petals: white, two or three grooves along them, a breath of green at the foot, thin and faintly grey towards the tip's notches
    for i in range(3):
        w, h, xx, yy = mesh(f'petal{i}'); x, y = xx / w * 2 - 1, 1 - yy / h; wob = .05 * np.sin(y * 5 + i * 2); g = -np.exp(-((x - .33 - wob) / .11) ** 2) - np.exp(-((x + .33 - wob) / .11) ** 2) - .5 * np.exp(-((x - wob) / .07) ** 2); H = (1 - x ** 2) * 7 + g * 2.6 + soft(h, w, 24, .35); fine = np.repeat(rng.normal(0, .012, (1, w)), h, 0) + soft(h, w, 10, .012)
        base = np.clip(1 - y / .20, 0, 1)[..., None] ** 1.5; col = lin((.93, .925, .90)) * (1 + .11 * g + fine)[..., None]; col = col * (1 - .55 * base) + lin((.72, .76, .42)) * .55 * base; put(f'petal{i}', col, H, .5, .92 + .08 * g - .25 * base[..., 0], .58 + .05 * (1 + g))
    # the yellow disc: florets in the spiral of a sunflower head
    w, h, xx, yy = mesh('disc'); H = np.zeros((h, w), np.float32); tone = np.zeros((h, w), np.float32); n = 420
    for k in range(n):
        r = math.sqrt((k + .5) / n) * w * .49; t = k * 2.399963; cx, cy = w / 2 + r * math.cos(t), h / 2 + r * math.sin(t); s = 4.4 + 1.6 * r / (w * .49); x0, x1, y0, y1 = [int(max(0, v)) for v in (cx - s - 1, cx + s + 2, cy - s - 1, cy + s + 2)]
        d = 1 - ((xx[y0:y1, x0:x1] - cx) ** 2 + (yy[y0:y1, x0:x1] - cy) ** 2) / s ** 2; d = np.sqrt(np.clip(d, 0, 1)); up = d > H[y0:y1, x0:x1]; H[y0:y1, x0:x1] = np.where(up, d, H[y0:y1, x0:x1]); tone[y0:y1, x0:x1] = np.where(up, rng.uniform(.75, 1.1), tone[y0:y1, x0:x1])
    rad = np.hypot(xx / w - .5, yy / h - .5) * 2; mid = np.clip(1 - rad / .45, 0, 1)[..., None]; col = (lin((.93, .66, .10)) * (1 - .45 * mid) + lin((.66, .60, .14)) * .45 * mid) * (.38 + .62 * H * tone)[..., None]; put('disc', col, H * 4, .8, .5 + .5 * H, .74 + .1 * (1 - H))
    # leaf (midrib and side veins) and stem (ribs along it)
    w, h, xx, yy = mesh('leaf'); x, y = xx / w * 2 - 1, yy / h; v = np.exp(-(x / .07) ** 2) + .45 * np.exp(-((((y * 9 + abs(x) * 1.4) % 1) - .5) / .13) ** 2) * (abs(x) > .06); col = lin((.27, .40, .16)) * (1 + .30 * v + soft(h, w, 20, .10))[..., None]; col[..., 0] *= 1 + soft(h, w, 40, .12); put('leaf', col, -v * 2.2 + (1 - x ** 2) * 4, .6, .95 - .12 * v, .60 + .06 * v)
    w, h, xx, yy = mesh('stem'); rib = np.cos(xx / w * 2 * math.pi * 5); col = lin((.30, .42, .17)) * (1 + .14 * rib + soft(h, w, 24, .08))[..., None]; put('stem', col, rib * 1.4, .6, .9 + .1 * rib, np.full((h, w), .62))
    for r in im: Image.fromarray((np.clip(im[r], 0, 1) * 255 + .5).astype(np.uint8)).save(HERE / f'Textures/T_Girl_PR_Gear_{r}.png', optimize=True)
    print('girl posy and basket painted')


if __name__ == '__main__':
    if 'tex' in sys.argv[1:]: paint()
    else:
        for l in range(4):
            for f_ in (basket, posy): p, f, t = f_(l); print(f_.__name__, l, len(p), sum(len(q) - 2 for q in f), p.min(0).round(3), p.max(0).round(3))
