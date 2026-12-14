"""The girl's flowers and basket (1997 pictures 331-339: a bunch of white flowers in one hand, a basket on the other).

    blender -b -t 4 <Characters>/NPC/Girl/SK_Girl_Photoreal.blend --python girl_props.py      (run_girl.sh, after girl_build.py)

Both are the low-poly pieces of the Unclaimed child (Unclaimed/npc_girl/Girl/SK_Girl_PR.blend, LOD0, baked into its outfit
atlas), not modelled again. They go onto every LOD as faces of the Gear slot, rigid on the hand bones:

  basket   on hand_l: its handle lies along the knuckles in the closed hand and the basket hangs away from the forearm, so with
           the arm down (the idle and the walk of the shared set) it hangs under the hand; set a little outward, off the skirt.
  flowers  on hand_r: the stems run along the knuckles like a stick in a fist and lean back towards the forearm, so with the
           arm down the bunch points forward and up.

No sixth slot: the girl has a gear set of her own (Textures/T_Girl_PR_Gear_{BC,N,ORM}.png, written by `girl_build.py gear`
BEFORE this stage): the Mother's gear atlas squeezed into the left half, the source's outfit atlas (the two pieces are baked
into it, all over its square) into the right half. This stage halves the u of her shoes and belt and puts the pieces at
0.5 + u / 2. Sizes are larger than the source's (the 1997 bunch is as big as her head) and are measured on the rig, before
the placement (0.66) makes her small."""
import bpy, bmesh, sys, os
import numpy as np
from pathlib import Path
from mathutils import Vector

CHARS = Path(__file__).resolve().parent.parent; HERE = CHARS / 'NPC/Girl'; SRC = CHARS.parent / 'Unclaimed/npc_girl/Girl'
RIG = 1.42                      # the source child (1.185 m) onto the rig (she is 0.66 of it in the game)
BASKET = dict(box=((0.235, 0.41), (-0.26, -0.07), (0.53, 0.705)), origin=(0.32, -0.16, 0.685), scale=RIG * 1.30, out=0.0, along=0.0, thin=0.7)
FLOWERS = dict(box=((-0.38, -0.265), (-0.24, -0.115), (0.61, 0.84)), origin=(-0.325, -0.175, 0.672), scale=RIG * 1.75, lean=0.55, along=0.0, thin=0.8)

STEM_UV = (0.125, 0.25)        # girl_build.py STEM_UV
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
lods = sorted((o for o in bpy.data.objects if o.type == 'MESH' and '_LOD' in o.name), key=lambda o: o.name)
assert len(lods) == 4 and not arm.get('props'), 'girl_props: run on the file girl_build.py wrote'
with bpy.data.libraries.load(str(SRC / 'SK_Girl_PR.blend'), link=False) as (src, dst): dst.objects = ['SK_Girl_PR_LOD0']
so = dst.objects[0]; sme = so.data
outfit = next(i for i, s in enumerate(so.material_slots) if '_Outfit' in s.material.name)      # appended beside the girl's own materials it is ..._Outfit.001


def piece(cfg):
    (x0, x1), (y0, y1), (z0, z1) = cfg['box']
    bm = bmesh.new(); bm.from_mesh(sme)
    def inside(f): return f.material_index == outfit and all(x0 < v.co.x < x1 and y0 < v.co.y < y1 and z0 < v.co.z < z1 for v in f.verts)
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if not inside(f)], context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    me = bpy.data.meshes.new('prop'); bm.to_mesh(me); bm.free()
    return me


def unit(v): return v / np.linalg.norm(v)
def bone(n): return np.array(arm.matrix_world @ arm.data.bones[n].head_local)


def frame(sd):
    d = unit(bone(f'hand_{sd}') - bone(f'lowerarm_{sd}'))                        # down the forearm into the hand
    k = bone(f'pinky_01_{sd}') - bone(f'index_01_{sd}'); k = unit(k - (k @ d) * d)      # along the knuckles, index to little finger
    n = np.cross(d, k); side = np.array([1.0 if sd == 'l' else -1.0, 0.0, 1.0])
    if n @ side < 0: n = -n                                                      # out of the back of the hand
    grip = bone(f'middle_01_{sd}') - n * 0.021 + d * 0.004      # the hollow of the fist (fist() below)
    return d, k, n, grip


def rot(axis, ang):
    a = unit(axis); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]]); return np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * (K @ K)


def fist(o, sd, curl=(1.25, 1.45, 0.85)):
    """Her hands closed round the stems and the handle: the shared clips hold an open hand (the bunch lay loose on her palm).
    The four fingers are curled in the mesh itself and then ride the hand bone alone, so no clip opens them."""
    d, k, n, _ = frame(sd); me = o.data; names = [g.name for g in o.vertex_groups]
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3); new = co.copy(); moved = 0
    hand = o.vertex_groups[f'hand_{sd}']
    for fg in ('index', 'middle', 'ring', 'pinky'):
        chain = [f'{fg}_0{i}_{sd}' for i in (1, 2, 3)]
        if not all(c in names for c in chain): continue
        dirf = unit(bone(chain[1]) - bone(chain[0])); axis = np.cross(dirf, n)      # turning about it takes the finger towards the palm (-n)
        if (rot(axis, 0.5) @ dirf) @ n > 0: axis = -axis
        A = np.eye(3); t = np.zeros(3); T = {}
        for c, ang in zip(chain, curl):      # v' = A v + t, joint by joint down the finger
            h = bone(c); R = rot(axis, ang); A2 = A @ R; t = A @ (h - R @ h) + t; A = A2; T[c] = (A.copy(), t.copy())
        idx = {c: names.index(c) for c in chain}
        for v in me.vertices:
            w = {g.group: g.weight for g in v.groups}; wf = {c: w.get(i, 0.0) for c, i in idx.items()}; s = sum(wf.values())
            if s <= 0: continue
            p = co[v.index]; q = p * (1 - min(s, 1.0)) if s < 1 else np.zeros(3)
            for c, wc in wf.items():
                if wc > 0: q = q + (wc / max(s, 1.0)) * (T[c][0] @ p + T[c][1])
            new[v.index] = q; moved += 1
            for c in chain: o.vertex_groups[c].remove([v.index])
            hand.add([v.index], min(1.0, w.get(hand.index, 0.0) + s), 'REPLACE')
    me.vertices.foreach_set('co', new.reshape(-1)); me.update()
    return moved


def place(me, cfg, sd):
    d, k, n, grip = frame(sd)
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = (co.reshape(-1, 3) - np.array(cfg['origin'])) * cfg['scale']
    if 'out' in cfg:      # the basket: its handle (the source's x) along the knuckles, its height (z) back up the forearm
        Z = -d; X = k; Y = np.cross(Z, X); o = grip + n * cfg['out'] + d * cfg['along']
    else:                 # the flowers: the stems (z) along the knuckles towards the thumb, leaning back to the forearm
        Z = unit(-k - cfg['lean'] * d); X = unit(n - (n @ Z) * Z); Y = np.cross(Z, X); o = grip + d * cfg['along']
    R = np.stack([X, Y, Z], axis=1); assert abs(np.linalg.det(R) - 1) < 1e-6
    me.vertices.foreach_set('co', (o + co @ R.T).reshape(-1)); me.update()
    return f'hand_{sd}'


def green_stems(me):
    """The source's bake of the stems is broken (faces in the dress's red, in white and in black): every long thin piece of the
    bunch goes onto one clean green patch of the atlas."""
    bm = bmesh.new(); bm.from_mesh(me); uvl = bm.loops.layers.uv.active; seen = set(); stems = []
    for v0 in bm.verts:
        if v0.index in seen: continue
        comp = []; stack = [v0]; seen.add(v0.index)
        while stack:
            a = stack.pop(); comp.append(a)
            for e in a.link_edges:
                b = e.other_vert(a)
                if b.index not in seen: seen.add(b.index); stack.append(b)
        P = np.array([v.co for v in comp]); ext = np.sort(np.ptp(P, axis=0))
        if (ext[2] > 0.10 and ext[1] < 0.035) or P[:, 2].max() < 0.765: stems.append({f for v in comp for f in v.link_faces})      # the stems (15 cm and more by 2 cm) and the leaves below the heads
    for faces in stems:      # girl_build.py `gear` paints a clean green patch there (colour, flat normal, full occlusion value)
        for f in faces:
            for lp in f.loops: lp[uvl].uv = STEM_UV
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    # open pieces (petals and leaves are single sheets) get a second side: the Gear material is one-sided in the game
    back = [f for f in bm.faces if any(e.is_boundary for v in f.verts for e in v.link_edges)]
    for f in back:
        g = bm.faces.new([bm.verts.new(v.co) for v in reversed(f.verts)])
        for lp, src in zip(g.loops, reversed(f.loops)): lp[uvl].uv = src[uvl].uv
    print('[PR] girl_props flowers faces', len(bm.faces) - len(back), 'second sides', len(back))
    bm.to_mesh(me); bm.free()
    print('[PR] girl_props stems', len(stems), 'on the patch', STEM_UV)


parts = []
for name, cfg, sd in (('basket', BASKET, 'l'), ('flowers', FLOWERS, 'r')):
    me = piece(cfg); assert len(me.polygons) > 40, (name, len(me.polygons))
    if name == 'flowers': green_stems(me)      # measured in the source's own size, before the piece is placed
    if cfg.get('thin', 1.0) < 1.0:      # the kit's hard budget of 35,000 triangles: the two pieces together were 672 over it
        t_ = bpy.data.objects.new('thin', me); bpy.context.scene.collection.objects.link(t_); md = t_.modifiers.new('d', 'DECIMATE'); md.ratio = cfg['thin']; md.delimit = {'UV'}
        me2 = bpy.data.meshes.new_from_object(t_.evaluated_get(bpy.context.evaluated_depsgraph_get())); bpy.data.objects.remove(t_); bpy.data.meshes.remove(me); me = me2
    b = place(me, cfg, sd); parts.append((me, b))
    print('[PR] girl_props', name, 'faces', len(me.polygons), 'vertices', len(me.vertices), 'on', b)

# The props share the Gear slot: the girl's own gear set (girl_build.py `gear`) is the Mother's gear atlas in its left half and the
# source's outfit atlas (where the two pieces are baked) in its right half, so no sixth slot is needed.
for me, _ in parts: me.uv_layers.active.name = lods[0].data.uv_layers.active.name
images = {}
for role in ('BC', 'N', 'ORM'):
    images[role] = bpy.data.images.load(str(HERE / f'Textures/T_Girl_PR_Gear_{role}.png'))
    if role != 'BC': images[role].colorspace_settings.name = 'Non-Color'
mat = bpy.data.materials['MI_Girl_PR_Gear']
for nd in mat.node_tree.nodes:
    if nd.type == 'TEX_IMAGE' and nd.image:
        role = os.path.splitext(nd.image.filepath)[0].rsplit('_', 1)[-1]; nd.image = images[role]

def slim_dress(o, target):
    """LOD0 under the kit's hard budget: the dress alone gives up the triangles the two pieces add (a vertex group steers the collapse)"""
    me = o.data; tris = sum(len(p_.vertices) - 2 for p_ in me.polygons)
    if tris <= target: return tris
    oi = next(i for i, s_ in enumerate(o.material_slots) if s_.material.name.endswith('_Outfit'))
    other = {v for p_ in me.polygons if p_.material_index != oi for v in p_.vertices}; dress = {v for p_ in me.polygons if p_.material_index == oi for v in p_.vertices} - other
    vg = o.vertex_groups.new(name='slim'); vg.add(sorted(dress), 1.0, 'REPLACE')
    md = o.modifiers.new('slim', 'DECIMATE'); md.ratio = target / tris; md.vertex_group = 'slim'; md.vertex_group_factor = 1000.0; md.delimit = {'UV', 'MATERIAL'}
    while o.modifiers[0].name != 'slim': o.modifiers.move(len(o.modifiers) - 1, 0)      # before the armature
    bpy.context.view_layer.objects.active = o; bpy.ops.object.modifier_apply(modifier='slim'); o.vertex_groups.remove(o.vertex_groups['slim'])
    return sum(len(p_.vertices) - 2 for p_ in o.data.polygons)


prop_tris = sum(len(p_.vertices) - 2 for me, _ in parts for p_ in me.polygons)
print('[PR] girl_props dress slimmed to', slim_dress(lods[0], 34900 - prop_tris), 'for', prop_tris, 'triangles of the two pieces')
for o in lods:
    print('[PR] girl_props fists', o.name, [fist(o, sd) for sd in 'lr'])
    slot = next(i for i, s_ in enumerate(o.material_slots) if s_.material == mat)
    bm = bmesh.new(); bm.from_mesh(o.data); uvl = bm.loops.layers.uv.active; dl = bm.verts.layers.deform.verify()
    for f in bm.faces:      # her shoes and belt: into the left half
        if f.material_index == slot:
            for lp in f.loops: lp[uvl].uv.x *= 0.5
    for me, bname in parts:
        gi = o.vertex_groups[bname].index
        uv = np.empty(len(me.loops) * 2); me.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
        vs = [bm.verts.new(v.co) for v in me.vertices]
        for v in vs: v[dl][gi] = 1.0
        for p in me.polygons:
            try: f = bm.faces.new([vs[i] for i in p.vertices])
            except ValueError: continue
            f.material_index = slot; f.smooth = bname == 'hand_l'      # the basket smooth, the flowers flat (thin prisms and sheets)
            for lp, li in zip(f.loops, p.loop_indices): lp[uvl].uv = (0.5 + 0.5 * uv[li][0], uv[li][1])
    bm.to_mesh(o.data); bm.free(); o.data.update()
    print('[PR] girl_props', o.name, 'triangles', sum(len(p.vertices) - 2 for p in o.data.polygons), 'slots', [s.material.name for s in o.material_slots])
for me, _ in parts: bpy.data.meshes.remove(me)
stray = [s_.material for s_ in so.material_slots if s_.material]; bpy.data.objects.remove(so); bpy.data.meshes.remove(sme)
for m in stray:
    if m.users == 0: bpy.data.materials.remove(m)
arm['props'] = 1
bpy.ops.file.make_paths_relative()
bpy.ops.wm.save_mainfile(compress=True, relative_remap=True)
print('[PR] girl_props saved', os.path.basename(bpy.data.filepath))
