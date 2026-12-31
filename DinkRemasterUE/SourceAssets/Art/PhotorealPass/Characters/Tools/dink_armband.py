"""Stage 8b: the red cloth tied round the hero's left upper arm (28 Dec 2026). Every 1997 picture of him shows it (dink/walk, dink/idle:
bright red over the slate sleeve, its two ends standing off behind the arm); the photoreal hero never had it.

    python3 -I dink_armband.py maps                                                     paint the cloth into a free strip of the outfit maps (once)
    blender -b -t 4 Dink/SK_Dink_Photoreal.blend --python dink_armband.py               the cloth on all four LODs, before dink_07_physique.py

A gathered band, a knot at the outer back of the arm and two loose ends, in the Outfit slot. The band takes the weights of the sleeve
under it, so it bends and grows with the arm; knot and ends ride on the arm under the knot. Running it again replaces the cloth."""
import sys, os
from pathlib import Path
import numpy as np
RECT = (1204, 16, 2076, 232)      # texels of the 4096 map: x0, y0, x1, y1 (free of every other piece)
SIZE = 4096
CH = Path(os.path.abspath(__file__)).parent.parent


def paint():
    from PIL import Image
    x0, y0, x1, y1 = [v + d for v, d in zip(RECT, (-12, -12, 12, 12))]; h, w = y1 - y0, x1 - x0; y, x = np.mgrid[0:h, 0:w].astype(np.float32); rng = np.random.default_rng(29)
    fy, fx = np.fft.fftfreq(h)[:, None], np.fft.rfftfreq(w)[None]; blur = lambda a, r: np.fft.irfft2(np.fft.rfft2(a) * np.exp(-2 * (np.pi * r) ** 2 * (fx * fx + fy * fy)), (h, w))
    def noise(r): a = blur(rng.normal(size=(h, w)), r); return a / a.std()
    warp, weft = noise(.6), noise(.6); p = 6.0                                      # a coarse plain weave, six texels a thread
    slub = noise(9) * .25; thr = np.cos(2 * np.pi * (x + slub) / p), np.cos(2 * np.pi * (y + slub) / p); over = (np.floor(x / p) + np.floor(y / p)) % 2
    H = np.where(over > 0, .5 + .5 * thr[0], .5 + .5 * thr[1]) * .8 + .1 * warp
    worn, dirt = np.clip(.5 + .35 * noise(26), 0, 1), np.clip(.35 + .4 * noise(40) + .15 * noise(7), 0, 1)
    col = np.array([.62, .055, .040]) * (.70 + .34 * H[..., None]) * (1 + .05 * weft[..., None])      # sRGB: madder red, clear as in the pictures
    col = col * (1 - .22 * dirt[..., None]) + np.array([.30, .17, .11]) * .16 * dirt[..., None]; col = col + (np.array([.74, .20, .15]) - col) * (.18 * worn * H)[..., None]
    gx, gy = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) * .5, (np.roll(H, -1, 0) - np.roll(H, 1, 0)) * .5; n = np.dstack([-gx * .8, gy * .8, np.ones_like(H)]); n /= np.linalg.norm(n, axis=2, keepdims=True)      # green up, as the baked set
    orm = np.dstack([.80 + .2 * np.clip(H, 0, 1), .86 - .05 * worn, np.zeros_like(H)])
    for f, v in (('BC', col), ('N', n * .5 + .5), ('ORM', orm)):
        q = CH / 'Dink/Textures' / ('T_Dink_PR_Outfit_%s.png' % f); im = Image.open(q).convert('RGB'); assert im.size == (SIZE, SIZE)
        im.paste(Image.fromarray((np.clip(v, 0, 1) * 255 + .5).astype(np.uint8)), (x0, y0)); im.save(q, optimize=True); print('painted', q.name)


if __name__ == '__main__' and 'maps' in sys.argv: paint(); sys.exit(0)
import bpy, bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
sys.path.insert(0, str(Path(__file__).resolve().parent))
from prlib import log, save_blend

D = bpy.data.objects; arm = D['Armature']; A = np.array(arm.data.bones['upperarm_l'].head_local); B = np.array(arm.data.bones['lowerarm_l'].head_local)
ax = (B - A) / np.linalg.norm(B - A); L = float(np.linalg.norm(B - A)); out = np.array([0, 0, 1.0]); out = out - ax * (out @ ax); out /= np.linalg.norm(out)      # out: the outer side of the arm (up in the rest pose)
back = np.cross(ax, out); back = back if back[1] > 0 else -back
S_MID, S_HALF, PHK = .50 * L, .042, np.radians(58)      # where the band sits, half its width, the knot's azimuth from the outer side towards the back
UV = lambda u, v: ((RECT[0] + (RECT[2] - RECT[0]) * u) / SIZE, 1 - (RECT[1] + (RECT[3] - RECT[1]) * v) / SIZE)
direc = lambda ph: out * np.cos(ph) + back * np.sin(ph)
sst = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def cloth(NA, NW, tail_n):
    """-> points, faces, face-corner UVs, kind (0 band, 1 knot and ends)"""
    P, F, T, K = [], [], [], []
    def grid(G, uv, kind, closed=False, flip=False):
        n0, n1 = G.shape[:2]; b = len(P); P.extend(G.reshape(-1, 3)); K.extend([kind] * (n0 * n1))
        for i in range(n0 - 1):
            for j in range(n1 if closed else n1 - 1):
                j1 = (j + 1) % n1; q = [b + i * n1 + j, b + i * n1 + j1, b + (i + 1) * n1 + j1, b + (i + 1) * n1 + j]; c = [uv(i, j), uv(i, j + 1), uv(i + 1, j + 1), uv(i + 1, j)]
                F.append(q[::-1] if flip else q); T.append(c[::-1] if flip else c)
    ph = np.arange(NA) / NA * 2 * np.pi; u = np.linspace(-1, 1, NW); dk = np.abs((ph - PHK + np.pi) % (2 * np.pi) - np.pi)      # angle from the knot
    s = S_MID + .006 * np.cos(ph - .5)[None] + u[:, None] * (S_HALF * (.46 + .54 * sst(.0, 1.25, dk)))[None]
    R = np.zeros((NW, NA))
    for i in range(NW):
        for j in range(NA):
            c = A + ax * s[i, j]; d = direc(ph[j]); best = 0.0; o = Vector(c); far = .0
            for _ in range(6):
                h = bvh.ray_cast(o, Vector(d), .11 - far)
                if h[0] is None: break
                best = float(np.linalg.norm(np.array(h[0]) - c)); far = best; o = h[0] + Vector(d) * 1e-4
            R[i, j] = best
    R[R < .02] = np.median(R[R >= .02]); F_ = np.fft.rfft(R, axis=1); F_[:, 7:] = 0; Rs = np.fft.irfft(F_, NA, axis=1); R = np.maximum(Rs, R - .001)      # drawn tight: it bridges the sleeve's small folds
    near = 1 - sst(.15, 1.5, dk)[None]; uu = u[:, None]
    fold = .0021 * np.sin(np.pi * (2.6 * uu + .55 * np.sin(ph * 2 + .8)[None] + .9 * near)) + .0013 * np.sin(np.pi * (5.2 * uu - .8 * np.cos(ph * 3)[None]) + 1.0)
    lift = .0046 + .0024 * near + fold * (1 + .7 * near); edge = 1 - np.abs(uu) ** 7; G = np.array([[A + ax * s[i, j] + direc(ph[j]) * (R[i, j] + lift[i, j] * edge[i, 0] - .0030 * (1 - edge[i, 0])) for j in range(NA)] for i in range(NW)])
    grid(G, lambda i, j: UV(j / NA, .04 + .92 * i / (NW - 1)), 0, closed=True)
    # the knot: a tight roll across the band
    rk = float(np.interp(PHK, ph, R[NW // 2])); kc = A + ax * (S_MID + .006 * np.cos(PHK - .5)) + direc(PHK) * (rk + .0125); e0, e1, e2 = ax, np.cross(direc(PHK), ax), direc(PHK)
    m0, m1 = max(6, NW), max(8, NA // 4); th = np.linspace(.02, np.pi - .02, m0); q = np.arange(m1) / m1 * 2 * np.pi
    KN = np.array([[kc + e0 * .0185 * np.cos(a) + (e1 * .0135 * np.cos(b) + e2 * .0105 * np.sin(b)) * np.sin(a) ** .55 * (1 + .10 * np.cos(4 * b + 3.2 * a) + .05 * np.cos(7 * b - 2 * a)) for b in q] for a in th])
    grid(KN, lambda i, j: UV(.40 + .10 * j / m1, .15 + .30 * i / (m0 - 1)), 1, closed=True)
    # the ends: two strips out of the knot, down the arm and off it, each a thin closed sleeve of cloth
    for k, (length, w0, w1, turn, off, sg) in enumerate(((.100, .0085, .0195, .34, .62, 1), (.078, .0085, .0170, -.30, .80, -1))):
        t = np.linspace(0, 1, tail_n); d0 = e2 * off + e1 * turn * 1.6 + ax * .35; g = ax * .95 + e2 * .20 + e1 * turn; path = [kc + e1 * .006 * sg]; stp = length / (tail_n - 1)
        for a in t[1:]:
            v = d0 * (1 - a) ** 2 + g * (1 - (1 - a) ** 2) + e2 * .28 * np.sin(5.2 * a + k); path.append(path[-1] + v / np.linalg.norm(v) * stp)
        path = np.array(path); tan = np.gradient(path, axis=0); tan /= np.linalg.norm(tan, axis=1, keepdims=True); nc = 5; ring = []
        for i, a in enumerate(t):
            wv = np.cross(tan[i], e2 + .5 * sg * e1 * np.sin(3 * a)); wv /= np.linalg.norm(wv); nv = np.cross(wv, tan[i]); hw = w0 + (w1 - w0) * sst(0, .75, a); x = np.linspace(-1, 1, nc)
            slant = (.012 * x * sg if i == tail_n - 1 else 0 * x); cup = .0038 * (1 - a * .4) * (1 - x * x) + .0016 * np.sin(4 * x + 6 * a)
            c = path[i] + np.outer(x * hw, wv) + np.outer(cup, nv) + np.outer(slant, tan[i]); th_ = np.outer(.0009 * (1 - x ** 6) + .0001, nv); ring.append(np.concatenate([c + th_, (c - th_)[::-1]]))
        rg = np.array(ring); nr = rg.shape[1]; v0 = .52 * k; grid(rg, lambda i, j, v0=v0, nr=nr: UV(.55 + .40 * i / (tail_n - 1), v0 + .04 + .40 * (1 - abs(1 - 2 * j / (nr - 1)))), 1, closed=True)
        b = len(P) - nr; F.append([b + j for j in range(nr)]); T.append([UV(.95, v0 + .04 + .40 * (1 - abs(1 - 2 * j / (nr - 1)))) for j in range(nr)])
    return np.array(P), F, T, np.array(K)


lods = sorted((o for o in D if o.type == 'MESH' and '_LOD' in o.name), key=lambda o: o.name); assert len(lods) == 4
l0 = lods[0].data; outfit = next(i for i, m in enumerate(l0.materials) if m.name.endswith('_Outfit'))
bvh = BVHTree.FromPolygons([v.co for v in l0.vertices], [tuple(p.vertices) for p in l0.polygons if p.material_index == outfit and not p.hide])
for o, res in zip(lods, ((56, 11, 11), (36, 7, 7), (22, 5, 5), (14, 3, 4))):
    me = o.data; assert not me.shape_keys or True
    if me.shape_keys:
        for k in list(me.shape_keys.key_blocks)[::-1]: o.shape_key_remove(k)
    bm = bmesh.new(); bm.from_mesh(me); uvl = bm.loops.layers.uv.active; dl = bm.verts.layers.deform.verify(); lo, hi = UV(-.01, 1.02), UV(1.01, -.02)
    old = [f for f in bm.faces if f.material_index == outfit and all(lo[0] < l[uvl].uv.x < hi[0] and lo[1] < l[uvl].uv.y < hi[1] for l in f.loops)]
    if old: bmesh.ops.delete(bm, geom=old, context='FACES'); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    bm.verts.ensure_lookup_table(); sl = sorted({v.index for f in bm.faces if f.material_index == outfit for v in f.verts}); bm.verts.index_update(); sleeve = [v for v in bm.verts if any(f.material_index == outfit for f in v.link_faces)]
    sc = np.array([v.co[:] for v in sleeve]); P, F, T, K = cloth(*res); G = {g.name: g.index for g in o.vertex_groups}; ng = len(o.vertex_groups); up = {G[n] for n in G if n.startswith('upperarm') and n.endswith('_l')}
    use = np.array([sum(w for g, w in v[dl].items() if g in up) > .5 for v in sleeve]); sc = sc[use]; sw = [dict(v[dl].items()) for v, q in zip(sleeve, use) if q]
    def weights(p):
        d = np.linalg.norm(sc - p, axis=1); ix = np.argsort(d)[:6]; w = 1 / (d[ix] + .004) ** 2; w /= w.sum(); r = {}
        for i, a in zip(ix, w):
            for g, x in sw[i].items(): r[g] = r.get(g, 0) + a * x
        r = dict(sorted(r.items(), key=lambda q: -q[1])[:4]); t = sum(r.values()); return {g: x / t for g, x in r.items()}
    kn = weights(P[K == 1][:40].mean(0)); vs = []
    for p, k in zip(P, K):
        v = bm.verts.new(p); vs.append(v)
        for g, x in (weights(p) if k == 0 else kn).items(): v[dl][g] = float(x)
    ctr = {0: None}; n = 0
    for f, t in zip(F, T):
        q = bm.faces.new([vs[i] for i in f]); q.material_index = outfit; q.smooth = True; n += len(f) - 2
        for lp, c in zip(q.loops, t): lp[uvl].uv = c
    new = list(bm.faces)[-len(F):]; bmesh.ops.recalc_face_normals(bm, faces=new); band = new[:(res[1] - 1) * res[0]]; q = band[len(band) // 2]; c = np.array(q.calc_center_median()); r = c - (A + ax * ((c - A) @ ax))
    if r @ np.array(q.normal) < 0: bmesh.ops.reverse_faces(bm, faces=band)
    bmesh.ops.triangulate(bm, faces=[f for f in bm.faces if len(f.verts) > 3])      # export_char.py writes shape keys only from triangles
    bm.to_mesh(me); bm.free(); me.update(); log('armband', o.name, 'triangles', n, 'replaced', len(old), 'knot weights', {o.vertex_groups[g].name: round(w, 2) for g, w in kn.items()})
save_blend(filepath=bpy.data.filepath)
