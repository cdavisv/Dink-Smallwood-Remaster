"""Beard cards whose last pieces fold back on themselves (pushed off the chest while the groom was built) ended in a straight crease with a striped
flap (28 Dec 2026). From the first sharp bend on, a card now runs on the way it was going, bending down gently, clear of the clothes.
   blender -b SK_X_Photoreal.blend --python beard_folds.py -- <out.blend>   (after beard_core.py, once)"""
import bpy, re, sys, numpy as np
from collections import defaultdict
from mathutils.bvhtree import BVHTree
out = sys.argv[sys.argv.index('--') + 1]; COS = .72          # the straightened part keeps half its length: folded, it did not add any
unit = lambda v: v / (np.linalg.norm(v) + 1e-12)
for o in sorted((o for o in bpy.data.objects if o.type == 'MESH' and re.fullmatch(r'SK_\w+_Photoreal_LOD\d', o.name)), key=lambda o: o.name):
    me = o.data; mats = [m.name for m in me.materials]; h = next(i for i, m in enumerate(mats) if '_Hair' in m); uv = me.uv_layers.active.data; W = np.array(o.matrix_world); I = np.linalg.inv(W); par = {}
    X = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', X); X = X.reshape(-1, 3) @ W[:3, :3].T + W[:3, 3]; cn = [c.vector[:] for c in me.corner_normals]
    def root(i):
        par.setdefault(i, i)
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    P = [p for p in me.polygons if p.material_index == h]
    for p in P:
        for v in p.vertices[1:]: par[root(v)] = root(p.vertices[0])
    C = defaultdict(list)
    for p in P: C[root(p.vertices[0])].append(p)
    body = BVHTree.FromPolygons([tuple(x) for x in X], [tuple(p.vertices) for p in me.polygons if mats[p.material_index].rsplit('_', 1)[-1] in ('Outfit', 'Skin')])
    ez = np.mean([X[v][2] for p in me.polygons if '_Eyes' in mats[p.material_index] for v in p.vertices]); n = cards = 0
    for c in C.values():
        V = {me.loops[l].vertex_index: uv[l].uv[:] for p in c for l in p.loop_indices}
        if min(X[i][2] for i in V) > ez - .09 or (min(u for u, v in V.values()) < .4999 and max(v for u, v in V.values()) > .5) or min(v for u, v in V.values()) < .2499: continue
        rows = defaultdict(list)
        for i, (u, v) in V.items(): rows[round(v, 3)].append(i)
        R = [rows[k] for k in sorted(rows, reverse=True)]
        if len(R) < 3 or any(len(r) != 2 for r in R): continue
        cards += 1; m = np.array([X[r].mean(0) for r in R]); s = np.diff(m, axis=0); ln = np.linalg.norm(s, axis=1); d = s / (ln[:, None] + 1e-12); bad = [k for k in range(1, len(d)) if d[k] @ d[k - 1] < COS and k >= len(d) // 3]
        if not bad: continue
        k = bad[0]; way = unit(d[max(0, k - 2):k].mean(0)); q = m[k].copy(); side0 = X[R[k][1]] - X[R[k][0]]; w0 = np.linalg.norm(side0) ; n += 1
        for j in range(k + 1, len(R)):
            way = unit(way + np.array([0, 0, -.10])); q = q + way * ln[j - 1] * .5; hit = body.find_nearest(tuple(q), .05)
            if hit[0] is not None:
                a = q - np.array(hit[0]); nn = np.array(hit[1]); g = float(a @ nn)
                if g < .006: q = q + nn * (.006 - g); way = unit(q - (X[R[j - 1]].mean(0)))
            side = unit(side0 - (side0 @ way) * way) * min(np.linalg.norm(X[R[j][1]] - X[R[j][0]]), w0) / 2; sgn = 1 if (uv and V[R[j][1]][0] - V[R[j][0]][0]) * (V[R[k][1]][0] - V[R[k][0]][0]) >= 0 else -1
            X[R[j][0]] = q - side * sgn; X[R[j][1]] = q + side * sgn
    me.vertices.foreach_set('co', (X @ I[:3, :3].T + I[:3, 3]).ravel()); me.update(); me.normals_split_custom_set(cn); me.update(); print('FOLDS', o.name, 'cards', cards, 'straightened', n)
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True, copy=True)
