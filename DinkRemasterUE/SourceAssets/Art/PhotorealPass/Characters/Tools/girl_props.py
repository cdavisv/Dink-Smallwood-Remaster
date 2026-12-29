"""The girl's flowers and basket (1997 pictures 331-339: a bunch of white flowers in one hand, a basket on the other).

    blender -b -t 4 <Characters>/NPC/Girl/SK_Girl_Photoreal.blend --python girl_props.py      (run_girl.sh, after girl_build.py)

Both are modelled in girl_posy.py (28 Dec 2026), once per level. They go onto every LOD as faces of the Gear slot, rigid on the hand bones:

  basket   on hand_l: its handle lies along the knuckles in the closed hand and the basket hangs away from the forearm, so with
           the arm down (the idle and the walk of the shared set) it hangs under the hand; set a little outward, off the skirt.
  flowers  on hand_r: the stems run along the knuckles like a stick in a fist and lean back towards the forearm, so with the
           arm down the bunch points forward and up.

No sixth slot: the girl has a gear set of her own (Textures/T_Girl_PR_Gear_{BC,N,ORM}.png, written by `girl_build.py gear` and
`girl_posy.py tex` BEFORE this stage): the Mother's gear atlas squeezed into the left half, willow, linen, petals and leaves in the
right half. This stage halves the u of her shoes and belt. Sizes are measured on the rig, before the placement (0.66) makes her small."""
import bpy, bmesh, sys, os
import numpy as np
from pathlib import Path
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
import girl_posy
CHARS = Path(__file__).resolve().parent.parent; HERE = CHARS / 'NPC/Girl'
BASKET = dict(out=0.0, along=0.0)
FLOWERS = dict(lean=0.55, along=0.0)

arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
lods = sorted((o for o in bpy.data.objects if o.type == 'MESH' and '_LOD' in o.name), key=lambda o: o.name)
assert len(lods) == 4 and not arm.get('props'), 'girl_props: run on the file girl_build.py wrote'


def unit(v): return v / np.linalg.norm(v)
def bone(n): return np.array(arm.matrix_world @ arm.data.bones[n].head_local)


def frame(sd):
    d = unit(bone(f'hand_{sd}') - bone(f'lowerarm_{sd}'))                        # down the forearm into the hand
    k = bone(f'pinky_01_{sd}') - bone(f'index_01_{sd}'); k = unit(k - (k @ d) * d)      # along the knuckles, index to little finger
    n = np.cross(d, k); side = np.array([1.0 if sd == 'l' else -1.0, 0.0, 1.0])
    if n @ side < 0: n = -n                                                      # out of the back of the hand
    return d, k, n, GRIP.get(sd)      # the hollow of the fist, found by fist() on LOD0


GRIP = {}
def rot(axis, ang):
    a = unit(axis); K = np.array([[0, -a[2], a[1]], [a[2], 0, -a[0]], [-a[1], a[0], 0]]); return np.eye(3) + np.sin(ang) * K + (1 - np.cos(ang)) * (K @ K)


JOINTS = ((0.10, 1.15), (0.42, 1.45), (0.74, 0.95))      # where along a finger (0 web, 1 tip) it bends, and by how much


def fingers(o, sd):
    """The four fingers as the mesh has them: the pieces the hand falls into beyond the webs. The finger bones of the shared skeleton do not
    lie in the girl's fingers (two of hers hang on the index bones), so turning about the bones tore them (until 28 Dec 2026)."""
    d, k, n, _ = frame(sd); me = o.data; names = [g.name for g in o.vertex_groups]; skin = {i for i, m_ in enumerate(o.material_slots) if m_.material.name.endswith('_Skin')}
    hand0 = bone(f'hand_{sd}'); fam = {i for i, q in enumerate(names) if q.endswith('_' + sd) and q.split('_')[0] in ('hand', 'index', 'middle', 'ring', 'pinky', 'thumb')}; thumb = {i for i in fam if names[i].startswith('thumb')}
    pts = {}; w_thumb = {}; co = {}
    for p_ in me.polygons:
        if p_.material_index not in skin: continue
        for vi in p_.vertices:
            if vi in co: continue
            v = me.vertices[vi]; w = {g.group: g.weight for g in v.groups}
            if sum(x for i, x in w.items() if i in fam) < .5: continue
            co[vi] = np.array(v.co); w_thumb[vi] = sum(x for i, x in w.items() if i in thumb)
    key = {vi: tuple(np.round(c, 5)) for vi, c in co.items()}; edges = [(key[a], key[b]) for p_ in me.polygons if p_.material_index in skin for a, b in p_.edge_keys if a in co and b in co]
    along = {key[vi]: float((c - hand0) @ d) for vi, c in co.items()}; far = max(along.values())
    for cut in np.arange(.55, .85, .01) * far:
        par = {q: q for q, t in along.items() if t > cut}
        def root(q):
            while par[q] != q: par[q] = par[par[q]]; q = par[q]
            return q
        for a, b in edges:
            if a in par and b in par: par[root(a)] = root(b)
        comp = {}
        for vi, q in key.items():
            if q in par: comp.setdefault(root(q), []).append(vi)
        comp = [c for c in comp.values() if np.mean([w_thumb[v] for v in c]) < .4 and max(along[key[v]] for v in c) - cut > .018]
        if len(comp) == 4: break
    else: raise AssertionError(('fingers', o.name, sd))
    out = []
    for c in comp:
        P = np.array([co[v] for v in c]); t = P @ d; lo = P[t < t.min() + .010].mean(0); tip = P[t > t.max() - .006].mean(0); u = unit(tip - lo); a_ = unit(np.cross(n, u)); N = np.cross(u, a_)
        if N @ n < 0: N = -N; a_ = -a_
        out.append(dict(v=c, base=lo + u * (((P - lo) @ u).min()), u=u, a=a_, N=N, L=float(np.ptp((P - lo) @ u))))
    return out


def fist(o, sd):
    """Her hands closed round the stems and the handle: the shared clips hold an open hand. Every finger is bent along its own middle line,
    in the mesh itself (no width or thickness is lost), and rides the hand bone alone, so no clip opens it."""
    F = fingers(o, sd); me = o.data; hollow = []
    for f in F:
        s_ = np.linspace(0, 1, 201); phi = sum(amt * np.clip((s_ - at) / .17 + .5, 0, 1) ** 2 * (3 - 2 * np.clip((s_ - at) / .17 + .5, 0, 1)) for at, amt in JOINTS)
        T = np.cos(phi)[:, None] * f['u'] - np.sin(phi)[:, None] * f['N']; C = f['base'] + np.vstack([np.zeros(3), np.cumsum((T[1:] + T[:-1]) / 2, axis=0)]) * f['L'] / 200
        hollow.append((C[50:].mean(0), f))
        for vi in f['v']:
            q = np.array(me.vertices[vi].co) - f['base']; t = min(max(q @ f['u'] / f['L'], 0), 1); i = t * 200; c = np.array([np.interp(i, range(201), C[:, x]) for x in range(3)]); ph = np.interp(i, range(201), phi)
            me.vertices[vi].co = c + (q @ f['a']) * f['a'] + (q @ f['N']) * (np.cos(ph) * f['N'] + np.sin(ph) * f['u']) + (q @ f['u'] - t * f['L']) * (np.cos(ph) * f['u'] - np.sin(ph) * f['N'])
    if sd not in GRIP: GRIP[sd] = np.mean([h for h, _ in hollow], axis=0); print('[PR] girl_props grip', sd, GRIP[sd].round(4), 'finger lengths', [round(f['L'], 3) for f in F])
    names = [g.name for g in o.vertex_groups]; own = {i for i, q in enumerate(names) if q.endswith('_' + sd) and q.split('_')[0] in ('index', 'middle', 'ring', 'pinky')}; hand = o.vertex_groups[f'hand_{sd}']; moved = 0
    for v in me.vertices:
        w = {g.group: g.weight for g in v.groups}; s = sum(x for i, x in w.items() if i in own)
        if s <= 0: continue
        for i in w:
            if i in own: o.vertex_groups[i].remove([v.index])
        hand.add([v.index], w.get(hand.index, 0.0) + s, 'REPLACE'); moved += 1
    me.update(); return moved


def place(me, cfg, sd):
    d, k, n, grip = frame(sd)
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    if 'out' in cfg:      # the basket: its handle (the source's x) along the knuckles, its height (z) back up the forearm
        Z = -d; X = k; Y = np.cross(Z, X); o = grip + n * cfg['out'] + d * cfg['along']
    else:                 # the flowers: the stems (z) along the knuckles towards the thumb, leaning back to the forearm
        Z = unit(-k - cfg['lean'] * d); X = unit(n - (n @ Z) * Z); Y = np.cross(Z, X); o = grip + d * cfg['along']
    R = np.stack([X, Y, Z], axis=1); assert abs(np.linalg.det(R) - 1) < 1e-6
    me.vertices.foreach_set('co', (o + co @ R.T).reshape(-1)); me.update()
    return f'hand_{sd}'


def piece(make, level):
    p, faces, uvs = make(level); me = bpy.data.meshes.new('prop'); me.from_pydata([tuple(v) for v in p], [], faces)
    bm = bmesh.new(); bm.from_mesh(me); uvl = bm.loops.layers.uv.new('UVMap')
    for f, t in zip(bm.faces, uvs):
        for lp, q in zip(f.loops, t): lp[uvl].uv = q
    bmesh.ops.dissolve_degenerate(bm, dist=1e-6, edges=bm.edges[:]); bmesh.ops.remove_doubles(bm, verts=bm.verts[:], dist=1e-6); bm.to_mesh(me); bm.free(); return me


for o in lods: print('[PR] girl_props fists', o.name, [fist(o, sd) for sd in 'lr'])      # LOD0 first: it says where the hollow of each fist is
parts = {}      # level -> [(mesh, bone)]
for level in range(4):
    parts[level] = []
    for name, make, cfg, sd in (('basket', girl_posy.basket, BASKET, 'l'), ('flowers', girl_posy.posy, FLOWERS, 'r')):
        me = piece(make, level); b = place(me, cfg, sd); parts[level].append((me, b)); print('[PR] girl_props', name, level, 'faces', len(me.polygons), 'vertices', len(me.vertices), 'on', b)

# The props share the Gear slot: the girl's own gear set (girl_build.py `gear`) is the Mother's gear atlas in its left half and the
# maps of the two pieces in its right half, so no sixth slot is needed.
images = {}
for role in ('BC', 'N', 'ORM'):
    images[role] = bpy.data.images.load(str(HERE / f'Textures/T_Girl_PR_Gear_{role}.png'))
    if role != 'BC': images[role].colorspace_settings.name = 'Non-Color'
mat = bpy.data.materials['MI_Girl_PR_Gear']
for nd in mat.node_tree.nodes:
    if nd.type == 'TEX_IMAGE' and nd.image:
        role = os.path.splitext(nd.image.filepath)[0].rsplit('_', 1)[-1]; nd.image = images[role]

def slim_dress(o, target):
    """LOD0 under her budget of 41,000 (28 Dec 2026; at the kit's 35,000 the dress alone paid for the two pieces and kept a quarter of its folds)"""
    me = o.data; tris = sum(len(p_.vertices) - 2 for p_ in me.polygons)
    if tris <= target: return tris
    oi = next(i for i, s_ in enumerate(o.material_slots) if s_.material.name.endswith('_Outfit'))
    other = {v for p_ in me.polygons if p_.material_index != oi for v in p_.vertices}; dress = {v for p_ in me.polygons if p_.material_index == oi for v in p_.vertices} - other
    vg = o.vertex_groups.new(name='slim'); vg.add(sorted(dress), 1.0, 'REPLACE')
    md = o.modifiers.new('slim', 'DECIMATE'); md.ratio = target / tris; md.vertex_group = 'slim'; md.vertex_group_factor = 1000.0; md.delimit = {'UV', 'MATERIAL'}
    while o.modifiers[0].name != 'slim': o.modifiers.move(len(o.modifiers) - 1, 0)      # before the armature
    bpy.context.view_layer.objects.active = o; bpy.ops.object.modifier_apply(modifier='slim'); o.vertex_groups.remove(o.vertex_groups['slim'])
    return sum(len(p_.vertices) - 2 for p_ in o.data.polygons)


prop_tris = sum(len(p_.vertices) - 2 for me, _ in parts[0] for p_ in me.polygons)
print('[PR] girl_props dress slimmed to', slim_dress(lods[0], 40400 - prop_tris), 'for', prop_tris, 'triangles of the two pieces')
for level, o in enumerate(lods):
    slot = next(i for i, s_ in enumerate(o.material_slots) if s_.material == mat)
    bm = bmesh.new(); bm.from_mesh(o.data); uvl = bm.loops.layers.uv.active; dl = bm.verts.layers.deform.verify()
    for f in bm.faces:      # her shoes and belt: into the left half
        if f.material_index == slot:
            for lp in f.loops: lp[uvl].uv.x *= 0.5
    for me, bname in parts[level]:
        gi = o.vertex_groups[bname].index
        uv = np.empty(len(me.loops) * 2); me.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
        vs = [bm.verts.new(v.co) for v in me.vertices]
        for v in vs: v[dl][gi] = 1.0
        for p in me.polygons:
            try: f = bm.faces.new([vs[i] for i in p.vertices])
            except ValueError: continue
            f.material_index = slot; f.smooth = True
            for lp, li in zip(f.loops, p.loop_indices): lp[uvl].uv = tuple(uv[li])
    bm.to_mesh(o.data); bm.free(); o.data.update()
    print('[PR] girl_props', o.name, 'triangles', sum(len(p.vertices) - 2 for p in o.data.polygons), 'slots', [s.material.name for s in o.material_slots])
for me, _ in sum(parts.values(), []): bpy.data.meshes.remove(me)
arm['props'] = 1
bpy.ops.file.make_paths_relative()
bpy.ops.wm.save_mainfile(compress=True, relative_remap=True)
print('[PR] girl_props saved', os.path.basename(bpy.data.filepath))
