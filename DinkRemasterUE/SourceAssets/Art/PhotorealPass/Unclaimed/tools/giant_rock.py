"""The stone giant's surface as real weathered rock (the finished figure's maps, painted in space).

1997 (graphics/foes/stonegnt/walk) shows grey-green rock with rust stains; the first remake was one brown all over and read
as wrinkled hide. Three CC0 photographs (ThirdParty/polyhaven: rock_boulder_dry, mossy_rock, rock_face) are laid on the body
from three sides by the place and direction of every texel, so no seam shows between the atlas' many small pieces; lichen lies on
what faces the sky, rust runs in patches, dirt sits in the cracks, worn edges are pale. The rock's own relief goes on the normal map.

    blender -b stone_giant/Stone_Giant/SK_Stone_Giant_PR.blend -t 3 --python tools/giant_rock.py -- <giant_carve.py's maps> <folder out>
"""
import bpy, sys, numpy as np
from pathlib import Path
from PIL import Image
SRC, DST = map(Path, sys.argv[sys.argv.index('--') + 1:][:2]); PH = Path(sys.argv[-1]) if len(sys.argv[sys.argv.index('--'):]) > 3 else Path(bpy.data.filepath).resolve().parents[3] / 'ThirdParty/polyhaven'; STEM = 'T_Stone_Giant_PR_'
load = lambda p: np.asarray(Image.open(p).convert('RGB'), np.float32) / 255
bc, nm, orm = (load(SRC / f'{STEM}{m}.png').copy() for m in ('BC', 'N', 'ORM')); S = len(bc); print('ROCK maps', bc.shape, nm.shape, orm.shape)
st = lambda v, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((v - a) / (b - a), 0, 1))
def fit(a, n): return np.asarray(Image.fromarray((a * 255).astype(np.uint8)).resize((n, n), Image.LANCZOS), np.float32) / 255
ob = bpy.data.objects['SK_Stone_Giant_PR_LOD0']; me = ob.data; me.calc_loop_triangles(); M = np.array(ob.matrix_world); R3 = M[:3, :3]
V = np.array([v.co[:] for v in me.vertices]) @ R3.T + M[:3, 3]; VN = np.array([v.normal[:] for v in me.vertices]) @ R3.T; UV = np.array([l.uv[:] for l in me.uv_layers.active.data]); PAD = 5
P = np.zeros((S, S, 3), np.float32); Nn = np.zeros((S, S, 3), np.float32); have = np.zeros((S, S), np.int8)
for t in me.loop_triangles:      # place and smooth normal of every texel, a gutter of PAD texels carried on past the edges
    q = UV[list(t.loops)] * S; q[:, 1] = S - q[:, 1]; vi = list(t.vertices); E = np.array([q[1] - q[0], q[2] - q[0]]).T; det = E[0, 0] * E[1, 1] - E[0, 1] * E[1, 0]
    if abs(det) < 1e-6: continue
    lo = np.floor(q.min(0) - PAD).astype(int).clip(0, S); hi = np.ceil(q.max(0) + PAD).astype(int).clip(0, S)
    if (hi <= lo).any(): continue
    yy, xx = np.mgrid[lo[1]:hi[1], lo[0]:hi[0]]; dx = xx + .5 - q[0, 0]; dy = yy + .5 - q[0, 1]; a = (E[1, 1] * dx - E[0, 1] * dy) / det; b = (-E[1, 0] * dx + E[0, 0] * dy) / det; c = 1 - a - b
    hgt = abs(det) / np.array([np.hypot(*(q[2] - q[0])), np.hypot(*(q[1] - q[0])), np.hypot(*(q[2] - q[1]))]); near = np.minimum(np.minimum(a * hgt[0], b * hgt[1]), c * hgt[2])      # texels inside (+) or outside (-) the edge
    s = np.s_[lo[1]:hi[1], lo[0]:hi[0]]; m = (near > -.6) | ((near > -PAD) & (have[s] == 0)); m &= ~((have[s] == 2) & (near <= 0)); h = have[s]
    for buf, src in ((P, V), (Nn, VN)): buf[s][m] = (a[..., None] * src[vi[1]] + b[..., None] * src[vi[2]] + c[..., None] * src[vi[0]])[m]
    h[m] = np.where(near[m] > -.6, 2, 1)
ok = have > 0; print('ROCK covered', (have == 2).mean().round(3), 'with gutter', ok.mean().round(3)); p = P[ok]; n = Nn[ok]; n /= np.maximum(np.linalg.norm(n, axis=1, keepdims=True), 1e-6)
def bil(im, u, v):
    h, w = im.shape[:2]; u = (u % 1) * w - .5; v = (v % 1) * h - .5; i = np.floor(u).astype(int); j = np.floor(v).astype(int); fu = u - i; fv = v - j
    if im.ndim == 3: fu, fv = fu[:, None], fv[:, None]
    g = lambda jj, ii: im[jj % h, ii % w]; return (g(j, i) * (1 - fu) + g(j, i + 1) * fu) * (1 - fv) + (g(j + 1, i) * (1 - fu) + g(j + 1, i + 1) * fu) * fv
W3 = np.abs(n) ** 5; W3 /= W3.sum(1, keepdims=True)
def tri(im, size, off=(0, 0), q=None):
    q = p if q is None else q; o = 0
    for ax, (u, v) in enumerate(((1, 2), (0, 2), (0, 1))): w = W3[:, ax]; r = bil(im, q[:, u] / size + off[0] + .37 * ax, -q[:, v] / size + off[1] + .61 * ax); o = o + (r * w[:, None] if im.ndim == 3 else r * w)
    return o
rng = np.random.default_rng(821); G3 = rng.standard_normal((24, 24, 24)).astype(np.float32)
def lat(q, f):      # value noise in space
    x = q * f; i = np.floor(x).astype(int); t = x - i; t = t * t * (3 - 2 * t); o = 0
    for k in range(8): d = np.array([(k >> 2) & 1, (k >> 1) & 1, k & 1]); w = np.where(d, t, 1 - t).prod(1); j = (i + d) % 24; o = o + w * G3[j[:, 0], j[:, 1], j[:, 2]]
    return o
def fbm(q, f, o=4): return sum(.55 ** k * lat(q + 7.3 * k, f * 2 ** k) for k in range(o)) / 1.1
lin = lambda a: a ** 2.2
boulder, moss, red = (lin(fit(load(PH / f'{x}/{x}_diff_2k.jpg'), 1024)) for x in ('rock_boulder_dry', 'mossy_rock', 'rock_face')); L3 = np.array((.2126, .7152, .0722), np.float32)
one = lambda a: a if a.ndim == 2 else a[..., 0]
disp = {x: one(np.asarray(Image.open(PH / f'{x}/{x}_disp_2k.png'), np.float32))[::2, ::2] for x in ('mossy_rock', 'rock_face_03')}; disp = {k: (a - a.mean()) / a.std() for k, a in disp.items()}
warp = p + .05 * np.stack([lat(p + 3, 3.1), lat(p + 11, 3.1), lat(p + 19, 3.1)], 1); up = n[:, 2]; ao = orm[ok][:, 0]
old = nm[ok] * 2 - 1; steep = np.hypot(old[:, 0], old[:, 1]); qa = np.quantile(ao, (.03, .30)); crack = 1 - st(ao, *qa); eye = orm[ok][:, 1] < .35      # the bake's own cracks: dark in the occlusion
print('ROCK ao quantiles', np.quantile(ao, (.02, .1, .25, .5, .9)).round(2))
A = tri(boulder, 1.15, q=warp); A2 = tri(boulder, .47, (.3, .7)); base = A * (A2 @ L3 / (boulder @ L3).mean())[:, None] ** .55; lum = (base @ L3)[:, None]; base = lum + (base - lum) * .42      # grey rock: little of the photograph's own ochre
base *= np.array((.95, 1.0, .82)) * .155 / (base @ L3).mean(); base *= np.exp(.20 * fbm(p, 1.7))[:, None]
rust = st(fbm(p + 31, 2.1) + .5 * fbm(p + 5, 9, 3), .32, 1.15); Rr = tri(red, .9); rl = (Rr @ L3)[:, None]; Rr = rl + (Rr - rl) * .68; Rr *= np.array((1.06, .90, .60)); Rr *= .088 / (Rr @ L3).mean(); base = base * (1 - .62 * rust[:, None]) + .62 * rust[:, None] * Rr
Mm = tri(moss, .62, q=warp); ml = (Mm @ L3)[:, None]; Mm = ml + (Mm - ml) * .62; Mm *= .135 / (Mm @ L3).mean(); lich = st(up + .55 * fbm(p + 47, 2.6), .15, 1.05) * .80 * (1 - .5 * rust); base = base * (1 - lich[:, None]) + lich[:, None] * Mm
dirt = np.array((.042, .036, .026)); base = base * (1 - .80 * crack[:, None]) + .80 * crack[:, None] * dirt; edge = st(steep, .30, .75) * (1 - crack) * st(fbm(p + 13, 14, 2), -.3, .9); base *= (1 + .38 * edge)[:, None]
foot = 1 - st(p[:, 2], .02, .42); base = base * (1 - .40 * foot[:, None]) + .40 * foot[:, None] * np.array((.115, .085, .055))      # earth from the ground on fists and feet
keep = bc[ok][eye].copy(); base = base.clip(0, 1) ** (1 / 2.2); base[eye] = keep; bc[ok] = base; rough = .86 + .05 * fbm(p + 3, 12, 2) + .05 * lich - .05 * edge; rough = np.where(eye, .1, rough.clip(.6, .98)); orm[ok] = np.stack([ao, rough, np.zeros_like(ao)], 1)
# relief: height in space -> slope in the atlas (red falls with x, green rises with the image's y, as the shield's bake showed)
Hh = np.zeros((S, S), np.float32); Hh[ok] = .0042 * tri(disp['rock_face_03'], .85, q=warp) + .0030 * tri(disp['mossy_rock'], .5) * (.35 + .65 * lich) + .0012 * fbm(p + 9, 38, 2)
g = np.zeros((S, S, 2), np.float32)
for ax, (d0, d1) in enumerate((((0, -1), (0, 1)), ((-1, 0), (1, 0)))):
    a, b = (np.roll(Hh, (-d[0], -d[1]), (0, 1)) for d in (d0, d1)); u, v = (np.roll(P, (-d[0], -d[1]), (0, 1)) for d in (d0, d1)); f = np.roll(ok, (-d0[0], -d0[1]), (0, 1)) & np.roll(ok, (-d1[0], -d1[1]), (0, 1)) & ok; w = np.linalg.norm(v - u, axis=-1); f &= (w > 1e-6) & (w < .05)
    g[..., ax] = np.where(f, (b - a) / np.maximum(w, 1e-4), 0)
g = np.clip(g, -.9, .9); print('ROCK slope rms', np.sqrt((g[ok] ** 2).mean(0)).round(3)); nx = old[:, 0] - g[ok][:, 0]; ny = old[:, 1] + g[ok][:, 1]; nz = np.maximum(old[:, 2], .15); ln = np.sqrt(nx ** 2 + ny ** 2 + nz ** 2); nm[ok] = np.stack([nx / ln, ny / ln, nz / ln], 1) * .5 + .5
DST.mkdir(parents=True, exist_ok=True)
for m, a in (('BC', bc), ('N', nm), ('ORM', orm)): Image.fromarray((a.clip(0, 1) * 255 + .5).astype(np.uint8)).save(DST / f'{STEM}{m}.png', optimize=True)
