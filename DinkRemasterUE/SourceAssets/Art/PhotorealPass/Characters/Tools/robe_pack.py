"""<name>_parts.blend -> the parts file of the character (dink_06_assemble.py): lining at the open edges, weights, under-sleeves"""
import bpy, bmesh, sys, os, math, json
import numpy as np
from mathutils import Vector
from mathutils.kdtree import KDTree
A = sys.argv[sys.argv.index('--') + 1:]; NAME = A[0]; OUTF = A[1]; C = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W = os.environ.get('DINK_ROBE_WORK') or os.path.join(C, '../../../../Saved/RobeWork'); os.makedirs(W, exist_ok=True); n_ = NAME.lower(); HABIT = NAME == 'OldMan'; GNOME = NAME == 'Gnome'; LONG = HABIT or GNOME      # LONG: a skirt that covers the knees; else a coat with trousers and boots (robe_build.py's KIND)
sst = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
bpy.ops.wm.open_mainfile(filepath=f'{C}/NPC/{NAME}/Work/{n_}_packed.blend'); D = bpy.data.objects; sc = bpy.context.scene; arm = next(o for o in D if o.type == 'ARMATURE')
BITS = ['Belt', 'BeltTail', 'Buckle', 'Pouch', 'PouchLoop', 'Button0', 'Button1', 'Button2', 'Trousers', 'Boot_l', 'Boot_r', 'Sole_l', 'Sole_r', 'ShirtCuff_l', 'ShirtCuff_r']
for n in ['Robe', 'RobeCape', 'RobeHood', 'RobeRope', 'RobeCane', 'Shoes', 'Stocking_l', 'Stocking_r', 'Trousers_l', 'Trousers_r'] + BITS:
    if n in D: bpy.data.objects.remove(D[n], do_unlink=True)
def load(path, names):
    with bpy.data.libraries.load(path) as (s, d): d.objects = [n for n in s.objects if n in names]
    for o in d.objects: sc.collection.objects.link(o)
    return {o.name.split('.')[0]: o for o in d.objects}
P = load(f'{W}/{NAME}_parts.blend', ['Robe_LO', 'Cape_LO', 'Hood_LO', 'RopeTurns_LO', 'RopeKnot_LO', 'RopeEndA_LO', 'RopeEndB_LO', 'Cane_LO', 'CapCloth_LO'] + [n + '_LO' for n in BITS]); src = load(f'{C}/Dink/Work/dink_base.blend', ['Skin', 'OldWardrobe'])
def act(*os_):
    for x in list(bpy.context.selected_objects): x.select_set(False)
    for o in os_: o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = os_[0]
def co_of(o): c = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get('co', c); return c.reshape(-1, 3)
def put(o, c): o.data.vertices.foreach_set('co', np.asarray(c, np.float32).ravel()); o.data.update()
bones = [b.name for b in arm.data.bones]
def weights_of(o): 
    W_ = np.zeros((len(o.data.vertices), len(bones))); nm = {g.index: g.name for g in o.vertex_groups}
    for v in o.data.vertices:
        for g in v.groups:
            if nm[g.group] in bones: W_[v.index, bones.index(nm[g.group])] = g.weight
    return W_
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from townsfolk import TOWNSFOLK; from girthlib import stout; import robe_cut; GIRTH = TOWNSFOLK[NAME].get('girth')
if GIRTH:
    for o in src.values(): put(o, stout(o, arm, co_of(o), GIRTH))      # the clothes were draped on the stout build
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
    if GNOME: zh = .30; t = np.clip((zw - c[:, 2]) / (zw - zh), 0, 1); L = sst(.05, .55, t) * .94; wl = sst(-.17, .17, c[:, 0]); kb = sst(.56, .30, c[:, 2]) * (.30 + .45 * sst(-.06, .12, c[:, 1]))
    elif not HABIT: L = sst(.97, .74, c[:, 2]) * .96; wl = sst(-.075, .075, c[:, 0]); kb = kb * 0      # a coat ends above the knee and is slit in front and behind: each half goes with its thigh
    s[:, ix_['pelvis']] = 1 - L; s[:, ix_['thigh_l']] = L * wl * (1 - kb); s[:, ix_['thigh_r']] = L * (1 - wl) * (1 - kb); s[:, ix_['calf_l']] = L * wl * kb; s[:, ix_['calf_r']] = L * (1 - wl) * kb; f = (sst(zw + .06, zw - .06, c[:, 2]) * (1 - armw))[:, None]; return w * (1 - f) + s * f
robe = P['Robe_LO']; rc = co_of(robe); rest = np.empty(len(rc) * 3, np.float32); robe.data.attributes['rest'].data.foreach_get('vector', rest); rest = rest.reshape(-1, 3)
def shirt():
    """the end of a shirt sleeve at each wrist, drawn over his own skin (which ends there), and the coat's cuff kept clear of it"""
    from mathutils.bvhtree import BVHTree
    global rc
    sk = src['Skin']; bv = BVHTree.FromPolygons(co_of(sk).tolist(), [p.vertices[:] for p in sk.data.polygons]); NS, NR = 22, 9; cu = P['Cape_LO'].data.uv_layers.active.data; lp = [l.index for l in P['Cape_LO'].data.loops if P['Cape_LO'].data.vertices[l.vertex_index].co.y > .08 and abs(P['Cape_LO'].data.vertices[l.vertex_index].co.x) < .06]; uv0 = np.median([cu[l].uv[:] for l in lp], 0)
    for sd in ('_l', '_r'):
        E_, W_ = B('lowerarm' + sd), B('hand' + sd); ax = (W_ - E_) / np.linalg.norm(W_ - E_); a = np.cross(ax, [0, 1., 0]); a /= np.linalg.norm(a); b = np.cross(ax, a); ts = np.linspace(.004, -.115, NR); K_ = 1.6 if GNOME else 1; ph = np.arange(NS) / NS * 2 * np.pi; D_ = a * np.cos(ph)[:, None] + b * np.sin(ph)[:, None]; R = np.full((NR, NS), np.nan)
        for i, t in enumerate(ts):
            for j in range(NS):
                h = bv.ray_cast(Vector(W_ + ax * t + D_[j] * .075 * K_), Vector(-D_[j]), .072 * K_)
                if h[0] is not None: R[i, j] = .075 * K_ - h[3]
        for i in range(1, NR): R[i] = np.where(np.isnan(R[i]), R[i - 1] * 1.03, R[i])
        for _ in range(3): R = np.maximum(R, (np.roll(R, 1, 1) + np.roll(R, -1, 1)) / 2)
        R = R + (.0065 if GNOME else .0035) + .0014 * np.sin(5 * ph + 3 * ts[:, None] * 60) * (ts[:, None] < -.004); R = np.concatenate([R[:1] - .003, R]); ts2 = np.concatenate([[ts[0] - .004], ts]); n = NR + 1
        v = np.concatenate([W_ + ax * t + D_ * r[:, None] for t, r in zip(ts2, R)]); f = [(i * NS + j, i * NS + (j + 1) % NS, (i + 1) * NS + (j + 1) % NS, (i + 1) * NS + j) for i in range(n - 1) for j in range(NS)]; me = bpy.data.meshes.new('ShirtCuff' + sd); me.from_pydata(v.tolist(), [], f); me.update(); q = me.polygons[NS * 3]
        if (np.array(q.center) - W_ - ax * ((np.array(q.center) - W_) @ ax)) @ np.array(q.normal) < 0: me.flip_normals()
        o = bpy.data.objects.new('ShirtCuff' + sd, me); sc.collection.objects.link(o); u = me.uv_layers.new(name='UVMap').data
        for p in me.polygons:
            i, j = divmod(p.index, NS)
            for l in p.loop_indices: k = me.loops[l].vertex_index; ii, jj = divmod(k, NS); jj = NS if jj == 0 and j == NS - 1 else jj; u[l].uv = uv0 + np.array([(jj / NS - .5) * .19, ts2[ii] + .055]) * PPM
            p.use_smooth = True
        t = (v - W_) @ ax; w = np.zeros((len(v), len(bones))); k = sst(-.03, .02, t); w[:, ix_['lowerarm' + sd]] = 1 - .5 * k; w[:, ix_['hand' + sd]] = .5 * k; set_w(o, w); o['fabric'] = 'wool'; o['mat'] = 'outfit'; o['weights'] = 'keep'
        t = (rc - W_) @ ax; q = rc - W_ - ax * t[:, None]; r = np.linalg.norm(q, axis=1); near_ = (t > (-.14 if GNOME else -.10)) & (t < .04) & (r < .10 * K_); a_ = np.arctan2(q @ b, q @ a) % (2 * np.pi); ti = np.clip((ts[0] - t) / (ts[0] - ts[-1]) * (NR - 1), 0, NR - 1).round().astype(int) + 1; need = R[ti, (a_ / (2 * np.pi) * NS).round().astype(int) % NS] + (.010 if GNOME else .005) + .003 * sst(-.05, .0, t); k = near_ & (r < need); rc[k] += (q / np.maximum(r, 1e-6)[:, None] * (need - r)[:, None])[k]
    put(robe, rc)
PPM = 0
if not HABIT:
    q_ = [(np.linalg.norm(np.array(P['Cape_LO'].data.uv_layers.active.data[p.loop_indices[0]].uv) - np.array(P['Cape_LO'].data.uv_layers.active.data[p.loop_indices[1]].uv)) / max((P['Cape_LO'].data.vertices[p.vertices[0]].co - P['Cape_LO'].data.vertices[p.vertices[1]].co).length, 1e-6)) for p in P['Cape_LO'].data.polygons]; PPM = float(np.median(q_)); print('[PACK] uv per metre', PPM); shirt()
armn = [i for i, b in enumerate(bones) if b.startswith(('upperarm', 'lowerarm', 'hand'))]; w = near(rc)
S, E = B('upperarm_l'), B('lowerarm_l'); x = np.stack([np.abs(rest[:, 0]), rest[:, 1], rest[:, 2]], 1); sl = sst(-.05, .07, (x - S) @ np.array([.92, 0, -.39])) * sst(.95, 1.02, rest[:, 2]) * sst(.17, .27, x[:, 0] + .25 * np.maximum(0, x[:, 2] - 1.15))      # how much of a point is sleeve, by the pattern
if GNOME: sl = robe_cut.sleeve(rest)
a_ = w[:, armn].sum(1, keepdims=True); body_ = w.copy(); body_[:, armn] = 0; bs = body_.sum(1, keepdims=True)
trunk = np.zeros_like(w); zs = [(B(b)[2], b) for b in ('pelvis', 'spine_01', 'spine_02', 'spine_03', 'spine_04', 'spine_05')]
for k, (z, b) in enumerate(zs): lo_ = zs[k - 1][0] if k else -9; hi_ = zs[k + 1][0] if k < 5 else 9; trunk[:, ix_[b]] = np.clip(np.minimum((rc[:, 2] - lo_) / max(z - lo_, 1e-3) if k else 1, (hi_ - rc[:, 2]) / (hi_ - z) if k < 5 else 1), 0, 1)
trunk /= np.maximum(trunk.sum(1, keepdims=True), 1e-6); body_ = np.where(bs > .15, body_ / np.maximum(bs, 1e-6), trunk); armp = w.copy(); mask = np.zeros(len(bones), bool); mask[armn] = True; armp[:, ~mask] = 0; s_ = armp.sum(1, keepdims=True)
side = np.where(rest[:, 0] > 0, 0, 1); fall = np.zeros_like(w); el = sst(-.05, .05, (x - E) @ ((B('hand_l') - E) / np.linalg.norm(B('hand_l') - E)))
for k, sd in enumerate('lr'): q = side == k; fall[q, ix_['upperarm_' + sd]] = 1 - el[q]; fall[q, ix_['lowerarm_' + sd]] = el[q]
armp = np.where(s_ > .3, .5 * armp / np.maximum(s_, 1e-6) + .5 * fall, fall)
if not HABIT:      # over the shirt cuff the sleeve goes with the forearm alone
    H_ = B('hand_l'); k = sst(-.17, -.09, (np.stack([np.abs(rc[:, 0]), rc[:, 1], rc[:, 2]], 1) - H_) @ ((H_ - E) / np.linalg.norm(H_ - E)))[:, None] * (sl > .5)[:, None]; armp = armp * (1 - k) + fall * k
w = body_ * (1 - sl[:, None]) + armp * sl[:, None]; w = skirt(rc, w, sl); w = spread(robe, w, 6)
set_w(robe, w); WR = w
kr = KDTree(len(rc))
for i, p in enumerate(rc): kr.insert(p, i)
kr.balance()
def from_robe(o, k=6):
    c = co_of(o); r = np.zeros((len(c), len(bones)))
    for i, p in enumerate(c): h = kr.find_n(p, k); q = np.array([1 / (x_[2] + .004) ** 2 for x_ in h]); r[i] = (WR[[x_[1] for x_ in h]] * q[:, None]).sum(0) / q.sum()
    return c, r
cape = P['Cape_LO']; c, w = from_robe(cape); w = spread(cape, w, 10); set_w(cape, w)      # the cape gives a little less than the arm under it
hood = P['Hood_LO']; c = co_of(hood); w = np.zeros((len(c), len(bones))); up = sst(1.46, 1.58, c[:, 2]) * (.35 if HABIT else .15); w[:, ix_['spine_05']] = 1 - up; w[:, ix_['neck_01']] = up
if GNOME: w[:] = 0; w[:, ix_['head']] = 1      # the hat
set_w(hood, w)
for n in ('RopeTurns_LO', 'RopeEndA_LO', 'RopeEndB_LO', 'Belt_LO', 'BeltTail_LO'):
    if n in P: c, w = from_robe(P[n], 12); set_w(P[n], spread(P[n], w, 8))
for n in ('RopeKnot_LO', 'Buckle_LO', 'Pouch_LO', 'PouchLoop_LO', 'Button0_LO', 'Button1_LO', 'Button2_LO'):      # stiff things
    if n in P: c, w = from_robe(P[n], 12); set_w(P[n], np.repeat(w.mean(0)[None], len(c), 0))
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
lining(robe, lambda p: p.z < (.4 if HABIT else .6 if GNOME else 1.) and abs(p.x) < (.45 if GNOME else .36), .05 if LONG else .09); lining(robe, lambda p: abs(p.x) > .33 and 1. < p.z < 1.3, .085 if HABIT else .03); lining(cape, lambda p: p.z < (1.52 if GNOME else 1.42), .035)
if HABIT:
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
else:
    rope = cane = None
    for sd in ('_l', '_r'):      # the hero's boots, their whole shaft; shaft on the calf, below the ankle on the foot, the toes on the ball
        for n in ('Boot', 'Sole'):
            o = P[n + sd + '_LO']; c = co_of(o); z, y = c[:, 2], c[:, 1]; f = sst(.215, .105, z + .30 * (y + .02)); b = f * sst(-.115, -.175, y); w = np.zeros((len(c), len(bones))); w[:, ix_['calf' + sd]] = 1 - f; w[:, ix_['foot' + sd]] = f - b; w[:, ix_['ball' + sd]] = b; set_w(o, w)
    t = P['Trousers_LO']; c = co_of(t); kn = B('calf_l')[2]; f = sst(kn + .055, kn - .055, c[:, 2]); hp = sst(.80, .98, c[:, 2]); l_ = c[:, 0] > 0; w = np.zeros((len(c), len(bones))); w[:, ix_['pelvis']] = hp      # by hand: the hero's own weights there are his tunic's
    for sd, q in (('_l', l_), ('_r', ~l_)): w[q, ix_['thigh' + sd]] = ((1 - f) * (1 - hp))[q]; w[q, ix_['calf' + sd]] = (f * (1 - hp))[q]
    set_w(t, w)
    bm = bmesh.new(); bm.from_mesh(t.data); bmesh.ops.bisect_plane(bm, geom=list(bm.verts) + list(bm.edges) + list(bm.faces), plane_co=(0, 0, 0), plane_no=(1, 0, 0)); bmesh.ops.split_edges(bm, edges=[e for e in bm.edges if all(abs(v.co.x) < 1e-5 for v in e.verts)]); bm.to_mesh(t.data); bm.free()
    for sd, sg in (('_l', 1), ('_r', -1)):      # one object per leg: hug() fits the skirt to them
        o = t.copy(); o.data = t.data.copy(); o.name = 'Trousers' + sd; sc.collection.objects.link(o); bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().x * sg < 0], context='FACES'); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS'); bm.to_mesh(o.data); bm.free(); P['Trousers' + sd + '_LO'] = o
    bpy.data.objects.remove(P.pop('Trousers_LO'), do_unlink=True)
    d = P.pop('CapCloth_LO', None)
    if d is not None: uv = np.array([q.uv[:] for q in d.data.uv_layers.active.data]); json.dump([float(x) for x in (*((uv.max(0) + uv.min(0)) / 2), (uv.max(0) - uv.min(0)).min() / 2 * .97)], open(f'{C}/NPC/{NAME}/cfg/cap_uv.json', 'w')); bpy.data.objects.remove(d, do_unlink=True)
    GEAR = ('Boot_l', 'Boot_r', 'Sole_l', 'Sole_r', 'Pouch', 'PouchLoop'); polys = []      # these show the same maps through the Gear slot, as does the cap: the bare-headed twin hides the cap by that slot's alpha (npc_variants.py)
    for k, o in list(P.items()):
        n = k[:-3]
        if n in ('Robe', 'Cape', 'Hood'): continue
        o.name = n; o.data.name = n; o['fabric'] = 'leather_boot' if n in GEAR else 'wool'; o['mat'] = 'gear' if n in GEAR else 'outfit'; o['weights'] = 'keep'; o.data.materials.clear(); o.hide_render = False
        if n in GEAR: polys += [[[round(x, 5) for x in o.data.uv_layers.active.data[l].uv] for l in p.loop_indices] for p in o.data.polygons]
    json.dump(polys, open(f'{C}/NPC/{NAME}/cfg/gear_uv.json', 'w'))
def hug(robe, legs, bone='calf', end='foot', top=.62, use_z=(.115, 9.)):
    """The boots and stockings must not come through the robe in a step. In steps of the walk of the game (clip_pose.py) the leg's points outside the cloth are found, and the cloth
    there takes more of that calf; what is left goes in with the leg itself."""
    from mathutils.bvhtree import BVHTree
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from clip_pose import clip_pose, clip_poses, walk_steps, game_mix, STOOP, STAND
    stand = clip_pose(STOOP if NAME == 'OldMan' else STAND); full_ = lambda p: {b: np.array(p.get(b, np.eye(4))) for b in bones}      # at a slow walk the game mixes the step with the stance
    A_ = [full_(stand)] + [full_(game_mix(arm, p, stand, t, NAME == 'OldMan')) for p in walk_steps() for t in ((.8, .6, .4) if NAME == 'OldMan' else (1., .7, .45))]
    inv = np.stack([np.linalg.inv(np.array(arm.data.bones[b].matrix_local)) for b in bones]); MS = [np.stack([p[b] for b in bones]) @ inv for p in A_]
    lbs = lambda c, w, M: np.einsum('nij,nj->ni', np.einsum('nb,bij->nij', w, M), np.c_[c, np.ones(len(c))])[:, :3]
    n0 = len(rc); W0 = weights_of(robe); w = W0[:n0].copy(); robe.data.calc_loop_triangles(); T = np.array([t.vertices[:] for t in robe.data.loop_triangles]); T = T[(T < n0).all(1)]
    e = np.sort(np.concatenate([T[:, [0, 1]], T[:, [1, 2]], T[:, [2, 0]]]), 1); u, k = np.unique(e, axis=0, return_counts=True); rim = np.zeros(n0, bool); rim[u[k == 1].ravel()] = True; low = rc[:, 2] < top
    L = []
    for o in legs: c = co_of(o); L.append([o, c, weights_of(o), ix_[bone + ('_l' if c[:, 0].mean() > 0 else '_r')], (c[:, 2] > use_z[0]) & (c[:, 2] < use_z[1])])
    def outside(M, c, wl, use):
        R = lbs(rc, w, M); bv = BVHTree.FromPolygons(R.tolist(), T.tolist()); q = lbs(c, wl, M); out = []
        for i in np.nonzero(use)[0]:
            h, n, t, d = bv.find_nearest(Vector(q[i]), .09)
            if h is None or rim[T[t]].any(): continue
            s_ = (Vector(q[i]) - h).dot(n)
            if s_ > -.007 and abs(s_) > .5 * d: out.append((i, np.array(h), np.array(n), s_ + .009))
        return R, out
    swap = [ix_.get(b[:-2] + ('_r' if b.endswith('_l') else '_l'), i) if b[-2:] in ('_l', '_r') else i for i, b in enumerate(bones)]; probe = np.nonzero((rc[:, 2] < (.80 if HABIT else .95)) & (np.abs(rc[:, 0]) < .30))[0][::2]
    FAR = .16
    def crossed(M):      # points of the skirt that lie behind the other side of it: the halves twist against each other in a long step
        R = lbs(rc, w, M); bv = BVHTree.FromPolygons(R.tolist(), T.tolist()); fn = np.cross(R[T[:, 1]] - R[T[:, 0]], R[T[:, 2]] - R[T[:, 0]]); vn_ = np.zeros_like(R)
        for k_ in range(3): np.add.at(vn_, T[:, k_], fn)
        vn_ /= np.linalg.norm(vn_, axis=1, keepdims=True) + 1e-12; out = []
        for i in probe:
            n = Vector(vn_[i]); h, hn, t, d = bv.ray_cast(Vector(R[i]) + n * .001, n, .10)
            if h is None or np.linalg.norm(rc[T[t]].mean(0) - rc[i]) < FAR: h, hn, t, d = bv.ray_cast(Vector(R[i]) - n * .001, -n, .022)      # or so close that the linings meet
            if h is not None and (LONG or (np.abs(rc[T[t], 0]).max() < .34 and rc[T[t], 2].max() < 1.0)) and np.linalg.norm(rc[T[t]].mean(0) - rc[i]) > FAR: out += [int(i), *map(int, T[t])]
        return out
    for it in range(16 if LONG else 5):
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
        for j, a in add.items(): a = np.maximum(spread(robe_outer, a[:, None], 6)[:, 0], 0) * 1.3 * low; w = w * (1 - a[:, None]); w[:, j] += a      # smooth, or the hem gets ragged
        x = spread(robe_outer, w, 2, .5); w[low] = x[low]
    for o, c, wl, j, use in L:      # the rest: the leg gives way
        ax0, ax1 = (B(bones[j].replace(bone, x)) for x in (end, bone)); t = ((c - ax0) @ (ax1 - ax0) / ((ax1 - ax0) @ (ax1 - ax0)))[:, None]; m = ax0 + (ax1 - ax0) * t; m[:, 1] += .004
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
if HABIT: hug(robe, [D[n] for n in ('Boot_l', 'Boot_r', 'Stocking_l', 'Stocking_r')])
else:
    if GNOME: hug(robe, [D[n] for n in ('Boot_l', 'Boot_r', 'Trousers_l', 'Trousers_r')], 'calf', 'foot', .66, (.20, .50))
    hug(robe, [D[n] for n in ('Trousers_l', 'Trousers_r')], 'thigh', 'calf', .98, (.52, .84))
if GNOME:      # the girdled waist goes with the trunk alone, and so do the belt and what hangs on it
    ac = co_of(robe); w = weights_of(robe); tr = np.zeros_like(w)
    for k, (z, b) in enumerate(zs): lo_ = zs[k - 1][0] if k else -9; hi_ = zs[k + 1][0] if k < 5 else 9; tr[:, ix_[b]] = np.clip(np.minimum((ac[:, 2] - lo_) / max(z - lo_, 1e-3) if k else 1, (hi_ - ac[:, 2]) / (hi_ - z) if k < 5 else 1), 0, 1)
    tr /= tr.sum(1, keepdims=True); one = tr[np.abs(ac[:, 2] - .992) < .02].mean(0); hold = (sst(.86, .935, ac[:, 2]) * sst(1.13, 1.055, ac[:, 2]))[:, None]; tr = tr * (1 - hold) + one * hold      # and no bend inside the height of the belt
    k_ = (sst(.80, .93, ac[:, 2]) * sst(1.17, 1.055, ac[:, 2]) * sst(.45, .20, w[:, armn].sum(1)))[:, None]; w = w * (1 - k_) + tr * k_; set_w(robe, w)
    for n in ('Belt', 'BeltTail', 'Buckle', 'Pouch', 'PouchLoop'): set_w(D[n], np.repeat(one[None], len(D[n].data.vertices), 0))
for o, n in ((robe, 'Robe'), (cape, 'RobeCape'), (hood, 'RobeHood')) + (((rope, 'RobeRope'),) if rope is not None else ()) + (((cane, 'RobeCane'),) if cane is not None else ()): o.name = n; o.data.name = n; o['fabric'] = 'wool'; o['mat'] = 'outfit'; o['weights'] = 'keep'; o.data.materials.clear(); o.hide_render = False
for a in [a.name for a in robe.data.attributes if a.name == 'rest']: robe.data.attributes.remove(robe.data.attributes[a])
for sd, sg in (('l', 1), ('r', -1)):      # the under-sleeve takes the colour of the sleeve's cloth
    o = D.get('UnderSleeve_' + sd)
    if o is None: continue
    if not HABIT:      # a shirt of undyed wool: the shawl's cloth
        l = cape.data.loops[len(cape.data.loops) // 2].index; u = cape.data.uv_layers.active.data[l].uv[:]
        for q in o.data.uv_layers.active.data: q.uv = u
        continue
    i = int(np.argmin(((rc - (E + (B('hand_l') - E) * .4) * [sg, 1, 1]) ** 2).sum(1))); l = next(l.index for l in robe.data.loops if l.vertex_index == i); u = robe.data.uv_layers.active.data[l].uv[:]; uv = o.data.uv_layers.active
    for q in uv.data: q.uv = u
for o in src.values(): bpy.data.objects.remove(o, do_unlink=True)
for o in D:
    if o.type == 'MESH': print('[PACK]', o.name, sum(len(p.vertices) - 2 for p in o.data.polygons), o.get('mat'), len(o.vertex_groups), o.data.uv_layers.active.name)
bpy.ops.wm.save_as_mainfile(filepath=OUTF)
