"""Game mesh, texture layout, bake and weights of the draped robe: <name>_drape.blend -> <name>_robe_parts.blend + bake maps in maps/<name>_*.npy"""
import bpy, bmesh, sys, os, math, time
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree
A = sys.argv[sys.argv.index('--') + 1:]; NAME = A[0]; SZ = int(A[1]) if len(A) > 1 else 2048; C = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W = os.environ.get('DINK_ROBE_WORK') or os.path.join(C, '../../../../Saved/RobeWork'); os.makedirs(W, exist_ok=True)
os.makedirs(f'{W}/maps', exist_ok=True); sys.path.insert(0, C + '/Tools')
from townsfolk import TOWNSFOLK
from girthlib import carry
import robe_cut
ROW = TOWNSFOLK.get(NAME, {}); GIRTH = ROW.get('girth'); GNOME = NAME == 'Gnome'; RW, CY, BZ = (.40, -.075, .34) if GNOME else (.235, -.05, .20)      # rays for the waist: from how far, about which axis, how deep
bpy.ops.wm.open_mainfile(filepath=f'{W}/{NAME}_drape.blend'); D = bpy.data.objects; sc = bpy.context.scene; t0 = time.time(); log = lambda *a: print('[BUILD]', round(time.time() - t0), *a, flush=True)
sst = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
def act(*os_):
    for x in list(bpy.context.selected_objects): x.select_set(False)
    for o in os_: o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = os_[0]
def apply(o):
    act(o)
    for m in list(o.modifiers): bpy.ops.object.modifier_apply(modifier=m.name)
def co_of(o): c = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get('co', c); return c.reshape(-1, 3)
def put(o, c): o.data.vertices.foreach_set('co', np.asarray(c, float).ravel()); o.data.update()
def dup(o, n): q = o.copy(); q.data = o.data.copy(); q.name = n; q.data.name = n; sc.collection.objects.link(q); return q
def smooth(o, on=True): o.data.polygons.foreach_set('use_smooth', [on] * len(o.data.polygons)); o.data.update()
def tris(o): return sum(len(p.vertices) - 2 for p in o.data.polygons)
def obj(name, v, f):
    m = bpy.data.meshes.new(name); m.from_pydata([tuple(p) for p in v], [], f); m.update(); o = bpy.data.objects.new(name, m); sc.collection.objects.link(o); return o
def outward(o):
    bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free(); o.data.update()
    n = np.array([p.normal[:] for p in o.data.polygons]); c = np.array([p.center[:] for p in o.data.polygons]); a = np.array([p.area for p in o.data.polygons]); mid = c.copy(); mid[:, 0] *= .55; mid[:, 1] = -.02
    if ((n * (c - mid)).sum(1) * a).sum() < 0: o.data.flip_normals()


robe, cape_, hood_ = D['Robe'], D['Cape'], D['Hood']; arm = next(o for o in D if o.type == 'ARMATURE')
for o in (robe, cape_): outward(o)
rest = np.empty(len(robe.data.vertices) * 3, np.float32); robe.data.attributes['rest'].data.foreach_get('vector', rest); rest = rest.reshape(-1, 3)
# ---- the rope: two strands laid round each other, twice round the waist, knotted at his left hip with two hanging ends
bv = BVHTree.FromObject(robe, bpy.context.evaluated_depsgraph_get())
def waist(z, off):
    n = 240; r = np.zeros(n)
    for i in range(n):
        a = 2 * np.pi * i / n; d = Vector((math.cos(a), math.sin(a), 0)); best = 0
        for dz in (-.006, 0, .006):
            h = bv.ray_cast(Vector((0, CY, z + dz)) + d * RW, -d, RW - .005)
            if h[0] is not None and h[3] < BZ: best = max(best, RW - h[3])
        r[i] = best
    r[r == 0] = np.median(r[r > 0]); lo = np.array([np.sort(np.roll(r, k - i)[:2 * k + 1])[int(1.2 * k)] for i in range(n) for k in (9,)])
    for _ in range(14): lo = (lo + np.roll(lo, 1) + np.roll(lo, -1)) / 3
    a = np.arange(n) / n * 2 * np.pi; return np.stack([(lo + off) * np.cos(a), CY + (lo + off) * np.sin(a), np.full(n, z)], 1)
def frames(P, out=(0, -1, 0)):
    T = np.gradient(P, axis=0); T /= np.linalg.norm(T, axis=1)[:, None]; u = np.cross(T[0], [0, 0, 1.]); u = u if np.linalg.norm(u) > .2 else np.cross(T[0], np.array(out, float)); u /= np.linalg.norm(u); U = [u]
    for i in range(1, len(P)): u = U[-1] - T[i] * (U[-1] @ T[i]); U.append(u / np.linalg.norm(u))
    U = np.array(U); return T, U, np.cross(T, U)
def resample(P, step): s = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=1))]); n = max(2, int(s[-1] / step)); q = np.linspace(0, s[-1], n + 1); return np.stack([np.interp(q, s, P[:, i]) for i in range(3)], 1), q
def pipe(name, P, R, ns, twist=0., strands=0):
    P, s = resample(P, .0022 if strands else .003 if name == 'Cane_HI' else .009 if 'Knot' in name else .021 if 'Cane' in name else .027); T, U, V = frames(P); a = np.arange(ns) / ns * 2 * np.pi; v = []
    for i in range(len(P)):
        r = R(s[i] / s[-1]) if callable(R) else R; rr = np.full(ns, r)
        if strands: rr = r * (.80 + .20 * np.abs(np.cos(strands / 2 * (a - twist * s[i]))) ** .7 + .018 * np.sin(9 * (a - twist * s[i]) + 900 * s[i]))
        v.append(P[i] + (np.cos(a) * rr)[:, None] * U[i] + (np.sin(a) * rr)[:, None] * V[i])
    n = len(P); f = [(i * ns + j, i * ns + (j + 1) % ns, (i + 1) * ns + (j + 1) % ns, (i + 1) * ns + j) for i in range(n - 1) for j in range(ns)] + [tuple(range(ns))[::-1], tuple((n - 1) * ns + j for j in range(ns))]
    o = obj(name, np.concatenate(v), f); uv = o.data.uv_layers.new(name='UVMap').data
    for p in o.data.polygons:
        i, j = divmod(p.index, ns)
        if p.index < (n - 1) * ns:
            for l, (di, dj) in zip(p.loop_indices, ((0, 0), (0, 1), (1, 1), (1, 0))): uv[l].uv = ((j + dj) * 2 * np.pi / ns * (R if not callable(R) else R(.3)), s[i + di])
        else:
            for q, l in enumerate(p.loop_indices): uv[l].uv = (.002 * math.cos(q) + .01, .002 * math.sin(q) + (0 if i < n else s[-1]))
    o['len'] = float(s[-1]); return o
def spline(P, n=60):
    t = np.linspace(0, len(P) - 1, n); i = np.clip(t.astype(int), 0, len(P) - 2); f = (t - i)[:, None]; g = lambda j: P[np.clip(j, 0, len(P) - 1)]; p0, p1, p2, p3 = g(i - 1), g(i), g(i + 1), g(i + 2)
    return .5 * (2 * p1 + (p2 - p0) * f + (2 * p0 - 5 * p1 + 4 * p2 - p3) * f ** 2 + (3 * p1 - p0 - 3 * p2 + p3) * f ** 3)
KIND = {}
if NAME == 'OldMan':
    RR = .0085; ZB = 1.107; L1, L2 = waist(ZB + .0085, RR * .6), waist(ZB - .0085, RR * .6); a0 = int(240 * (-55 % 360) / 360)
    turns = np.concatenate([np.roll(L1, -a0, 0), np.roll(L2, -a0, 0)[:]]); turns[:, 2] += -.0085 * 0 + np.interp(np.arange(480), [0, 215, 265, 480], [0, 0, 0, 0]); k = turns[0].copy(); out = (k - np.array([0, -.05, k[2]])); out /= np.linalg.norm(out)
    turns[:, 2] = np.interp(np.arange(480), [0, 205, 275, 479], [ZB + .0085, ZB + .0085, ZB - .0085, ZB - .0085])
    for _ in range(3): turns[1:-1] = (turns[:-2] + 2 * turns[1:-1] + turns[2:]) / 4
    def hang(dx, L, dy=0):      # an end that falls on the skirt
        P = [k + out * .012 + [0, 0, -.002]]; side = np.array([-out[1], out[0], 0])
        for t in np.linspace(.04, 1, 40):
            z = k[2] - L * t; g = k + side * (dx * t ** .7 + .006 * math.sin(4 * t + dx * 40)); h = bv.ray_cast(Vector((g[0], g[1], z)) + Vector(out) * .25, -Vector(out), .5); q = np.array(h[0]) + out * (RR + .002) if h[0] is not None else np.array([g[0], g[1], z]) ; P.append(np.array([q[0], q[1], z]))
        P = np.array(P)
        for _ in range(8): P[1:-1] = (P[:-2] + 2 * P[1:-1] + P[2:]) / 4
        return P
    side = np.array([-out[1], out[0], 0]); kp = np.array([k + out * .004 + side * .020 + [0, 0, .012], k + out * .016 + side * .012 + [0, 0, .006], k + out * .020 + [0, 0, -.010], k + out * .017 - side * .012 + [0, 0, -.006], k + out * .015 - side * .013 + [0, 0, .010], k + out * .021 + [0, 0, .014], k + out * .018 + side * .013 + [0, 0, -.004], k + out * .006 + side * .018 + [0, 0, -.018]])
    tail = lambda t: RR * (1 if t < .90 else 1.25 if t < .945 else 1.0 + .5 * (t - .945) / .055)      # whipped above the frayed end
    RP = [('RopeTurns', turns, RR), ('RopeKnot', spline(kp), RR * 1.05), ('RopeEndA', hang(.030, .44), tail), ('RopeEndB', hang(-.022, .35), tail)]
    ropes = [(pipe(n + '_LO', P, r, 6), pipe(n + '_HI', P, r, 28, twist=2 * np.pi / .034, strands=3)) for n, P, r in RP]
    # ---- the cane: a branch with a bent head, in the place where the closed hand holds it (cane_path.py)
    if os.path.exists(f'{W}/{NAME}_cane.json'):
        import json
        cp = spline(np.array(json.load(open(f'{W}/{NAME}_cane.json'))), 260); cr = lambda t: (.0152 - .0040 * t) * (1 + .95 * math.exp(-((t - .022) / .020) ** 2) + .16 * math.exp(-((t - .33) / .012) ** 2) + .13 * math.exp(-((t - .61) / .012) ** 2)) * (.86 if t > .965 else 1) * (1.0 if t > .008 else .55)
        a_, b_ = pipe('Cane_LO', cp, cr, 10), pipe('Cane_HI', cp, cr, 44); c = co_of(b_); P_, s_ = resample(cp, .003); q = np.minimum(np.arange(len(c)) // 44, len(P_) - 1); d = c - P_[q]; rn = np.linalg.norm(d, axis=1, keepdims=True); th = (np.arange(len(c)) % 44) / 44 * 2 * np.pi; sv = s_[q]; dr = .0006 * np.sin(5 * th + 9 * sv) + .0004 * np.sin(11 * th - 22 * sv + 2 * np.sin(30 * sv)); r_ = np.random.default_rng(3)
        for k_ in range(9):
            s0, t0_ = r_.uniform(.06, s_[-1] - .08), r_.uniform(0, 6.28); w_ = np.exp(-((sv - s0) / .011) ** 2 - ((np.angle(np.exp(1j * (th - t0_)))) / .55) ** 2); dr = dr + .0042 * w_ - .0030 * np.exp(-((sv - s0) / .004) ** 2 - ((np.angle(np.exp(1j * (th - t0_)))) / .22) ** 2)
        dr = np.where(sv > s_[-1] * .965, 0, dr); put(b_, c + d / np.maximum(rn, 1e-6) * dr[:, None]); ropes.append((a_, b_))
else:
    # ---- belt, buckle, strap end, pouch, buttons; the hero's boots and wool trousers, whose sculpted originals are baked anew
    with bpy.data.libraries.load(f'{C}/Dink/Work/dink_packed.blend') as (s_, d_): d_.objects = [n for n in s_.objects if n.replace('_HI', '') in ('Boot_l', 'Boot_r', 'Sole_l', 'Sole_r', 'Buckle', 'Trousers')]
    for o in d_.objects: sc.collection.objects.link(o)
    G = {o.name.split('.')[0]: o for o in d_.objects}; ZB, HW = (.992, .030) if GNOME else (1.045, .0215); ring = waist(ZB, .0035); up = waist(ZB + HW * .8, .0035); dn = waist(ZB - HW * .8, .0035)
    if GNOME:      # beside the hips the hanging sleeve lies against the belt: there the lower line counts
        rad = lambda q: np.hypot(q[:, 0], q[:, 1] - CY); r0 = np.minimum(rad(dn), np.minimum(rad(ring), rad(up)) + .006)
        for _ in range(6): r0 = (r0 + np.roll(r0, 1) + np.roll(r0, -1)) / 3
        for q, a_ in ((up, .003), (ring, .0015), (dn, 0)): k_ = np.minimum(rad(q), r0 + a_) / rad(q); q[:, 0] *= k_; q[:, 1] = CY + (q[:, 1] - CY) * k_
    def strap(name, up_, dn_, nz, bulge, thick=.0042, closed=True, hw=HW):
        """a strap between two lines: nz rows on its face, turned edges, no back"""
        n = len(up_); mid = (up_ + dn_) / 2; T = np.roll(mid, -1, 0) - np.roll(mid, 1, 0) if closed else np.gradient(mid, axis=0); T /= np.linalg.norm(T, axis=1, keepdims=True); W_ = up_ - dn_; W_ /= np.linalg.norm(W_, axis=1, keepdims=True); N_ = np.cross(T, W_); N_ /= np.linalg.norm(N_, axis=1, keepdims=True); N_ *= np.sign((N_ * (mid - [0, CY, 0]) * [1, 1, 0]).sum(1).mean())
        rows = [(-1, -.2)] + [(q, 1 - .35 * abs(q) ** 6 + bulge * (1 - q * q)) for q in np.linspace(-1, 1, nz)] + [(1, -.2)]; v = np.stack([mid + W_ * (hw * q) + N_ * (thick * h_) for q, h_ in rows], 1); r_ = len(rows); L_ = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(np.concatenate([mid, mid[:1]]), axis=0), axis=1))]); f, uvs = [], []; wv = [q * (hw + (.0 if abs(h_) > 0 else 0)) + (0 if h_ > 0 else math.copysign(thick, q)) for q, h_ in rows]
        for i in range(n if closed else n - 1):
            for j in range(r_ - 1): f.append((i * r_ + j, i * r_ + j + 1, ((i + 1) % n) * r_ + j + 1, ((i + 1) % n) * r_ + j)); uvs.append([(wv[j], L_[i]), (wv[j + 1], L_[i]), (wv[j + 1], L_[i + 1]), (wv[j], L_[i + 1])])
        k = len(f) // (r_ - 1) // 2 * (r_ - 1) + (r_ - 1) // 2; q = v.reshape(-1, 3)[list(f[k])]
        if np.cross(q[1] - q[0], q[2] - q[0]) @ N_[k // (r_ - 1)] < 0: f = [t[::-1] for t in f]; uvs = [t[::-1] for t in uvs]      # the face looks outwards: the game draws one side only
        o = obj(name, v.reshape(-1, 3), f); uv = o.data.uv_layers.new(name='UVMap').data
        for p in o.data.polygons:
            for l, t in zip(p.loop_indices, uvs[p.index]): uv[l].uv = t
        smooth(o); return o
    ix = np.arange(0, 240, 4); ropes = [(strap('Belt_LO', up[ix], dn[ix], 2, 0), strap('Belt_HI', up, dn, 15, .25))]
    f0 = Vector(ring[int(240 * 270 / 360)]); front = lambda x, z, off: (lambda h: np.array(h[0]) + [0, -off, 0] if h[0] is not None else np.array([x, f0.y - off, z]))(bv.ray_cast(Vector((x, -.6, z)), Vector((0, 1, 0)), .6))
    # the strap end goes through the buckle, lies on the belt and hangs down beside it
    pt = [np.array([x, float(np.interp(x, ring[165:200][:, 0], ring[165:200][:, 1])) - .0085, ZB]) for x in np.linspace(-.012, .055, 6)]
    for t in np.linspace(.12, 1, 11): x = .062 + .020 * t ** .5; z = ZB - .004 - .150 * t; g = front(x, z, .008); g[1] = min(g[1], pt[-1][1] + .02); pt.append(np.array([x, g[1], z]))
    pt = np.array(pt)
    for _ in range(5): pt[1:-1] = (pt[:-2] + 2 * pt[1:-1] + pt[2:]) / 4
    def tail_(name, n, nz, bulge):      # rounded at its end
        P_, s_ = resample(spline(pt, 200), .001); P_ = P_[np.linspace(0, len(P_) - 1, n).astype(int)]; T_ = np.gradient(P_, axis=0); T_ /= np.linalg.norm(T_, axis=1, keepdims=True); W_ = np.cross(T_, [0, 1., 0]); W_ /= np.linalg.norm(W_, axis=1, keepdims=True); W_ *= np.sign(W_[0, 2]); tp = np.linspace(0, 1, n); w_ = HW * .86 * np.where(tp > .93, np.sqrt(np.maximum(1 - ((tp - .93) / .072) ** 2, .02)), 1); o = strap(name, P_ + W_ * .01, P_ - W_ * .01, nz, bulge, .0036, False, HW * .86); c = co_of(o).reshape(n, -1, 3); q = np.einsum('nrk,nk->nr', c - P_[:, None], W_); c += (q * (w_ / (HW * .86) - 1)[:, None])[..., None] * W_[:, None]; put(o, c.reshape(-1, 3)); return o
    ropes.append((tail_('BeltTail_LO', 18, 2, 0), tail_('BeltTail_HI', 160, 15, .25)))
    bc = co_of(G['Buckle']); mv = np.array([-.004 - (bc[:, 0].max() + bc[:, 0].min()) / 2, float(np.interp(0, ring[165:200][:, 0], ring[165:200][:, 1])) - .0055 - bc[:, 1].max(), ZB - (bc[:, 2].max() + bc[:, 2].min()) / 2]); ctr = np.array([-.004, 0, ZB])
    for o in (G['Buckle'], G['Buckle_HI']): c = co_of(o) + mv; c = ctr * [1, 0, 1] + (c - ctr * [1, 0, 1]) * ([1.45, 1, 1.52] if GNOME else [1.05, 1, 1.12]); put(o, c)
    ropes.append((G['Buckle'], G['Buckle_HI']))
    # the pouch: soft leather, drawn together under its lip, on a loop over the belt, at his left hip
    kp = 218; pc = ring[kp]; po = pc - [0, CY, pc[2]]; po = po / np.linalg.norm(po); ps = np.array([-po[1], po[0], 0]); prof = [(.000, .000, 0), (.012, .001, 0), (.026, .006, 0), (.037, .018, 0), (.041, .036, .1), (.037, .056, .35), (.027, .072, .8), (.0165, .082, 1), (.0155, .087, 1), (.021, .094, 1), (.026, .101, 1), (.022, .1015, 1), (.012, .096, 1)]
    def pouch(name, na, k):
        pr = np.array(prof); t = np.linspace(0, len(pr) - 1, (len(pr) - 1) * k + 1); R_, Z_, G_ = (np.interp(t, np.arange(len(pr)), pr[:, i]) for i in range(3))
        if k > 1:
            for q in (R_, Z_): q[1:-1] = (q[:-2] + 2 * q[1:-1] + q[2:]) / 4
        a = np.arange(na) / na * 2 * np.pi; hi_ = k > 1; v = []
        for r, z, g_ in zip(R_, Z_, G_): fd = 1 + hi_ * g_ * (.13 * np.sin(11 * a + np.sin(3 * a)) + .05 * np.sin(17 * a)) + hi_ * .02 * np.sin(3 * a + 40 * z); rr = r * fd; dep = np.where(np.sin(a) > 0, .80, .55); v.append(pc + ps * (rr * np.cos(a))[:, None] + po * (.020 + rr * np.sin(a) * dep - .004 * (z < .05))[:, None] + np.c_[np.zeros((na, 2)), np.full(na, -.112 + z)])
        n = len(v); s_ = np.concatenate([[0], np.cumsum(np.hypot(np.diff(R_), np.diff(Z_)))]); f = [(i * na + j, i * na + (j + 1) % na, (i + 1) * na + (j + 1) % na, (i + 1) * na + j) for i in range(n - 1) for j in range(na)]; o = obj(name, np.concatenate(v), f); uv = o.data.uv_layers.new(name='UVMap').data
        for p in o.data.polygons:
            i, j = divmod(p.index, na)
            for l, (di, dj) in zip(p.loop_indices, ((0, 0), (0, 1), (1, 1), (1, 0))): uv[l].uv = ((j + dj) / na * .20, s_[i + di])
        smooth(o); return o
    ropes.append((pouch('Pouch_LO', 14, 1), pouch('Pouch_HI', 132, 7)))
    lp = [pc + po * q + [0, 0, z] for q, z in ((-.004, .0215), (.003, .0262), (.0095, .0225), (.0112, .010), (.0112, -.006), (.0118, -.018), (.0150, -.027), (.0195, -.036))]; lu = np.array([p + ps * .0085 for p in lp]); ld = np.array([p - ps * .0085 for p in lp]); ropes.append((strap('PouchLoop_LO', lu, ld, 2, 0, .003, False, .0085), strap('PouchLoop_HI', *(np.array([np.interp(np.linspace(0, 7, 60), np.arange(8), q[:, i]) for i in range(3)]).T for q in (lu, ld)), 9, .2, .003, False, .0085)))
    def button(name, z, na, hi_):
        g = front(.0, z, 0); r = .0095; prof_ = [(1.0, 0), (1.02, .0016), (.90, .0034), (.62, .0044), (.55, .0036), (0, .0040)] if hi_ else [(1.0, 0), (.95, .0030), (0, .0042)]; a = np.arange(na) / na * 2 * np.pi; v = [np.stack([g[0] + r * q * np.cos(a), np.full(na, g[1] - .0005 - d), z + r * q * np.sin(a)], 1) for q, d in prof_[:-1]] + [np.array([[g[0], g[1] - .0005 - prof_[-1][1], z]])]; n = len(prof_) - 1
        f = [(i * na + j, i * na + (j + 1) % na, (i + 1) * na + (j + 1) % na, (i + 1) * na + j) for i in range(n - 1) for j in range(na)] + [((n - 1) * na + j, (n - 1) * na + (j + 1) % na, n * na) for j in range(na)]; V_ = np.concatenate(v); o = obj(name, V_, f); uv = o.data.uv_layers.new(name='UVMap').data
        for l in o.data.loops: uv[l.index].uv = tuple(((V_[l.vertex_index] - g) * 1.15)[[0, 2]])
        smooth(o); return o
    for i, z in enumerate(() if GNOME else (1.232, 1.178, 1.124)): ropes.append((button(f'Button{i}_LO', z, 10, False), button(f'Button{i}_HI', z, 40, True)))
    # the hero's boots stand on planks and their heels are egg-shaped: below the ankle the boot is filled out to its own outline, and the sole follows that
    for sd in ('_l', '_r'):
        hi_ = co_of(G['Boot' + sd + '_HI']); ft = hi_[hi_[:, 2] < .115][::3]; bs = ft[:, :2]; y0, y1 = bs[:, 1].min() + .044, bs[:, 1].max() - .062; ys = np.linspace(y0, y1, 24); mid = np.array([(lambda q: (q.min() + q.max()) / 2)(bs[np.abs(bs[:, 1] - y) < .012][:, 0]) for y in ys])
        def polar(c): y = np.clip(c[:, 1], y0, y1); d = np.stack([c[:, 0] - np.interp(y, ys, mid), c[:, 1] - y], 1); r = np.linalg.norm(d, axis=1); return y, d / np.maximum(r, 1e-6)[:, None], r
        def reach(c, pts):
            y, d, r = polar(c); py, pd, pr = polar(pts); out = np.zeros(len(c))
            for i in range(len(c)): k = (np.abs(py - y[i]) < .010) & (pd @ d[i] > .95); out[i] = pr[k].max() if k.any() else r[i]
            return out
        for n in ('Boot', 'Boot_HI'):
            o = G[n.replace('Boot', 'Boot' + sd)]; c = co_of(o); k = np.nonzero(c[:, 2] < .075)[0]; q = c[k]; y, d, r = polar(q); R_ = reach(q, ft); t = np.clip((.075 - q[:, 2]) / .055, 0, 1); t = t * t * (3 - 2 * t); tg = R_ * (1 - .05 * np.clip((.028 - q[:, 2]) / .016, 0, 1)); w_ = t * np.clip((r / np.maximum(R_, 1e-6) - .22) / .3, 0, 1); c[k, :2] += d * (np.maximum(tg - r, 0) * w_)[:, None]; dn = np.clip((.056 - q[:, 2]) / .024, 0, 1); dn = dn * dn * (3 - 2 * dn); c[k, 2] -= np.maximum(q[:, 2] - .0125, 0) * dn * .96; put(o, c)
        ft = co_of(G['Boot' + sd + '_HI']); ft = ft[ft[:, 2] < .04][::3]
        for n in ('Sole', 'Sole_HI'):
            o = G[n.replace('Sole', 'Sole' + sd)]; c = co_of(o); y, d, r = polar(c); R_ = reach(c, ft); own = reach(c, c); c[:, :2] += d * (r * ((R_ + .0045) / np.maximum(own, 1e-6) - 1))[:, None]; put(o, c)
    if GIRTH:      # his boots and trousers grow with his legs
        with bpy.data.libraries.load(f'{C}/Dink/Work/dink_base.blend') as (s_, d_): d_.objects = ['Skin', 'OldWardrobe']
        for o in d_.objects: sc.collection.objects.link(o)
        for o in d_.objects: o.hide_render = True
        carry([G[n + h_] for n in ('Boot_l', 'Boot_r', 'Sole_l', 'Sole_r', 'Trousers') for h_ in ('', '_HI')], d_.objects, arm, GIRTH)
        for o in d_.objects: bpy.data.objects.remove(o, do_unlink=True)
    for o in (G['Trousers'], G['Trousers_HI']):      # under the coat the trousers are slimmer than the hero's: a finger's breadth inside it everywhere
        c = co_of(o); up_ = np.clip((c[:, 2] - .60) / .08, 0, 1); up_ = up_ * up_ * (3 - 2 * up_); ax_ = np.stack([np.sign(c[:, 0]) * .098, np.full(len(c), -.02)], 1); c[:, :2] += (ax_ - c[:, :2]) * (.12 * up_)[:, None]
        for _ in range(12):
            for i in np.nonzero(c[:, 2] > .60)[0]:
                h, nn, t_, d = bv.find_nearest(Vector(c[i]), .12)
                if h is None: continue
                g = (Vector(c[i]) - h).dot(nn) + .017
                if g > 0: c[i, :2] -= np.array(nn)[:2] * min(g, .007) * up_[i]
        put(o, c)
    tr, trh = G['Trousers'], G['Trousers_HI']; bm = bmesh.new(); bm.from_mesh(tr.data); bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.calc_center_median().z > .80], context='FACES'); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS'); bm.to_mesh(tr.data); bm.free(); m = tr.modifiers.new('d', 'DECIMATE'); m.ratio = min(1, 3300 / tris(tr)); apply(tr)
    for n in ('Trousers', 'Boot_l', 'Boot_r', 'Sole_l', 'Sole_r'): ropes.append((G[n], G[n + '_HI']))
    for a, b in ropes:      # every closed piece turned outwards (open straps: strap())
        for o in (a, b):
            if o.name.startswith(('Pouch', 'Button')) and 'Loop' not in o.name:
                c = co_of(o).mean(0); s_ = sum(p.area * float(np.array(p.normal) @ (np.array(p.center) - c)) for p in o.data.polygons); log('outwards', o.name, round(s_ * 1e6, 2))
                if s_ < 0: o.data.flip_normals()
    for a, b in ropes:      # one layout per piece, in metres
        for o in (a, b):
            if o.data.uv_layers.get('UVMetric'):
                for l in [l.name for l in o.data.uv_layers if l.name != 'UVMetric']: o.data.uv_layers.remove(o.data.uv_layers[l])
                o.data.uv_layers['UVMetric'].name = 'UVMap'
            o.data.uv_layers.active_index = 0
        if not a.name.endswith('_LO'): a.name = a.name.split('.')[0] + '_LO'
    KIND = {'Belt': 3, 'BeltTail': 3, 'PouchLoop': 3, 'Buckle': 5, 'Button0': 5, 'Button1': 5, 'Button2': 5, 'Pouch': 6, 'Trousers': 7, 'Boot_l': 8, 'Boot_r': 8, 'Sole_l': 9, 'Sole_r': 9}
    # a round piece of the coat's cloth for the cap (townsfolk_cap.py), far from everything
    def disc(name, nr, na): r = .088; v = [(3, 0, 1)] + [(3 + r * i / nr * math.cos(a), 0, 1 + r * i / nr * math.sin(a)) for i in range(1, nr + 1) for a in np.arange(na) / na * 2 * np.pi]; f = [(0, 1 + (j + 1) % na, 1 + j) for j in range(na)] + [(1 + (i - 1) * na + j, 1 + (i - 1) * na + (j + 1) % na, 1 + i * na + (j + 1) % na, 1 + i * na + j) for i in range(1, nr) for j in range(na)]; o = obj(name, v, f); uv = o.data.uv_layers.new(name='UVMap').data; [setattr(uv[l.index], 'uv', (v[l.vertex_index][0], v[l.vertex_index][2])) for l in o.data.loops]; return o
    if ROW.get('cap'): ropes.append((disc('CapCloth_LO', 1, 24), disc('CapCloth_HI', 6, 24))); KIND['CapCloth'] = 0
log('rope', [(a.name, tris(a), tris(b)) for a, b in ropes])
# ---- detailed cloth
def hi_of(o, n, it=2):
    q = dup(o, n); m = q.modifiers.new('s', 'SMOOTH'); m.factor = .5; m.iterations = it; m = q.modifiers.new('d', 'SUBSURF'); m.levels = 1; m.subdivision_type = 'CATMULL_CLARK'; apply(q); smooth(q); return q
hi = [hi_of(robe, 'Robe_HI'), hi_of(cape_, 'Cape_HI', 3), hi_of(hood_, 'Hood_HI', 1)]
# ---- game mesh of the robe
lo = dup(robe, 'Robe_LO'); m = lo.modifiers.new('s', 'SMOOTH'); m.factor = .5; m.iterations = 2; m = lo.modifiers.new('d', 'DECIMATE'); m.ratio = (11000 if GNOME else 9600) / tris(robe); apply(lo); smooth(lo); lc = co_of(lo); me = robe.data
sb = BVHTree.FromPolygons([v.co[:] for v in robe.data.vertices], [p.vertices[:] for p in me.polygons]); lr = np.zeros_like(lc)
from mathutils.interpolate import poly_3d_calc
for i, p in enumerate(lc): h = sb.find_nearest(Vector(p)); q = me.polygons[h[2]].vertices[:]; w = np.array(poly_3d_calc([me.vertices[j].co for j in q], h[0])); lr[i] = (w[:, None] * rest[list(q)]).sum(0)
bh = lambda n: np.array(arm.data.bones[n].head_local); S, E, H = bh('upperarm_l'), bh('lowerarm_l'), bh('hand_l'); dU = (E - S) / np.linalg.norm(E - S)
def label(c):      # 0 front 1 back 2/3 sleeve left upper half, 4/5 right
    if GNOME: return np.where(robe_cut.sleeve(c) > .5, np.where(c[:, 0] > 0, 2, 3), np.where(c[:, 1] < -.015, 0, 1))
    x = np.stack([np.abs(c[:, 0]), c[:, 1], c[:, 2]], 1); s = (x - S) @ np.array([.92, 0, -.39]); sl = (s > .012) & (x[:, 2] > 1.0) & (x[:, 0] > .19 + .10 * sst(1.25, 1.10, x[:, 2]))
    return np.where(sl, np.where(c[:, 0] > 0, 2, 3), np.where(c[:, 1] < -.015, 0, 1))
fc = np.array([lr[list(p.vertices)].mean(0) for p in lo.data.polygons]); lab = label(fc)
fm = bmesh.new(); fm.from_mesh(lo.data); fm.faces.ensure_lookup_table()
for _ in range(6):      # even borders between the pieces
    new = lab.copy()
    for f in fm.faces:
        q = [lab[g.index] for e in f.edges for g in e.link_faces if g is not f]
        if q and q.count(max(set(q), key=q.count)) >= 2: new[f.index] = max(set(q), key=q.count)
    lab = new
axis = lambda s_: s_ * np.array([-1, 1, 1]) if False else s_
for e in fm.edges:
    if len(e.link_faces) < 2: continue
    a, b = [f.index for f in e.link_faces]; e.seam = bool(lab[a] != lab[b])
    if lab[a] == lab[b] and lab[a] in (2, 3):      # the under side of the sleeve
        def under(i):
            c = fc[i] * [1 if lab[i] == 2 else -1, 1, 1]; t = c[2] < 1.209; o_, d = (S, dU) if not t else (E, (H - E) / np.linalg.norm(H - E)); q = c - o_; q = q - d * (q @ d); f = np.cross(d, [0, 0, 1.]); f /= np.linalg.norm(f); return q @ f, q @ np.cross(f, d)
        (fa, ua), (fb, ub) = under(a), under(b)
        if fa * fb < 0 and ua < 0 and ub < 0: e.seam = True
fm.to_mesh(lo.data); fm.free()
for l in list(lo.data.uv_layers): lo.data.uv_layers.remove(l)
lo.data.uv_layers.new(name='UVMap'); put(lo, lr); act(lo); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.unwrap(method='MINIMUM_STRETCH' if False else 'ANGLE_BASED', margin=.0); bpy.ops.object.mode_set(mode='OBJECT'); put(lo, lc)
def grid_lo(o, si, sj, name, closed_i, closed_j):
    n, m = o['grid']; c = co_of(o).reshape(n, m, 3); I = list(range(0, n, si)); J = list(range(0, m, sj))
    if not closed_i and I[-1] != n - 1: I[-1] = n - 1
    if not closed_j and J[-1] != m - 1: J[-1] = m - 1
    G = c[np.ix_(I, J)]; a, b = len(I), len(J); f = []; uvs = []
    P = np.concatenate([G, G[:1]], 0) if closed_i else G; P = np.concatenate([P, P[:, :1]], 1) if closed_j else P
    U = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=0), axis=2).mean(1))]); V = np.concatenate([[0], np.cumsum(np.linalg.norm(np.diff(P, axis=1), axis=2).mean(0))])
    for i in range(P.shape[0] - 1):
        for j in range(P.shape[1] - 1): f.append([(i % a) * b + j % b, ((i + 1) % a) * b + j % b, ((i + 1) % a) * b + (j + 1) % b, (i % a) * b + (j + 1) % b]); uvs.append([(U[i], V[j]), (U[i + 1], V[j]), (U[i + 1], V[j + 1]), (U[i], V[j + 1])])
    q = obj(name, G.reshape(-1, 3), f); uv = q.data.uv_layers.new(name='UVMap').data
    for p in q.data.polygons:
        for l, t in zip(p.loop_indices, uvs[p.index]): uv[l].uv = t
    smooth(q); return q
def facing(o, ref):      # as the detailed one
    b = BVHTree.FromObject(ref, bpy.context.evaluated_depsgraph_get()); s = sum((np.array(b.find_nearest(p.center)[1]) @ np.array(p.normal)) > 0 for p in o.data.polygons)
    if s < len(o.data.polygons) / 2: o.data.flip_normals()
cape = grid_lo(cape_, 3, 3, 'Cape_LO', False, True); hood = grid_lo(hood_, 5, 3, 'Hood_LO', True, not GNOME); facing(cape, hi[1]); facing(hood, hi[2]); facing(lo, hi[0])
# the cape as a ring sector: around x down is a flat strip; cut it at the back into one piece (its u runs round)
LO = [lo, cape, hood] + [a for a, b in ropes]; HI = hi + [b for a, b in ropes]
for a, b in ropes: smooth(a); smooth(b); outward(b) if False else None
def cut_strip(o, ax, step):      # the pieces of a long strip become islands of their own
    uv = np.empty(len(o.data.loops) * 2); o.data.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2); top = uv[:, ax].max(); n = max(1, round(top / step))
    for p in o.data.polygons: l = list(p.loop_indices); g = min(n - 1, int(uv[l, ax].mean() / top * n)); uv[l, ax] -= 0; uv[l, 1 - ax] += g * 5.
    o.data.uv_layers.active.data.foreach_set('uv', uv.ravel())
def swap(o):
    uv = np.empty(len(o.data.loops) * 2); o.data.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)[:, ::-1] * [1, -1]; o.data.uv_layers.active.data.foreach_set('uv', uv.ravel())
swap(cape)
if GNOME:      # the hat: its cone laid out as the fan it is cut from, the brim as a strip in three pieces
    n, m = hood_['grid']; c = co_of(hood_).reshape(n, m, 3); I = list(range(0, n, 5)); J = list(range(0, m, 3)); J[-1] = m - 1; jb = next(j for j, q in enumerate(J) if q >= hood_['brim'] - 2); G_ = c[np.ix_(I, J)]; mid = G_.mean(0); sl = np.linalg.norm(np.diff(G_, axis=1), axis=2).mean(0); rad = np.linalg.norm(G_ - mid[None], axis=2).mean(0); rho = np.r_[np.cumsum(sl[::-1])[::-1], 0]; fan = 2 * np.pi * rad[jb] / rho[jb]; vs = np.r_[0, np.cumsum(sl)]; uv = hood.data.uv_layers.active.data; na = len(I); print('[BUILD] hat fan', round(math.degrees(fan)), 'degrees, slant', round(rho[jb], 2), 'rows of the brim', jb)
    for p in hood.data.polygons:
        i, j = divmod(p.index, len(J) - 1)
        for l in p.loop_indices:
            q = hood.data.loops[l].vertex_index; qi, qj = divmod(q, len(J)); qi = na if qi == 0 and i == na - 1 else qi
            if j >= jb: th = fan * (qi / na - .5); uv[l].uv = (rho[qj] * math.sin(th), -rho[qj] * math.cos(th))
            else: g = i * 3 // na; uv[l].uv = (5 + (qi - g * na / 3) / na * 2 * np.pi * rad[:jb + 1].mean(), g * 2 + vs[qj])
else: swap(hood)
cut_strip(cape, 0, .75)
for a, b in ropes:
    if a.name.startswith(('Rope', 'Cane', 'Belt')): cut_strip(a, 1, .42)
# scale every piece to metres, then pack
def metric(o):
    uv = np.empty(len(o.data.loops) * 2); o.data.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2); o.data.calc_loop_triangles(); a3 = a2 = 0; c = lr if o is lo else co_of(o)
    for t in o.data.loop_triangles: p = c[list(t.vertices)]; q = uv[list(t.loops)]; a3 += np.linalg.norm(np.cross(p[1] - p[0], p[2] - p[0])); a2 += abs(np.cross(np.append(q[1] - q[0], 0), np.append(q[2] - q[0], 0))[2])
    return uv, math.sqrt(a3 / a2)
for o in LO:
    uv, k_ = metric(o); uv = uv * k_ * (1.25 if 'Rope' in o.name or 'Cane' in o.name else 1.6 if o.name.startswith(('Buckle', 'Button')) else 1.15 if o.name.startswith(('Boot', 'Belt', 'Pouch')) else .7 if o.name.startswith('Sole') else 1.0)
    if o is lo:      # every panel upright: the grain of the cloth runs down
        lv = np.array([l.vertex_index for l in o.data.loops]); fl = np.concatenate([[lab[p.index]] * len(p.vertices) for p in o.data.polygons]); 
        for g in range(4):
            s_ = fl == g; c = lr[lv[s_]]; h = c[:, 2] if g < 2 else -(c * [1 if g == 2 else -1, 1, 1]) @ dU; q = uv[s_] - uv[s_].mean(0); d = q.T @ (h - h.mean()); d /= np.linalg.norm(d); R = np.array([[d[1], -d[0]], [d[0], d[1]]]); uv[s_] = q @ R.T + [g * 3, 0]
    o.data.uv_layers.active.data.foreach_set('uv', uv.ravel())
act(*LO); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.pack_islands(rotate=False, scale=True, margin_method='FRACTION', margin=.004, shape_method='CONCAVE'); bpy.ops.object.mode_set(mode='OBJECT')
u, k_ = metric(lo); ppm = SZ / k_; log('texture', round(ppm), 'pixels per metre; used', [round(float(x), 2) for x in (u.min(), u.max())], 'triangles', {o.name: tris(o) for o in LO})
# ---- what the maps need to know: place in the pattern, distance to an open edge
kd = {}
def rims(o, c, pick):
    bm = bmesh.new(); bm.from_mesh(o.data); r = [v.index for v in bm.verts if v.is_boundary]; bm.free(); r = [i for i in r if pick(c[i])]; k = KDTree(len(r))
    for i in r: k.insert(c[i], i)
    k.balance(); return np.array([k.find(p)[2] for p in c])
hc = co_of(hi[0]); hr = np.empty(len(hc) * 3, np.float32); hi[0].data.attributes['rest'].data.foreach_get('vector', hr); hr = hr.reshape(-1, 3).astype(float)
RIM = {0: rims(hi[0], hr, lambda p: p[2] < 1.3), 1: rims(hi[1], co_of(hi[1]), lambda p: p[2] < (1.52 if GNOME else 1.40))}
for i, o in enumerate(HI):
    n = len(o.data.vertices); P = hr if i == 0 else co_of(o); d = RIM.get(i, np.full(n, 1.)); a = o.data.attributes.new('pos', 'FLOAT_VECTOR', 'POINT'); a.data.foreach_set('vector', P.astype(np.float32).ravel()); a = o.data.attributes.new('inf', 'FLOAT_VECTOR', 'POINT'); a.data.foreach_set('vector', np.stack([d, np.full(n, float(KIND.get(o.name.replace('_HI', '').split('.')[0], 4 if 'Cane' in o.name else min(i, 3)))), co_of(o)[:, 2]], 1).astype(np.float32).ravel())
# ---- bake
sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.render.bake.use_selected_to_active = True; sc.render.bake.margin = 0; sc.render.bake.use_clear = False; sc.render.bake.max_ray_distance = .05
for o in D:
    if o.type == 'MESH': o.hide_render = o not in HI and o.name not in ('BodyVol', 'Skin')
mh = bpy.data.materials.new('hi'); mh.use_nodes = True; nt = mh.node_tree; em = nt.nodes.new('ShaderNodeEmission'); at = nt.nodes.new('ShaderNodeAttribute'); nt.links.new(at.outputs['Vector'], em.inputs['Color']); mo = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL'); bs = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
for o in HI: o.data.materials.clear(); o.data.materials.append(mh)
IM = {}
for n in ('N', 'AO', 'pos', 'inf'): im = bpy.data.images.new(n, SZ, SZ, alpha=True, float_buffer=True, is_data=True); im.generated_color = (0, 0, 0, 0); IM[n] = im
ml = bpy.data.materials.new('lo'); ml.use_nodes = True; tn = ml.node_tree.nodes.new('ShaderNodeTexImage'); ml.node_tree.nodes.active = tn
for o in LO: o.data.materials.clear(); o.data.materials.append(ml)
for kind in ('N', 'AO', 'pos', 'inf'):
    tn.image = IM[kind]; at.attribute_name = kind
    for l in list(mo.inputs['Surface'].links): nt.links.remove(l)
    nt.links.new((em if kind in ('pos', 'inf') else bs).outputs[0], mo.inputs['Surface']); sc.cycles.samples = 64 if kind == 'AO' else 4
    for a, b in zip(LO, HI):
        for o in HI: o.hide_render = ('Cane' in o.name) != ('Cane' in a.name)
        for n_ in ('BodyVol', 'Skin'): D[n_].hide_render = 'Cane' in a.name
        act(b, a); bpy.context.view_layer.objects.active = a; a.hide_render = False; sc.render.bake.cage_extrusion = .006 if 'Cane' in a.name or 'Boot' in a.name else .004 if a.name.startswith(('Rope', 'Belt', 'Buckle', 'Button', 'Sole')) else .012 if a.name.startswith('Pouch') else .016
        bpy.ops.object.bake(type={'N': 'NORMAL', 'AO': 'AO'}.get(kind, 'EMIT')); a.hide_render = True
    px = np.empty(SZ * SZ * 4, np.float32); IM[kind].pixels.foreach_get(px); np.save(f'{W}/maps/{NAME}_{kind}.npy', px.reshape(SZ, SZ, 4)[::-1]); log('baked', kind)
uvm = [[list(o.data.uv_layers.active.data[l].uv) for l in p.loop_indices] for o in LO for p in o.data.polygons]; np.save(f'{W}/maps/{NAME}_uv.npy', np.array([np.array(q + [q[-1]] * (6 - len(q)))[:6] for q in uvm if len(q) < 7]))
np.save(f'{W}/maps/{NAME}_ppm.npy', np.array([ppm]))
if GNOME: s_ = robe_cut.dyed(lr); np.save(f'{W}/maps/{NAME}_arm.npy', np.array([[[*lo.data.uv_layers.active.data[l].uv, s_[lo.data.loops[l].vertex_index]] for l in t.loops] for t in lo.data.loop_triangles], np.float32))      # how much each corner of the low robe is sleeve, for the paint: the bake finds the wrong layer where the sleeve lies on the trunk
at_ = lo.data.attributes.get('rest') or lo.data.attributes.new('rest', 'FLOAT_VECTOR', 'POINT'); at_.data.foreach_set('vector', lr.astype(np.float32).ravel())
for o in HI: bpy.data.objects.remove(o, do_unlink=True)
bpy.ops.wm.save_as_mainfile(filepath=f'{W}/{NAME}_parts.blend'); log('saved')
