"""The broad cards of a beard's core stretched one narrow lock of the atlas over four centimetres: coarse strips with a straight end (the old man
in the game, 28 Dec 2026). They now show a wide tile, whose strands card_ends.py lets end one by one. UVs only.
   blender -b SK_X_Photoreal.blend --python beard_core.py -- <out.blend> [narrowest width in m, default .024]   (once)"""
import bpy, re, sys, numpy as np
from collections import defaultdict
A = sys.argv[sys.argv.index('--') + 1:]; out = A[0]; wmin = float(A[1]) if len(A) > 1 else .024
for o in sorted((o for o in bpy.data.objects if o.type == 'MESH' and re.fullmatch(r'SK_\w+_Photoreal_LOD\d', o.name)), key=lambda o: o.name):
    me = o.data; h = next(i for i, m in enumerate(me.materials) if '_Hair' in m.name); uv = me.uv_layers.active.data; W = o.matrix_world; par = {}
    def root(i):
        par.setdefault(i, i)
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    P = [p for p in me.polygons if p.material_index == h]
    for p in P:
        for v in p.vertices[1:]: par[root(v)] = root(p.vertices[0])
    C = defaultdict(list)
    for p in P: C[root(p.vertices[0])].append(p)
    eyes = [i for i, m in enumerate(me.materials) if '_Eyes' in m.name]; ez = np.mean([(W @ me.vertices[v].co).z for p in me.polygons if p.material_index in eyes for v in p.vertices]); wid = []; n = 0; rng = np.random.default_rng(5)
    for c in C.values():
        L = [l for p in c for l in p.loop_indices]; U = np.array([uv[l].uv[:] for l in L]); X = np.array([(W @ me.vertices[me.loops[l].vertex_index].co)[:] for l in L])
        if U[:, 0].min() < .4999 or U[:, 1].min() < .2499 or X[:, 2].min() > ez - .09: continue          # a narrow lock tile, reaching below the mouth
        top = U[:, 1] > U[:, 1].max() - .01; a, b = X[top], U[top]; w = np.linalg.norm(a[b[:, 0].argmax()] - a[b[:, 0].argmin()]); wid.append(w)
        if w < wmin: continue
        u0, u1, v0, v1 = U[:, 0].min(), U[:, 0].max(), U[:, 1].min(), U[:, 1].max(); t = int(rng.integers(0, 4)) * .125; s = min(.113, .113 * w / .045 * rng.uniform(.75, 1)); x = t + .006 + rng.random() * (.113 - s); f = rng.random() < .5; e = .5 - .014
        for l, (u, v) in zip(L, U): q = (u - u0) / (u1 - u0 + 1e-9); q = 1 - q if f else q; uv[l].uv = (x + q * s, e - (v1 - v) / (v1 - v0 + 1e-9) * (e - .2515))
        n += 1
    print('CORE', o.name, 'cards', len(wid), 'widths mm', (np.percentile(wid, (5, 25, 50, 75, 90, 99)) * 1000).round(1) if wid else '', 'remapped', n)
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True, copy=True)
