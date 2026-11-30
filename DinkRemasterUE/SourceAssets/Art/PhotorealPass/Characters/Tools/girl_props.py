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
BASKET = dict(box=((0.235, 0.41), (-0.26, -0.07), (0.53, 0.705)), origin=(0.32, -0.16, 0.685), scale=RIG * 1.30, out=0.055, along=0.015)
FLOWERS = dict(box=((-0.38, -0.265), (-0.24, -0.115), (0.61, 0.84)), origin=(-0.325, -0.175, 0.672), scale=RIG * 1.75, lean=0.55, along=0.01)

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
    grip = (bone(f'middle_01_{sd}') + bone(f'hand_{sd}')) / 2 - n * 0.012 + d * 0.03      # the hollow of the closed hand
    return d, k, n, grip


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
    bunch gets one green texel of the atlas, the greenest any stem face has."""
    im = bpy.data.images.load(str(SRC / 'T_Girl_PR_Outfit_BC.png')); w, h = im.size
    px = np.empty(w * h * 4, np.float32); im.pixels.foreach_get(px); px = px.reshape(h, w, 4)[..., :3]; bpy.data.images.remove(im)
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
    best = None
    for faces in stems:
        for f in faces:
            c = sum((lp[uvl].uv for lp in f.loops), Vector((0, 0))) / len(f.loops); r, g, b = px[min(h - 1, int(c.y * h)), min(w - 1, int(c.x * w))]
            score = g - max(r, b)
            if best is None or score > best[0]: best = (score, c.copy(), (r, g, b))
    for faces in stems:
        for f in faces:
            for lp in f.loops: lp[uvl].uv = best[1]
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    # open pieces (petals and leaves are single sheets) get a second side: the Gear material is one-sided in the game
    back = [f for f in bm.faces if any(e.is_boundary for v in f.verts for e in v.link_edges)]
    for f in back:
        g = bm.faces.new([bm.verts.new(v.co) for v in reversed(f.verts)])
        for lp, src in zip(g.loops, reversed(f.loops)): lp[uvl].uv = src[uvl].uv
    print('[PR] girl_props flowers faces', len(bm.faces) - len(back), 'second sides', len(back))
    bm.to_mesh(me); bm.free()
    print('[PR] girl_props stems', len(stems), 'one texel', np.round(best[1], 4), 'colour', np.round(best[2], 3))


parts = []
for name, cfg, sd in (('basket', BASKET, 'l'), ('flowers', FLOWERS, 'r')):
    me = piece(cfg); assert len(me.polygons) > 40, (name, len(me.polygons))
    if name == 'flowers': green_stems(me)      # measured in the source's own size, before the piece is placed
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

for o in lods:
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
