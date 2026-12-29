"""Skin that pokes through the cloth just inside a neckline goes back behind it (the girl's jagged collar, 28 Dec 2026). Positions of covered skin only; what shows above the edge stays.
   blender -b SK_X_Photoreal.blend --python skin_tuck.py -- <out.blend>   (once)"""
import bpy, re, sys, numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from collections import Counter
out = sys.argv[sys.argv.index('--') + 1]; GAP = .005
def slot(me, part): return next(i for i, m in enumerate(me.materials) if m.name.endswith('_PR_' + part))
for o in sorted((o for o in bpy.data.objects if o.type == 'MESH' and re.fullmatch(r'SK_\w+_Photoreal_LOD\d', o.name)), key=lambda o: o.name):
    me = o.data; W = o.matrix_world; I = W.inverted(); so, sk = slot(me, 'Outfit'), slot(me, 'Skin'); P = [W @ v.co for v in me.vertices]
    F = [tuple(p.vertices) for p in me.polygons if p.material_index == so]; key = lambda i: tuple(round(c, 4) for c in P[i]); E = Counter(frozenset((key(f[a]), key(f[a - 1]))) for f in F for a in range(len(f))); rim = {k for e, c in E.items() if c == 1 for k in e}
    t = BVHTree.FromPolygons(P, F); cn = [c.vector.copy() for c in me.corner_normals]; R = W.to_3x3(); vn = [(R @ v.normal).normalized() for v in me.vertices]; vs = {i for p in me.polygons if p.material_index == sk for i in p.vertices}; n = 0; mx = 0
    for i in vs:
        p = P[i]
        if not (1.36 < p.z < 1.62 and abs(p.x) < .16): continue
        h, nn, fi, d = t.find_nearest(p, .03)
        if h is None: continue
        if nn.dot(vn[i]) < 0: nn = -nn                           # the lining's faces look at the body: out is where the skin faces
        v = p - h; s = v.dot(nn)
        if nn.dot(vn[i]) < .3 or s > .015: continue
        if (v - nn * s).length > .002 or s < -GAP: continue      # beyond the edge of the cloth (it shows), or already behind it
        P[i] = p - nn * (s + GAP); n += 1; mx = max(mx, s + GAP)
    for i in vs: me.vertices[i].co = I @ P[i]
    me.update(); me.normals_split_custom_set([tuple(c) for c in cn]); me.update(); print('TUCK', o.name, n, 'vertices, most', round(mx * 1000, 1), 'mm')
bpy.ops.wm.save_as_mainfile(filepath=out, compress=True, copy=True)
