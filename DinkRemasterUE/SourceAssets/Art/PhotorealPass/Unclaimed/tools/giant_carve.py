"""The stone giant carved again out of rock: chiselled planes and cracks instead of soft rings, a new game mesh and a new unwrap.

The first game mesh was cut by the automatic unwrap into thousands of small pieces that used 9 % of the map (under two texels
per square centimetre), and its relief was soft strata, so the giant read as wrinkled hide. Here the dense body kept in the .blend is
smoothed, broken into tilted planes of two sizes with cracks between them, decimated to a new game mesh, unwrapped in twenty large
pieces (each limb block a front and a back) and baked. Skeleton, skin weights, clips and stature stay. giant_rock.py then paints it.

    DINK_CPU=1 blender -b stone_giant/Stone_Giant/SK_Stone_Giant_PR.blend -t 4 --python tools/giant_carve.py -- <folder out> [px]
"""
import bpy, bmesh, os, sys, math, numpy as np
from mathutils import Vector
TOOLS = os.environ.get('GIANT_TOOLS') or os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, TOOLS)
A = sys.argv[sys.argv.index('--') + 1:]; OUT = os.path.abspath(A[0]); PX = int(A[1]) if len(A) > 1 else 4096; sys.argv = sys.argv[:1]
import pplib as L, creature as C
os.makedirs(OUT, exist_ok=True); D = bpy.data.objects; ASSET = 'SK_Stone_Giant_PR'; arm = D[ASSET + '_Armature']; hi = D['body']; old = D[ASSET + '_LOD0']; arm.data.pose_position = 'REST'
for o in (hi, *(D[n] for n in ('eye', 'eye.001'))): o.hide_viewport = False; o.hide_set(False)
co = lambda o: np.array([v.co[:] for v in o.data.vertices]) if len(o.data.vertices) < 9e4 else (lambda a: (o.data.vertices.foreach_get('co', a), a.reshape(-1, 3))[1])(np.zeros(len(o.data.vertices) * 3))
def put(o, P): o.data.vertices.foreach_set('co', P.ravel()); o.data.update()
def nrm(o): a = np.zeros(len(o.data.vertices) * 3); o.data.vertices.foreach_get('normal', a); return a.reshape(-1, 3)
st = lambda v, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((v - a) / (b - a), 0, 1))
if len(hi.data.polygons) < 1e6: L.subsurf(hi, 1)
E = np.zeros(len(hi.data.edges) * 2, int); hi.data.edges.foreach_get('vertices', E); E = E.reshape(-1, 2); P = co(hi); n = len(P); deg = np.bincount(E.ravel(), minlength=n)[:, None]; P0 = P.copy(); print('CARVE dense', n)
face = st(-P[:, 1], .60, .70) * st(P[:, 2], 1.58, 1.66) * (1 - st(np.abs(P[:, 0]), .17, .24))      # brow, eye pits and mouth keep their shape
def lap(P): return np.stack([np.bincount(E.ravel(), P[E[:, ::-1].ravel(), k], n) for k in range(3)], 1) / deg
for i in range(90): P += (.62 if i % 2 == 0 else -.60) * (lap(P) - P) if i >= 60 else .8 * (lap(P) - P)
P = P * (1 - .9 * face[:, None]) + P0 * .9 * face[:, None]; put(hi, P); N = nrm(hi)
rng = np.random.default_rng(825)
def cells(q, size, squash, seed):      # nearest and second nearest seed of a jittered lattice -> tilted plane of the cell, distance to its border
    r = np.random.default_rng(seed); K = 32; J = r.random((K, K, K, 3)) * .85 + .075; T = r.normal(size=(K, K, K, 3)); T /= np.linalg.norm(T, axis=-1, keepdims=True); H = r.random((K, K, K)) - .5; x = q / (np.array(squash) * size); i = np.floor(x).astype(int); d1 = np.full(len(q), 9.); d2 = d1.copy(); c1 = np.zeros_like(x); t1 = c1.copy(); h1 = np.zeros(len(q)); c2 = c1.copy()
    for a in range(-1, 2):
        for b in range(-1, 2):
            for c in range(-1, 2):
                j = i + (a, b, c); m = j % K; s = j + J[m[:, 0], m[:, 1], m[:, 2]]; d = np.linalg.norm(x - s, axis=1); f = d < d1; g = ~f & (d < d2)
                d2[f] = d1[f]; c2[f] = c1[f]; d1[f] = d[f]; c1[f] = s[f]; t1[f] = T[m[f, 0], m[f, 1], m[f, 2]]; h1[f] = H[m[f, 0], m[f, 1], m[f, 2]]; d2[g] = d[g]; c2[g] = s[g]
    w = c2 - c1; border = (((c1 + c2) / 2 - x) * w).sum(1) / np.maximum(np.linalg.norm(w, axis=1), 1e-6); return ((x - c1) * t1).sum(1), h1, border * size
G3 = rng.standard_normal((24, 24, 24))
def lat(q, f):
    x = q * f; i = np.floor(x).astype(int); t = x - i; t = t * t * (3 - 2 * t); o = 0
    for k in range(8): d = np.array([(k >> 2) & 1, (k >> 1) & 1, k & 1]); w = np.where(d, t, 1 - t).prod(1); j = (i + d) % 24; o = o + w * G3[j[:, 0], j[:, 1], j[:, 2]]
    return o
fbm = lambda q, f, o=4: sum(.52 ** k * lat(q + 5.1 * k, f * 2 ** k) for k in range(o))
q = P + .045 * np.stack([lat(P + s, 4.) for s in (3, 11, 19)], 1); q2 = P + .012 * np.stack([lat(P + s, 13.) for s in (2, 9, 23)], 1)
t1, h1, b1 = cells(q, .27, (1, 1, .72), 8251); t2, h2, b2 = cells(q2, .105, (1, 1, .7), 8252); t3, h3, b3 = cells(q2, .042, (1, 1, .75), 8253)
few = st(fbm(P + 40, 3., 2), -.35, .5)      # the small breaks run in patches, not everywhere
open1 = st(fbm(P + 70, 2.3, 3), .10, 1.0); open2 = st(fbm(P + 90, 4.5, 2), .25, 1.0)      # most borders are only a change of plane; a few stand open
h = .046 * t1 + .040 * h1 - .034 * open1 * (1 - st(b1, .001, .013)) - .004 * (1 - st(b1, 0, .006)) + (.35 + .65 * few) * (.018 * t2 + .017 * h2 - .012 * open2 * (1 - st(b2, 0, .006))) + .6 * few * (.0075 * t3 + .0065 * h3) + .0026 * fbm(P, 24, 4)
h *= 1 - .82 * face; P2 = P + N * h[:, None]; P2[:, 2] = np.maximum(P2[:, 2], .002); put(hi, P2); print('CARVE relief m', np.quantile(h, (.01, .5, .99)).round(3), 'size', (P2.max(0) - P2.min(0)).round(2), 'was', (P0.max(0) - P0.min(0)).round(2))
# game mesh
coll = bpy.data.collections[ASSET]; lo = L.dup(hi, 'lo_new', coll); lo.data.materials.clear(); L.mod(lo, 'DECIMATE', ratio=18000 / L.tri_count(lo)); L.apply_mods(lo); L.clean_mesh(lo); L.fix_normals(lo)
for g in old.vertex_groups: lo.vertex_groups.new(name=g.name)
L.activate(lo); m = lo.modifiers.new('w', 'DATA_TRANSFER'); m.object = old; m.use_vert_data = True; m.data_types_verts = {'VGROUP_WEIGHTS'}; m.vert_mapping = 'POLYINTERP_NEAREST'; m.layers_vgroup_select_src = 'ALL'; m.layers_vgroup_select_dst = 'NAME'; bpy.ops.object.modifier_apply(modifier='w')
bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4); bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False); print('CARVE game mesh', L.tri_count(lo), 'unweighted', sum(not any(g.weight > 1e-4 for g in v.groups) for v in lo.data.vertices))
# unwrap: a front and a back piece for every block of the body
B = {b.name: (np.array(b.head_local), np.array(b.tail_local)) for b in arm.data.bones}; block = {'neck_01': 'trunk', 'pelvis': 'trunk', 'spine_01': 'trunk', 'spine_02': 'trunk', 'root': 'trunk', 'head': 'head'}
for s in 'lr': block.update({'upperarm_' + s: 'ua' + s, 'lowerarm_' + s: 'la' + s, 'hand_' + s: 'la' + s, 'thigh_' + s: 'th' + s, 'calf_' + s: 'ca' + s, 'foot_' + s: 'ca' + s})
ax = {'trunk': (B['pelvis'][0], B['spine_02'][1]), 'head': B['head']}; dr = {'trunk': (0, -.45, 1), 'head': (0, 0, 1)}
for s in 'lr': ax.update({'ua' + s: B['upperarm_' + s], 'la' + s: (B['lowerarm_' + s][0], B['hand_' + s][1]), 'th' + s: B['thigh_' + s], 'ca' + s: B['calf_' + s]}); dr.update({k + s: (0, -1, 0) for k in ('ua', 'la', 'th', 'ca')})
names = sorted(ax); gi = {g.index: names.index(block[g.name]) for g in lo.vertex_groups if g.name in block}; me = lo.data; V = co(lo); W = np.zeros((len(V), len(names)))
for v in me.vertices:
    for g in v.groups:
        if g.group in gi: W[v.index, gi[g.group]] += g.weight
F = [list(p.vertices) for p in me.polygons]; FC = np.array([V[f].mean(0) for f in F]); lab = np.zeros(len(F), int); Wf = np.array([W[f].mean(0) for f in F]); ed = {}
for i, p in enumerate(me.polygons):
    for k in p.edge_keys: ed.setdefault(k, []).append(i)
nb = [[] for _ in F]
for k, f in ed.items():
    if len(f) == 2: nb[f[0]].append(f[1]); nb[f[1]].append(f[0])
for _ in range(12): Wf = np.array([Wf[i] * .4 + .6 * Wf[nb[i]].mean(0) if nb[i] else Wf[i] for i in range(len(F))])
blk = Wf.argmax(1); half = np.zeros(len(F))
for k, nme in enumerate(names):
    a, b = ax[nme]; u = (b - a) / np.linalg.norm(b - a); d = np.array(dr[nme], float); d -= u * (d @ u); d /= np.linalg.norm(d); i = blk == k; r = FC[i] - a; r -= np.outer(r @ u, u); half[i] = r @ d
for _ in range(6): half = np.array([half[i] * .5 + .5 * np.mean(half[nb[i]]) if nb[i] else half[i] for i in range(len(F))])
lab = blk * 2 + (half > 0)
for _ in range(20):      # loose crumbs join the piece around them
    seen = np.full(len(F), -1); comps = []
    for i in range(len(F)):
        if seen[i] >= 0: continue
        c = [i]; seen[i] = len(comps)
        for j in c:
            for t in nb[j]:
                if seen[t] < 0 and lab[t] == lab[i]: seen[t] = len(comps); c.append(t)
        comps.append(c)
    small = [c for c in comps if len(c) < 260]
    if not small: break
    for c in small:
        o = [lab[t] for j in c for t in nb[j] if lab[t] != lab[c[0]]]
        if o: lab[c] = max(set(o), key=o.count)
print('CARVE pieces', len(comps), sorted(len(c) for c in comps))
for l in list(me.uv_layers): me.uv_layers.remove(l)
me.uv_layers.new(name='UVMap')
for e in me.edges: f = ed.get(tuple(sorted(e.vertices)), []); e.use_seam = bool(len(f) != 2 or lab[f[0]] != lab[f[1]])
L.activate(lo); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=.004); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.minimize_stretch(iterations=60); bpy.ops.object.mode_set(mode='OBJECT'); L.pack_uv(lo, margin=.004)
me.polygons.foreach_set('use_smooth', [True] * len(F)); me.calc_loop_triangles(); uv = np.array([l.uv[:] for l in me.uv_layers.active.data]); T = np.array([t.loops[:] for t in me.loop_triangles]); a = uv[T]; ua = ((a[:, 1, 0] - a[:, 0, 0]) * (a[:, 2, 1] - a[:, 0, 1]) - (a[:, 1, 1] - a[:, 0, 1]) * (a[:, 2, 0] - a[:, 0, 0])) / 2; wa = np.array([t.area for t in me.loop_triangles])
r = np.abs(ua) / wa / (np.abs(ua).sum() / wa.sum()); print('CARVE map used %.3f' % np.abs(ua).sum(), 'texels per cm2 %.1f' % (np.abs(ua).sum() * PX * PX / wa.sum() / 1e4), 'flipped', int((ua < 0).sum()), 'scale 5/50/95 %', np.quantile(r, (.05, .5, .95)).round(2))
# bake and rebuild the levels
gm = old.data.materials[0]; lo.data.materials.append(gm); os.environ.setdefault('DINK_CPU', '1')
for o in D:
    if o.type == 'MESH' and o.name.startswith(ASSET + '_LOD'): o.hide_render = True
files, stats = L.bake_set(lo, [hi, D['eye'], D['eye.001']], PX, OUT, 'Stone_Giant_PR', extrude=.03, maxdist=.07, ao_dist=.30, spp_ao=32, margin=12); print('CARVE bake', stats)
for i in range(3): D.remove(D[f'{ASSET}_LOD{i}'], do_unlink=True)
lo.name = lo.data.name = ASSET + '_LOD0'; lo.parent = arm; lo.modifiers.new('Armature', 'ARMATURE').object = arm; lods = [lo] + [C.lod_keep_weights(lo, r, f'{ASSET}_LOD{i + 1}') for i, r in enumerate((.5, .25))]
for o in lods:
    for c in list(o.users_collection): c.objects.unlink(o)
    coll.objects.link(o); o.hide_render = o is not lo
for o in (hi, D['eye'], D['eye.001']): o.hide_render = True; o.hide_viewport = True
bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'zz_out.blend'), relative_remap=True, compress=True); print('CARVE levels', [L.tri_count(o) for o in lods])
