"""A single short hair card at the maiden's left temple stood off the skin and pointed against the comb (seen on every maiden and the girl
in the game, 28 Dec 2026). Takes such cards out on every level; a clean mesh is left as it is.
    blender -b SK_X_Photoreal.blend --python temple_lock.py"""
import bpy, bmesh, numpy as np
from mathutils.bvhtree import BVHTree
n = 0
for o in [x for x in bpy.data.objects if x.type == 'MESH' and '_LOD' in x.name]:
    me = o.data; mats = [s.material.name if s.material else '' for s in o.material_slots]; V = np.array([v.co[:] for v in me.vertices])
    of = lambda tag: [p for p in me.polygons if tag in mats[p.material_index]]
    skin, eyes, hair = of('_Skin'), of('_Eyes'), of('_Hair')
    if not (skin and eyes and hair): continue
    eye = np.mean([V[v] for p in eyes for v in p.vertices], 0); body = BVHTree.FromPolygons([tuple(v) for v in V], [tuple(p.vertices) for p in skin]); par = {}
    def root(i):
        par.setdefault(i, i)
        while par[i] != i: par[i] = par[par[i]]; i = par[i]
        return i
    for p in hair:
        for v in p.vertices[1:]: par[root(v)] = root(p.vertices[0])
    card = {}
    for p in hair: card.setdefault(root(p.vertices[0]), []).append(p)
    out = []
    for ps in card.values():
        q = V[sorted({v for p in ps for v in p.vertices})]; lo, hi = q.min(0) - eye, q.max(0) - eye
        if len(ps) <= 12 and lo[0] > .055 and hi[0] < .095 and lo[1] > -.012 and hi[1] < .06 and lo[2] > -.02 and hi[2] < .05 and np.ptp(q, 0).max() < .06:
            off = max(body.find_nearest(tuple(x))[3] or 0 for x in q)
            if off > .0095 and lo[2] < .005 or off > .015: out += [p.index for p in ps]; print('[PR] temple_lock', o.name, 'faces', len(ps), 'off the skin %.1f mm' % (off * 1000), lo.round(3), hi.round(3))
    if out:
        cn = [tuple(c.vector) for c in me.corner_normals]; keep = [i for p in me.polygons if p.index not in set(out) for i in p.loop_indices]; custom = me.has_custom_normals
        bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.faces[i] for i in out], context='FACES'); bm.to_mesh(me); bm.free(); me.update()
        if custom and len(keep) == len(me.loops): me.normals_split_custom_set([cn[i] for i in keep])
        n += len(out)
if n: bpy.ops.wm.save_mainfile(compress=True)
print('[PR] temple_lock', bpy.data.filepath.split('/')[-1], 'faces taken out', n)
