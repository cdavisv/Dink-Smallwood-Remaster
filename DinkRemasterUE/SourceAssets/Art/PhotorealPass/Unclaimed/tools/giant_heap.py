"""The dead stone giant (sprite 825): a heap of its own stones.

heap(src, arm) cuts the giant at the joints while it still stands in its rest pose, so no stone carries the stretched skin of a bent
joint, closes every break with a rough fracture face, sets the ten blocks where the last frame of the death clip leaves their bones and
lets them fall and settle as rigid bodies. Used by clips_monsters.py giant export.
"""
import math, random
import bpy, bmesh, numpy as np
from mathutils import Matrix, Vector, noise
from mathutils.bvhtree import BVHTree
from mathutils.geometry import delaunay_2d_cdt

PIECES = (('spine_01', ('pelvis', 'spine_01', 'spine_02')), ('head', ('neck_01', 'head')),
          ('upperarm_l', ('upperarm_l',)), ('lowerarm_l', ('lowerarm_l', 'hand_l')), ('upperarm_r', ('upperarm_r',)), ('lowerarm_r', ('lowerarm_r', 'hand_r')),
          ('thigh_l', ('thigh_l',)), ('calf_l', ('calf_l', 'foot_l')), ('thigh_r', ('thigh_r',)), ('calf_r', ('calf_r', 'foot_r')))
CAP_STEP = .045            # metres between the points of a fracture face
SETTLE = 220               # frames of falling
UPPER = (1, 3, 5, 7, 9)     # the stones that come down on top: head, forearms, shins
PULL = 2600                # force towards the trunk while they fall


def _fields(me, names):
    """(vertices, pieces): how much more a vertex belongs to a piece than to any other; its zero line is the break."""
    n = len(me.vertices); w = np.zeros((n, len(PIECES))); of = {b: k for k, (_, bs) in enumerate(PIECES) for b in bs}
    for v in me.vertices:
        for g in v.groups:
            k = of.get(names.get(g.group, ''))
            if k is not None: w[v.index, k] += g.weight
    e = np.array([x.vertices[:] for x in me.edges])
    # vertices along a texture seam share a place: smooth over places, so both sides of a seam break alike
    co = np.array([v.co[:] for v in me.vertices]); _, place = np.unique(np.round(co, 5), axis=0, return_inverse=True); place = place.ravel()
    m = place.max() + 1; cnt = np.bincount(place, minlength=m)
    p = np.stack([np.bincount(place, w[:, k], m) / cnt for k in range(w.shape[1])], 1); pe = place[e]
    for _ in range(14):
        s = np.zeros_like(p); c = np.zeros(m)
        for a, b in ((0, 1), (1, 0)): np.add.at(s, pe[:, a], p[pe[:, b]]); np.add.at(c, pe[:, a], 1)
        p = .5 * p + .5 * s / np.maximum(c, 1)[:, None]
    w = p[place]; out = np.empty_like(w)
    for k in range(w.shape[1]): out[:, k] = w[:, k] - np.delete(w, k, 1).max(1)
    return out, place


def _clip(tris, co, field, place):
    """The part of the surface where field > 0, as corners (place key, position, loop index weights), and the break segments."""
    faces, segs = [], []
    for t in tris:
        vs = t.vertices; ls = t.loops; f = [field[v] for v in vs]
        if max(f) <= 0: continue
        poly, cutp = [], []
        for i in range(3):
            j = (i + 1) % 3
            if f[i] > 0: poly.append((('v', int(place[vs[i]])), co[vs[i]], ((ls[i], 1.0),)))
            if (f[i] > 0) != (f[j] > 0):
                a, b = (i, j) if place[vs[i]] < place[vs[j]] else (j, i); s = min(.999, max(.001, f[a] / (f[a] - f[b])))
                q = (('e', int(place[vs[a]]), int(place[vs[b]])), co[vs[a]] * (1 - s) + co[vs[b]] * s, ((ls[a], 1 - s), (ls[b], s))); poly.append(q); cutp.append(q)
        for i in range(1, len(poly) - 1): faces.append((poly[0], poly[i], poly[i + 1]))
        if len(cutp) == 2: segs.append((cutp[0], cutp[1]))
    return faces, segs


def _largest(faces):
    par = {}
    def root(a):
        while par[a] != a: par[a] = par[par[a]]; a = par[a]
        return a
    for f in faces:
        for c in f: par.setdefault(c[0], c[0])
        a = root(f[0][0])
        for c in f[1:]: par[root(c[0])] = a
    cnt = {}
    for f in faces: r = root(f[0][0]); cnt[r] = cnt.get(r, 0) + 1
    best = max(cnt, key=cnt.get); return [f for f in faces if root(f[0][0]) == best]


def _loops(segs, used):
    pos, nb = {}, {}
    for a, b in segs:
        if a[0] not in used or b[0] not in used or a[0] == b[0]: continue
        pos[a[0]] = a[1]; pos[b[0]] = b[1]; nb.setdefault(a[0], set()).add(b[0]); nb.setdefault(b[0], set()).add(a[0])
    out = []; left = set(nb)
    while left:
        s = left.pop(); loop = [s]; prev, cur = None, s
        while True:
            nx = [q for q in nb[cur] if q != prev and (q in left or (q == s and len(loop) > 2))]
            if not nx or nx[0] == s: break
            prev, cur = cur, nx[0]; left.discard(cur); loop.append(cur)
        if len(loop) >= 5: out.append(np.array([pos[q] for q in loop]))
    return out


def _cap(loop, centre, seed):
    """A fracture face over a closed rim: follows the rim, stands out or falls in a little in broken facets."""
    c = loop.mean(0); u, s, vt = np.linalg.svd(loop - c, full_matrices=False); nrm = vt[2]
    if np.dot(nrm, c - centre) < 0: nrm = -nrm
    ax = vt[0]; ay = np.cross(nrm, ax); P = np.stack([(loop - c) @ ax, (loop - c) @ ay], 1); h = (loop - c) @ nrm
    if np.sum(P[:, 0] * np.roll(P[:, 1], -1) - np.roll(P[:, 0], -1) * P[:, 1]) < 0: P = P[::-1]; h = h[::-1]
    rad = float(np.sqrt((P ** 2).sum(1)).mean()); g = []; rnd = random.Random(seed); lo, hi = P.min(0), P.max(0)
    a, b = P, np.roll(P, -1, 0)
    for x in np.arange(lo[0], hi[0], CAP_STEP):
        for y in np.arange(lo[1], hi[1], CAP_STEP):
            q = np.array((x + rnd.uniform(-.3, .3) * CAP_STEP, y + rnd.uniform(-.3, .3) * CAP_STEP)); d = b - a
            t = np.clip(((q - a) * d).sum(1) / np.maximum((d * d).sum(1), 1e-12), 0, 1); dist = np.sqrt((((a + d * t[:, None]) - q) ** 2).sum(1)).min()
            cross = ((a[:, 1] > q[1]) != (b[:, 1] > q[1])) & (q[0] < (b[:, 0] - a[:, 0]) * (q[1] - a[:, 1]) / np.where(np.abs(b[:, 1] - a[:, 1]) < 1e-12, 1e-12, b[:, 1] - a[:, 1]) + a[:, 0])
            if cross.sum() % 2 and dist > CAP_STEP * .45: g.append((q[0], q[1], dist))
    pts = [Vector(p) for p in P] + [Vector(q[:2]) for q in g]; n = len(P)
    v2, _, f2, orig, _, _ = delaunay_2d_cdt(pts, [(i, (i + 1) % n) for i in range(n)], [], 1, 1e-6)
    out = []; off = Vector((seed * 3.1, seed * 1.7, seed * .9)); planes = [(Vector((rnd.gauss(0, 1), rnd.gauss(0, 1))).normalized() * rnd.uniform(.15, .5), rnd.uniform(-.1, .1)) for _ in range(5)]
    for i, p in enumerate(v2):
        o = [k for k in orig[i] if k < n]
        if o: z = h[o[0]]
        else:
            q = np.array(p[:]); w = 1 / (((P - q) ** 2).sum(1) + 1e-6); z = float((w * h).sum() / w.sum()); k = [k for k in orig[i] if k >= n]; d = g[k[0] - n][2] if k else CAP_STEP
            e = min(1.0, d / (rad * .45)); f = max(pl[0].dot(p) + pl[1] * rad for pl in planes)                 # a few tilted breaks meeting in ridges
            z += e * (.3 * rad - .5 * f + .05 * noise.noise(Vector((p.x * 5, p.y * 5, 0)) + off) + .022 * noise.noise(Vector((p.x * 15, p.y * 15, 3)) + off))
        out.append((c + ax * p.x + ay * p.y + nrm * z, (p.x, p.y)))
    return out, [tuple(f) for f in f2], rad


def _saddle(loop, centre, seed):
    """The break across both shoulders and the neck is one bent rim: no plane sees all of it. A skin stretched over it, then broken up."""
    n = len(loop); c = loop.mean(0); rad = float(np.linalg.norm(loop - c, axis=1).mean()); rings = max(6, int(rad / CAP_STEP)); off = Vector((seed * 3.1, seed * 1.7, seed * .9))
    R = np.array([c + (loop - c) * (1 - r / rings) for r in range(rings)]); mid = c.copy()
    for _ in range(600):
        out = np.concatenate([R[2:], np.broadcast_to(mid, (1, n, 3))]); R[1:] = .5 * R[1:] + .125 * (R[:-1] + out + np.roll(R[1:], 1, 1) + np.roll(R[1:], -1, 1)); mid = R[-1].mean(0)
    V = [q for ring in R for q in ring] + [mid]; F = []
    for r in range(rings - 1):
        for i in range(n):
            j = (i + 1) % n; a, b, d, e = r * n + i, r * n + j, (r + 1) * n + i, (r + 1) * n + j; F += [(a, b, e), (a, e, d)]
    F += [((rings - 1) * n + i, (rings - 1) * n + (i + 1) % n, rings * n) for i in range(n)]
    V = np.array(V); fa = np.array(F); fn = np.cross(V[fa[:, 1]] - V[fa[:, 0]], V[fa[:, 2]] - V[fa[:, 0]]); vol = (fn * (V[fa].mean(1) - centre)).sum()
    if vol < 0: F = [f[::-1] for f in F]; fn = -fn; fa = np.array(F)
    vn = np.zeros_like(V)
    for i in range(3): np.add.at(vn, fa[:, i], fn)
    vn /= np.maximum(np.linalg.norm(vn, axis=1), 1e-9)[:, None]; out = []
    for i, v in enumerate(V):
        e = min(1.0, (i // n) / rings / .35); q = Vector(v); f = .11 * noise.voronoi(q * 3.2 + off)[0][0] * 2 + .07 + .045 * noise.noise(q * 6 + off) + .02 * noise.noise(q * 16 + off)
        out.append(v + vn[i] * f * e)
    return out, F, rad


def _stone_patch(me, uvs):
    """Where in the texture the break faces take their stone: the middle of the roomiest stretch of the trunk's map, and its scale."""
    G = 256; grid = np.zeros((G, G), bool); tri = np.array([[uvs[l] for l in t.loops] for t in me.loop_triangles]); co = np.array([v.co[:] for v in me.vertices])
    for t in tri:
        lo = np.floor(t.min(0) * G).astype(int); hi = np.ceil(t.max(0) * G).astype(int); grid[max(0, lo[1]):hi[1] + 1, max(0, lo[0]):hi[0] + 1] = True
    d = np.where(grid, 1e9, 0.0)
    for _ in range(90):
        q = np.pad(d, 1); d = np.minimum(d, np.minimum(np.minimum(q[:-2, 1:-1], q[2:, 1:-1]), np.minimum(q[1:-1, :-2], q[1:-1, 2:])) + 1)
    y, x = np.unravel_index(np.argmax(d), d.shape); e, g = tri[:, 1] - tri[:, 0], tri[:, 2] - tri[:, 0]; a = np.abs(e[:, 0] * g[:, 1] - e[:, 1] * g[:, 0]).sum()
    vt = np.array([t.vertices[:] for t in me.loop_triangles]); b = np.linalg.norm(np.cross(co[vt[:, 1]] - co[vt[:, 0]], co[vt[:, 2]] - co[vt[:, 0]]), axis=1).sum()
    return np.array(((x + .5) / G, (y + .5) / G)), float(d[y, x]) / G * .8, math.sqrt(a / b)


def heap(src, arm, seed=825):
    me = src.data; me.calc_loop_triangles(); names = {g.index: g.name for g in src.vertex_groups}; co = np.array([v.co[:] for v in me.vertices]); uvl = me.uv_layers.active.data
    uvs = np.array([l.uv[:] for l in uvl]); field, place = _fields(me, names); tris = list(me.loop_triangles); mid, room, dens = _stone_patch(me, uvs); rnd = random.Random(seed)
    M = src.matrix_world; blocks = []; col = bpy.context.scene.collection
    for k, (bone, _) in enumerate(PIECES):
        faces, segs = _clip(tris, co, field[:, k], place); faces = _largest(faces); used = {c[0] for f in faces for c in f}; loops = _loops(segs, used)
        verts, index, fs, fuv, flat = [], {}, [], [], []
        for f in faces:
            ids = []
            for c in f:
                if c[0] not in index: index[c[0]] = len(verts); verts.append(c[1])
                ids.append(index[c[0]])
            if len(set(ids)) < 3: continue
            fs.append(ids); fuv.append([sum(uvs[l] * w for l, w in c[2]) for c in f]); flat.append(False)
        centre = np.mean(verts, 0)
        for j, lp in enumerate(loops):
            base = len(verts); sv = np.linalg.svd(lp - lp.mean(0), compute_uv=False); t = rnd.uniform(0, math.tau); R = np.array(((math.cos(t), -math.sin(t)), (math.sin(t), math.cos(t))))
            if sv[2] > .22 * sv[1]:
                vs, cf, rad = _saddle(lp, centre, k * 7 + j); mv = np.mean(vs, 0); sc = min(dens, room / max(np.linalg.norm(v - mv) for v in vs)); verts += list(vs)
                for f in cf:
                    q = np.array([vs[i] for i in f]) - mv; nn = np.abs(np.cross(q[1] - q[0], q[2] - q[0])); ax = [i for i in range(3) if i != int(np.argmax(nn))]
                    fs.append([base + i for i in f]); fuv.append([mid + R @ w[ax] * sc for w in q]); flat.append(True)
                continue
            pts, cf, rad = _cap(lp, centre, k * 7 + j); verts += [p for p, _ in pts]; sc = min(dens, room / max(.01, max(math.hypot(*q) for _, q in pts)))
            for f in cf:
                fs.append([base + i for i in f]); fuv.append([mid + R @ np.array(pts[i][1]) * sc for i in f]); flat.append(True)
        print('[HEAP] %-11s %5d faces, %d breaks %s' % (bone, len(fs), len(loops), [round(float(np.linalg.norm(l - l.mean(0), axis=1).mean()), 2) for l in loops]))
        bm = bpy.data.meshes.new('heap_%s' % bone); c0 = np.mean(verts, 0); bm.from_pydata([tuple(v - c0) for v in verts], [], fs); ul = bm.uv_layers.new(name=me.uv_layers.active.name)
        for p, uv, fl in zip(bm.polygons, fuv, flat):
            p.use_smooth = not fl
            for l, q in zip(p.loop_indices, uv): ul.data[l].uv = q
        for m in me.materials: bm.materials.append(m)
        ob = bpy.data.objects.new(bm.name, bm); col.objects.link(ob); pb = arm.pose.bones[bone]
        pose = arm.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted() @ arm.matrix_world.inverted() @ M @ Matrix.Translation(Vector(c0))
        loc, rot, scl = pose.decompose(); blocks.append([ob, loc, rot, scl])
    # settle: from the clip's last frame, a hand's breadth apart so no two stones start inside each other
    trunk = blocks[0][1].copy(); sc = bpy.context.scene
    if sc.rigidbody_world: bpy.ops.rigidbody.world_remove()
    bpy.ops.rigidbody.world_add(); sc.rigidbody_world.substeps_per_frame = 20; sc.rigidbody_world.solver_iterations = 40; sc.rigidbody_world.point_cache.frame_start = 1; sc.rigidbody_world.point_cache.frame_end = SETTLE; sc.frame_set(1)
    bpy.ops.mesh.primitive_cube_add(size=1); floor = bpy.context.active_object; floor.scale = (30, 30, 1); floor.location.z = -.5; bpy.ops.rigidbody.object_add(type='PASSIVE'); floor.rigid_body.friction = .9; floor.rigid_body.collision_shape = 'BOX'
    # every stone starts beside the trunk on its own side, clear of the others, and is drawn in while it falls
    placed = []
    def hull(ob):
        h = bmesh.new(); h.from_mesh(ob.data); h.transform(ob.matrix_world); r = bmesh.ops.convex_hull(h, input=h.verts); keep = {g for g in r['geom'] if isinstance(g, bmesh.types.BMFace)}
        bmesh.ops.delete(h, geom=[f for f in h.faces if f not in keep], context='FACES'); t = BVHTree.FromBMesh(h); vs = np.array([v.co[:] for v in h.verts]); h.free(); return t, vs.min(0), vs.max(0)
    for k, (ob, loc, rot, scl) in enumerate(blocks):
        ob.animation_data_clear(); ob.rotation_mode = 'QUATERNION'; ob.scale = scl; ob.rotation_quaternion = rot; d = Vector((loc.x - trunk.x, loc.y - trunk.y, 0))
        d = d.normalized() if d.length > .05 else Vector((1, 0, 0)); upper = k in UPPER; near = .62 if upper else .8
        if k: ob.rotation_quaternion = Matrix.Rotation(math.radians(rnd.uniform(35, 80) * rnd.choice((-1, 1))), 3, 'Z').to_quaternion() @ rot      # turned as it broke off
        for step in range(80):
            o = .05 * step; ob.location = (trunk.x + d.x * (near + o), trunk.y + d.y * (near + o), 0) if k and not upper else (trunk.x + d.x * near, trunk.y + d.y * near, 0) if k else loc; bpy.context.view_layer.update(); low = min((ob.matrix_world @ v.co).z for v in ob.data.vertices); ob.location.z += (.6 + o if upper else .02) - low; bpy.context.view_layer.update()
            t, lo, hi = hull(ob)
            if not any(t.overlap(q[0]) or (np.all(lo > q[1]) and np.all(hi < q[2])) or (np.all(lo < q[1]) and np.all(hi > q[2])) for q in placed): break
        if k: ob.location.z += .10
        placed.append((t, lo, hi))
        for o in bpy.context.view_layer.objects: o.select_set(False)
        ob.select_set(True); bpy.context.view_layer.objects.active = ob; bpy.ops.rigidbody.object_add(type='ACTIVE'); r = ob.rigid_body
        r.collision_shape = 'CONVEX_HULL'; r.use_margin = True; r.collision_margin = .004; r.friction = .6; r.restitution = 0; r.linear_damping = .5; r.angular_damping = .6; r.mass = 300 if k else 1500
    bpy.ops.object.effector_add(type='FORCE', location=(trunk.x, trunk.y, .5)); pull = bpy.context.active_object; pull.field.strength = -PULL; pull.field.falloff_power = 0
    for f, q in ((1, -PULL), (SETTLE // 2, -PULL), (SETTLE // 2 + 20, 0)): pull.field.strength = q; pull.field.keyframe_insert('strength', frame=f)
    for f in range(1, SETTLE + 1): sc.frame_set(f)
    dg = bpy.context.evaluated_depsgraph_get(); inv = M.inverted(); parts = []
    for ob, *_ in blocks:
        m = ob.evaluated_get(dg).matrix_world.copy(); parts.append((ob, m)); zs = [(m @ v.co).z for v in ob.data.vertices]; print('[HEAP] %-16s rests %.3f .. %.2f at %.2f %.2f' % (ob.name, min(zs), max(zs), m.translation.x, m.translation.y))
    bpy.ops.rigidbody.world_remove(); bpy.data.objects.remove(floor); bpy.data.objects.remove(pull)
    V, F, UV, S = [], [], [], []
    for ob, m in parts:
        b = len(V); V += [tuple(inv @ m @ v.co) for v in ob.data.vertices]; ul = ob.data.uv_layers[0].data
        for p in ob.data.polygons: F.append([b + i for i in p.vertices]); UV.append([tuple(ul[l].uv) for l in p.loop_indices]); S.append(p.use_smooth)
        bpy.data.objects.remove(ob)
    out = bpy.data.meshes.new('giant_heap'); out.from_pydata(V, [], F); ul = out.uv_layers.new(name=me.uv_layers.active.name)
    for p, uv, s in zip(out.polygons, UV, S):
        p.use_smooth = s
        for l, q in zip(p.loop_indices, uv): ul.data[l].uv = q
    for m in me.materials: out.materials.append(m)
    zs = [(M @ v.co).z for v in out.vertices]; dz = min(zs)
    if abs(dz) < .2:
        for v in out.vertices: v.co = inv @ (M @ v.co - Vector((0, 0, dz - .004)))
    out.validate(); out.update(); return out
