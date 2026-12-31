"""<name>_parts.blend -> the parts file of the character (dink_06_assemble.py): lining at the open edges, weights, under-sleeves"""
import bpy, bmesh, sys, os, math
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree
A = sys.argv[sys.argv.index('--') + 1:]; NAME = A[0]; OUTF = A[1]; C = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W = os.environ.get('DINK_ROBE_WORK') or os.path.join(C, '../../../../Saved/RobeWork'); os.makedirs(W, exist_ok=True); n_ = NAME.lower()
sst = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
bpy.ops.wm.open_mainfile(filepath=f'{C}/NPC/{NAME}/Work/{n_}_packed.blend'); D = bpy.data.objects; sc = bpy.context.scene; arm = next(o for o in D if o.type == 'ARMATURE')
for n in ('Robe', 'RobeCape', 'RobeHood', 'RobeRope', 'RobeCane', 'Shoes', 'Boot_l', 'Boot_r', 'Sole_l', 'Sole_r', 'Stocking_l', 'Stocking_r'):
    if n in D: bpy.data.objects.remove(D[n], do_unlink=True)
def load(path, names):
    with bpy.data.libraries.load(path) as (s, d): d.objects = [n for n in s.objects if n in names]
    for o in d.objects: sc.collection.objects.link(o)
    return {o.name.split('.')[0]: o for o in d.objects}
P = load(f'{W}/{NAME}_parts.blend', ['Robe_LO', 'Cape_LO', 'Hood_LO', 'RopeTurns_LO', 'RopeKnot_LO', 'RopeEndA_LO', 'RopeEndB_LO', 'Cane_LO']); src = load(f'{C}/Dink/Work/dink_base.blend', ['Skin', 'OldWardrobe'])
def act(*os_):
    for x in list(bpy.context.selected_objects): x.select_set(False)
    for o in os_: o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = os_[0]
def co_of(o): c = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get('co', c); return c.reshape(-1, 3)
bones = [b.name for b in arm.data.bones]
def weights_of(o): 
    W_ = np.zeros((len(o.data.vertices), len(bones))); nm = {g.index: g.name for g in o.vertex_groups}
    for v in o.data.vertices:
        for g in v.groups:
            if nm[g.group] in bones: W_[v.index, bones.index(nm[g.group])] = g.weight
    return W_
SC = np.concatenate([co_of(o) for o in src.values()]); SW = np.concatenate([weights_of(o) for o in src.values()]); fingers = [i for i, b in enumerate(bones) if b.startswith(('thumb', 'index', 'middle', 'ring', 'pinky'))]
for sd in 'lr': SW[:, bones.index('hand_' + sd)] += SW[:, [i for i in fingers if bones[i].endswith('_' + sd)]].sum(1)
SW[:, fingers] = 0; ok = SW.sum(1) > .5; ix = np.nonzero(ok)[0]; kd = KDTree(len(ix))
for k, i in enumerate(ix): kd.insert(SC[i], int(i))
kd.balance()
def near(c, k=8):
    w = np.zeros((len(c), len(bones)))
    for i, p in enumerate(c):
        h = kd.find_n(p, k); d = np.array([x[2] for x in h]); q = 1 / (d + .004) ** 2; w[i] = (SW[[x[1] for x in h]] * q[:, None]).sum(0) / q.sum()
    return w
def spread(o, w, it, lam=.6):
    e = np.array([x.vertices[:] for x in o.data.edges]); n = len(w)
    for _ in range(it):
        a = np.zeros_like(w); c = np.zeros(n); np.add.at(a, e[:, 0], w[e[:, 1]]); np.add.at(a, e[:, 1], w[e[:, 0]]); np.add.at(c, e.ravel(), 1); w = w * (1 - lam) + lam * a / np.maximum(c, 1)[:, None]
    return w
def set_w(o, w):
    s_ = np.argsort(w, 1)[:, :-4]; w = w.copy(); np.put_along_axis(w, s_, 0, 1); w /= w.sum(1, keepdims=True); o.vertex_groups.clear()
    for j, b in enumerate(bones):
        for i in np.nonzero(w[:, j] > 1e-3)[0]: (o.vertex_groups.get(b) or o.vertex_groups.new(name=b)).add([int(i)], float(w[i, j]), 'REPLACE')
B = lambda n: np.array(arm.data.bones[n].head_local); ix_ = {b: i for i, b in enumerate(bones)}
def skirt(c, w, armw):      # hang_skirt of townsfolk_port_pack.py: one cloth between the legs
    zw = B('pelvis')[2] + .02; zh = .13; t = np.clip((zw - c[:, 2]) / (zw - zh), 0, 1); L = sst(.04, .38, t) * .94; wl = sst(-.12, .12, c[:, 0]); kb = sst(.60, .36, c[:, 2]) * (.42 + .50 * sst(-.06, .09, c[:, 1])); s = np.zeros_like(w)
    s[:, ix_['pelvis']] = 1 - L; s[:, ix_['thigh_l']] = L * wl * (1 - kb); s[:, ix_['thigh_r']] = L * (1 - wl) * (1 - kb); s[:, ix_['calf_l']] = L * wl * kb; s[:, ix_['calf_r']] = L * (1 - wl) * kb; f = (sst(zw + .06, zw - .06, c[:, 2]) * (1 - armw))[:, None]; return w * (1 - f) + s * f
robe = P['Robe_LO']; rc = co_of(robe); rest = np.empty(len(rc) * 3, np.float32); robe.data.attributes['rest'].data.foreach_get('vector', rest); rest = rest.reshape(-1, 3)
armn = [i for i, b in enumerate(bones) if b.startswith(('upperarm', 'lowerarm', 'hand'))]; w = near(rc)
S, E = B('upperarm_l'), B('lowerarm_l'); x = np.stack([np.abs(rest[:, 0]), rest[:, 1], rest[:, 2]], 1); sl = sst(-.05, .07, (x - S) @ np.array([.92, 0, -.39])) * sst(.95, 1.02, rest[:, 2]) * sst(.17, .27, x[:, 0] + .25 * np.maximum(0, x[:, 2] - 1.15))      # how much of a point is sleeve, by the pattern
a_ = w[:, armn].sum(1, keepdims=True); body_ = w.copy(); body_[:, armn] = 0; bs = body_.sum(1, keepdims=True)
trunk = np.zeros_like(w); zs = [(B(b)[2], b) for b in ('pelvis', 'spine_01', 'spine_02', 'spine_03', 'spine_04', 'spine_05')]
for k, (z, b) in enumerate(zs): lo_ = zs[k - 1][0] if k else -9; hi_ = zs[k + 1][0] if k < 5 else 9; trunk[:, ix_[b]] = np.clip(np.minimum((rc[:, 2] - lo_) / max(z - lo_, 1e-3) if k else 1, (hi_ - rc[:, 2]) / (hi_ - z) if k < 5 else 1), 0, 1)
trunk /= np.maximum(trunk.sum(1, keepdims=True), 1e-6); body_ = np.where(bs > .15, body_ / np.maximum(bs, 1e-6), trunk); armp = w.copy(); mask = np.zeros(len(bones), bool); mask[armn] = True; armp[:, ~mask] = 0; s_ = armp.sum(1, keepdims=True)
side = np.where(rest[:, 0] > 0, 0, 1); fall = np.zeros_like(w); el = sst(-.05, .05, (x - E) @ ((B('hand_l') - E) / np.linalg.norm(B('hand_l') - E)))
for k, sd in enumerate('lr'): q = side == k; fall[q, ix_['upperarm_' + sd]] = 1 - el[q]; fall[q, ix_['lowerarm_' + sd]] = el[q]
armp = np.where(s_ > .3, .5 * armp / np.maximum(s_, 1e-6) + .5 * fall, fall); w = body_ * (1 - sl[:, None]) + armp * sl[:, None]; w = skirt(rc, w, sl); w = spread(robe, w, 6); set_w(robe, w); WR = w
kr = KDTree(len(rc))
for i, p in enumerate(rc): kr.insert(p, i)
kr.balance()
def from_robe(o, k=6):
    c = co_of(o); r = np.zeros((len(c), len(bones)))
    for i, p in enumerate(c): h = kr.find_n(p, k); q = np.array([1 / (x_[2] + .004) ** 2 for x_ in h]); r[i] = (WR[[x_[1] for x_ in h]] * q[:, None]).sum(0) / q.sum()
    return c, r
cape = P['Cape_LO']; c, w = from_robe(cape); w = spread(cape, w, 10); set_w(cape, w)      # the cape gives a little less than the arm under it
hood = P['Hood_LO']; c = co_of(hood); w = np.zeros((len(c), len(bones))); up = sst(1.46, 1.58, c[:, 2]) * .35; w[:, ix_['spine_05']] = 1 - up; w[:, ix_['neck_01']] = up; set_w(hood, w)
for n in ('RopeTurns_LO', 'RopeEndA_LO', 'RopeEndB_LO'): c, w = from_robe(P[n], 12); set_w(P[n], spread(P[n], w, 8))
k_ = P['RopeKnot_LO']; c, w = from_robe(k_, 12); set_w(k_, np.repeat(w.mean(0)[None], len(c), 0))
def lining(o, pick, deep, thick=.0045):
    """the inside of an open edge: the cloth is turned in and runs up on the inside"""
    bm = bmesh.new(); bm.from_mesh(o.data); bm.normal_update(); uvl = bm.loops.layers.uv.active; dl = bm.verts.layers.deform.active; rim = [v for v in bm.verts if v.is_boundary and pick(v.co)]; dist = {v: 0. for v in rim}; fr = list(rim)
    while fr:
        nx = []
        for v in fr:
            for e in v.link_edges:
                u = e.other_vert(v); d = dist[v] + e.calc_length()
                if d < deep * 1.3 and d < dist.get(u, 9): dist[u] = d; nx.append(u)
        fr = nx
    fs = [f for f in bm.faces if all(v in dist for v in f.verts) and np.mean([dist[v] for v in f.verts]) < deep]; new = {}
    for f in fs:
        for v in f.verts:
            if v not in new: q = bm.verts.new(v.co - v.normal * (thick + .006 * min(1, dist[v] / .03))); new[v] = q; q[dl].clear(); [q[dl].__setitem__(k, x_) for k, x_ in v[dl].items()]
    n = 0
    for f in fs:
        g = bm.faces.new([new[l.vert] for l in reversed(f.loops)]); g.smooth = True; n += 1; g.material_index = f.material_index
        for a, b in zip(g.loops, reversed(f.loops)): a[uvl].uv = b[uvl].uv
    for e in [e for e in bm.edges if len(e.link_faces) == 1 and e.verts[0] in dist and e.verts[1] in dist and dist[e.verts[0]] == 0 and dist[e.verts[1]] == 0]:
        l = e.link_loops[0]; a, b = l.vert, l.link_loop_next.vert
        if a in new and b in new:
            g = bm.faces.new([b, a, new[a], new[b]]); g.smooth = True; ua, ub = l[uvl].uv.copy(), l.link_loop_next[uvl].uv.copy()
            for lp, t in zip(g.loops, (ub, ua, ua, ub)): lp[uvl].uv = t
    bm.to_mesh(o.data); bm.free(); o.data.update(); print('[PACK] lining', o.name, n)
lining(robe, lambda p: p.z < .4, .05); lining(robe, lambda p: abs(p.x) > .33 and p.z < 1.3, .085); lining(cape, lambda p: p.z < 1.42, .035)
act(P['RopeTurns_LO'], P['RopeKnot_LO'], P['RopeEndA_LO'], P['RopeEndB_LO']); bpy.ops.object.join(); rope = P['RopeTurns_LO']
cane = P.get('Cane_LO')
if cane is not None: cane.vertex_groups.clear(); cane.vertex_groups.new(name='hand_r').add(list(range(len(cane.data.vertices))), 1.0, 'REPLACE')
boots = load(f'{C}/Dink/Work/dink_packed.blend', ['Boot_l', 'Boot_r', 'Sole_l', 'Sole_r'])      # the hero's boots with his gear maps
for o in boots.values(): print('[PACK] boots', o.name, o.get('mat'), o.get('fabric'), [u.name for u in o.data.uv_layers])
for o in boots.values():      # shaft on the calf, below the ankle on the foot, the toes on the ball
    c = co_of(o); q = c[:, 2] > .13; mx = c[c[:, 2] > .20].mean(0) if 'Boot' in o.name else c.mean(0)      # a short boot: the tall shaft came through the back of the robe
    if 'Boot' in o.name: k = sst(.10, .24, c[:, 2])[:, None]; c[:, :2] = c[:, :2] * (1 - .16 * k) + mx[:2] * .16 * k; c[q, 2] = .13 + (c[q, 2] - .13) * .50; o.data.vertices.foreach_set('co', c.ravel()); o.data.update()
    if 'Sole' in o.name: c[:, 0] = mx[0] + (c[:, 0] - mx[0]) * .93; c[:, 1] = np.where(c[:, 1] > 0, c[:, 1] * .80, c[:, 1] * .985); o.data.vertices.foreach_set('co', c.ravel()); o.data.update()
    z, y = c[:, 2], c[:, 1]; f = sst(.215, .105, z + .30 * (y + .02)); b = f * sst(-.115, -.175, y); w = np.zeros((len(c), len(bones))); sd = '_l' if c[:, 0].mean() > 0 else '_r'; w[:, ix_['calf' + sd]] = 1 - f; w[:, ix_['foot' + sd]] = f - b; w[:, ix_['ball' + sd]] = b; set_w(o, w); o['weights'] = 'keep'
for sd, sg in (('_l', 1), ('_r', -1)):      # a knitted stocking on the shin: a lifted boot is not empty
    K, F_ = B('calf' + sd), B('foot' + sd); v = []; N_ = 10; zs_ = (.17, .24, .32, .40, .47)
    for i, z in enumerate(zs_):
        t = (z - F_[2]) / (K[2] - F_[2]); m = F_ + (K - F_) * t; r = .035 + .016 * math.sin(math.pi * min(1, t * .9)); v += [(m[0] + r * math.cos(a) * .95, m[1] + .012 * math.sin(3 * t) + r * math.sin(a) * 1.08, z) for a in np.arange(N_) / N_ * 2 * np.pi]
    m_ = bpy.data.meshes.new('Stocking' + sd); m_.from_pydata(v, [], [(i * N_ + j, i * N_ + (j + 1) % N_, (i + 1) * N_ + (j + 1) % N_, (i + 1) * N_ + j) for i in range(len(zs_) - 1) for j in range(N_)]); o = bpy.data.objects.new('Stocking' + sd, m_); sc.collection.objects.link(o); u_ = m_.uv_layers.new(name='UVMap')
    i = int(np.argmin(((rc - np.array([.0, .12, .75])) ** 2).sum(1))); l = next(l.index for l in robe.data.loops if l.vertex_index == i); u0 = np.array(robe.data.uv_layers.active.data[l].uv[:])
    for l in m_.loops: p = v[l.vertex_index]; u_.data[l.index].uv = tuple(u0 + [(l.vertex_index % N_) / N_ * .05 - .025, (p[2] - .3) * .12])
    for p in m_.polygons: p.use_smooth = True
    o.vertex_groups.new(name='calf' + sd).add(list(range(len(v))), 1.0, 'REPLACE'); o['fabric'] = 'wool'; o['mat'] = 'outfit'; o['weights'] = 'keep'
def hug(robe, legs):
    """The boots and stockings must not come through the robe in a step. In steps of the walk of the game (clip_pose.py) the leg's points outside the cloth are found, and the cloth
    there takes more of that calf; what is left goes in with the leg itself."""
    from mathutils.bvhtree import BVHTree
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from clip_pose import clip_pose, clip_poses, walk_steps, game_mix, STOOP, STAND
    stand = clip_pose(STOOP if NAME == 'OldMan' else STAND); full_ = lambda p: {b: np.array(p.get(b, np.eye(4))) for b in bones}      # at a slow walk the game mixes the step with the stance
    A_ = [full_(stand)] + [full_(game_mix(arm, p, stand, t, NAME == 'OldMan')) for p in walk_steps() for t in ((.8, .6, .4) if NAME == 'OldMan' else (1., .7, .45))]
    inv = np.stack([np.linalg.inv(np.array(arm.data.bones[b].matrix_local)) for b in bones]); MS = [np.stack([p[b] for b in bones]) @ inv for p in A_]
    lbs = lambda c, w, M: np.einsum('nij,nj->ni', np.einsum('nb,bij->nij', w, M), np.c_[c, np.ones(len(c))])[:, :3]
    n0 = len(rc); W0 = weights_of(robe); w = W0[:n0].copy(); robe.data.calc_loop_triangles(); T = np.array([t.vertices[:] for t in robe.data.loop_triangles]); T = T[(T < n0).all(1)]
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); u, k = np.unique(e, axis=0, return_counts=True); rim = np.zeros(n0, bool); rim[u[k == 1].ravel()] = True; low = rc[:, 2] < .62
    L = []
    for o in legs: c = co_of(o); L.append([o, c, weights_of(o), ix_['calf_l' if c[:, 0].mean() > 0 else 'calf_r'], c[:, 2] > .115])
    def outside(M, c, wl, use):
        R = lbs(rc, w, M); bv = BVHTree.FromPolygons(R.tolist(), T.tolist()); q = lbs(c, wl, M); out = []
        for i in np.nonzero(use)[0]:
            h, n, t, d = bv.find_nearest(Vector(q[i]), .09)
            if h is None or rim[T[t]].any(): continue
            s_ = (Vector(q[i]) - h).dot(n)
            if s_ > -.007 and abs(s_) > .5 * d: out.append((i, np.array(h), np.array(n), s_ + .009))
        return R, out
    swap = [ix_.get(b[:-2] + ('_r' if b.endswith('_l') else '_l'), i) if b[-2:] in ('_l', '_r') else i for i, b in enumerate(bones)]; probe = np.nonzero((rc[:, 2] < .80) & (np.abs(rc[:, 0]) < .30))[0][::2]
    def crossed(M):      # points of the skirt that lie behind the other side of it: the halves twist against each other in a long step
        R = lbs(rc, w, M); bv = BVHTree.FromPolygons(R.tolist(), T.tolist()); fn = np.cross(R[T[:, 1]] - R[T[:, 0]], R[T[:, 2]] - R[T[:, 0]]); vn_ = np.zeros_like(R)
        for k_ in range(3): np.add.at(vn_, T[:, k_], fn)
        vn_ /= np.linalg.norm(vn_, axis=1, keepdims=True) + 1e-12; out = []
        for i in probe:
            n = Vector(vn_[i]); h, hn, t, d = bv.ray_cast(Vector(R[i]) + n * .001, n, .10)
            if h is None or np.linalg.norm(rc[T[t]].mean(0) - rc[i]) < .16: h, hn, t, d = bv.ray_cast(Vector(R[i]) - n * .001, -n, .022)      # or so close that the linings meet
            if h is not None and np.linalg.norm(rc[T[t]].mean(0) - rc[i]) > .16: out += [int(i), *map(int, T[t])]
        return out
    for it in range(16):
        add = {}; tot = 0; x_ = [i for M in MS for i in crossed(M)]; print('[PACK] front through back', it, len(x_) // 4)
        if x_:      # there both sides take less of the twist, evenly and smoothly
            a = np.zeros(n0); d_ = np.unique(x_); kd = np.array([rc[d_]]); near = np.sqrt(((rc[:, None, :2] - kd[..., :2]) ** 2).sum(-1).min(1)) if False else np.sqrt((((rc[:, None] - rc[d_][None]) * [1, 1, .6]) ** 2).sum(-1).min(1))
            a = .30 * sst(.11, .02, near); a = np.maximum(spread(robe_outer, a[:, None], 8)[:, 0], 0)[:, None]; w = w * (1 - a) + a * .5 * (w + w[:, swap])
        for M in MS:
            for o, c, wl, j, use in L:
                R, out = outside(M, c, wl, use); tot += len(out); a = add.setdefault(j, np.zeros(n0))
                if not out: continue
                mv = lbs(rc, np.eye(len(bones))[np.full(n0, j)], M) - R
                for i, h, n, d in out: r = np.linalg.norm(R - h, axis=1); g = np.nonzero((r < .075) & low)[0]; m = mv[g] @ n; a[g] = np.maximum(a[g], np.where(m > .01, np.clip(d / np.maximum(m, .01), 0, .22), 0) * sst(.075, .02, r[g]))
        print('[PACK] points of the legs outside the robe', it, tot)
        if not tot and not x_: break
        for j, a in add.items(): a = np.maximum(spread(robe_outer, a[:, None], 6)[:, 0], 0) * 1.3 * (rc[:, 2] < .62); w = w * (1 - a[:, None]); w[:, j] += a      # smooth, or the hem gets ragged
        x = spread(robe_outer, w, 2, .5); w[low] = x[low]
    for o, c, wl, j, use in L:      # the rest: the leg gives way
        ax0, ax1 = (B(bones[j].replace('calf', x)) for x in ('foot', 'calf')); t = ((c - ax0) @ (ax1 - ax0) / ((ax1 - ax0) @ (ax1 - ax0)))[:, None]; m = ax0 + (ax1 - ax0) * t; m[:, 1] += .004
        for it in range(8):
            bad = np.zeros(len(c))
            for M in MS:
                for i, *_ in outside(M, c, wl, use)[1]: bad[i] = 1
            if not bad.any(): break
            ed = np.array([x.vertices[:] for x in o.data.edges])
            for _ in range(2): b2 = bad.copy(); np.maximum.at(b2, ed[:, 0], .6 * bad[ed[:, 1]]); np.maximum.at(b2, ed[:, 1], .6 * bad[ed[:, 0]]); bad = b2
            c = c + (m - c) * (.13 * bad * sst(.10, .15, c[:, 2]))[:, None]
        o.data.vertices.foreach_set('co', c.ravel()); o.data.update(); print('[PACK] leg', o.name, 'left outside', int(bad.sum()))
    ac = co_of(robe); full = np.zeros((len(ac), len(bones))); full[:n0] = w
    for i in range(n0, len(ac)): full[i] = w[kr.find(ac[i])[1]]
    set_w(robe, full)
bm_ = bmesh.new(); bm_.from_mesh(robe.data); bmesh.ops.delete(bm_, geom=[v for v in list(bm_.verts)[len(rc):]], context='VERTS'); me_ = bpy.data.meshes.new('outer'); bm_.to_mesh(me_); bm_.free()
class robe_outer: data = me_
hug(robe, [D[n] for n in ('Boot_l', 'Boot_r', 'Stocking_l', 'Stocking_r')])
for o, n in ((robe, 'Robe'), (cape, 'RobeCape'), (hood, 'RobeHood'), (rope, 'RobeRope')) + (((cane, 'RobeCane'),) if cane is not None else ()): o.name = n; o.data.name = n; o['fabric'] = 'wool'; o['mat'] = 'outfit'; o['weights'] = 'keep'; o.data.materials.clear(); o.hide_render = False
for a in [a.name for a in robe.data.attributes if a.name == 'rest']: robe.data.attributes.remove(robe.data.attributes[a])
for sd, sg in (('l', 1), ('r', -1)):      # the under-sleeve takes the colour of the sleeve's cloth
    o = D.get('UnderSleeve_' + sd)
    if o is None: continue
    i = int(np.argmin(((rc - (E + (B('hand_l') - E) * .4) * [sg, 1, 1]) ** 2).sum(1))); l = next(l.index for l in robe.data.loops if l.vertex_index == i); u = robe.data.uv_layers.active.data[l].uv[:]; uv = o.data.uv_layers.active
    for q in uv.data: q.uv = u
for o in src.values(): bpy.data.objects.remove(o, do_unlink=True)
for o in D:
    if o.type == 'MESH': print('[PACK]', o.name, sum(len(p.vertices) - 2 for p in o.data.polygons), o.get('mat'), len(o.vertex_groups), o.data.uv_layers.active.name)
bpy.ops.wm.save_as_mainfile(filepath=OUTF)
