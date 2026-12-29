"""The goblin soldier's shield, painted again on the finished atlas: oak boards, the iron cross and rivets of the 1997
picture (graphics/foes/goblin/soldier/walk), an iron tyre. The bake had printed the arm behind the thin boards on both
faces (its outline in colour and relief, its shadow through the wood). Colour, relief and ORM of the two faces are new.

    blender -b goblin_soldier/Goblin_Soldier/SK_Goblin_Soldier_PR.blend -t 3 --python tools/shield_boards.py -- <maps folder in> <folder out>
"""
import bpy, sys, numpy as np
from pathlib import Path
from PIL import Image
SRC, DST = map(Path, sys.argv[sys.argv.index('--') + 1:][:2]); ART = Path(__file__).resolve()
OAK = Path(bpy.data.filepath).resolve().parents[4] / 'SharedMaterials/OakLime2mV1/Inputs/OakReference/AgedOak_Albedo_Raw.png'
STEM = 'T_Goblin_Soldier_PR_'; FACES = ((246 / 1400, 1088 / 1400, False), (436 / 1400, 1178 / 1400, True))      # centre in the atlas, is it the front
BOARD = .083; TYRE = .306; STRAP = .021; rng = np.random.default_rng(801)
bc, nm, orm = (np.asarray(Image.open(SRC / f'{STEM}{m}.png').convert('RGB'), np.float32) / 255 for m in ('BC', 'N', 'ORM'))
bc, nm, orm = bc.copy(), nm.copy(), orm.copy(); S = bc.shape[0]; assert nm.shape == orm.shape == bc.shape, (nm.shape, orm.shape)
oak = np.asarray(Image.open(OAK).convert('RGB'), np.float32) / 255; oak = oak ** 1.0


def blur(a, r):
    k = np.arange(-int(3 * r + 1), int(3 * r + 1) + 1); g = np.exp(-k * k / (2. * r * r)); g /= g.sum(); h = len(k) // 2
    for ax in (0, 1): a = np.apply_along_axis(lambda v: np.convolve(np.pad(v, h, 'reflect'), g, 'valid'), ax, a)
    return a
def noise(shape, r):
    a = blur(rng.standard_normal(shape), r); return (a - a.mean()) / a.std()
def smooth(a, lo, hi): t = np.clip((a - lo) / (hi - lo), 0, 1); return t * t * (3 - 2 * t)


me = bpy.data.objects['SK_Goblin_Soldier_PR_LOD0'].data; ob = bpy.data.objects['SK_Goblin_Soldier_PR_LOD0']; me.calc_loop_triangles(); U = me.uv_layers.active.data
co = np.array([(ob.matrix_world @ v.co)[:] for v in me.vertices]); tri = [(np.array([(U[l].uv[0], 1 - U[l].uv[1]) for l in t.loops]), co[list(t.vertices)]) for t in me.loop_triangles]
for cx, cy, front in FACES:
    T = [(u, p) for u, p in tri if np.hypot(*(u.mean(0) - (cx, cy))) < .08]; mid = np.median(np.concatenate([p for _, p in T]), 0)
    T = [(u, p) for u, p in T if np.linalg.norm(p - mid, axis=1).max() < .45]; q = np.concatenate([p for _, p in T]); area = [np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])) for _, p in T]
    c = np.average([p.mean(0) for _, p in T], axis=0, weights=area); n = np.sum([np.cross(p[1] - p[0], p[2] - p[0]) for _, p in T], axis=0); n /= np.linalg.norm(n)
    up = np.array((0, 0, 1.)) - n * n[2]; up /= np.linalg.norm(up); side = np.cross(up, n)
    x0, y0 = int((cx - .085) * S), int((cy - .085) * S); W = int(.17 * S); A = np.full((W, W), np.nan, np.float32); B = A.copy(); yy, xx = np.mgrid[0:W, 0:W]; pts = np.stack([xx + .5, yy + .5], -1)
    for u, p in T:      # the place on the shield of every texel, a little past each piece's edge
        v = u * S - (x0, y0); lo = np.floor(v.min(0) - 6).astype(int).clip(0, W); hi = np.ceil(v.max(0) + 6).astype(int).clip(0, W)
        if (hi <= lo).any(): continue
        M = np.array([v[1] - v[0], v[2] - v[0]]).T
        if abs(np.linalg.det(M)) < 1e-6: continue
        w = (pts[lo[1]:hi[1], lo[0]:hi[0]] - v[0]) @ np.linalg.inv(M).T; near = np.minimum(np.minimum(w[..., 0], w[..., 1]), 1 - w.sum(-1)); sz = np.sqrt(abs(np.linalg.det(M))); a = (p - c) @ side; b = (p - c) @ up
        s = np.s_[lo[1]:hi[1], lo[0]:hi[0]]; inside = near > -1e-4; m = inside | ((near * sz > -5) & np.isnan(A[s]))
        A[s] = np.where(m, a[0] + w[..., 0] * (a[1] - a[0]) + w[..., 1] * (a[2] - a[0]), A[s]); B[s] = np.where(m, b[0] + w[..., 0] * (b[1] - b[0]) + w[..., 1] * (b[2] - b[0]), B[s])
    ok = ~np.isnan(A); a = np.nan_to_num(A); b = np.nan_to_num(B); r = np.hypot(a, b); px = np.median(np.hypot(*np.gradient(a))[ok])
    print('SHIELD', 'front' if front else 'back', len(T), 'pieces, normal', n.round(2), 'reach', r[ok].max().round(3), 'm per texel', px.round(5))
    # boards: each its own cut of the oak photograph, its own tone, a slightly cupped face, a dark gap between
    k = np.floor(a / BOARD + .5); f = a / BOARD + .5 - k; edge = np.minimum(f, 1 - f) * BOARD + .0009 * noise(a.shape, 14); ks = k.astype(int) + 8
    ox, oy = rng.random(17) * .8, rng.random(17) * .8; flip = rng.random(17) < .5; tone = 1 + .16 * (rng.random((17, 1)) - .5) * 2 + .05 * (rng.random((17, 3)) - .5); tilt = (rng.random(17) - .5) * .0012
    h_, w_ = oak.shape[:2]; sx = ((np.where(flip[ks], -a, a) + ox[ks]) % 1 * w_).astype(int) % w_; sy = ((b + oy[ks]) % 1 * h_).astype(int) % h_; wood = oak[sy, sx] * tone[ks]
    lum = wood.mean(-1); gap = 1 - smooth(edge, .0006, .0030); col = wood * (1.12 if front else .80); worn = smooth(noise(a.shape, 30) + .8 * noise(a.shape, 6), .9, 2.4) * (1 - gap)
    col = col * (1 - .22 * worn[..., None]) + .22 * worn[..., None] * np.array((.50, .42, .32)); col *= (1 - .82 * gap)[..., None]
    grain = lum - blur(lum, 6); high = .0045 * grain - .0028 * gap + tilt[ks] * (f - .5) * 2; rough = .74 + .10 * noise(a.shape, 20) * .3 - .06 * worn; metal = np.zeros_like(a); occ = 1 - .55 * gap
    # iron: the cross of straps (front) or two battens (back, wood), rivets, the tyre
    iron = np.maximum(smooth(STRAP - np.minimum(np.abs(a), np.abs(b)), -.0005, .0008), 0) * (r < TYRE + .01) if front else np.zeros_like(a); tyre = smooth(r + .0008 * noise(a.shape, 10), TYRE - .0006, TYRE + .0008); iron = np.maximum(iron, tyre)
    lip = (np.minimum(np.abs(a), np.abs(b)) - STRAP) if front else np.full_like(a, 1.); lip = np.where(lip > 0, lip, 1.); lip = np.minimum(lip, np.where(r < TYRE, TYRE - r, 1.)); shade = np.exp(-np.maximum(lip, 0) / .006) * (1 - iron)
    col *= (1 - .55 * shade)[..., None]; occ *= 1 - .45 * shade
    if not front:      # a pale scuffed board across, nailed over the joints, above and below the fist
        for by in (.17, -.17):
            d = .026 - np.abs(b - by - .02 * a); m = smooth(d, -.0004, .001) * (r < TYRE - .012); t = oak[((a + by + .3) % 1 * h_).astype(int) % h_, ((b + .61) % 1 * w_).astype(int) % w_] * .92; e = np.exp(-np.maximum(-d, 0) / .006) * (1 - m) * (r < TYRE)
            col = col * (1 - m)[..., None] * (1 - .5 * e)[..., None] + t * m[..., None]; high = high * (1 - m) + m * (.005 + .0045 * (t.mean(-1) - blur(t.mean(-1), 6))); occ = np.where(m > .5, 1, occ * (1 - .4 * e))
    rust = smooth(noise(a.shape, 26) + .7 * noise(a.shape, 5), .75, 2.0) * iron; dent = noise(a.shape, 16); steel = np.array((.335, .33, .325)) * (1 + .10 * noise(a.shape, 9) * .5 + .05 * noise(a.shape, 2))[..., None]
    steel = steel * (1 - rust[..., None]) + rust[..., None] * np.array((.235, .125, .065)); col = col * (1 - iron)[..., None] + steel * iron[..., None]; metal = iron * (1 - .85 * rust); rough = rough * (1 - iron) + iron * (.46 + .05 * dent * .6 + .34 * rust); high = high * (1 - iron) + iron * (.0032 + .00022 * dent)
    riv = [(s * d, 0) for d in (.055, .125, .195, .265) for s in (1, -1)] + [(0, s * d) for d in (.055, .125, .195, .265) for s in (1, -1)] + [(0, 0)] if front else [((j - 3) * BOARD + BOARD * o, y + .02 * (j - 3) * BOARD) for y in (.17, -.17) for j in range(7) for o in (-.25, .25)]
    for i, (u0, v0) in enumerate(riv):
        if np.hypot(u0, v0) > TYRE - .02: continue
        R = (.020 if (u0, v0) == (0, 0) else .0075) if front else .0042; d = np.hypot(a - u0, b - v0) / R; dome = np.sqrt(np.clip(1 - d * d, 0, 1)); m = smooth(1 - d, 0, .12); halo = np.exp(-np.maximum(d - 1, 0) / .5) * (1 - m)
        col = col * (1 - .5 * halo[..., None]); col = col * (1 - m[..., None]) + m[..., None] * np.array((.40, .39, .38)) * (.72 + .28 * dome)[..., None]; high = high + R * (.55 if front else .3) * dome; metal = np.maximum(metal, m); rough = rough * (1 - m) + .40 * m; occ *= 1 - .4 * halo
    # relief: the shield's own bulge (a smooth fit of the old normals off the arm's outline), then the new height on it
    s = np.s_[y0:y0 + W, x0:x0 + W]; old = nm[s] * 2 - 1; use = ok & (r < TYRE - .02); P = np.stack([a ** i * b ** j for i in range(5) for j in range(5 - i)], -1); fit = np.zeros((W, W, 2))
    for ch in (0, 1):
        g = use.copy()
        for _ in range(6): k_ = np.linalg.lstsq(P[g], old[..., ch][g], rcond=None)[0]; res = np.abs(P @ k_ - old[..., ch]); g = use & (res < max(2 * np.median(res[use]), .02))
        fit[..., ch] = P @ k_
    seam = blur(bc[s].mean(-1), 1); gy, gx = np.gradient(seam); hp = [old[..., ch] - blur(old[..., ch], 8) for ch in (0, 1)]; quiet = use & (np.abs(old[..., 0] - fit[..., 0]) < .25) & (np.abs(old[..., 1] - fit[..., 1]) < .25)
    sg = [float(np.sign((hp[0] * gx)[quiet].sum())), float(np.sign((hp[1] * gy)[quiet].sum()))]; print('  sign of the height slope in red, green', sg, 'arm outline outside the fit', (~quiet & use).sum())      # dark gap = low: the old map tells which way it writes a slope
    lim = use | ok; rr = np.clip(r / (TYRE - .02), 1, None); dy, dx = np.gradient(blur(high / px, .6)); nx = np.clip(fit[..., 0], -.6, .6) + sg[0] * dx; ny = np.clip(fit[..., 1], -.6, .6) + sg[1] * dy; nz = np.sqrt(np.clip(1 - np.clip(fit[..., 0], -.6, .6) ** 2 - np.clip(fit[..., 1], -.6, .6) ** 2, .2, 1)); L = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2)
    keepn = smooth(r, TYRE - .004, TYRE + .006)[..., None]; new = np.stack([nx, ny, nz], -1) / L[..., None]; new = new * (1 - keepn) + old * keepn; new /= np.linalg.norm(new, axis=-1, keepdims=True)      # past the tyre's edge the turned rim keeps the relief it had
    # occlusion: open air in front, the body's half shade behind and the arm's soft contact
    occ = occ * (1 - iron) + iron * np.maximum(occ, .92)
    if not front: occ = occ * (.62 + .30 * smooth(r, .02, .30))
    # and the gutter round the piece, so that the small mips take nothing of the old rim (never onto another piece)
    from PIL import ImageDraw
    im = Image.new('L', (W, W)); dr = ImageDraw.Draw(im); mine = {id(u) for u, _ in T}
    for u, _ in tri:
        if id(u) not in mine and abs(u.mean(0) - (cx, cy)).max() < .12: dr.polygon([tuple(p) for p in (u * S - (x0, y0))], fill=255, outline=255)
    free = np.asarray(im) == 0; out = [col.clip(0, 1), new * .5 + .5, np.stack([occ, rough, metal], -1).clip(0, 1)]; have = ok & free; out = [np.where(have[..., None], o, 0) for o in out]
    for _ in range(18):
        w = np.zeros((W, W)); acc = [np.zeros((W, W, 3)) for _ in out]
        for dy, dx in ((0, 1), (1, 0), (0, -1), (-1, 0)):
            g = np.roll(have, (dy, dx), (0, 1)); w += g
            for q_, o in zip(acc, out): q_ += np.roll(o, (dy, dx), (0, 1)) * g[..., None]
        put = ~have & free & (w > 0)
        for q_, o in zip(acc, out): o[put] = (q_[put] / w[put][:, None])
        have = have | put
    for whole, o in zip((bc, nm, orm), out): whole[s] = np.where(have[..., None], o, whole[s])
DST.mkdir(parents=True, exist_ok=True)
for m, a in (('BC', bc), ('N', nm), ('ORM', orm)): Image.fromarray((a.clip(0, 1) * 255 + .5).astype(np.uint8)).save(DST / f'{STEM}{m}.png', optimize=True)
