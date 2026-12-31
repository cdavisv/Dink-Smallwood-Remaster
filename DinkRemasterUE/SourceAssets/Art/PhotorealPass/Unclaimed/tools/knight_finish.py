"""Last step of the armoured knight after build_knight.py: works on the finished game meshes and maps, so nothing is baked again.

1. The right gauntlet. The builder closes it round a haft held by an arm that hangs straight down; the game's guard holds his
   forearm level (AnimationPassV1 Guard_Stand), so that fist lay across the pole. It is replaced by the left gauntlet mirrored
   (same UVs), its fingers closed round the haft on the palm side and the thumb laid over them.
2. Plates with an open back (the shoulder lames, tassets, straps) get an inner face: seen from behind only their rolled rim was drawn.
3. The mail is iron, not cloth: its base colour goes down, the share is read from the mail parts' own UV triangles.

    blender -b --python knight_finish.py -- <SK_Knight_PR.blend> <out folder> <mesh.blend>
"""
import bpy, bmesh, sys, os, math, numpy as np
from mathutils import Matrix, Vector
A = sys.argv[sys.argv.index('--') + 1:]; SRC, OUT, PARTS = A[:3]
RC, RR = (.074, .040), .0310                                 # the haft's middle from the wrist (along the hand, towards the palm), and the ring the finger bones lie on


UPR, PIV = Vector((.216, .429, .877)).normalized(), np.array([.025, 0, 0.])         # which way is up for this hand when the guard stands (its axes: along, palm, thumb side), and the point in the cuff it turns about


def unit(v): v = np.array(v, float); return v / np.linalg.norm(v)


def hand_frame(arm, s):
    b = arm.data.bones; wr = np.array(b['hand_' + s].head_local); he = np.array(b['hand_' + s].tail_local); sx = 1 if s == 'l' else -1
    dn = unit(he - wr); pm = np.array([-sx, 0, 0.]); pm = unit(pm - dn * (pm @ dn)); wd = np.cross(dn, pm); wd *= -np.sign(wd[1]); return wr, np.stack([dn, pm, wd])


def finger_pieces():
    """(old start, old end, old up, new start, new end, new up) of every finger plate, in the hand's own axes (along, palm, thumb side)"""
    out = []
    for f, (off, ls) in enumerate(((0.034, 0.96), (0.0115, 1.05), (-0.0115, 1.0), (-0.034, 0.82))):
        p = np.array([.088 + .004 - .004 * abs(f - 1.3), 0, off]); a = 0.0; q = np.array([.0925 - .0015 * abs(f - 1.3), .006, off * .97]); ring = RR * (1.0 if f < 3 else .96)
        for g, (sl, bend) in enumerate(((.040, 28), (.028, 52), (.023, 38))):
            a += math.radians(bend); v = np.array([math.cos(a), math.sin(a), 0]); e = p + v * sl * ls; up = np.array([-math.sin(a), math.cos(a), 0])
            if g == 0: th = math.radians(4 + 2 * abs(f - 1)); r = np.array([RC[0] + ring * math.cos(th), RC[1] + ring * math.sin(th), off * .97])
            else:
                th += 2 * math.asin(min(.95, sl * ls * 1.06 / (2 * ring))); r = np.array([RC[0] + ring * math.cos(th), RC[1] + ring * math.sin(th), off * .97])
            w = unit(r - q); out.append((p, e, up, q, r, np.array([-w[1], w[0], 0]))); p, q = e, r
    p = np.array([.038, .006, .040]); q = np.array([.036, .012, .041])
    for g, (sl, v, r) in enumerate(((.038, (.72, .42, .42), (.0385, .056, .040)), (.032, (.80, .60, -.05), (.0600, .0755, .0300)))):
        v = unit(v); e = p + v * sl; r = np.array(r); w = unit(r - q); wd = np.array([0, 0, 1.0]); out.append((p, e, unit(np.cross(v, wd)), q, r, unit(np.cross(w, wd)))); p, q = e, r
    return out


def comps(bm):
    bm.verts.ensure_lookup_table(); seen = set(); out = []
    for v in bm.verts:
        if v.index in seen: continue
        st = [v]; seen.add(v.index); c = []
        while st:
            x = st.pop(); c.append(x)
            for e in x.link_edges:
                y = e.other_vert(x)
                if y.index not in seen: seen.add(y.index); st.append(y)
        out.append(c)
    return out


def finish(o, arm):
    me = o.data; custom = 'custom_normal' in me.attributes; bm = bmesh.new(); bm.from_mesh(me); bm.verts.index_update(); dl = bm.verts.layers.deform.verify(); gi = {g.name: g.index for g in o.vertex_groups}; wl, FL = hand_frame(arm, 'l'); wr, FR = hand_frame(arm, 'r')
    pcs = finger_pieces(); mid = np.array([(p + e) / 2 for p, e, *_ in pcs]); L, R = gi['hand_l'], gi['hand_r']; left = []; drop = []; opened = []
    for c in comps(bm):
        P = np.array([v.co for v in c]); w = c[0][dl]; b = max(w.keys(), key=lambda k: w[k]) if w.keys() else -1; m = P.mean(0)
        if b == L and (FL @ (m - wl))[0] > .034: left.append((c, (P - wl) @ FL.T))
        if b == R and np.ptp(P[:, 2]) < .5 and np.linalg.norm(m - wr) < .16 and (FR @ (m - wr))[0] > .034: drop += c
        elif any(e.is_boundary for v in c for e in v.link_edges): opened.append(c)
    n0 = len(bm.verts); print('FINISH', o.name, 'verts', n0, 'left pieces', len(left), 'dropped', len(drop), 'open plates', len(opened), 'custom normals', custom)
    for c in opened:                                          # the inner side: the same faces turned about, a plate's thickness further in
        fs = list({f for v in c for f in v.link_faces}); no = {v: v.normal.copy() for v in c}; d = bmesh.ops.duplicate(bm, geom=fs); mp = d['vert_map']
        for v in c: nv = mp[v]; nv.co = v.co - no[v] * .0012
        bmesh.ops.reverse_faces(bm, faces=[g for g in d['geom'] if isinstance(g, bmesh.types.BMFace)])
    TW = np.array(Vector((0, 0, 1)).rotation_difference(UPR).to_matrix())                                   # the haft stands upright, so the closed hand turns in its cuff until its tunnel does too
    for c, Q in left:
        fs = list({f for v in c for f in v.link_faces}); d = bmesh.ops.duplicate(bm, geom=fs); mp = d['vert_map']; m = Q.mean(0); far = np.linalg.norm(mid - m, axis=1); k = int(far.argmin()); size = np.ptp(Q, axis=0).max()
        if far[k] < .012 and size < .07:                      # a finger plate: from its old place to its new one, stretched along itself only
            p, e, u, q, r, u2 = pcs[k]; a0, a1 = unit(e - p), unit(r - q); F0 = np.stack([a0, u, np.cross(a0, u)]); F1 = np.stack([a1, u2, np.cross(a1, u2)]); X = (Q - (p + e) / 2) @ F0.T; X[:, 0] *= np.linalg.norm(r - q) / np.linalg.norm(e - p); Q = X @ F1 + (q + r) / 2
        Q = (Q - PIV) @ TW.T + PIV
        for v, x in zip(c, Q):
            nv = mp[v]; nv.co = Vector(wr + x @ FR); nv[dl].clear(); nv[dl][R] = 1.0
        bmesh.ops.reverse_faces(bm, faces=[g for g in d['geom'] if isinstance(g, bmesh.types.BMFace)])
    bmesh.ops.delete(bm, geom=drop, context='VERTS'); bm.to_mesh(me); bm.free()
    if custom and 'custom_normal' in me.attributes: me.attributes.remove(me.attributes['custom_normal'])
    me.update(); me.calc_loop_triangles(); print('FINISH', o.name, 'triangles', len(me.loop_triangles), 'vertices', len(me.vertices))


def raster(uv, size, mask):
    """marks the texels of UV triangles (n, 3, 2)"""
    for t in uv * size:
        x0, y0 = np.floor(t.min(0) - 2).astype(int).clip(0, size - 1); x1, y1 = np.ceil(t.max(0) + 2).astype(int).clip(0, size - 1); X, Y = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5); a, b, c = t
        den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-9: continue
        l0 = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / den; l1 = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / den; e = 3.0 / max(1.0, math.sqrt(abs(den))); mask[y0:y1 + 1, x0:x1 + 1] |= (l0 > -e) & (l1 > -e) & (l0 + l1 < 1 + e)
    return mask


bpy.ops.wm.open_mainfile(filepath=SRC)
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); obs = [o for o in bpy.data.objects if o.type == 'MESH' and any(m.type == 'ARMATURE' for m in o.modifiers)]
if 'dry' in A: print([(o.name, len(o.data.vertices), [a.name for a in o.data.attributes]) for o in obs])
for o in obs: finish(o, arm)
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'SK_Knight_PR.blend'), compress=True)

sys.path.insert(0, os.environ.get('KNIGHT_TOOLS') or os.path.dirname(os.path.abspath(__file__))); sys.dont_write_bytecode = True
import json, creature
for i, o in enumerate(sorted(obs, key=lambda o: o.name)): creature.export_skeletal(os.path.join(OUT, 'SK_Knight_PR_LOD%d.fbx' % i), arm, o)
json.dump([len(o.data.loop_triangles) for o in sorted(obs, key=lambda o: o.name)], open(os.path.join(OUT, 'tris.json'), 'w'))

# ---- the mail
from PIL import Image
lo = next(o for o in obs if o.name.endswith('LOD0')); me = lo.data; pt = np.zeros(len(me.vertices), np.int32); me.attributes['part'].data.foreach_get('value', pt); co = np.array([v.co for v in me.vertices]); me.calc_loop_triangles()
with bpy.data.libraries.load(PARTS) as (a_, b_): b_.objects = list(a_.objects)
mail = [o for o in b_.objects if o and o.type == 'MESH' and any(m and m.name.startswith('mail') for m in o.data.materials)]; ids = []
for i in np.unique(pt):
    q = co[pt == i]; box = np.r_[q.min(0), q.max(0)]
    for o in mail:
        m = np.array([v.co for v in o.data.vertices]); d = np.abs(np.r_[m.min(0), m.max(0)] - box).max()
        if d < .006: ids.append(int(i)); print('MAIL part', i, o.name, round(float(d), 4)); break
uv = np.array([d.uv for d in me.uv_layers['UVMap'].data]) if 'UVMap' in me.uv_layers else np.array([d.uv for d in me.uv_layers[0].data]); tri = [t.loops[:] for t in me.loop_triangles if pt[t.vertices[0]] in ids]; base = os.path.dirname(SRC); mask = None
for f in ('T_Knight_PR_BC.png', 'T_Knight_PR_Red_BC.png', 'T_Knight_PR_Silver_BC.png'):
    im = np.asarray(Image.open(os.path.join(base, f)).convert('RGB'), np.float32) / 255; n = im.shape[0]
    if mask is None: mask = raster(uv[np.array(tri)], n, np.zeros((n, n), bool))[::-1]; print('MAIL covers %.1f%% of the map, mean colour %s' % (100 * mask.mean(), im[mask].mean(0).round(3)))
    g = im[mask]; g = np.clip(g, 0, 1) ** 1.12 * np.array([.60, .60, .615]); im = im.copy(); im[mask] = g; Image.fromarray((im * 255 + .5).astype(np.uint8)).save(os.path.join(OUT, f))
print('FINISH done')
