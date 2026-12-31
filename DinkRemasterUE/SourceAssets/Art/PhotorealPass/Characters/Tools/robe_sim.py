"""A robe as real cloth (30 Dec 2026): a loose pattern is cut round the hero's body, simulated as wool under gravity and drawn in at the waist.

    blender -b -t 6 --python robe_sim.py -- <Name> [frames, 70] [keep]      -> <work>/<Name>_robe.blend, <Name>_drape.blend   (keep: the robe of the last run)
    blender -b -t 6 --python robe_build.py -- <Name> [map size, 2048]       game meshes, texture layout, bake maps -> <Name>_parts.blend, maps/
    python3 robe_paint.py <Name> <NPC/<Name>/Textures>                      colour, normal and packed map
    blender -b -t 4 --python robe_pack.py -- <Name> <NPC/<Name>/Work/<name>_packed.blend>      weights, linings, boots: the parts file of dink_06_assemble.py

<work> is Saved/RobeWork, or DINK_ROBE_WORK. run_townsfolk.sh runs all four in its pack stage for a figure with the row key `robe` (townsfolk.py).
Before this the robes were swept tubes with painted ribs. Robe: cloth simulation on the closed body; cape: cut a finger off the robe and let
down on it (body and robe as ONE closed volume: points slip through open cloth and are pushed out sideways); hood: modelled."""
import bpy, bmesh, sys, os, math, time
import numpy as np
from mathutils import Vector
from mathutils.bvhtree import BVHTree
C = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A = sys.argv[sys.argv.index('--') + 1:]; NAME = A[0]; FR = int(A[1]) if len(A) > 1 else 90; W = os.environ.get('DINK_ROBE_WORK') or os.path.join(C, '../../../../Saved/RobeWork'); os.makedirs(W, exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=f'{C}/Dink/Work/dink_bodyvol.blend'); D = bpy.data.objects; sc = bpy.context.scene
arm = next(o for o in D if o.type == 'ARMATURE'); B = arm.data.bones; bh = lambda n: np.array(B[n].head_local)
for o in list(D):
    if o.type == 'MESH' and o.name not in ('BodyVol', 'Skin'): bpy.data.objects.remove(o, do_unlink=True)
body, skin = D['BodyVol'], D['Skin']
for o in (body, skin): o.modifiers.clear()
t0 = time.time(); log = lambda *a: print('[ROBE]', round(time.time() - t0), *a, flush=True)
sst = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def obj(name, v, f):
    m = bpy.data.meshes.new(name); m.from_pydata([tuple(p) for p in v], [], f); m.update(); o = bpy.data.objects.new(name, m); sc.collection.objects.link(o); return o
def act(o):
    for x in bpy.context.selected_objects: x.select_set(False)
    o.hide_set(False); o.select_set(True); bpy.context.view_layer.objects.active = o
def apply(o):
    act(o)
    for m in list(o.modifiers): bpy.ops.object.modifier_apply(modifier=m.name)
def co_of(o): c = np.empty(len(o.data.vertices) * 3); o.data.vertices.foreach_get('co', c); return c.reshape(-1, 3)
def put(o, c): o.data.vertices.foreach_set('co', np.asarray(c, float).ravel()); o.data.update()
def loft(name, rings, cap=True):      # rings: list of (n, 3) arrays
    n = len(rings[0]); v = np.concatenate(rings); f = [(i * n + j, i * n + (j + 1) % n, (i + 1) * n + (j + 1) % n, (i + 1) * n + j) for i in range(len(rings) - 1) for j in range(n)]
    if cap: f += [tuple(range(n))[::-1], tuple((len(rings) - 1) * n + j for j in range(n))]
    return obj(name, v, f)
def ell(z, rx, fy, by, n=64, p=2.2):      # a ring: half width, front (y<0) and back extents; p rounds the corners
    a = np.arange(n) / n * 2 * np.pi; c, s = np.cos(a), np.sin(a); k = (np.abs(c) ** p + np.abs(s) ** p) ** (-1 / p); cy = (by + fy) / 2; ry = (by - fy) / 2
    return np.stack([rx * c * k, cy + ry * s * k, np.full(n, z)], 1)
def tube(name, P, R, n=40, ref=(0, 0, 1)):
    P = np.array(P, float); rings = []
    for i in range(len(P)):
        d = P[min(i + 1, len(P) - 1)] - P[max(i - 1, 0)]; d /= np.linalg.norm(d); u = np.cross(d, ref); u /= np.linalg.norm(u); w = np.cross(u, d); a = np.arange(n) / n * 2 * np.pi
        ru, rw, dn = R[i]; rings.append(P[i] + np.outer(np.cos(a), u) * ru + np.outer(np.sin(a), w) * rw - w * dn)
    return loft(name, rings)
def union(objs, vox, name):
    act(objs[0])
    for o in objs: o.select_set(True)
    bpy.ops.object.join(); o = objs[0]; o.name = name; bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free()
    m = o.modifiers.new('r', 'REMESH'); m.mode = 'VOXEL'; m.voxel_size = vox; m = o.modifiers.new('s', 'SMOOTH'); m.factor = .5; m.iterations = 10; apply(o); return o
def cut(o, drop):      # drop(centres) -> faces to take away
    bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table(); c = np.array([f.calc_center_median()[:] for f in bm.faces]); k = drop(c)
    bmesh.ops.delete(bm, geom=[bm.faces[i] for i in np.nonzero(k)[0]], context='FACES'); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    # keep the largest piece
    seen = set(); best = []
    for f0 in bm.faces:
        if f0 in seen: continue
        st = [f0]; seen.add(f0); c_ = []
        while st:
            f = st.pop(); c_.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g not in seen: seen.add(g); st.append(g)
        if len(c_) > len(best): best = c_
    b = set(best); bmesh.ops.delete(bm, geom=[f for f in bm.faces if f not in b], context='FACES'); bm.to_mesh(o.data); bm.free(); o.data.update()
def even_rim(o, it=30):      # the stair steps of the cut leave the open edges
    bm = bmesh.new(); bm.from_mesh(o.data); nb = {}
    for e in bm.edges:
        if len(e.link_faces) == 1: a, b = e.verts; nb.setdefault(a.index, []).append(b.index); nb.setdefault(b.index, []).append(a.index)
    bm.free(); c = co_of(o); ix = np.array([i for i, q in nb.items() if len(q) == 2]); q = np.array([nb[i] for i in ix])
    for _ in range(it): c[ix] = .5 * c[ix] + .25 * (c[q[:, 0]] + c[q[:, 1]])
    put(o, c); m = o.modifiers.new('s', 'LAPLACIANSMOOTH') if False else None; return ix
def tris(o, edge):      # even triangles of the wanted length: quads fold along their grid
    act(o); a = sum(p.area for p in o.data.polygons); n = int(a / edge ** 2); bpy.ops.object.quadriflow_remesh(target_faces=n, use_mesh_symmetry=False, use_preserve_boundary=True, smooth_normals=False, seed=1); log(o.name, 'area', round(a, 2), 'faces', len(o.data.polygons), 'of', n)
def drape(o, cols, frames, pin=None, goal=None, bend=.35, stiff=18., mass=.32, dist=.004, selfc=False, fric=12., damp=4., grav=1., shrink=0., key_end=.45, pressure=None, air=2.):
    """cloth on `cols`; pin: weights 0..1, goal: where the pinned points travel in the first `key_end` of the run"""
    sc.frame_start = 1; sc.frame_end = frames; sc.frame_set(1)
    for c in cols:
        c.modifiers.new('col', 'COLLISION'); c.collision.thickness_outer = .003; c.collision.thickness_inner = .02; c.collision.cloth_friction = fric; c.collision.damping = .6
    if goal is not None:
        o.shape_key_add(name='Basis'); k = o.shape_key_add(name='goal'); k.data.foreach_set('co', np.asarray(goal, float).ravel()); k.value = 0; k.keyframe_insert('value', frame=1); k.value = 1; k.keyframe_insert('value', frame=max(2, int(frames * key_end)))
    m = o.modifiers.new('cloth', 'CLOTH'); s = m.settings; s.quality = 8; s.mass = mass; s.tension_stiffness = stiff; s.compression_stiffness = stiff * .6; s.shear_stiffness = stiff * .3; s.bending_stiffness = bend; s.bending_model = 'ANGULAR'
    s.tension_damping = damp; s.compression_damping = damp; s.shear_damping = damp; s.bending_damping = .4; s.air_damping = air; s.effector_weights.gravity = grav; s.shrink_min = shrink
    if pin is not None:
        g = o.vertex_groups.get('pin') or o.vertex_groups.new(name='pin')
        for i in np.nonzero(pin > 0)[0]: g.add([int(i)], float(pin[i]), 'REPLACE')
        s.vertex_group_mass = 'pin'; s.pin_stiffness = 1.
    if pressure: s.use_pressure = True; s.uniform_pressure_force = pressure
    cs = m.collision_settings; cs.use_collision = True; cs.distance_min = dist; cs.collision_quality = 4; cs.use_self_collision = selfc; cs.self_distance_min = .004
    m.point_cache.frame_start = 1; m.point_cache.frame_end = frames
    for f in range(1, frames + 1):
        sc.frame_set(f)
        if f % 30 == 0: log(o.name, 'frame', f)
    ev = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); c = np.array([v.co[:] for v in ev.data.vertices]); o.modifiers.remove(m)
    if goal is not None: o.shape_key_clear()
    for x in cols: x.modifiers.remove(x.modifiers['col'])
    sc.frame_set(1); put(o, c); log(o.name, 'draped', np.round(c.min(0), 2), np.round(c.max(0), 2)); return c


# ---- the body the cloth lies on
m = body.modifiers.new('d', 'DECIMATE'); m.ratio = .16; apply(body); log('body', len(body.data.polygons))
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); from townsfolk import TOWNSFOLK
from robe_cut import TUNIC, HEM
GIRTH = TOWNSFOLK.get(NAME, {}).get('girth')
if GIRTH:      # a stout figure: the cloth is cut for and laid on the stout build (girthlib.py)
    from girthlib import carry, stout
    with bpy.data.libraries.load(f'{C}/Dink/Work/dink_base.blend') as (s_, d_): d_.objects = ['Skin', 'OldWardrobe']
    for o in d_.objects: sc.collection.objects.link(o)
    carry([body], d_.objects, arm, GIRTH)
    if len(skin.vertex_groups): put(skin, stout(skin, arm, co_of(skin), GIRTH))
    for o in d_.objects: bpy.data.objects.remove(o, do_unlink=True)
    c = co_of(body); g_ = GIRTH.get('belly')      # a paunch: (height, how high, how far forward)
    if g_: k = np.exp(-((c[:, 2] - g_[0]) / g_[1]) ** 2) * np.clip((-.02 - c[:, 1]) / .12, 0, 1) * np.clip(1 - (np.abs(c[:, 0]) / .26) ** 2, 0, 1); c[:, 1] -= g_[2] * k; put(body, c)
    log('stout body', np.round(c.min(0), 2), np.round(c.max(0), 2))
S, E, H = bh('upperarm_l'), bh('lowerarm_l'), bh('hand_l'); X = np.array([-1, 1, 1.])
rng = np.random.default_rng(231)


def robe():
    dF = (H - E) / np.linalg.norm(H - E); parts = []
    for sg in (np.ones(3), X):
        P = [S * [.35, 1, 1] + [0, 0, -.02], S + [0, 0, -.015], (S + E) / 2, E, (E + H) / 2, H - dF * .015, H + dF * .03]
        parts.append(tube('sl', [p * sg for p in P], [(.092, .092, .008), (.088, .092, .012), (.076, .080, .010), (.064, .068, .008), (.055, .058, .006), (.050, .053, .004), (.051, .054, .004)]))
    T = [ell(1.535, .09, -.055, .085), ell(1.505, .15, -.075, .125), ell(1.45, .205, -.13, .165), ell(1.36, .225, -.175, .18), ell(1.22, .222, -.195, .172), ell(1.10, .22, -.20, .155), ell(.98, .235, -.21, .165), ell(.80, .262, -.225, .185), ell(.55, .295, -.25, .225), ell(.30, .322, -.27, .265), ell(.08, .345, -.285, .30)]
    o = union([loft('torso', T)] + parts, .011, 'Robe'); Hx = lambda c: np.abs(c[:, 0])
    cut(o, lambda c: (c[:, 2] < .125) | ((c * [0, 0, 1]).sum(1) > 1.515) | (((np.stack([Hx(c), c[:, 1], c[:, 2]], 1) - H) @ dF > .012) & (Hx(c) > .36)))
    even_rim(o); tris(o, .0115); even_rim(o, 6); c = co_of(o)
    c += rng.normal(0, .0006, c.shape); put(o, c)
    # the rope draws the waist in: the points of the band travel to a ring close to the body, gathered in uneven folds, a little upwards so that the cloth above bags over it
    zb = 1.085; ax = np.abs(c[:, 0]); band = (np.abs(c[:, 2] - zb) < .010) & (ax < .3); top = c[:, 2] > 1.497; a = np.arctan2(c[:, 1] + .05, c[:, 0]); tgt = c.copy()
    rx, ry = .150, .125; q = 1.0 + .035 * np.sin(17 * a + 1.3 * np.sin(3 * a)) + .025 * np.sin(29 * a + 2 * np.sin(2 * a) + 1); tgt[band, 0] = (rx * np.cos(a) * q)[band]; tgt[band, 1] = (-.052 + ry * np.sin(a) * q)[band]; tgt[band, 2] += .022
    m_ = np.stack([ax, c[:, 1], c[:, 2]], 1); along = (m_ - H) @ dF; cuff = (ax > .36) & (along > -.012); up = cuff * sst(-.01, .05, ((m_ - H) - np.outer(along, dF)) @ np.array([.4, .3, .86]))      # the back of the cuff rests on the wrist
    at = o.data.attributes.new('rest', 'FLOAT_VECTOR', 'POINT'); at.data.foreach_set('vector', c.astype(np.float32).ravel())
    drape(o, [body], FR, pin=np.maximum((band | top).astype(float), .6 * up), goal=tgt); return o


def solid(objs, vox=.010, name='Solid'):
    """one closed volume of the body and the clothes already on it: open cloth is a poor thing to lie on (points slip through and are pushed out sideways)"""
    parts = []
    for o in objs:
        q = o.copy(); q.data = o.data.copy(); sc.collection.objects.link(q); q.modifiers.clear(); parts.append(q)
        if o.name != 'BodyVol': m = q.modifiers.new('s', 'SOLIDIFY'); m.thickness = .016; m.offset = 0; apply(q)
    s_ = union(parts, vox, name); m = s_.modifiers.new('s', 'SMOOTH'); m.factor = .5; m.iterations = 3; apply(s_); s_.hide_render = True; log('solid', len(s_.data.polygons)); return s_
def cape(under):
    """the shoulder cape: cut close over the shoulders, wide at the hem, let down on the robe; held at the neck and along the shoulder line so that it cannot slide"""
    n = 240; a = np.arange(n) / n * 2 * np.pi; rings = []; m = 40; bv = BVHTree.FromObject(under, bpy.context.evaluated_depsgraph_get()); by = BVHTree.FromObject(body, bpy.context.evaluated_depsgraph_get())
    for i in range(m):      # a ray from outside towards the spine finds the robe: the cape starts a finger off it
        t = i / (m - 1); ring = []
        for q in a:
            el = np.radians(78 - 92 * t ** .9 - 6 * t * (np.sin(q) < 0)); o_ = Vector((0, .025, 1.33)); d = Vector((np.cos(q) * np.cos(el), np.sin(q) * np.cos(el), np.sin(el))); r = 0
            for tr in (bv, by):
                h = tr.ray_cast(o_ + d * 1.2, -d); r = max(r, (h[0] - o_).length if h[0] is not None and h[3] < 1.19 else 0)
            ring.append(r)
        rings.append(ring)
    R = np.array(rings); lim = np.full((m, n), .36); R = np.minimum(R, lim)
    for _ in range(6): R = np.maximum(R, (np.roll(R, 3, 1) + np.roll(R, -3, 1)) / 2)      # no hollow: cloth spans it
    for _ in range(8): R = (R + np.roll(R, 1, 1) + np.roll(R, -1, 1)) / 3; R[1:-1] = (R[:-2] + R[1:-1] * 2 + R[2:]) / 4
    P = np.zeros((m, n, 3))
    for i in range(m):
        t = i / (m - 1); el = np.radians(78 - 92 * t ** .9 - 6 * t * (np.sin(a) < 0)); r = R[i] + .012 + .035 * t ** 1.5 * (1 + .35 * np.sin(7 * a + 1) + .25 * np.sin(12 * a))
        P[i] = np.stack([r * np.cos(a) * np.cos(el), .025 + r * np.sin(a) * np.cos(el), 1.33 + r * np.sin(el)], 1)
    keep = P[:, :, :2] - [0, .02]; k0 = int(np.argmax(np.hypot(keep[:, :, 0], keep[:, :, 1]).min(1) > .062)); P = P[k0:]; m = len(P)
    o = loft('Cape', list(P), cap=False); o['grid'] = [m, n]; c = co_of(o) + rng.normal(0, .0006, (m * n, 3)); put(o, c)
    pin = np.zeros(m * n); pin[:n * 3] = 1; side = (np.abs(np.cos(np.tile(a, m))) > .93) & (np.repeat(np.arange(m), n) < m * .45); pin[side] = np.maximum(pin[side], .15)
    s_ = solid([body, under]); drape(o, [s_], 80, pin=pin, bend=.5, mass=.34, dist=.005, fric=20.); bpy.data.objects.remove(s_, do_unlink=True); return o
def hood(unders):
    """the hood thrown back: modelled, not simulated: a soft doubled roll round the neck with slack folds, a bag that hangs in a point between the shoulder blades"""
    n = 220; m = 60; a = np.arange(n) / n * 2 * np.pi; back = .5 + .5 * np.sin(a); bk = back ** 1.8; pt = back ** 7; V = np.zeros((n, m, 3))      # a = 90 degrees is the back
    dg = bpy.context.evaluated_depsgraph_get(); T = [BVHTree.FromObject(u, dg) for u in unders]
    for j in range(m):
        q = 2 * np.pi * j / m; c, s_ = np.cos(q), np.sin(q)      # q = 0 outside, 90 top, 180 inside, 270 under
        hw = .019 + .040 * bk; hh = .023 + .034 * bk; low = max(0, -s_) ** .8 * (.55 + .45 * c); drop = low * (.055 * bk + .165 * pt)
        fold = 1 + (.10 * np.sin(5 * q + 3 * a + 1.5 * np.sin(2 * a)) + .07 * np.sin(8 * q - 5 * a + 1) * bk + .05 * np.sin(13 * a + 2 * q)) * (.45 + .55 * bk)
        r = .083 + hw + hw * c * fold + .012 * pt * low; z = 1.532 + .018 * bk - .036 * (1 - back) ** 2.2 + hh * s_ * fold - drop
        V[:, j] = np.stack([r * np.cos(a), .018 + r * np.sin(a) * .95, z], 1)
    # the under side lies on the cape
    for i in range(n):
        for j in range(m):
            p = Vector(V[i, j]); q = 2 * np.pi * j / m
            for t in T:
                h = t.ray_cast(Vector((p.x, p.y, 1.75)), Vector((0, 0, -1)))
                if h[0] is not None and p.z < h[0].z + .004:
                    g = t.find_nearest(p); nr = g[1] if g[1].z > -.2 else -g[1]; p = g[0] + nr * (.004 + .004 * (np.sin(q) > 0)); V[i, j] = p
    for _ in range(3): V = V * .5 + .125 * (np.roll(V, 1, 0) + np.roll(V, -1, 0) + np.roll(V, 1, 1) + np.roll(V, -1, 1))
    fr = (sst(.62, .30, back))[:, None, None]      # the narrow front, pressed on the cape, evened out
    for _ in range(14): V = V * (1 - fr) + fr * (V * .4 + .15 * (np.roll(V, 1, 0) + np.roll(V, -1, 0) + np.roll(V, 1, 1) + np.roll(V, -1, 1)))
    V[:, :, 2] += .007 * fr[:, :, 0]; V[:, :, 1] -= .006 * fr[:, :, 0]
    f = [(i * m + j, ((i + 1) % n) * m + j, ((i + 1) % n) * m + (j + 1) % m, i * m + (j + 1) % m) for i in range(n) for j in range(m)]
    o = obj('Hood', V.reshape(-1, 3), f); o['grid'] = [n, m]; bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free(); return o


def coat():
    """a belted coat to the middle of the thigh, open below the belt in front, a short vent behind; sleeves a little too long, pushed up at the wrist so that they crease"""
    dF = (H - E) / np.linalg.norm(H - E); parts = []
    for sg in (np.ones(3), X):
        P = [S * [.35, 1, 1] + [0, 0, -.02], S + [0, 0, -.012], (S + E) / 2, E, (E + H) / 2, H - dF * .015, H + dF * .035]
        parts.append(tube('sl', [p * sg for p in P], [(.092, .092, .008), (.086, .090, .010), (.070, .074, .007), (.060, .063, .005), (.051, .053, .003), (.044, .047, .002), (.045, .048, .002)]))
    T = [ell(1.535, .09, -.055, .085), ell(1.505, .15, -.075, .125), ell(1.45, .200, -.13, .160), ell(1.36, .216, -.172, .170), ell(1.22, .208, -.190, .155), ell(1.10, .198, -.185, .135), ell(1.02, .205, -.190, .135), ell(.92, .235, -.205, .160), ell(.80, .272, -.232, .200), ell(.66, .312, -.262, .238), ell(.58, .330, -.275, .255)]
    o = union([loft('torso', T)] + parts, .010, 'Robe'); Hx = lambda c: np.abs(c[:, 0])
    cut(o, lambda c: (c[:, 2] < .635) | (c[:, 2] > 1.515) | (((np.stack([Hx(c), c[:, 1], c[:, 2]], 1) - H) @ dF > .016) & (Hx(c) > .36)) | ((Hx(c - [.012, 0, 0]) < .006) & (c[:, 1] < -.05) & (c[:, 2] < .955)) | ((Hx(c) < .006) & (c[:, 1] > .05) & (c[:, 2] < .79)))
    even_rim(o); tris(o, .0105); even_rim(o, 6); c = co_of(o); c += rng.normal(0, .0006, c.shape); put(o, c)
    zb = 1.035; ax = np.abs(c[:, 0]); band = (np.abs(c[:, 2] - zb) < .012) & (ax < .3); top = c[:, 2] > 1.497; a = np.arctan2(c[:, 1] + .05, c[:, 0]); tgt = c.copy()
    rx, ry = .160, .131; q = 1.0 + .022 * np.sin(13 * a + 1.5 * np.sin(3 * a)) + .016 * np.sin(23 * a + 2 * np.sin(2 * a) + 1); tgt[band, 0] = (rx * np.cos(a) * q)[band]; tgt[band, 1] = (-.050 + ry * np.sin(a) * q)[band]; tgt[band, 2] += .018
    m_ = np.stack([ax, c[:, 1], c[:, 2]], 1); along = (m_ - H) @ dF; cuff = (ax > .36) & (along > -.006); tgt[cuff] -= (dF * [1, 1, 1])[None] * np.c_[np.sign(c[cuff, 0]), np.ones((cuff.sum(), 2))] * .034
    at = o.data.attributes.new('rest', 'FLOAT_VECTOR', 'POINT'); at.data.foreach_set('vector', c.astype(np.float32).ravel())
    drape(o, [body], FR, pin=np.maximum((band | top).astype(float), .75 * cuff), goal=tgt, bend=.55, mass=.36); return o
def shawl(under):
    """a heavy shawl of thick wool over the shoulders (the 1997 merchants): the cape's way of cutting it, shorter, its hem lower in front and behind, thick folds round the neck"""
    n = 240; a = np.arange(n) / n * 2 * np.pi; rings = []; m = 36; dg = bpy.context.evaluated_depsgraph_get(); trs = (BVHTree.FromObject(under, dg), BVHTree.FromObject(body, dg)); el0 = lambda t: np.radians(78 - (77 + 9 * np.abs(np.sin(a)) ** 2) * t ** .9)
    for i in range(m):
        el = el0(i / (m - 1)); ring = []
        for q, e in zip(a, el):
            o_ = Vector((0, .025, 1.33)); d = Vector((np.cos(q) * np.cos(e), np.sin(q) * np.cos(e), np.sin(e))); r = 0
            for tr in trs: h = tr.ray_cast(o_ + d * 1.2, -d); r = max(r, (h[0] - o_).length if h[0] is not None and h[3] < 1.19 else 0)
            ring.append(r)
        rings.append(ring)
    R = np.minimum(np.array(rings), .34)
    for _ in range(7): R = np.maximum(R, (np.roll(R, 3, 1) + np.roll(R, -3, 1)) / 2)
    for _ in range(8): R = (R + np.roll(R, 1, 1) + np.roll(R, -1, 1)) / 3; R[1:-1] = (R[:-2] + R[1:-1] * 2 + R[2:]) / 4
    P = np.zeros((m, n, 3))
    for i in range(m):
        t = i / (m - 1); el = el0(t); r = R[i] + .015 + .024 * t ** 1.4 * (1 + .8 * np.sin(5 * a + 1) + .5 * np.sin(9 * a + .7)); P[i] = np.stack([r * np.cos(a) * np.cos(el), .025 + r * np.sin(a) * np.cos(el), 1.33 + r * np.sin(el)], 1)
    keep = P[:, :, :2] - [0, .02]; k0 = int(np.argmax(np.hypot(keep[:, :, 0], keep[:, :, 1]).min(1) > .062)); P = P[k0:]; m = len(P)
    o = loft('Cape', list(P), cap=False); o['grid'] = [m, n]; c = co_of(o) + rng.normal(0, .0006, (m * n, 3)); put(o, c)
    pin = np.zeros(m * n); pin[:n * 3] = 1; side = (np.abs(np.cos(np.tile(a, m))) > .93) & (np.repeat(np.arange(m), n) < m * .45); pin[side] = np.maximum(pin[side], .15)
    s_ = solid([body, under]); drape(o, [s_], 80, pin=pin, bend=3.5, mass=.60, dist=.006, fric=6.); bpy.data.objects.remove(s_, do_unlink=True); V = co_of(o).reshape(m, n, 3)
    for _ in range(7): V[1:-1] = .5 * V[1:-1] + .125 * (V[:-2] + V[2:] + np.roll(V, 1, 1)[1:-1] + np.roll(V, -1, 1)[1:-1]); V[-1] = .5 * V[-1] + .25 * (np.roll(V[-1], 1, 0) + np.roll(V[-1], -1, 0))      # thick wool has no fine creases
    put(o, V); return o
def roll(unders):
    """the shawl's end wound round the neck: a thick loose roll whose folds run slanting round it, deeper on the breast, crossed there"""
    n = 220; m = 60; a = np.arange(n) / n * 2 * np.pi; back = .5 + .5 * np.sin(a); V = np.zeros((n, m, 3)); dg = bpy.context.evaluated_depsgraph_get(); T = [BVHTree.FromObject(u, dg) for u in unders]; fr = (1 - back) ** 2
    for j in range(m):
        q = 2 * np.pi * j / m; c, s_ = np.cos(q), np.sin(q); hw = .030 + .010 * back + .008 * fr + .004 * np.sin(3 * a + 1); hh = .036 + .017 * back + .012 * fr; ph = q + .55 * a
        cr = lambda x: 1 - np.abs(np.sin(x)) ** .7      # round folds with sharp valleys
        fold = 1 - .17 * cr(2.0 * ph + .5 * np.sin(2 * a)) - .09 * cr(3.5 * q - 1.0 * a + 1.2 * np.sin(a) + .7) + .03 * np.sin(9 * a + 3 * q)
        r = .072 + hw + hw * c * fold + .018 * fr * max(0, -s_); z = 1.522 + .010 * back - .052 * fr + hh * s_ * fold - max(0, -s_) * .030 * fr
        V[:, j] = np.stack([r * np.cos(a), .016 + r * np.sin(a) * (.95 + .10 * fr), z], 1)
    lift = np.full((n, m), -9.)      # it lies ON the shawl: every point at least a finger's breadth above it, evened out so that no edge gets ragged
    for i in range(n):
        for j in range(m):
            for t in T:
                h = t.ray_cast(Vector((V[i, j, 0], V[i, j, 1], 1.75)), Vector((0, 0, -1)))
                if h[0] is not None and h[0].z < 1.60: lift[i, j] = max(lift[i, j], h[0].z + .007)
    d = np.maximum(lift - V[:, :, 2], 0)
    for _ in range(12): d = np.maximum(d, .25 * (np.roll(d, 1, 0) + np.roll(d, -1, 0) + np.roll(d, 1, 1) + np.roll(d, -1, 1)))
    V[:, :, 2] += d
    for _ in range(3): V = V * .5 + .125 * (np.roll(V, 1, 0) + np.roll(V, -1, 0) + np.roll(V, 1, 1) + np.roll(V, -1, 1))
    f = [(i * m + j, ((i + 1) % n) * m + j, ((i + 1) % n) * m + (j + 1) % m, i * m + (j + 1) % m) for i in range(n) for j in range(m)]
    o = obj('Hood', V.reshape(-1, 3), f); o['grid'] = [n, m]; bm = bmesh.new(); bm.from_mesh(o.data); bmesh.ops.recalc_face_normals(bm, faces=bm.faces); bm.to_mesh(o.data); bm.free(); return o


def tunic():
    """the gnome's tunic: wide, to below the knee, belted under his paunch; ballooned sleeves gathered at the wrist"""
    dF = (H - E) / np.linalg.norm(H - E); parts = []
    for sg in (np.ones(3), X):
        P = [S * [.40, 1, 1] + [0, 0, -.03], S + [0, 0, -.015], (S + E) / 2, E, (E + H) / 2, H - dF * .035, H + dF * .035]
        parts.append(tube('sl', [p * sg for p in P], [(.118, .118, .006), (.120, .124, .010), (.121, .126, .016), (.124, .128, .018), (.122, .126, .016), (.094, .098, .006), (.066, .068, .002)]))
    o = union([loft('torso', [ell(*q) for q in TUNIC])] + parts, .0115, 'Robe'); Hx = lambda c: np.abs(c[:, 0])
    cut(o, lambda c: (c[:, 2] < HEM) | (c[:, 2] > 1.527) | (((np.stack([Hx(c), c[:, 1], c[:, 2]], 1) - H) @ dF > .016) & (Hx(c) > .38)))
    even_rim(o); tris(o, .0125); even_rim(o, 6); c = co_of(o); c += rng.normal(0, .0006, c.shape); put(o, c)
    zb = .985; ax = np.abs(c[:, 0]); band = (np.abs(c[:, 2] - zb) < .013) & (ax < .34); top = c[:, 2] > 1.508; a = np.arctan2(c[:, 1] + .075, c[:, 0]); tgt = c.copy()
    rx, ry = .222, .208; q = 1.0 + .022 * np.sin(15 * a + 1.5 * np.sin(3 * a)) + .018 * np.sin(26 * a + 2 * np.sin(2 * a) + 1); tgt[band, 0] = (rx * np.cos(a) * q)[band]; tgt[band, 1] = (-.075 + ry * np.sin(a) * q)[band]; tgt[band, 2] += .020
    m_ = np.stack([ax, c[:, 1], c[:, 2]], 1); along = (m_ - H) @ dF; cuff = (ax > .38) & (along > -.006); tgt[cuff] -= (dF * [1, 1, 1])[None] * np.c_[np.sign(c[cuff, 0]), np.ones((cuff.sum(), 2))] * .055
    at = o.data.attributes.new('rest', 'FLOAT_VECTOR', 'POINT'); at.data.foreach_set('vector', c.astype(np.float32).ravel())
    drape(o, [body], FR, pin=np.maximum((band | top).astype(float), .8 * cuff), goal=tgt, bend=.40, mass=.32); return o
DAGS = 20
def capelet(under):
    """a short shoulder cape with a dagged hem: twenty points"""
    n = 240; a = np.arange(n) / n * 2 * np.pi; m = 40; dg = bpy.context.evaluated_depsgraph_get(); trs = (BVHTree.FromObject(under, dg), BVHTree.FromObject(body, dg)); O = np.array([0, .035, 1.30]); rings = []
    tooth = 1 - np.abs(((a / (2 * np.pi) * DAGS) % 1) * 2 - 1); el0 = lambda t: np.radians(80 - (63 + 13 * tooth ** .8) * t ** .9)
    for i in range(m):
        el = el0(i / (m - 1)); ring = []
        for q, e in zip(a, el):
            o_ = Vector(O); d = Vector((np.cos(q) * np.cos(e), np.sin(q) * np.cos(e), np.sin(e))); r = 0
            for tr in trs: h = tr.ray_cast(o_ + d * 1.2, -d); r = max(r, (h[0] - o_).length if h[0] is not None and h[3] < 1.19 else 0)
            ring.append(r)
        rings.append(ring)
    R = np.minimum(np.array(rings), .40)
    for _ in range(7): R = np.maximum(R, (np.roll(R, 3, 1) + np.roll(R, -3, 1)) / 2)
    for _ in range(8): R = (R + np.roll(R, 1, 1) + np.roll(R, -1, 1)) / 3; R[1:-1] = (R[:-2] + R[1:-1] * 2 + R[2:]) / 4
    P = np.zeros((m, n, 3))
    for i in range(m): t = i / (m - 1); el = el0(t); r = R[i] + .014 + .020 * t ** 1.4 * (1 + .6 * np.sin(6 * a + 1) + .4 * np.sin(11 * a + .7)); P[i] = np.stack([r * np.cos(a) * np.cos(el), O[1] + r * np.sin(a) * np.cos(el), O[2] + r * np.sin(el)], 1)
    keep = P[:, :, :2] - [0, .025]; k0 = int(np.argmax(np.hypot(keep[:, :, 0], keep[:, :, 1]).min(1) > .072)); P = P[k0:]; m = len(P)
    rim = np.stack([.101 * np.cos(a), .002 + .106 * np.sin(a), 1.570 + .012 * np.sin(a)], 1)
    for i in range(9): w_ = 1 - sst(0, 1, i / 8.5); P[i] = P[i] * (1 - w_) + (rim * [1 + .05 * i, 1 + .05 * i, 1] + [0, .003 * i, -.0055 * i]) * w_      # an even neck edge, standing a little
    o = loft('Cape', list(P), cap=False); o['grid'] = [m, n]; c = co_of(o) + rng.normal(0, .0006, (m * n, 3)); put(o, c)
    pin = np.zeros(m * n); pin[:n * 3] = 1; side = (np.abs(np.cos(np.tile(a, m))) > .90) & (np.repeat(np.arange(m), n) < m * .5); pin[side] = np.maximum(pin[side], .15)
    s_ = solid([body, under]); drape(o, [s_], 70, pin=pin, bend=1.6, mass=.42, dist=.005, fric=16.); bpy.data.objects.remove(s_, do_unlink=True); V = co_of(o).reshape(m, n, 3)
    for _ in range(3): V[1:-1] = .5 * V[1:-1] + .125 * (V[:-2] + V[2:] + np.roll(V, 1, 1)[1:-1] + np.roll(V, -1, 1)[1:-1])
    put(o, V); return o
def hat(unders):
    """the pointed hat, modelled where it sits on the grown head (townsfolk.py `hat`): soft felt, a wide brim rolled up all round, a tall cone that has sunk into itself and bends over"""
    row = TOWNSFOLK[NAME]['hat']; c0 = np.array(row['to']); n = 160; a = np.arange(n) / n * 2 * np.pi; sq = 1 + .05 * np.cos(2 * a + np.pi)      # longer than wide, as a head is
    R0, TOP = row.get('r', .178), row.get('top', .74); wv = .5 * np.sin(2 * a + .6) + .35 * np.sin(3 * a + 2.1) + .25 * np.sin(5 * a)
    pr = []      # (radius, height, waviness): from under the brim outwards, up, over the rolled edge and down behind it to the foot of the cone
    for r, z, w in ((.985, .012, 0), (1.03, -.004, .1), (1.12, -.012, .3), (1.22, -.004, .6), (1.30, .022, .9), (1.355, .060, 1), (1.385, .098, 1), (1.395, .124, 1), (1.375, .139, 1), (1.345, .134, 1), (1.325, .112, 1), (1.285, .070, .9), (1.21, .034, .5), (1.12, .024, .2), (1.045, .030, .1)): pr.append((r * R0, z, w))
    pr = np.array(pr); k = np.linspace(0, len(pr) - 1, 37); br = np.stack([np.interp(k, np.arange(len(pr)), pr[:, i]) for i in range(3)], 1)
    for _ in range(2): br[1:-1] = (br[:-2] + 2 * br[1:-1] + br[2:]) / 4
    V = []
    for r, z, w in br: rr = r * (1 + .045 * w * wv); V.append(np.stack([rr * np.cos(a) * (2 - sq) , rr * np.sin(a) * sq, z + .020 * w * np.roll(wv, 23)], 1))
    ts = np.linspace(0, 1, 74)[1:]; ax = np.array([.0, .0, .030]); lean = np.zeros(3); prev = 0; pos = np.array([0, 0, .030])
    for t in ts:      # the axis leans back and to his left, more towards the point
        ds = (t - prev) * TOP; prev = t; b = .10 + .16 * sst(.25, .6, t) + .95 * sst(.70, 1.0, t); az = 1.15 + .5 * sst(.4, .9, t); d = np.array([math.sin(b) * math.cos(az), math.sin(b) * math.sin(az), math.cos(b)]); pos = pos + d * ds
        u = np.array([1., 0, 0]) - d * d[0]; u /= np.linalg.norm(u); v = np.cross(d, u); r = R0 * ((1 - t) ** .92 * 1.0 + .010 * (1 - t)) + .006 * (1 - t) ** .3
        env = sst(.0, .10, t) * (1 - .55 * t); slack = .062 * np.sin(2 * np.pi * (t * 4.3 + .10 * np.sin(a + 1) + .07 * np.sin(2 * a + 4 * t))) * (.55 + .45 * np.sin(a * 1 - 2.2 + 3 * t)) + .032 * np.sin(2 * np.pi * (t * 9.1 + .22 * np.sin(a - .8) + .1 * np.sin(3 * a))) + .030 * np.sin(4 * a + 5 * t) + .020 * np.sin(7 * a - 9 * t)
        q = r * (1 + env * slack); w_ = 1 - sst(.0, .5, t); V.append(pos + np.outer(q * np.cos(a) * (1 + (1 - sq) * w_), u) + np.outer(q * np.sin(a) * (1 + (sq - 1) * w_), v) + [0, 0, 1] * (.010 * env * np.sin(3 * a + 11 * t))[:, None])
    V[-1] = V[-1] * .0 + pos + (V[-1] - V[-1].mean(0)) * .6; V = np.array(V); tl = math.radians(row.get('tilt', 0)); Rx = np.array([[1, 0, 0], [0, math.cos(tl), -math.sin(tl)], [0, math.sin(tl), math.cos(tl)]]); V = V @ Rx.T + c0; m = len(V); V = V.transpose(1, 0, 2)
    f = [(i * m + j, ((i + 1) % n) * m + j, ((i + 1) % n) * m + j + 1, i * m + j + 1) for i in range(n) for j in range(m - 1)]; o = obj('Hood', V.reshape(-1, 3), f); o['grid'] = [n, m]; o['brim'] = len(br); return o


CUT = {'OldMan': (robe, cape, hood), 'Merchant': (coat, shawl, roll), 'Gnome': (tunic, capelet, hat)}[NAME]      # what each figure wears
if 'keep' in A:      # the robe of the last run
    bpy.ops.wm.open_mainfile(filepath=f'{W}/{NAME}_robe.blend'); D = bpy.data.objects; sc = bpy.context.scene; body = D['BodyVol']; r = D['Robe']; skin = D['Skin']
else: r = CUT[0](); bpy.ops.wm.save_as_mainfile(filepath=f'{W}/{NAME}_robe.blend')
c = CUT[1](r); h = CUT[2]([r, c]); bpy.ops.wm.save_as_mainfile(filepath=f'{W}/{NAME}_drape.blend'); log('saved')
