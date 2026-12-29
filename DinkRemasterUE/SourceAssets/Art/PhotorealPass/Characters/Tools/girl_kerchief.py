"""The girl's kerchief (23 Dec 2026; 1997 pictures 331-339: her head is one olive mass, read as a cloth over the hair).

    python3 -I girl_kerchief.py tex                                                            the cloth patch in her gear set
    blender -b -t 4 <Characters>/NPC/Girl/SK_Girl_Photoreal.blend --python-exit-code 1 --python girl_kerchief.py
    (run_girl.sh: after `girl_build.py gear` and after girl_props.py)

An olive linen square folded to a triangle: over the crown from behind the fringe, above the ears, tied at the nape over
the long hair, which hangs out below the knot; two short ends. It is built on each level from that level's own head:
rays from outside find the outermost of skull and hair, the cloth lies 4 mm off that, drawn into folds towards the knot.
Faces of the Gear slot on the head bone (no sixth slot); its texels are a free rectangle of the left half of
T_Girl_PR_Gear_* (PATCH, painted by `tex`). Hair cards wholly under the cloth are removed, which pays for its triangles
(her budget on LOD0: girl_props.py slim_dress)."""
import sys, math, os
from pathlib import Path
import numpy as np

CHARS = Path(__file__).resolve().parent.parent; HERE = CHARS / 'NPC/Girl'
PATCH = (0.205, 0.785, 0.475, 0.975)      # u0, v0, u1, v1 (v up) of the cloth in the gear set; girl_props.py squeezes the Mother's gear into u < 0.5 and leaves this free
OLIVE = (0.46, 0.44, 0.17)                # sRGB 0..1: the dull yellow-green of the 1997 head
GRID = [(44, 12), (32, 9), (22, 7), (16, 5)]      # (round the head, crown to edge) per level
try:
    import bpy
except ImportError:
    bpy = None

if bpy is None:
    from PIL import Image
    S = 2048; u0, v0, u1, v1 = PATCH; x0, x1 = int(u0 * S) - 6, int(u1 * S) + 6; y0, y1 = int((1 - v1) * S) - 6, int((1 - v0) * S) + 6
    h, w = y1 - y0, x1 - x0; rng = np.random.default_rng(331)
    yy, xx = np.mgrid[0:h, 0:w].astype(np.float32)
    # plain weave, 3.2 px a thread: warp and weft cross, each thread of its own thickness and tone (hand-spun linen)
    pitch = 3.2
    warp_t = rng.normal(1, .16, w // 3 + 2)[(xx / pitch).astype(int)]; weft_t = rng.normal(1, .16, h // 3 + 2)[(yy / pitch).astype(int)]
    wx = np.cos(xx / pitch * 2 * np.pi) * .5 + .5; wy = np.cos(yy / pitch * 2 * np.pi) * .5 + .5
    over = ((xx / pitch).astype(int) + (yy / pitch).astype(int)) % 2
    height = np.where(over == 1, wx * warp_t, wy * weft_t) * .8 + .2 * np.minimum(wx, wy)
    slub = np.clip(rng.normal(0, 1, (h, 1)) * .5, -1, 1) * .05 + np.clip(rng.normal(0, 1, (1, w)) * .5, -1, 1) * .05
    low = rng.normal(0, 1, (h // 32 + 2, w // 32 + 2)).astype(np.float32)
    low = np.asarray(Image.fromarray(low).resize((w, h), Image.BICUBIC)) * .045      # wear and uneven dye
    tone = np.where(over == 1, warp_t, weft_t)
    val = (.80 + .26 * height) * (1 + slub + low) * (.94 + .06 * tone)
    lin = lambda c: np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4)
    srgb = lambda c: np.where(c <= .0031308, c * 12.92, 1.055 * np.power(np.clip(c, 0, None), 1 / 2.4) - .055)
    col = lin(np.array(OLIVE, np.float32))[None, None, :] * val[..., None]
    col[..., 0] *= 1 + low * .6; col[..., 2] *= 1 - low * .8
    bc = (np.clip(srgb(col), 0, 1) * 255 + .5).astype(np.uint8)
    gx = np.gradient(height, axis=1); gy = np.gradient(height, axis=0); k = 1.6
    nrm = np.dstack([-gx * k, gy * k, np.ones_like(gx)]); nrm /= np.linalg.norm(nrm, axis=2, keepdims=True)
    nm = ((nrm * .5 + .5) * 255 + .5).astype(np.uint8)
    orm = np.dstack([np.clip(.72 + .28 * height, 0, 1), np.clip(.86 + .08 * (1 - height) + rng.normal(0, .015, (h, w)), 0, 1), np.zeros((h, w))])
    orm = (orm * 255 + .5).astype(np.uint8)
    for role, patch in (('BC', bc), ('N', nm), ('ORM', orm)):
        p = HERE / f'Textures/T_Girl_PR_Gear_{role}.png'; im = Image.open(p).convert('RGB'); assert im.size == (S, S), im.size
        im.paste(Image.fromarray(patch), (x0, y0)); im.save(p, optimize=True)
    print('girl kerchief cloth painted', (x0, y0, x1, y1)); sys.exit(0)

import bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree

arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
lods = sorted((o for o in bpy.data.objects if o.type == 'MESH' and '_LOD' in o.name), key=lambda o: o.name)
assert len(lods) == 4 and arm.get('props') and not arm.get('kerchief'), 'girl_kerchief: run once, on the file girl_props.py wrote'
OFF = .004; UP = Vector((0, 0, 1))


def unit(v): return v / np.linalg.norm(v)


def noise(p, seed):
    return math.sin(p[0] * 61.0 + seed) * math.sin(p[1] * 53.0 + seed * 1.7) * math.sin(p[2] * 47.0 + seed * .6)


def build(o, nphi, nth, first):
    me = o.data; slots = [s.material.name.split('_PR_')[-1].split('.')[0] for s in o.material_slots]
    gear = slots.index('Gear'); hair = slots.index('Hair'); skin = slots.index('Skin')
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    head_i = o.vertex_groups['head'].index
    hw = np.zeros(len(co))
    for v in me.vertices:
        for g in v.groups:
            if g.group == head_i: hw[v.index] = g.weight
    sk = np.zeros(len(co), bool)
    for p in me.polygons:
        if p.material_index == skin: sk[list(p.vertices)] = True
    skull = co[sk & (hw > .95)]
    top = float(skull[:, 2].max()); xs = skull[skull[:, 2] > top - .10]
    ctr = np.array([0.0, float((xs[:, 1].min() + xs[:, 1].max()) / 2), top - .105])
    front_y = float(xs[:, 1].min()); back_y = float(xs[:, 1].max())
    # the cloth's edge is a plane: from 3 cm behind the hair line on top of the forehead down to the nape
    pf = np.array([0.0, front_y + .052, top - .012]); pb = np.array([0.0, back_y + .012, top - .178])
    axis = unit(np.cross(pb - pf, [1.0, 0, 0])); axis = axis if axis[2] > 0 else -axis       # out of the covered side
    faces = [p.vertices[:] for p in me.polygons if p.material_index in (hair, skin) and all(co[v][2] > top - .30 for v in p.vertices)]
    tree = BVHTree.FromPolygons([Vector(c) for c in co], faces)
    ex = unit(np.cross(axis, [0, -1.0, 0])); ey = np.cross(axis, ex)      # ex to her left, ey towards the back
    pole = ctr + axis * 0.0

    def surface(phi, th):
        d = axis * math.cos(th) + (ex * math.cos(phi) + ey * math.sin(phi)) * math.sin(th)
        start = Vector(pole + d * .45)
        loc, _, _, _ = tree.ray_cast(start, Vector(-d), .45)
        r = (.45 - (loc - start).length) if loc is not None else .08
        return d, r

    R = np.zeros((nphi, nth + 1)); TH = np.zeros((nphi, nth + 1))
    for i in range(nphi):
        phi = 2 * math.pi * i / nphi
        lo, hi = 0.2, 2.6                                   # the angle at which the envelope meets the edge plane
        for _ in range(22):
            mid = (lo + hi) / 2; d, r = surface(phi, mid)
            if (pole + d * (r + OFF) - pf) @ axis > 0: lo = mid
            else: hi = mid
        for j in range(nth + 1):
            TH[i, j] = lo * j / nth; R[i, j] = surface(phi, TH[i, j])[1]
    # hair cards make the envelope ragged: a cloth spans the hollows (running maximum of neighbours, then smoothing)
    for _ in range(2):
        R = np.maximum(R, (np.roll(R, 1, 0) + np.roll(R, -1, 0)) / 2)
        R[:, 1:-1] = np.maximum(R[:, 1:-1], (R[:, :-2] + R[:, 2:]) / 2)
    for _ in range(3):
        R = (np.roll(R, 1, 0) + 2 * R + np.roll(R, -1, 0)) / 4
        R[:, 1:-1] = (R[:, :-2] + 2 * R[:, 1:-1] + R[:, 2:]) / 4
    R[:, 0] = R[:, 0].mean()
    knot_phi = math.pi / 2                                   # ey: the back of the head
    P = np.zeros((nphi, nth + 1, 3))
    for i in range(nphi):
        phi = 2 * math.pi * i / nphi
        for j in range(nth + 1):
            th = TH[i, j]; d = axis * math.cos(th) + (ex * math.cos(phi) + ey * math.sin(phi)) * math.sin(th)
            k = j / nth
            # folds drawn towards the knot: deeper near the edge and at the back; a little unevenness everywhere
            back = .5 + .5 * math.cos(phi - knot_phi)
            fold = .0022 * k ** 1.5 * (.35 + .65 * back ** 2) * math.sin((phi - knot_phi) * 9 + 1.3 * math.sin(phi * 3))
            p = pole + d * (R[i, j] + OFF + fold)
            p = p + d * .0009 * noise(p, 3.1)
            P[i, j] = p
    bm = bmesh.new(); bm.from_mesh(me); uvl = bm.loops.layers.uv.active; dl = bm.verts.layers.deform.verify()
    # hair wholly under the cloth goes (10 mm inside the edge plane and no deeper than the cloth)
    bm.verts.ensure_lookup_table()
    under = [f for f in bm.faces if f.material_index == hair and all((np.array(v.co) - pf) @ axis > .012 for v in f.verts)
             and all(v.co.z > top - .30 for v in f.verts) and all(l[uvl].uv.y > .249 for l in f.loops)]
    removed = sum(len(f.verts) - 2 for f in under)
    bmesh.ops.delete(bm, geom=under, context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    u0, v0, u1, v1 = PATCH; du, dv = u1 - u0, v1 - v0
    thmax = float(TH.max())
    new = []

    def vert(p):
        v = bm.verts.new(Vector(p)); v[dl][head_i] = 1.0; return v

    def face(vs, uvs):
        try: f = bm.faces.new(vs)
        except ValueError: return
        f.material_index = gear; f.smooth = True; new.append(f)
        for lp, uv in zip(f.loops, uvs): lp[uvl].uv = uv

    def cap_uv(i, j):      # the crown unrolled flat into the left 64 % of the patch
        phi = 2 * math.pi * i / nphi; r = TH[i % nphi, j] / thmax * .5
        return (u0 + du * .64 * (.5 + r * math.cos(phi)), v0 + dv * (.5 + r * math.sin(phi)))

    apex = vert(P[:, 0].mean(0)); ring = [[vert(P[i, j]) for i in range(nphi)] for j in range(1, nth + 1)]
    for i in range(nphi):
        a = (i + 1) % nphi
        face([apex, ring[0][i], ring[0][a]], [cap_uv(0, 0), cap_uv(i, 1), cap_uv(i + 1, 1)])
        for j in range(nth - 1):
            face([ring[j][i], ring[j + 1][i], ring[j + 1][a], ring[j][a]], [cap_uv(i, j + 1), cap_uv(i, j + 2), cap_uv(i + 1, j + 2), cap_uv(i + 1, j + 1)])
    # the hem: the edge rolled under towards the head, so no paper edge shows
    hem = []
    for i in range(nphi):
        p = P[i, nth]; d = unit(p - pole)
        hem.append(vert(p - d * .0045 - axis * .0035))
    for i in range(nphi):
        a = (i + 1) % nphi; e = lambda i_, s: (cap_uv(i_, nth)[0], cap_uv(i_, nth)[1] - s * .004)
        face([ring[-1][i], hem[i], hem[a], ring[-1][a]], [e(i, 0), e(i, 1), e(i + 1, 1), e(i + 1, 0)])
    # the knot at the nape and the two ends
    ik = int(round(knot_phi / (2 * math.pi) * nphi)) % nphi
    kc = P[ik, nth] + unit(P[ik, nth] - pole) * .010 - axis * .004
    kout = unit(P[ik, nth] - pole); kx = unit(np.cross(kout, axis)); ky = np.cross(kout, kx)
    ns, nr = (8, 5) if first else (6, 4)
    ku = lambda a, b: (u0 + du * (.68 + .12 * a), v0 + dv * (.70 + .28 * b))
    rows = []
    for b in range(nr + 1):
        t = math.pi * b / nr; row = []
        for a in range(ns):
            s = 2 * math.pi * a / ns
            q = kc + kx * .019 * math.sin(t) * math.cos(s) + ky * .013 * math.cos(t) + kout * .011 * math.sin(t) * math.sin(s)
            q = q + (q - kc) * .12 * math.sin(s * 3 + t * 2)
            row.append(vert(q))
        rows.append(row)
    for b in range(nr):
        for a in range(ns):
            c = (a + 1) % ns
            face([rows[b][a], rows[b][c], rows[b + 1][c], rows[b + 1][a]], [ku(a / ns, b / nr), ku((a + 1) / ns, b / nr), ku((a + 1) / ns, (b + 1) / nr), ku(a / ns, (b + 1) / nr)])
    nseg = 6 if first else 4
    for sgn in (-1, 1):
        # an end: a strip that leaves the knot sideways and falls on the hair, creased down its middle, cut to a point
        length = .105 if sgn > 0 else .088
        tu = lambda a, b: (u0 + du * (.82 + (.09 if sgn > 0 else 0) + .08 * a), v0 + dv * (.04 + .92 * b))
        prev = None
        for n in range(nseg + 1):
            k = n / nseg
            c = kc + kx * sgn * (.010 + .030 * k ** .7) - ky * 0 - axis * (length * k ** 1.25) + kout * (.004 - .010 * k)
            d_ = unit(c - pole); start = Vector(pole + d_ * .45); loc, _, _, _ = tree.ray_cast(start, Vector(-d_), .45)
            if loc is not None and (c - pole) @ d_ < (np.array(loc) - pole) @ d_ + .004:
                c = np.array(loc) + d_ * (.004 + .002 * k)                               # lies on the hair, never in it
            wdt = .017 * (1 - .12 * k) * (1 - max(0.0, (k - .72) / .28) ** 1.5 * .96)
            side = unit(np.cross(d_, -axis)) * sgn
            pts = [c - side * wdt, c + d_ * .0035 * (1 - k), c + side * wdt]
            cur = [vert(q) for q in pts]; und = [vert(q - d_ * .0006) for q in pts]      # the Gear material is one-sided in the game: the ends hang free and get an underside of their own
            if prev:
                for m in (0, 1):
                    uv4 = [tu(m / 2, (n - 1) / nseg), tu(m / 2, k), tu((m + 1) / 2, k), tu((m + 1) / 2, (n - 1) / nseg)]
                    top4 = [prev[m], cur[m], cur[m + 1], prev[m + 1]]; bot4 = [prevu[m], und[m], und[m + 1], prevu[m + 1]]
                    if sgn < 0: top4.reverse(); face(top4, uv4[::-1]); face(bot4, uv4)
                    else: bot4.reverse(); face(top4, uv4); face(bot4, uv4[::-1])
            prevu = und
            prev = cur
    # outward faces: the crown's normals must point away from the head
    bm.normal_update()
    flip = [f for f in new[:nphi * nth] if f.normal.dot(f.calc_center_median() - Vector(pole)) < 0]
    if len(flip) > nphi * nth / 2:
        bmesh.ops.reverse_faces(bm, faces=new[:nphi * (nth + 1)])
    kf = new[nphi * (nth + 1):nphi * (nth + 1) + ns * nr]
    if sum(f.normal.dot(f.calc_center_median() - Vector(kc)) for f in kf) < 0:
        bmesh.ops.reverse_faces(bm, faces=kf)
    added = sum(len(f.verts) - 2 for f in new)
    bm.to_mesh(me); bm.free(); me.update()
    tris = sum(len(p.vertices) - 2 for p in me.polygons)
    print('[PR] girl_kerchief', o.name, 'cloth triangles', added, 'hair triangles removed', removed, 'total', tris, 'top z', round(top, 3))
    return tris


for o, (nphi, nth) in zip(lods, GRID):
    tris = build(o, nphi, nth, o is lods[0])
    assert o is not lods[0] or tris <= 41000, tris      # her budget (girl_props.py slim_dress)
    assert all(0 < len(v.groups) for v in o.data.vertices)
arm['kerchief'] = 1
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_mainfile(compress=True, relative_remap=True)
print('[PR] girl_kerchief saved', os.path.basename(bpy.data.filepath))
