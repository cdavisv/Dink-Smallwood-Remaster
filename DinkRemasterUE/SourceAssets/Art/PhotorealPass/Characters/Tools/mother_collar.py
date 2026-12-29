"""The women's dress (Mother, the maidens, the girl: one pattern), 28 Dec 2026: the neckline at the nape runs as one even curve instead of a torn zigzag, the dents on the shoulders are eased out.
Positions only: weights, UVs, slots and triangle counts stay.   blender -b SK_X_Photoreal.blend --python mother_collar.py -- <out.blend>   (once)"""
import bpy, re, sys, numpy as np
from mathutils.bvhtree import BVHTree
from collections import Counter, defaultdict
out = sys.argv[sys.argv.index('--') + 1]
def slot(me, part): return next(i for i, m in enumerate(me.materials) if m.name.endswith('_PR_' + part))
for o in sorted((o for o in bpy.data.objects if o.type == 'MESH' and re.fullmatch(r'SK_\w+_Photoreal_LOD\d', o.name)), key=lambda o: o.name):
    L = o.name[3:]; me = o.data; so = slot(me, 'Outfit'); W = np.array(o.matrix_world); n = len(me.vertices)
    P = np.empty(n * 3); me.vertices.foreach_get('co', P); P = P.reshape(-1, 3) @ W[:3, :3].T + W[:3, 3]; Q = P.copy()
    faces = [tuple(p.vertices) for p in me.polygons if p.material_index == so]; vo = np.array(sorted({i for f in faces for i in f}))
    key = {i: tuple(np.round(P[i], 4)) for i in vo}; ids = {k: j for j, k in enumerate(sorted(set(key.values())))}; g = np.array([ids[key[i]] for i in vo]); X = np.array(sorted(ids)); X0 = X.copy()
    of = dict(zip(vo, g)); E = Counter(tuple(sorted((of[f[a]], of[f[a - 1]]))) for f in faces for a in range(len(f))); adj = defaultdict(set); nb = defaultdict(set)
    for (a, b), c in E.items():
        nb[a].add(b); nb[b].add(a)
        if c == 1: adj[a].add(b); adj[b].add(a)
    s = min((k for k in adj if abs(X[k][0]) < .03 and X[k][2] > 1.38), key=lambda k: X[k][1]); loop = [s, min(adj[s])]
    while loop[-1] != s:
        nx = [k for k in adj[loop[-1]] if k != loop[-2] and (k == s or k not in loop)]
        if not nx: break
        loop.append(nx[0])
    loop = np.array(loop[:-1]); C = X[loop]; m = len(loop); i = np.arange(m)
    sig = 3.2 * m / 70; d = np.minimum(abs(i[:, None] - i), m - abs(i[:, None] - i)); K = np.exp(-.5 * (d / sig) ** 2); K /= K.sum(1, keepdims=True); S = K @ (K @ C)
    w = np.clip((C[:, 1] - .015) / .03, 0, 1)[:, None]; T = C * (1 - w) + S * w                         # the front keeps its shape
    mv = T - C; D = np.linalg.norm(X[:, None] - C[None], axis=2); k = np.exp(-(D / .012) ** 2) + 1e-12; near = np.clip(1 - (D.min(1) - .002) / .035, 0, 1) ** 1.5
    X = X + (k @ mv) / k.sum(1, keepdims=True) * near[:, None]; X[loop] = T
    # dents: a vertex off the average of its neighbours eases back, on the shoulders between collar and sleeve seam
    z = (abs(abs(X[:, 0]) - .125) < .055) & (X[:, 2] > 1.42) & (X[:, 1] > -.09) & (X[:, 1] < .09); fix = z & ~np.isin(np.arange(len(X)), list(adj)); a = X.copy()
    for it in range(8):
        for lam in (.5, -.52): a[fix] += lam * np.array([a[list(nb[j])].mean(0) - a[j] for j in np.nonzero(fix)[0]]) if fix.any() else 0
    X = a; sk = slot(me, 'Skin'); t = BVHTree.FromPolygons([tuple(p) for p in P], [tuple(p.vertices) for p in me.polygons if p.material_index == sk])
    near2 = fix; X2 = X.copy(); tri = [[of[i] for i in f] for f in faces]; tri = [f for f in tri if all(X[j][2] > 1.38 for j in f)]
    for it in range(12):                                # the cloth stays 5 mm clear of the skin, at its corners and in the middle of its faces
        up = np.zeros_like(X); c = np.zeros(len(X))
        for js, p in [([j], X[j]) for j in np.nonzero(near2)[0]] + [(f, X[f].mean(0)) for f in tri] + [([f[a], f[a - 1]], (X[f[a]] + X[f[a - 1]]) / 2) for f in tri for a in range(len(f))]:
            h = t.find_nearest(tuple(p), .06)
            if h[0] is None: continue
            nn = np.array(h[1]); v = p - np.array(h[0]); q = .005 - float(v @ nn)
            if np.linalg.norm(v - (v @ nn) * nn) > .003 or q > .02: continue
            if q > 0:
                for j in js: up[j] += nn * min(q, .008); c[j] += 1
        m2 = near2 & (c > 0); X[m2] += up[m2] / c[m2][:, None]; mvv = X - X2; ln = np.linalg.norm(mvv, axis=1, keepdims=True); X = X2 + mvv * np.minimum(1, .009 / np.maximum(ln, 1e-9))
    print('LIFT left', int(m2.sum())); Q[vo] = X[g]; print('COLLAR', L, 'loop', m, 'max move mm', round(float(np.linalg.norm(X - X0, axis=1).max() * 1000), 1), 'eased', int(fix.sum()), 'custom normals', me.has_custom_normals)
    I = np.linalg.inv(W); me.vertices.foreach_set('co', ((Q @ I[:3, :3].T) + I[:3, 3]).ravel())
    # shading follows the moved cloth: welded area-weighted normals there, the stored ones everywhere else
    cn = np.empty(len(me.loops) * 3); me.corner_normals.foreach_get('vector', cn); cn = cn.reshape(-1, 3).copy(); me.update(); FN = np.zeros_like(X)
    for f in faces: FN[[of[i] for i in f]] += np.cross(X[of[f[1]]] - X[of[f[0]]], X[of[f[2]]] - X[of[f[0]]])
    FN = FN @ W[:3, :3]; FN /= np.linalg.norm(FN, axis=1, keepdims=True) + 1e-12; moved = np.linalg.norm(X - X0, axis=1) > .0004; hit = 0
    for p in me.polygons:
        if p.material_index != so: continue
        for l in p.loop_indices:
            j = of[me.loops[l].vertex_index]
            if moved[j]: cn[l] = FN[j]; hit += 1
    me.normals_split_custom_set(cn.tolist()); me.update(); print('NORMALS', hit)
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True, copy=True)
