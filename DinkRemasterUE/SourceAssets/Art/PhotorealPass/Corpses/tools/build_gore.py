"""The corpse kit: remains whose gore is part of the asset, as the 1997 sprites show it (the owner's rule: keep ALL
original gore, never less than 1997; 13 Nov 2026: "increased the blood and everything, like the 1997").

Every asset is ONE static mesh that a row of families.json can place: the body with its wounds on one baked atlas,
and under it a flat card with the pool of blood, the thrown drops and the mist (tools/gore_sheets.py, alpha-tested),
so nothing depends on a companion decal.

  Dragon_Corpse     sprites 212 / 216: the dragon torn open; ribs, raw flesh and entrails, one wing torn off
  Corpse_Knight     sprite 275: the knight on his back, the snapped halberd shaft standing in his chest, its head in the blood
  Corpse_<Person>   the posed bodies of PhotorealPass/Unclaimed (merchant blue and green, girl, maiden, mother, peasant,
                    soldier, Dink), soaked and gashed, each in its own pool
  Blood_Splat_*     sprites 187-189: thrown blood without a body (cards only)
  Burn_Hole_*       sprite 158: scorch holes (cards only)

Sources are read from PhotorealPass/Unclaimed (the rigged dragon and knight, the posed bodies) and PhotorealPass/Characters.

    ../../Unclaimed/tools/bl.sh ../../Corpses/tools/build_gore.py <name[,name...]|all|people|sheets> [preview]

`preview` skips the bake and the export and writes quick renders of the high source to _review/.
"""
import bpy, bmesh, json, math, os, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__)); CORP = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(os.path.dirname(CORP), 'Unclaimed', 'tools')); sys.path.insert(0, HERE)
import pplib as L
import gore_sheets as GS
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

SCRIPT = 'build_gore.py'
REVIEW = os.path.join(CORP, '_review')
RNG = np.random.default_rng(1997)


# ------------------------------------------------------------------------------------------------ source handling
def open_src(folder, blend):
    d = os.path.join(L.UNC, *folder); bpy.ops.wm.open_mainfile(filepath=os.path.join(d, blend)); sc = bpy.context.scene; L.use_hip_gpu(sc); sc.render.threads_mode = 'FIXED'; sc.render.threads = 4
    for im in bpy.data.images:                       # stored paths are relative or scrubbed: find each map by its file name
        fn = os.path.basename(im.filepath.replace('\\', '/'))
        if fn and os.path.exists(os.path.join(d, fn)):
            im.filepath = os.path.join(d, fn); im.reload()
    return next(o for o in bpy.data.objects if o.type == 'ARMATURE'), d


def world_rot(arm, bone, axis, deg):
    """turn a pose bone (and its children) about a world axis through the bone's head"""
    bpy.context.view_layer.update(); pb = arm.pose.bones[bone]; h = arm.matrix_world @ pb.head; R = Matrix.Translation(h) @ Matrix.Rotation(math.radians(deg), 4, axis) @ Matrix.Translation(-h)
    pb.matrix = arm.matrix_world.inverted() @ R @ arm.matrix_world @ pb.matrix; bpy.context.view_layer.update()


def aim(arm, bone, target):
    """turn a pose bone (and its children) so it points along a world direction"""
    bpy.context.view_layer.update(); pb = arm.pose.bones[bone]; h = arm.matrix_world @ pb.head; d = ((arm.matrix_world @ pb.tail) - h).normalized(); tv = Vector(target).normalized(); ax = d.cross(tv)
    if ax.length < 1e-6:
        return
    R = Matrix.Translation(h) @ Matrix.Rotation(d.angle(tv), 4, ax.normalized()) @ Matrix.Translation(-h); pb.matrix = arm.matrix_world.inverted() @ R @ arm.matrix_world @ pb.matrix; bpy.context.view_layer.update()


def bone_pos(arm, bone, tail=False):
    bpy.context.view_layer.update(); pb = arm.pose.bones[bone]; return np.array(arm.matrix_world @ (pb.tail if tail else pb.head))


def posed_copy(src, name):
    """the posed LOD as a plain mesh, with its skin weights as arrays {group: per-vertex weight}"""
    lo = L.dup(src, name); lo.hide_render = False; lo.hide_viewport = False; L.apply_mods(lo); lo.parent = None; names = [g.name for g in lo.vertex_groups]
    W = {n: np.zeros(len(lo.data.vertices)) for n in names}
    for v in lo.data.vertices:
        for g in v.groups:
            W[names[g.group]][v.index] = g.weight
    lo.vertex_groups.clear(); return lo, W


def drop_everything_but(keep):
    for o in list(bpy.data.objects):
        if o not in keep:
            bpy.data.objects.remove(o, do_unlink=True)
    for c in list(bpy.data.collections):
        if not c.all_objects:
            bpy.data.collections.remove(c)


def split_verts(ob, mask, name):
    """move the faces whose vertices are all in mask into a new object; returns it"""
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.verts.ensure_lookup_table(); faces = [f for f in bm.faces if all(mask[v.index] for v in f.verts)]
    other = L.dup(ob, name); bm2 = bmesh.new(); bm2.from_mesh(other.data); bm2.verts.ensure_lookup_table()
    bmesh.ops.delete(bm2, geom=[f for f in bm2.faces if not all(mask[v.index] for v in f.verts)], context='FACES'); bm2.to_mesh(other.data); bm2.free()
    bmesh.ops.delete(bm, geom=faces, context='FACES'); bm.to_mesh(ob.data); bm.free(); ob.data.update(); other.data.update(); return other


def delete_faces(ob, fn):
    """delete the faces whose centre satisfies fn(centres (n, 3)) -> bool array"""
    bm = bmesh.new(); bm.from_mesh(ob.data); C = np.array([f.calc_center_median()[:] for f in bm.faces]); kill = fn(C)
    bmesh.ops.delete(bm, geom=[f for f, k in zip(bm.faces, kill) if k], context='FACES'); loose = [v for v in bm.verts if not v.link_faces]
    bmesh.ops.delete(bm, geom=loose, context='VERTS'); bm.to_mesh(ob.data); bm.free(); ob.data.update(); return ob


def drop_small_islands(ob, min_faces=14):
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.faces.ensure_lookup_table(); seen = set(); kill = []
    for f in bm.faces:
        if f.index in seen:
            continue
        isl = [f]; seen.add(f.index); i = 0
        while i < len(isl):
            for e in isl[i].edges:
                for g in e.link_faces:
                    if g.index not in seen:
                        seen.add(g.index); isl.append(g)
            i += 1
        if len(isl) < min_faces:
            kill += isl
    bmesh.ops.delete(bm, geom=kill, context='FACES'); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS'); bm.to_mesh(ob.data); bm.free(); ob.data.update(); return ob


def torn_rim(ob, depth, slot, seed=3, near=None):
    """turn every open border of the hide inwards: a strip of raw flesh (material slot `slot`) that runs from the torn edge into the body
    (near = [(point, radius)]: only there, so that hems, cuffs and boot tops keep their own edge)"""
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.normal_update(); uvl = bm.loops.layers.uv.active; edges = [e for e in bm.edges if e.is_boundary]
    if near is not None:
        edges = [e for e in edges if any(np.linalg.norm(np.array((e.verts[0].co + e.verts[1].co) / 2) - q) < r for q, r in near)]
    if not edges:
        bm.free(); return ob
    inner = {}
    for e in edges:
        for v in e.verts:
            if v not in inner:
                n = v.normal; j = 0.6 + 0.8 * L._hash(int(v.co.x * 997), int(v.co.y * 991), int(v.co.z * 983), seed)
                inner[v] = bm.verts.new(v.co - n * depth * j)
    for e in edges:
        a, b = e.verts; f0 = e.link_faces[0]; la = next(l for l in f0.loops if l.vert is a); order = (b, a) if la.link_loop_next.vert is b else (a, b)
        f = bm.faces.new((order[0], order[1], inner[order[1]], inner[order[0]])); f.material_index = slot; f.smooth = True
        if uvl:                                      # its own small rectangle at true proportions (packed with the rest later)
            w = max((order[0].co - order[1].co).length, 1e-4); h = max(depth, 1e-4)
            for l, uvq in zip(f.loops, ((0.0, 0.0), (w, 0.0), (w, h), (0.0, h))):
                l[uvl].uv = uvq
    bm.to_mesh(ob.data); bm.free(); ob.data.update(); return ob


def coat_falls(body, P, W, head):
    """the skirt of a coat (robe_sim.py) on a man who lies on his back: it stood off his thighs like a bell. Everything of the figure's clothes below the belt
    comes down onto a height map of legs and ground whose steepest slope is a cloth's; folds keep a part of their depth, small stiff things go down as a whole"""
    L.set_co(body, P); lab, n = islands(body); out = np.zeros(len(P), bool); mi = [i for i, m in enumerate(body.data.materials) if m and ('Outfit' in m.name or 'Gear' in m.name)]
    for p in body.data.polygons:
        if p.material_index in mi: out[list(p.vertices)] = True
    cnt = np.bincount(lab, weights=out, minlength=n); coat = lab == int(np.argmax(cnt)); a = mesh_dir(head); ax = np.array([math.cos(a), math.sin(a)]); u = -(P[:, :2] @ ax)
    lw = np.clip(limb_weight(W, LEG_KEYS, 'l') + limb_weight(W, LEG_KEYS, 'r'), 0, 1); under = np.zeros(len(P), bool)
    for i in range(n):
        k = lab == i
        if cnt[i] and k.sum() > 60 and not coat[k].any() and lw[k].mean() > .9: under |= k
    belt = np.percentile(u[coat & (W['pelvis'] > .6)], 20); F = [list(p.vertices) for p in body.data.polygons if under[list(p.vertices)].all()]; bv = BVHTree.FromPolygons(P.tolist(), F); lo = P[coat, :2].min(0) - .05; hi = P[coat, :2].max(0) + .05; c = .012; nx, ny = (np.ceil((hi - lo) / c)).astype(int) + 1; H = np.zeros((nx, ny))
    for i in range(nx):
        for j in range(ny):
            h = bv.ray_cast(Vector((lo[0] + i * c, lo[1] + j * c, 1.)), Vector((0, 0, -1)))
            if h[0] is not None: H[i, j] = h[0].z
    pr = np.array([-ax[1], ax[0]]); X_, Y_ = np.meshgrid(lo[0] + np.arange(nx) * c, lo[1] + np.arange(ny) * c, indexing='ij'); gu = -(X_ * ax[0] + Y_ * ax[1]); gv = X_ * pr[0] + Y_ * pr[1]; pv = P[:, :2] @ pr      # hips and belly, which the figure does not have under his clothes
    lu = u[under].min(); k = coat & (np.abs(u - belt) < .04); v0 = np.median(pv[k]); t0 = np.percentile(P[k, 2], 80) - .02; k = under & (u < lu + .05); t1 = np.percentile(P[k, 2], 90); v1 = np.median(pv[k]); half = np.percentile(np.abs(pv[k] - v1), 95)
    w = np.clip((gu - belt) / max(lu + .03 - belt, .05), 0, 1); top = t0 + (t1 - t0) * w; e_ = 1 - ((gv - v0 - (v1 - v0) * w) / half) ** 2; H = np.maximum(H, np.where((gu > belt - .08) & (e_ > 0), top * np.sqrt(np.maximum(e_, 0)) ** .7 * np.clip((lu + .20 - gu) / .17, 0, 1) ** .5, 0))
    for _ in range(40):
        q = np.pad(H, 1, mode='edge'); H = np.maximum.reduce([H] + [q[1 + dx:nx + 1 + dx, 1 + dy:ny + 1 + dy] - 1.15 * c * math.hypot(dx, dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1) if dx or dy])
    for _ in range(3): q = np.pad(H, 1, mode='edge'); H = .5 * H + .125 * (q[2:, 1:-1] + q[:-2, 1:-1] + q[1:-1, 2:] + q[1:-1, :-2])
    g = (P[:, :2] - lo) / c; i = np.clip(g.astype(int), 0, [nx - 2, ny - 2]); t = np.clip(g - i, 0, 1); hh = (H[i[:, 0], i[:, 1]] * (1 - t[:, 0]) + H[i[:, 0] + 1, i[:, 1]] * t[:, 0]) * (1 - t[:, 1]) + (H[i[:, 0], i[:, 1] + 1] * (1 - t[:, 0]) + H[i[:, 0] + 1, i[:, 1] + 1] * t[:, 0]) * t[:, 1]
    x = np.clip((u - belt - .02) / .16, 0, 1); f = x * x * (3 - 2 * x); zm = float(np.median(P[under][:, 2])); want = hh + .010 + .22 * np.clip(P[:, 2] - zm, 0, .3); dz = np.minimum(want - P[:, 2], 0) * f * (P[:, 2] > zm)
    print('COAT', int(coat.sum()), 'points, down by at most', round(float(-dz[coat].min()), 3)); P = P.copy(); P[coat, 2] += dz[coat]
    for k_ in range(n):
        k = lab == k_
        if cnt[k_] and not under[k].any() and not coat[k].any() and lw[k].mean() < .9 and u[k].mean() > belt - .03: P[k, 2] += dz[k].mean()
    return P


def scale_all(obs, s):
    for o in obs:
        L.set_co(o, L.co(o) * s)


def shift_all(obs, d):
    for o in obs:
        L.set_co(o, L.co(o) + np.asarray(d))


# ------------------------------------------------------------------------------------------------ gore materials
BLOOD_DARK = (0.022, 0.0012, 0.0012); BLOOD_MID = (0.06, 0.003, 0.0025); BLOOD_BRIGHT = (0.11, 0.005, 0.004)
# In the game the dry-earth screens are exposed bright: the first set of colours (pool rim 0.39 linear) read as red paint there (capture of 14 Nov 2026).


def m_flesh(name='flesh', k=1.0):
    """raw muscle: fibre bundles in deep red, pale fat and sinew between them, wet"""
    t = L.NT(name); fib = t.mapping(t.obj, scale=(22 * k, 22 * k, 6 * k), rot=(0.4, 0.3, 0.0)); v = t.voronoi(1.0, vec=fib, feature='F1'); edge = t.voronoi(1.0, vec=fib, feature='DISTANCE_TO_EDGE')
    big = t.noise(4.5 * k, 5, 0.6); fine = t.noise(70 * k, 4, 0.6)
    col = t.ramp(t.math('ADD', t.math('MULTIPLY', big, 0.75), t.math('MULTIPLY', v, 0.35)), [(0.25, (0.018, 0.0014, 0.0014)), (0.45, (0.04, 0.002, 0.002)), (0.62, (0.075, 0.005, 0.004)), (0.85, (0.12, 0.014, 0.010))])
    fat = t.ramp(t.math('ADD', t.math('MULTIPLY', edge, 6.0), t.math('MULTIPLY', t.noise(9 * k, 4, 0.6), 1.2)), [(0.42, 1.0), (0.58, 0.0)])            # pale seams between the bundles, in patches
    col = t.mix(t.math('MULTIPLY', fat, 0.38), col, (0.22, 0.11, 0.07)); clot = t.ramp(t.noise(11 * k, 5, 0.65), [(0.60, 0.0), (0.70, 1.0)]); col = t.mix(t.math('MULTIPLY', clot, 0.85), col, BLOOD_DARK)
    h = t.math('ADD', t.math('MULTIPLY', t.math('SUBTRACT', 1.0, edge), -0.5), t.math('ADD', t.math('MULTIPLY', big, 1.2), t.math('MULTIPLY', fine, 0.12)))
    t.set(base=col, rough=t.mixf(clot, t.maprange(fine, 0.3, 0.7, 0.42, 0.60), 0.38), normal=t.bump(h, 0.35, 0.008 / k), spec=0.3); return t.mat


def m_bone(name='bone'):
    """rib and vertebra: ivory, pitted, blood in the pits and at the broken ends"""
    t = L.NT(name); n = t.noise(26, 5, 0.6); st = t.ramp(t.noise(9, 4, 0.6), [(0.46, 1.0), (0.66, 0.0)])
    col = t.mix(n, (0.36, 0.29, 0.19), (0.52, 0.45, 0.33)); col = t.mix(t.math('MULTIPLY', st, 0.92), col, BLOOD_MID)
    t.set(base=col, rough=t.mixf(st, 0.55, 0.28), normal=t.bump(n, 0.25, 0.002), spec=0.4); return t.mat


def m_gut(name='gut'):
    """entrails: grey-pink, veined, slick"""
    t = L.NT(name); n = t.noise(14, 4, 0.55); vein = t.ramp(t.voronoi(40, feature='DISTANCE_TO_EDGE'), [(0.0, 1.0), (0.06, 0.0)]); bl = t.ramp(t.noise(5, 4, 0.6), [(0.45, 1.0), (0.66, 0.0)])
    col = t.mix(n, (0.22, 0.10, 0.09), (0.34, 0.19, 0.16)); col = t.mix(t.math('MULTIPLY', vein, 0.6), col, (0.20, 0.02, 0.05)); col = t.mix(t.math('MULTIPLY', bl, 0.8), col, BLOOD_MID)
    t.set(base=col, rough=0.26, normal=t.bump(t.math('ADD', n, t.math('MULTIPLY', vein, -0.3)), 0.3, 0.004), spec=0.5); return t.mat


def m_blood(name='blood', k=1.0):
    """pooled blood: nearly black where it is deep, red where it thins out at the rim, a skin of half-dried clots"""
    t = L.NT(name); z = t.sep(t.obj)[2]; deep = t.maprange(z, 0.0015, 0.011, 0.0, 1.0); n = t.noise(6 * k, 5, 0.6); clot = t.ramp(t.noise(34 * k, 4, 0.7), [(0.60, 0.0), (0.68, 1.0)])
    col = t.mix(t.math('MULTIPLY', deep, 0.9), BLOOD_BRIGHT, BLOOD_DARK); col = t.mix(t.math('MULTIPLY', n, 0.5), col, BLOOD_MID); col = t.mix(t.math('MULTIPLY', clot, 0.7), col, (0.012, 0.001, 0.001))
    t.set(base=col, rough=t.mixf(clot, t.maprange(deep, 0, 1, 0.44, 0.27), 0.50), normal=t.bump(t.math('ADD', t.math('MULTIPLY', n, 0.4), clot), 0.14, 0.0015), spec=0.38); return t.mat


def worn_steel(mat, bc_path, grime_k=0.86, tar_k=1.0, dent_k=0.7):
    """turn a clean plate-armour material into worn steel: the silver base colour map, grime in patches, scratches, dull and uneven
    roughness, dents. Rewires base colour, roughness and normal of its Principled BSDF."""
    nt = mat.node_tree; Lk = nt.links; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')
    bc = next(n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.name.upper().split('.')[0].endswith('_BC')); im = bpy.data.images.load(bc_path); im.colorspace_settings.name = 'sRGB'; bc.image = im

    def node(typ, **kw):
        n = nt.nodes.new(typ)
        for k_, v in kw.items():
            setattr(n, k_, v)
        return n

    def noise(scale, detail, vec=None, rough=0.6):
        n = node('ShaderNodeTexNoise'); n.inputs['Scale'].default_value = scale; n.inputs['Detail'].default_value = detail; n.inputs['Roughness'].default_value = rough; Lk.new(vec or geo.outputs['Position'], n.inputs['Vector']); return n.outputs['Fac']

    def ramp(src, lo, hi):
        n = node('ShaderNodeMapRange'); n.inputs['From Min'].default_value = lo; n.inputs['From Max'].default_value = hi; Lk.new(src, n.inputs['Value']); return n.outputs['Result']

    def mixc(fac, a, bcol):
        n = node('ShaderNodeMix', data_type='RGBA'); Lk.new(fac, n.inputs[0])
        if isinstance(a, tuple):
            n.inputs[6].default_value = a + (1,)
        else:
            Lk.new(a, n.inputs[6])
        n.inputs[7].default_value = bcol + (1,); return n.outputs[2]
    geo = node('ShaderNodeNewGeometry')
    grime = ramp(noise(7.0, 6, rough=0.7), 0.40, 0.62); fine = noise(140.0, 3)
    mp = node('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (260.0, 9.0, 9.0); mp.inputs['Rotation'].default_value = (0.3, 0.5, 0.9); Lk.new(geo.outputs['Position'], mp.inputs['Vector'])
    mp2 = node('ShaderNodeMapping'); mp2.inputs['Scale'].default_value = (8.0, 240.0, 11.0); mp2.inputs['Rotation'].default_value = (0.8, 0.1, 0.4); Lk.new(geo.outputs['Position'], mp2.inputs['Vector'])
    s1 = ramp(noise(1.0, 2, mp.outputs[0]), 0.70, 0.76); s2 = ramp(noise(1.0, 2, mp2.outputs[0]), 0.71, 0.77)
    mx = node('ShaderNodeMath', operation='MAXIMUM'); Lk.new(s1, mx.inputs[0]); Lk.new(s2, mx.inputs[1]); scr = mx.outputs[0]
    g2 = node('ShaderNodeMath', operation='MULTIPLY'); Lk.new(grime, g2.inputs[0]); g2.inputs[1].default_value = grime_k
    col = mixc(g2.outputs[0], bc.outputs[0], (0.030, 0.026, 0.022))          # old oil, dirt and rust-brown in patches
    tk = node('ShaderNodeMath', operation='MULTIPLY'); Lk.new(ramp(noise(3.0, 5), 0.44, 0.70), tk.inputs[0]); tk.inputs[1].default_value = tar_k; tar = mixc(tk.outputs[0], col, (0.085, 0.052, 0.034)); sc2 = node('ShaderNodeMath', operation='MULTIPLY'); Lk.new(scr, sc2.inputs[0]); sc2.inputs[1].default_value = 0.55
    col = mixc(sc2.outputs[0], tar, (0.52, 0.52, 0.53))                      # bright scratches through to clean steel
    Lk.new(col, b.inputs['Base Color'])
    r = b.inputs['Roughness']; old = r.links[0].from_socket if r.links else None
    rr = node('ShaderNodeMix', data_type='FLOAT'); Lk.new(grime, rr.inputs[0]); rr.inputs[2].default_value = 0.42; rr.inputs[3].default_value = 0.70
    r2 = node('ShaderNodeMix', data_type='FLOAT'); Lk.new(scr, r2.inputs[0]); Lk.new(rr.outputs[0], r2.inputs[2]); r2.inputs[3].default_value = 0.28
    r3 = node('ShaderNodeMath', operation='ADD'); Lk.new(r2.outputs[0], r3.inputs[0]); f2 = node('ShaderNodeMath', operation='MULTIPLY'); Lk.new(fine, f2.inputs[0]); f2.inputs[1].default_value = 0.10; Lk.new(f2.outputs[0], r3.inputs[1])
    Lk.new(r3.outputs[0], r)
    nrm = b.inputs['Normal']; oldn = nrm.links[0].from_socket if nrm.links else None
    vo = node('ShaderNodeTexVoronoi'); vo.inputs['Scale'].default_value = 11.0; Lk.new(geo.outputs['Position'], vo.inputs['Vector'])
    dent = ramp(vo.outputs['Distance'], 0.0, 0.22); hh = node('ShaderNodeMath', operation='ADD'); Lk.new(dent, hh.inputs[0]); s3 = node('ShaderNodeMath', operation='MULTIPLY'); Lk.new(scr, s3.inputs[0]); s3.inputs[1].default_value = -0.25; Lk.new(s3.outputs[0], hh.inputs[1])
    bp = node('ShaderNodeBump'); bp.inputs['Strength'].default_value = dent_k; bp.inputs['Distance'].default_value = 0.006; Lk.new(hh.outputs[0], bp.inputs['Height'])
    if oldn is not None:
        Lk.new(oldn, bp.inputs['Normal'])
    Lk.new(bp.outputs['Normal'], nrm)
    return mat


def bloody(mat, centres, ground=0.10, amount=1.0, spatter=0.62, keep_metal=False, drench=0.0, use_link=False, runs=None, char=0.0, vivid=None, living=False, patch=1.2):
    """soak a baked material in blood: around each (xyz, radius) centre, wherever it comes near the ground, and in spatters elsewhere.
    Rewires base colour, roughness and metallic of its Principled BSDF; the base colour is taken straight from the BC map (no AO multiply)."""
    nt = mat.node_tree; Lk = nt.links; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'); bc = next((n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.name.upper().split('.')[0].endswith('_BC')), None)
    base_src = bc.outputs[0] if (bc and not use_link) else (b.inputs['Base Color'].links[0].from_socket if b.inputs['Base Color'].links else None); base_def = tuple(b.inputs['Base Color'].default_value)

    def node(typ, **kw):
        n = nt.nodes.new(typ)
        for k_, v in kw.items():
            setattr(n, k_, v)
        return n

    def mth(op, a, b_=None, clamp=False):
        n = node('ShaderNodeMath', operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                Lk.new(v, n.inputs[i])
        return n.outputs[0]
    if mat.get('dink_tint') and base_src is not None:       # hair atlases are neutral: the game multiplies them by the figure's colour (HAIR_LOOK)
        tn = node('ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); tn.inputs[0].default_value = 1.0; Lk.new(base_src, tn.inputs[6]); tn.inputs[7].default_value = tuple(float(x) for x in mat['dink_tint']) + (1,); base_src = tn.outputs[2]
    geo = node('ShaderNodeNewGeometry'); sep = node('ShaderNodeSeparateXYZ'); Lk.new(geo.outputs['Position'], sep.inputs[0]); near = None
    for c, r in centres:
        d = node('ShaderNodeVectorMath', operation='DISTANCE'); Lk.new(geo.outputs['Position'], d.inputs[0]); d.inputs[1].default_value = tuple(float(x) for x in c)
        v = mth('SUBTRACT', 1.0, mth('DIVIDE', d.outputs['Value'], float(r)), clamp=True); near = v if near is None else mth('MAXIMUM', near, v)
    noi = node('ShaderNodeTexNoise'); noi.inputs['Scale'].default_value = 7.0; noi.inputs['Detail'].default_value = 6.0; noi.inputs['Roughness'].default_value = 0.7; Lk.new(geo.outputs['Position'], noi.inputs['Vector'])
    spk = node('ShaderNodeTexNoise'); spk.inputs['Scale'].default_value = 130.0; spk.inputs['Detail'].default_value = 2.0; Lk.new(geo.outputs['Position'], spk.inputs['Vector'])
    low = mth('SUBTRACT', 1.0, mth('DIVIDE', sep.outputs[2], ground), clamp=True)
    field = mth('ADD', mth('ADD', mth('MULTIPLY', near if near is not None else 0.0, 1.25), mth('MULTIPLY', low, 0.9)), mth('MULTIPLY', mth('SUBTRACT', noi.outputs['Fac'], 0.5), patch))
    if runs:                                        # blood run down from a wound: streaks drawn out along Z, under and round (xyz, radius)
        rc, rr = runs; flat = node('ShaderNodeVectorMath', operation='MULTIPLY'); Lk.new(geo.outputs['Position'], flat.inputs[0]); flat.inputs[1].default_value = (1.0, 1.0, 0.0)
        dd = node('ShaderNodeVectorMath', operation='DISTANCE'); Lk.new(flat.outputs[0], dd.inputs[0]); dd.inputs[1].default_value = (float(rc[0]), float(rc[1]), 0.0)
        reach = mth('SUBTRACT', 1.0, mth('DIVIDE', dd.outputs['Value'], float(rr)), clamp=True); below = mth('MULTIPLY', mth('SUBTRACT', float(rc[2]) + 0.02, sep.outputs[2]), 40.0, clamp=True)
        mp = node('ShaderNodeMapping'); mp.inputs['Scale'].default_value = (34.0, 34.0, 2.2); Lk.new(geo.outputs['Position'], mp.inputs['Vector'])
        sn = node('ShaderNodeTexNoise'); sn.inputs['Scale'].default_value = 1.0; sn.inputs['Detail'].default_value = 3.0; Lk.new(mp.outputs[0], sn.inputs['Vector'])
        streak = mth('MULTIPLY', mth('SUBTRACT', sn.outputs['Fac'], 0.50), 7.0, clamp=True)
        field = mth('ADD', field, mth('MULTIPLY', mth('MULTIPLY', mth('MULTIPLY', reach, below), streak), 1.9))
    if drench:                                      # sprites 245, 335, 355, 405, 415: red from head to foot, whatever the height above the ground
        field = mth('ADD', field, float(drench))
    soak = mth('MULTIPLY', mth('SUBTRACT', field, 0.30), 5.0, clamp=True); spat = mth('MULTIPLY', mth('SUBTRACT', spk.outputs['Fac'], spatter), 14.0, clamp=True)
    mask = mth('MULTIPLY', mth('MAXIMUM', soak, mth('MULTIPLY', spat, 0.85)), 0.96 * amount, clamp=True)
    dark = node('ShaderNodeMix', data_type='RGBA'); Lk.new(noi.outputs['Fac'], dark.inputs[0]); dark.inputs[6].default_value = (tuple(vivid[0]) if vivid else BLOOD_DARK) + (1,); dark.inputs[7].default_value = (tuple(vivid[1]) + (1,)) if vivid else (0.075, 0.003, 0.003, 1)      # vivid: fresh blood as bright as the 1997 picture (15 Nov 2026 look pass)
    wet_ = 0.22
    if living:                                      # 28 Dec 2026: one even lacquer read as red plastic. A smeared film lets skin and weave through, blood lies thick and dark between, clots go dull
        fn = node('ShaderNodeTexNoise'); fn.inputs['Scale'].default_value = 19.0; fn.inputs['Detail'].default_value = 5.0; fn.inputs['Roughness'].default_value = 0.62; Lk.new(geo.outputs['Position'], fn.inputs['Vector'])
        amt = mth('ADD', mth('MULTIPLY', mth('SUBTRACT', field, 0.30), 0.55, clamp=True), mth('MULTIPLY', mth('SUBTRACT', fn.outputs['Fac'], 0.5), 1.9))
        thick = mth('MULTIPLY', mth('SUBTRACT', amt, 0.10), 3.4, clamp=True); clot = mth('MULTIPLY', mth('SUBTRACT', amt, 0.62), 4.0, clamp=True)
        film = node('ShaderNodeMix', data_type='RGBA', blend_type='MULTIPLY'); film.inputs[0].default_value = 1.0; film.inputs[7].default_value = (0.46, 0.055, 0.035, 1)
        if base_src is not None:
            Lk.new(base_src, film.inputs[6])
        else:
            film.inputs[6].default_value = base_def
        body_ = node('ShaderNodeMix', data_type='RGBA'); Lk.new(thick, body_.inputs[0]); Lk.new(film.outputs[2], body_.inputs[6]); Lk.new(dark.outputs[2], body_.inputs[7])
        dk = node('ShaderNodeMix', data_type='RGBA'); Lk.new(clot, dk.inputs[0]); Lk.new(body_.outputs[2], dk.inputs[6]); dk.inputs[7].default_value = (0.011, 0.0017, 0.0015, 1); dark = dk
        wet_ = mth('ADD', mth('SUBTRACT', 0.50, mth('MULTIPLY', thick, 0.20)), mth('ADD', mth('MULTIPLY', clot, 0.26), mth('MULTIPLY', mth('SUBTRACT', spk.outputs['Fac'], 0.5), 0.3)))
    mix = node('ShaderNodeMix', data_type='RGBA'); Lk.new(mask, mix.inputs[0])
    if base_src is not None:
        Lk.new(base_src, mix.inputs[6])
    else:
        mix.inputs[6].default_value = base_def
    Lk.new(dark.outputs[2], mix.inputs[7]); Lk.new(mix.outputs[2], b.inputs['Base Color'])
    for ch, wet in (('Roughness', wet_), ('Metallic', None if keep_metal else 0.0)):
        if wet is None:
            continue
        s = b.inputs[ch]; m2 = node('ShaderNodeMix', data_type='FLOAT'); Lk.new(mth('MULTIPLY', mask, 0.85), m2.inputs[0])
        if s.links:
            Lk.new(s.links[0].from_socket, m2.inputs[2])
        else:
            m2.inputs[2].default_value = s.default_value
        if isinstance(wet, (int, float)):
            m2.inputs[3].default_value = wet
        else:
            Lk.new(wet, m2.inputs[3])
        Lk.new(m2.outputs[0], s)
    if char:                                        # sprite 355: the body lay in the burning house: charred black in patches over the red, dry and cracked
        cn = node('ShaderNodeTexNoise'); cn.inputs['Scale'].default_value = 5.5; cn.inputs['Detail'].default_value = 7.0; cn.inputs['Roughness'].default_value = 0.75; Lk.new(geo.outputs['Position'], cn.inputs['Vector'])
        vor = node('ShaderNodeTexVoronoi', feature='DISTANCE_TO_EDGE'); vor.inputs['Scale'].default_value = 85.0; Lk.new(geo.outputs['Position'], vor.inputs['Vector'])
        cm = mth('MULTIPLY', mth('SUBTRACT', cn.outputs['Fac'], 0.66 - 0.24 * float(char)), 9.0, clamp=True)
        crack = mth('MULTIPLY', mth('SUBTRACT', 0.035, vor.outputs['Distance']), 60.0, clamp=True)       # cracks in the char show raw red underneath
        cc = node('ShaderNodeMix', data_type='RGBA'); Lk.new(spk.outputs['Fac'], cc.inputs[0]); cc.inputs[6].default_value = (0.004, 0.0035, 0.003, 1); cc.inputs[7].default_value = (0.028, 0.014, 0.009, 1)
        ck = node('ShaderNodeMix', data_type='RGBA'); Lk.new(crack, ck.inputs[0]); Lk.new(cc.outputs[2], ck.inputs[6]); ck.inputs[7].default_value = (0.16, 0.012, 0.006, 1)
        cur = b.inputs['Base Color'].links[0].from_socket; cx = node('ShaderNodeMix', data_type='RGBA'); Lk.new(cm, cx.inputs[0]); Lk.new(cur, cx.inputs[6]); Lk.new(ck.outputs[2], cx.inputs[7]); Lk.new(cx.outputs[2], b.inputs['Base Color'])
        s = b.inputs['Roughness']; cur = s.links[0].from_socket; m3 = node('ShaderNodeMix', data_type='FLOAT'); Lk.new(mth('MULTIPLY', cm, mth('SUBTRACT', 1.0, crack)), m3.inputs[0]); Lk.new(cur, m3.inputs[2]); m3.inputs[3].default_value = 0.92; Lk.new(m3.outputs[0], s)
    return mat


# ------------------------------------------------------------------------------------------------ gore geometry (high and game mesh share the shape functions)
def lump(name, centre, radii, seed, sub, amp=0.22, freq=None, rot=0.0, flat=None):
    """a displaced blob; the same call with a lower `sub` gives the game mesh of the same shape. flat = z below which it is cut off flat (resting on the ground)"""
    r = np.asarray(radii, float) if not np.isscalar(radii) else np.full(3, radii); ob = L.icosphere(name, 1.0, sub); P = L.co(ob); f = freq or 1.6
    d = 1.0 + amp * L.fbm(P * f + seed * 3.7, seed, 1.0, 4) + amp * 0.35 * L.fbm(P * f * 3.1 + seed, seed + 5, 1.0, 3); P = P * d[:, None] * r
    c, s = math.cos(rot), math.sin(rot); P = P @ np.array([[c, s, 0], [-s, c, 0], [0, 0, 1]]); P = P + np.asarray(centre, float)
    if flat is not None:
        P[:, 2] = np.maximum(P[:, 2], flat)
    L.set_co(ob, P); return ob


def pool(name, outline, n_theta=120, rings=7, h=0.011, edge=0.0016, centre=(0.0, 0.0)):
    """a pool of blood as a thin lens on the ground. outline(theta) -> radius. Top surface only; z runs from `edge` at the rim to `h` inside."""
    th = np.arange(n_theta) / n_theta * 2 * math.pi; R = outline(th); V = [(centre[0], centre[1], h)]; F = []
    for j in range(1, rings + 1):
        u = j / rings; rr = R * (u ** 0.8); z = edge + (h - edge) * np.clip(1 - u ** 6, 0, 1) if j < rings else np.full(n_theta, edge * 0.5)
        if j == rings:
            z = np.full(n_theta, 0.0004)
        for a, r_, z_ in zip(th, rr, np.broadcast_to(z, th.shape)):
            V.append((centre[0] + math.cos(a) * r_, centre[1] + math.sin(a) * r_, float(z_)))
    for k in range(n_theta):
        k1 = (k + 1) % n_theta; F.append((0, 1 + k, 1 + k1))
        for j in range(rings - 1):
            a = 1 + j * n_theta; b = 1 + (j + 1) * n_theta; F.append((a + k, b + k, b + k1, a + k1))
    ob = L.new_obj(name, V, F); L.fix_normals(ob)
    if L.vnormals(ob)[0][2] < 0:
        ob.data.flip_normals()
    return ob


def lobed(base, seed, lobes=0.22, fine=0.07, runs=()):
    """outline function: radius `base` (number or function of theta) broken into lobes; runs = [(angle, width, extra length)] tongues that reach further out"""
    def fn(th):
        b = base(th) if callable(base) else np.full(th.shape, float(base)); P = np.stack([np.cos(th), np.sin(th), np.zeros_like(th)], 1)
        r = b * (1 + lobes * L.fbm(P * 1.3 + seed, seed, 1.0, 3) + fine * L.fbm(P * 6.0 + seed, seed + 9, 1.0, 3))
        for a, w, e in runs:
            d = np.angle(np.exp(1j * (th - a))); r = r + e * np.exp(-(d / w) ** 2)
        return r
    return fn


def splashes(prefix, n, r0, r1, seed, size=(0.012, 0.05), away=(0.0, 0.0)):
    """drops and streaks thrown out beyond a pool: small lenses, the far ones smaller and drawn out along the direction they flew"""
    rng = np.random.default_rng(seed); out = []
    for i in range(n):
        a = rng.uniform(0, 2 * math.pi); u = rng.uniform(0, 1) ** 1.6; d = r0 + (r1 - r0) * u; s = size[1] - (size[1] - size[0]) * u ** 0.5; s *= rng.uniform(0.6, 1.3); el = 1.0 + rng.uniform(0.0, 2.2) * u
        ob = pool('%s_%02d' % (prefix, i), lobed(s, seed * 31 + i, lobes=0.35, fine=0.0), n_theta=12, rings=2, h=min(0.006, s * 0.25), edge=0.001)
        P = L.co(ob); P[:, 0] *= el; c, sn = math.cos(a), math.sin(a); P = P @ np.array([[c, sn, 0], [-sn, c, 0], [0, 0, 1]]); P[:, 0] += away[0] + c * d; P[:, 1] += away[1] + sn * d; L.set_co(ob, P); out.append(ob)
    return out


def with_mat(obs, mat):
    for o in (obs if isinstance(obs, (list, tuple)) else [obs]):
        L.assign(o, mat)
    return obs


def unwrap(ob, angle=66, top=False):
    """fresh UVs for a game-mesh part (packed together later)"""
    for l in list(ob.data.uv_layers):
        ob.data.uv_layers.remove(l)
    if top:                                          # flat things: project straight down
        uv = ob.data.uv_layers.new(name='UVMap'); P = L.co(ob); lo, hi = P.min(0), P.max(0); s = max(hi[0] - lo[0], hi[1] - lo[1], 1e-6)
        for lp in ob.data.loops:
            p = P[lp.vertex_index]; uv.data[lp.index].uv = ((p[0] - lo[0]) / s, (p[1] - lo[1]) / s)
    else:
        L.smart_uv(ob, angle=angle, margin=0.006)
    return ob


def game_mesh(parts, name):
    """join the unwrapped parts, weight their texture share, pack once"""
    lo = L.join(parts, name) if len(parts) > 1 else parts[0]; lo.name = name; lo.data.name = name; lo.data.materials.clear(); L.clean_mesh(lo)
    lo.data.polygons.foreach_set('use_smooth', [True] * len(lo.data.polygons)); L.pack_uv(lo, margin=0.004, average=True); return lo


def preview(obs, tag, shots):
    R = L.review_setup(ground='park_dirt', ground_scale=0.6, exposure=-5.0)
    for i, kw in enumerate(shots):
        L.shot(R, os.path.join(REVIEW, '%s_%d.png' % (tag, i)), obs, spp=48, res=(1000, 750), **kw)


def final_renders(lo, outdir, beauty, close):
    R = L.review_setup(ground='park_dirt', ground_scale=0.6, exposure=-5.0)
    L.shot(R, os.path.join(outdir, 'render_beauty.png'), [lo], spp=160, **beauty); L.shot(R, os.path.join(outdir, 'render_close.png'), [lo], spp=160, res=(1000, 800), **close)


# ------------------------------------------------------------------------------------------------ the kit's common steps
def relink(dirs):
    """stored image paths are relative or scrubbed: find each map by its file name in the given folders"""
    for im in bpy.data.images:
        fn = os.path.basename(im.filepath.replace('\\', '/'))
        if not fn or os.path.exists(bpy.path.abspath(im.filepath)):
            continue
        for d in dirs:
            if os.path.exists(os.path.join(d, fn)):
                im.filepath = os.path.join(d, fn); im.reload(); break


def ensure_principled(m):
    """bake_set reads Base Color / Roughness / Metallic / Alpha from a Principled BSDF; materials built from other shaders
    (the photoreal pass hair) get one that carries their base-colour map and its alpha"""
    nt = m.node_tree
    if any(n.type == 'BSDF_PRINCIPLED' for n in nt.nodes):
        return
    bc = next((n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image and os.path.basename(n.image.filepath).upper().endswith('_BC.PNG')), None)
    b = nt.nodes.new('ShaderNodeBsdfPrincipled'); b.inputs['Roughness'].default_value = 0.55
    if bc:
        nt.links.new(bc.outputs[0], b.inputs['Base Color']); nt.links.new(bc.outputs[1], b.inputs['Alpha'])
    nm = next((n for n in nt.nodes if n.type == 'NORMAL_MAP'), None)
    if nm:
        nt.links.new(nm.outputs[0], b.inputs['Normal'])
    out = next(n for n in nt.nodes if n.type == 'OUTPUT_MATERIAL' and n.is_active_output); nt.links.new(b.outputs[0], out.inputs['Surface'])


def spin_z(obs, ang, pivot=(0.0, 0.0)):
    c, s = math.cos(ang), math.sin(ang); R = np.array([[c, -s, 0], [s, c, 0], [0, 0, 1]]); pv = np.array([pivot[0], pivot[1], 0.0])
    for o in obs:
        L.set_co(o, (L.co(o) - pv) @ R.T + pv)


def mesh_dir(sprite_deg):
    """a direction read off the sprite (degrees anticlockwise from screen right) as a mesh XY angle in Blender: the game looks
    north, screen right is +X and screen up is +Y here (the FBX import turns +Y into Unreal's -Y, north); for yaw_from_sprite rows"""
    return math.radians(sprite_deg)


def bvh_of(ob):
    dg = bpy.context.evaluated_depsgraph_get(); return BVHTree.FromObject(ob, dg)


def drop_on(bvh, x, y, top=3.0):
    """the highest point of the body under (x, y): (location, normal) or None"""
    hit = bvh.ray_cast(Vector((x, y, top)), Vector((0, 0, -1)))
    return (np.array(hit[0]), np.array(hit[1])) if hit[0] is not None else None


def gash(bvh, cxy, ang, length, width, seed, dense):
    """a slash laid open on the body: swollen lips and a groove of raw muscle between them. Built on the body's surface under the
    line through cxy. Returns the patch (None if the line misses the body)."""
    nu, nv = (40, 13) if dense else (10, 5); V = []; ok = True; d = np.array([math.cos(ang), math.sin(ang)]); p = np.array([-d[1], d[0]])
    for i in range(nu):
        u = -1 + 2 * i / (nu - 1); wob = 0.22 * width * math.sin(u * 5.0 + seed) + (0.07 * width * math.sin(u * 19.0 + seed * 1.7) if dense else 0.0)
        for j in range(nv):
            v = -1 + 2 * j / (nv - 1); w = width / 2 * (1 - u * u) ** 0.55 + 0.002; q = np.asarray(cxy) + d * u * length / 2 + p * (v * w + wob)
            h = drop_on(bvh, q[0], q[1])
            if h is None:
                ok = False; h = (np.array([q[0], q[1], 0.0]), np.array([0, 0, 1.0]))
            lip = math.exp(-((abs(v) - 0.72) / 0.22) ** 2) * (1 - u * u) ** 0.5; groove = math.exp(-(v / 0.38) ** 2)
            lift = (0.0010 + 0.0028 * lip - 0.0005 * groove) if dense else 0.0026
            V.append(h[0] + h[1] * lift)
    if not ok:
        return None
    F = [(i * nv + j, (i + 1) * nv + j, (i + 1) * nv + j + 1, i * nv + j + 1) for i in range(nu - 1) for j in range(nv - 1)]
    ob = L.new_obj('gash_%d_%s' % (seed, 'hi' if dense else 'lo'), V, F); L.fix_normals(ob)
    if L.vnormals(ob)[:, 2].mean() < 0:
        ob.data.flip_normals()
    return ob


def sheet_card(name, size, files, z=0.006, centre=(0.0, 0.0), anchor=False):
    """the ground card of a sheet: a square of `size` metres just above the ground, UV 0..1, alpha-tested.
    anchor adds one tiny triangle at z = 0 under the middle (the family layer stands a mesh on its lowest point)"""
    h = size / 2; V = [(-h, -h, z), (h, -h, z), (h, h, z), (-h, h, z)]; F = [(0, 1, 2, 3)]
    if anchor:
        V += [(-0.004, -0.004, 0.0), (0.004, -0.004, 0.0), (0.0, 0.004, 0.0)]; F.append((4, 5, 6))
    ob = L.new_obj(name, [(x + centre[0], y + centre[1], zz) for x, y, zz in V], F, smooth=False); uv = ob.data.uv_layers.new(name='UVMap')
    for lp in ob.data.loops:
        x, y, _ = V[lp.vertex_index]; uv.data[lp.index].uv = ((x + h) / size, (y + h) / size) if lp.vertex_index < 4 else (0.002, 0.002)
    mat = L.game_material('MI_' + name, files, alpha='CLIP'); L.assign(ob, mat); return ob


def write_sheet(sheet, outdir, tname):
    os.makedirs(outdir, exist_ok=True); return GS.save(sheet, os.path.join(outdir, 'T_' + tname))


def finish(asset, cls, outdir, families, dresses, weaknesses, body=None, hi=(), card=None, px=2048, ss=2, alpha=False, extrude=0.005, maxdist=0.02,
           third_party=(), extra=None, beauty=None, close=None, ao_dist=None, card_kind='masked', card_pit=None):
    """bake the body atlas, join the ground card, export one FBX object named after the asset, save the .blend, renders and manifest.json"""
    from PIL import Image
    os.makedirs(outdir, exist_ok=True); name = asset[3:]; ac = L.coll(asset); ac['dink_class'] = cls; parts = []; kit = []; stats = None
    if body is not None:
        L.link(body, ac); body.name = asset + '_body'
        files, stats = L.bake_set(body, list(hi), px, outdir, name, extrude=extrude, maxdist=maxdist, alpha=alpha, ss=ss, ao_dist=ao_dist, ao_floor=0.25)
        L.assign(body, L.game_material('MI_' + name, files, alpha='CLIP' if alpha else None)); parts.append(body)
        kit.append({'name': 'MI_' + name, 'kind': 'masked' if alpha else 'opaque', 'files': {k: L.rel(p) for k, p in files.items()}})
    if card is not None:
        ob, cfiles = card; L.link(ob, ac); parts.append(ob); kit.append({'name': ob.data.materials[0].name, 'kind': card_kind, 'files': {k: L.rel(p) for k, p in cfiles.items()}, **({'pit': card_pit} if card_pit else {})})
    for o in parts:
        for l in o.data.uv_layers:
            l.name = 'UVMap'
    lo = L.join(parts, asset) if len(parts) > 1 else parts[0]; lo.name = asset; lo.data.name = asset
    st = L.mesh_stats(lo); fbx = os.path.join(outdir, asset + '.fbx'); L.export_fbx(fbx, [lo])
    for o in hi:
        try:
            bpy.data.objects.remove(o)
        except Exception:
            pass
    R = L.review_setup(ground='park_dirt', ground_scale=0.6, exposure=-5.0)
    L.shot(R, os.path.join(outdir, 'render_beauty.png'), [lo], spp=128, **(beauty or dict(az=0, el=52, fill=1.0, lens=60)))
    L.shot(R, os.path.join(outdir, 'render_close.png'), [lo], spp=128, res=(1000, 800), **(close or dict(az=-35, el=24, fill=1.9, lens=70)))
    for im in list(bpy.data.images):                 # nothing but this asset's maps stays in the file
        if im.users == 0:
            bpy.data.images.remove(im)
    blend = os.path.join(outdir, asset + '.blend'); L.save_blend(blend)
    if os.path.exists(blend + '1'):
        os.remove(blend + '1')
    tex = [{'file': f, 'size_px': list(Image.open(os.path.join(L.REPO, f)).size), 'material': k['name'],
            'channels': {'BC': 'base colour sRGB' + (' + alpha (cut-out)' if k['kind'] == 'masked' else ' + alpha (cover with a stained rim, dithered by the soak material)' if k['kind'] == 'soak' else ' + alpha (cover, dithered by the pit material)' if k['kind'] == 'pit' else ''), 'N': 'tangent normal, OpenGL (green up; flip green on import)',
                         'ORM': 'R occlusion, G roughness, B void mask of the pit material (not metallic)' if k['kind'] == 'pit' else 'R occlusion, G roughness, B metallic'}[r]}
           for k in kit for r, f in k['files'].items()]
    man = {'name': asset, 'class': cls, 'fbx': L.rel(fbx), 'source_blend': L.rel(blend), 'build': 'Unclaimed/tools/bl.sh ../../Corpses/tools/%s %s' % (SCRIPT, name),
           'dimensions_m': st['dimensions_m'], 'bounds_min_m': st['bounds_min_m'], 'bounds_max_m': st['bounds_max_m'], 'lod0_triangles': st['triangles'],
           'textures': tex, 'materials': [k['name'] for k in kit], 'kit_materials': kit, 'collision_hulls': 0,
           'material_exception': 'unique BC/N/ORM bakes private to this asset (not a row of ART_STANDARD.md section 2): remains are one-off set pieces',
           'pivot': 'bbox centre in X/Y, lowest point at z = 0; in Blender +X is screen right and +Y screen up (north) for a yaw_from_sprite row',
           'families': families, 'dresses': dresses, 'third_party': list(third_party), 'known_weaknesses': weaknesses}
    if stats:
        man['bake_stats'] = stats
    if extra:
        man.update(extra)
    json.dump(man, open(os.path.join(outdir, 'manifest.json'), 'w'), indent=1); print('MANIFEST', asset); return man


# ================================================================================================ the people
PEOPLE_TP = ['MakeHuman CC0 base mesh, skin, eyes and hair (Art/Characters/ThirdParty/MakeHuman), through the source character', 'park_dirt (render ground)']
W_PERSON = ('The body is the posed, frozen %s of PhotorealPass/Unclaimed (no ragdoll, clothes not draped by simulation, eyes open), baked again onto one %d px atlas together with the new blood and the gashes, '
            'so face, hands and hair are softer than on the living character and the hair is a hard cut-out. The gashes are relief on the surface (swollen lips, a groove of muscle), not cuts into the body: no bone, no organs. '
            'The pool, the drops and the mist are a flat alpha-tested card 6 mm above the ground: a hard-edged cut-out without soaking into the ground, and it does not follow uneven ground. Static.')
HUMANS = {
    # head = where the head points in the sprite, degrees anticlockwise from screen right
    'Corpse_Merchant': dict(src=('corpse_merchant', 'Corpse_Merchant'), who='merchant', fams=['corpse_merchant', '345 people/merchant/death-'], head=205, seed=345,
                            dresses='the dead merchant (blue) on his back, drenched, slashed across chest and belly, in a pool of his blood with thrown drops round it'),
    'Corpse_Merchant_Green': dict(src=('corpse_merchant', 'Corpse_Merchant'), who='merchant', fams=['corpse_merchant', '385 people/merchant/green/death-'], head=335, seed=385, swap=('Outfit', 'T_Corpse_Merchant_PR_Outfit_Green_BC.png'),
                                  dresses='the dead merchant in green on his back, drenched, slashed, in a pool of his blood'),
    'Corpse_Girl': dict(src=('corpse_girl', 'Corpse_Girl'), who='girl', fams=['corpse_girl', '335 people/girl/death-'], head=150, seed=335, pool=0.8,
                        dresses='the dead village girl on her back, dress and face drenched, in a pool of her blood'),
    'Corpse_Maiden': dict(src=('corpse_maiden', 'Corpse_Maiden'), who='maiden', fams=['corpse_maiden', '245 people/maiden/red/death-'], head=205, seed=245, drench=0.35,
                          dresses='the dead woman in the crimson dress on her back, drenched and slashed, in a pool of her blood'),
    'Corpse_Mother': dict(src=('corpse_mom', 'Corpse_Mother'), who='Mother', fams=['corpse_mom', '355 people/mom/death-'], head=205, seed=355, drench=0.35,
                          dresses='the dead mother of the burnt house on her back, drenched and slashed, in a pool of her blood'),
    'Corpse_Peasant': dict(src=('corpse_peasant', 'Corpse_Peasant'), who='peasant', fams=['corpse_peasant', '415 people/peasant2/death-'], head=120, seed=415, pool=1.15, pole=True,
                           dresses='the dead peasant on his back, tunic and face drenched, slashed, his scythe pole lying beside him in the wide pool'),
    'Corpse_Soldier': dict(src=('corpse_soldier', 'Corpse_Soldier'), who='soldier (Milder)', fams=['corpse_soldier', '405 people/soldier/death-'], head=215, seed=405,
                           dresses='the dead soldier on his back, jerkin and mail drenched, slashed, in a pool of his blood'),
    'Dink_Dead': dict(src=('dink_dead', 'Dink_Dead'), who='Dink', fams=['dink_dead', '436 dink/die/ds-x3-'], head=320, seed=436, amount=0.8, pool=0.9, shift=(0.25, 0.2),
                      dresses='Dink lying dead on his back (the cutscene picture), blood over chest and face, the pool spreading from under him'),
}


# card width of the 1997 picture in the world, metres (ImportData/placements.json `card.width_m`, 14 Nov 2026)
FOOT = {'Corpse_Mother': 1.70, 'Corpse_Mother_Joppa': 1.70, 'Corpse_Knight': 2.02, 'Corpse_Merchant': 1.85, 'Corpse_Merchant_Green': 1.85, 'Corpse_Girl': 1.45, 'Corpse_Maiden': 1.57, 'Corpse_Soldier': 1.85, 'Corpse_Peasant': 2.85, 'Dink_Dead': 2.60}
# card height of the same pictures, metres, by picture number (`card.height_m`)
FOOT_H = {'275': 1.38, '345': 1.32, '385': 1.32, '335': 0.93, '245': 1.18, '405': 1.43, '415': 1.48, '436': 2.25, '355': 1.25}


def fit_scale(obs, foot_m, margin=0.10):
    """uniform scale (never above 1) that brings the bodies' ground extent inside the sprite footprint, leaving `margin` for the pool's edge"""
    P = np.vstack([L.co(o) for o in obs]); ext = float(max(np.ptp(P[:, 0]), np.ptp(P[:, 1])))
    s = min(1.0, (foot_m - margin) / ext); print('FIT body extent %.2f m -> scale %.3f for a %.2f m footprint' % (ext, s, foot_m)); return s


def person_pool(P, c, seed, pool=1.0, shift=(0.0, 0.0), reach=0.42, grow=0.11, extra_pts=None, fit_m=None, sprite=None, colours=None, under=False, stamp_fill=0):
    """the blood sheet under a body: it hugs the body's outline, swells under the torso and throws drops outwards"""
    low = P[P[:, 2] < 0.30]; foot = low[::9, :2]
    if extra_pts is not None:
        foot = np.vstack([foot, extra_pts])
    rng = np.random.default_rng(seed); cc = (c[0] + shift[0], c[1] + shift[1]); rot = rng.uniform(0, math.pi)
    if fit_m:
        # the 1997 picture's footprint (card width of placements.json) and its blood: the red of the picture is laid on the ground at its
        # size (owner's rule: never less blood than 1997), the pool also hugs the body, and drops are thrown round it as the picture has them
        half = fit_m / 2.0; grow = 0.05; reach = 0.24; r = np.hypot(foot[:, 0] - cc[0], foot[:, 1] - cc[1]); foot = foot[r < half + 0.05]
        a = min(0.62 * pool, half * 0.62); b = min(0.42 * pool, half * 0.42); stamp = None; red_m2 = 0.0; sd = 0.0
        if sprite:
            sim, sw, sd, sc, red_m2 = GS.sprite_red(os.path.join(L.REPO, 'DinkRemasterUE', 'ImportData', 'sprites', sprite + '.png'), fit_m, FOOT_H[sprite[:3]], fill=stamp_fill)
            if under:                                # the picture's red laid under the body (its own middle on the pool's middle), not where the card had it
                sc = (cc[0] - GS.sprite_red.centroid[0], cc[1] - GS.sprite_red.centroid[1])
            stamp = (sim, sw, sd, sc)
        pools = [(cc[0], cc[1], a, b, rot, [(rng.uniform(0, 6.3), 0.3, 0.16 * a / 0.62), (rng.uniform(0, 6.3), 0.2, 0.2 * a / 0.62)])]
        size = round(max(fit_m, sd) + 2 * reach + 0.25, 1)
        sheet = GS.blood_sheet(2048, size, seed, pools=pools, foot=foot, grow=grow, n_drops=150, reach=reach, casts=5, mist=500, drop_r=(0.004, 0.022), centre=cc, stamp=stamp, **(colours or {}))
        pool_m2 = float((GS.blur(sheet['cover'], 1.0) > 0.5).sum()) * (size / 2048.0) ** 2
        cov = sheet['cover'] > 0.5; ex = np.ptp(np.nonzero(cov.any(0))[0]) / 2048.0 * size
        print('FOOTPRINT blood %.2f m wide incl. drops (sprite card %.2f m), blood area %.2f m2 (red of the picture %.2f m2)' % (ex, fit_m, pool_m2, red_m2))
        sheet['extent_m'] = float(ex); sheet['area_m2'] = pool_m2; sheet['sprite_red_m2'] = red_m2; return sheet, size
    ext = float(np.abs(foot).max()) + grow + reach + 0.12; size = round(2 * ext + 0.049, 1)
    pools = [(cc[0], cc[1], 0.62 * pool, 0.42 * pool, rot, [(rng.uniform(0, 6.3), 0.35, 0.22 * pool), (rng.uniform(0, 6.3), 0.2, 0.3 * pool), (rng.uniform(0, 6.3), 0.25, 0.16 * pool)])]
    return GS.blood_sheet(2048, size, seed, pools=pools, foot=foot, grow=grow * pool, n_drops=170, reach=reach, casts=6, mist=700, centre=cc), size


def soak_and_gash(body, c, axis, seed, amount=1.0, n_gash=3, drench=0.0):
    """drench every material of the body and lay slashes open on it; returns (hi gashes, lo gashes)"""
    rng = np.random.default_rng(seed); cen = [(np.array([c[0] + axis[0] * t, c[1] + axis[1] * t, 0.15]), r) for t, r in ((0.0, 0.44), (0.30, 0.38), (-0.30, 0.36), (0.62, 0.24), (-0.62, 0.30), (-0.9, 0.24))]
    for m in body.data.materials:
        ensure_principled(m)
        if any(n.type == 'TEX_IMAGE' and n.image and n.image.name.upper().split('.')[0].endswith('_BC') for n in m.node_tree.nodes):
            bloody(m, cen, ground=0.15, amount=amount, spatter=0.60, drench=drench)
    bvh = bvh_of(body); wm = m_flesh('wound', k=4.0); hi = []; lo = []; perp = np.array([-axis[1], axis[0]])
    for i in range(n_gash):
        t = (-0.05, 0.28, -0.26)[i % 3] + rng.normal(0, 0.03); q = np.array(c[:2]) + axis * t + perp * rng.normal(0, 0.04); ang = math.atan2(perp[1], perp[0]) + rng.uniform(-0.7, 0.7)
        ln = rng.uniform(0.15, 0.24); wd = rng.uniform(0.028, 0.045); h = gash(bvh, q, ang, ln, wd, seed + i, True); l_ = gash(bvh, q, ang, ln, wd, seed + i, False)
        if h is None or l_ is None:
            continue
        L.assign(h, wm); unwrap(l_, top=True); hi.append(h); lo.append(l_)
    return hi, lo


def body_lo(body, extra, name, big=()):
    """the game mesh of a body: the same triangles with every island repacked onto one atlas; islands of the materials named in `big`
    (hair, eyes) get a larger share"""
    lo = L.dup(body, name); lo.hide_render = False; parts = [lo] + list(extra); lo = L.join(parts, name) if len(parts) > 1 else lo
    L.pack_uv(lo, margin=0.003, average=True)
    if big:
        idx = {i for i, m in enumerate(lo.data.materials) if m and any(b in m.name for b in big)}; uv = lo.data.uv_layers.active.data
        for p in lo.data.polygons:
            if p.material_index in idx:
                for li in p.loop_indices:
                    uv[li].uv = uv[li].uv * 1.7
        L.pack_uv(lo, margin=0.003, average=False)
    lo.data.materials.clear(); return lo


def person(name, prev=False):
    v = HUMANS[name]; asset = 'SM_%s_PR' % name; d = os.path.join(L.UNC, *v['src']); outdir = os.path.join(CORP, name)
    bpy.ops.wm.open_mainfile(filepath=os.path.join(d, 'SM_%s_PR.blend' % v['src'][1])); sc = bpy.context.scene; L.use_hip_gpu(sc); sc.render.threads_mode = 'FIXED'; sc.render.threads = 4
    relink([d] + [os.path.join(L.PP, 'Characters', b, 'Textures') for b in ('Mother', 'Milder', 'Dink')])
    body = bpy.data.objects['SM_%s_PR' % v['src'][1]]; drop_everything_but([body]); body.hide_render = False; body.hide_viewport = False
    for w in list(bpy.data.worlds):
        bpy.data.worlds.remove(w)
    if v.get('swap'):
        m = next(m for m in body.data.materials if v['swap'][0] in m.name); n = next(n for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.name.upper().split('.')[0].endswith('_BC'))
        im = bpy.data.images.load(os.path.join(d, v['swap'][1])); im.colorspace_settings.name = 'sRGB'; n.image = im
    # turn the body the way the sprite shows it: head towards `head`
    P = L.co(body); c0 = P.mean(0); hair = {i for i, m in enumerate(body.data.materials) if m and ('Hair' in m.name or 'Eyes' in m.name)}
    hv = sorted({vi for p in body.data.polygons if p.material_index in hair for vi in p.vertices}); hd = P[hv].mean(0) - c0
    spin_z([body], mesh_dir(v['head']) - math.atan2(hd[1], hd[0]), pivot=c0[:2]); P = L.co(body); P[:, :2] -= (P[:, :2].min(0) + P[:, :2].max(0)) / 2; P[:, 2] -= P[:, 2].min(); L.set_co(body, P)
    c = P.mean(0); a = mesh_dir(v['head']); axis = np.array([math.cos(a), math.sin(a)])
    hi_g, lo_g = soak_and_gash(body, c, axis, v['seed'], amount=v.get('amount', 1.0), drench=v.get('drench', 0.0)); hi = [body] + hi_g; extra_lo = list(lo_g); extra_pts = None
    if v.get('pole'):                               # sprite 415: the peasant's long-handled sickle lies along his side in the blood
        side = np.array([-axis[1], axis[0]]) * (1 if axis[0] < 0 else -1)          # the side towards the camera (-Y)
        p0 = c[:2] + axis * 0.95 + side * 0.42; p1 = c[:2] - axis * 1.05 + side * 0.50; wood = m_pole()
        for dense in (True, False):
            n = 40 if dense else 6; pts = np.array([[*(p0 + (p1 - p0) * t), 0.022 + 0.004 * math.sin(t * 9)] for t in np.linspace(0, 1, n)]); sh = L.tube('pole_' + ('hi' if dense else 'lo'), pts, 0.017, sides=14 if dense else 6)
            m2 = 24 if dense else 7; th = np.linspace(0, 2.3, m2); r = 0.24; cen = p0 + axis * 0.02 - side * r
            bl = np.array([[*(cen + r * (math.cos(t) * side + math.sin(t) * axis)), 0.02] for t in th]); blade = L.tube('sickle_' + ('hi' if dense else 'lo'), bl, np.linspace(0.016, 0.003, m2), sides=8 if dense else 4)
            Pb = L.co(blade); Pb[:, 2] = 0.012 + (Pb[:, 2] - 0.012) * 0.3; L.set_co(blade, Pb)
            if dense:
                L.assign(sh, wood); L.assign(blade, m_iron()); hi += [sh, blade]
            else:
                unwrap(sh); unwrap(blade); extra_lo += [sh, blade]
        extra_pts = np.array([p0 + (p1 - p0) * t for t in np.linspace(0, 1, 30)])
        bloody(wood, [(np.array([c[0], c[1], 0.0]), 0.9)], ground=0.03, amount=0.9, spatter=0.45)
    if prev:
        for o in extra_lo:
            o.hide_render = True
        preview(hi, name, [dict(az=0, el=52, fill=1.0, lens=60), dict(az=-35, el=24, fill=1.6, lens=70)] + ([dict(az=-20, el=45, lens=70, center=tuple(L.co(hi_g[0]).mean(0)), radius=0.22, fill=1.0)] if hi_g else [])); return
    lo = body_lo(body, extra_lo, asset + '_lo', big=('Hair', 'Eyes'))
    sheet, size = person_pool(L.co(body), c, v['seed'], pool=v.get('pool', 1.0), shift=v.get('shift', (0.0, 0.0)), extra_pts=extra_pts)
    cfiles = write_sheet(sheet, outdir, name + '_Pool'); card = sheet_card(name + '_Pool', size, cfiles)
    finish(asset, 'prop', outdir, v['fams'], v['dresses'], W_PERSON % (v['who'], 2048), body=lo, hi=hi, card=(card, cfiles), px=2048, ss=2, alpha=True, extrude=0.005, maxdist=0.02, third_party=PEOPLE_TP,
           extra={'derived_from': 'Unclaimed/%s/%s (SM_%s_PR), turned to the sprite, soaked, gashed and baked again' % (v['src'][0], v['src'][1], v['src'][1]), 'gore_in_mesh': 'blood over the whole body (wet), slashes, pool with thrown drops and mist (no companion decal)',
                  'pool_card_m': size})


# ------------------------------------------------------------------------------------------------ people, second version (review of PR #103)
# Posed from the rigged characters as dead weight, opened as the 1997 pictures show them, bloodied round the wounds only (the
# clothes keep their colours), and scaled so body and pool stay inside the picture's footprint (FOOT).
ARM_KEYS = ('upperarm', 'lowerarm', 'hand', 'index', 'middle', 'thumb', 'pinky', 'ring'); LEG_KEYS = ('thigh', 'calf', 'foot', 'ball')
CHAR_TEX = ('Mother', 'Milder', 'Dink')
# arms / legs: ((upper x, upper z), (lower x, lower z)) for the left and the right limb in the standing rig, x = away from the body, z = up
# open: (along the body from its middle, across, half length, half width, turn against the body axis, what shows: 'ribs', 'gut' or both)
# sever: (bone name prefixes, side, moved along the body, moved across, turned)
PEOPLE = {
    'Corpse_Girl': dict(rig=('..', 'Characters/NPC/Girl', 'SK_Girl_Photoreal'), hair=(1.3, 1.03, 1.0), who='girl', fams=['corpse_girl', '335 people/girl/death-'], head=150, spr='335_01', seed=335, turn=-40, flat=(0.09, 0.3), lay=[('hand_l', 78, -0.42, 0.46, 0.5), ('hand_r', 'flat', 0.30, -0.42, 0.9)],
                        arms=(((0.95, -0.3), (0.2, 0.98)), ((0.55, -0.83), (0.85, -0.5))), legs=(((0.30, -0.95), (-0.05, -1.0)), ((0.12, -0.99), (0.3, -0.95))),
                        open=[(0.02, 0.0, 0.17, 0.085, 0.15, 'ribs gut')], sever=[(('calf', 'foot', 'ball'), 'l', -0.10, 0.16, 0.7), (('lowerarm', 'hand'), 'r', 0.05, -0.14, -0.9)],
                        dresses='the village girl torn open: belly and chest laid open over ribs and entrails, a leg and a forearm torn off beside her, in her blood'),
    'Corpse_Maiden': dict(rig=('..', 'Characters/NPC/MaidenRed', 'SK_MaidenRed_Photoreal'), swap=('Outfit', 'Textures/T_MaidenRed_PR_Outfit_BC.png'), hair=(1.3, 1.03, 1.0), who='woman in the crimson dress', fams=['corpse_maiden', '245 people/maiden/red/death-'], head=205, spr='245_01', seed=245, turn=35, skirt=0.3,
                          arms=(((0.8, -0.6), (0.9, 0.4)), ((0.9, -0.42), (0.35, -0.93))), legs=(((0.14, -0.99), (0.0, -1.0)), ((0.26, -0.96), (-0.1, -1.0))),
                          open=[(0.10, 0.0, 0.24, 0.10, -0.1, 'ribs gut')], sever=[],
                          dresses='the woman in the crimson dress torn open from throat to belly, ribs bare, entrails pulled out onto the ground, in her blood'),
    'Corpse_Mother': dict(rig=('..', 'Characters/Mother', 'SK_Mother_Photoreal'), who='mother', fams=['corpse_mom', '355 people/mom/death-'], spr='355_01', head=200, seed=355, turn=-35, skirt=0.3, drench=0.62, char=0.22, vivid=((0.06, 0.003, 0.003), (0.40, 0.018, 0.012)), pool_rgb=dict(thin=(150, 12, 8), mid=(108, 6, 5), deep=(58, 3, 3), dried=(92, 16, 10), smear=(122, 14, 9)),
                         
                          arms=(((0.9, -0.42), (0.5, 0.87)), ((0.75, -0.66), (0.95, -0.3))), legs=(((0.16, -0.99), (0.0, -1.0)), ((0.30, -0.95), (-0.12, -1.0))),
                          open=[(0.16, 0.0, 0.20, 0.045, 0.6, 'ribs'), (-0.04, 0.0, 0.18, 0.055, -0.7, 'gut')], sever=[],
                          dresses='the mother in the burning house, red from head to foot as her picture: the chest split to the ribs, the belly cut open with entrails out, skin and dress soaked in blood and charred black in patches, in her blood'),
    # the Joppa farm mother (s5-fmom, walk 360: kill picture 365 = the same bitmap as 355, people/mom/death-): not burnt, her dress shows where it is not soaked
    'Corpse_Mother_Joppa': dict(rig=('..', 'Characters/Mother', 'SK_Mother_Photoreal'), who='mother', fams=['365 people/mom/death-'], spr='355_01', head=160, seed=365, turn=30, skirt=0.3, drench=0.50,
                          vivid=((0.028, 0.0015, 0.0015), (0.20, 0.009, 0.006)), pool_rgb=dict(thin=(150, 12, 8), mid=(108, 6, 5), deep=(58, 3, 3), dried=(92, 16, 10), smear=(122, 14, 9)),
                          arms=(((0.75, -0.66), (0.95, -0.3)), ((0.9, -0.42), (0.5, 0.87))), legs=(((0.30, -0.95), (-0.12, -1.0)), ((0.16, -0.99), (0.0, -1.0))),
                          open=[(0.14, 0.0, 0.21, 0.050, -0.5, 'ribs'), (-0.05, 0.0, 0.19, 0.060, 0.8, 'gut')], sever=[],
                          dresses='the farm mother of Joppa killed by the player: red from head to foot as picture 365 (the same picture as 355), the chest split to the ribs, the belly cut open with entrails out, in her blood; not burnt'),
    'Dink_Dead': dict(rig=('..', 'Characters/Dink', 'SK_Dink_Photoreal'), who='hero (the body on screen 58 that "sort of looks like me")', fams=['dink_dead', '436 dink/die/ds-x3-'], spr='436_16', head=335, seed=436, turn=40, drench=0.05,
                      arms=(((0.85, -0.5), (0.9, 0.4)), ((0.6, -0.8), (0.9, -0.4))), legs=(((0.22, -0.97), (0.45, -0.9)), ((0.34, -0.94), (-0.1, -1.0))), knees=(0.30, 0.19),       # knees drawn up as picture 436 frame 16
                      pool_rgb=dict(thin=(196, 18, 11), mid=(162, 10, 7), deep=(108, 5, 4), dried=(112, 18, 11), smear=(160, 16, 10)), pool_under=True, pool_fill=3,
                      open=[(0.20, 0.0, 0.13, 0.040, 0.5, 'ribs')], sever=[],
                      dresses='a dead young man in the hero\'s clothes on his back, the chest split, his head and shoulders in a wide pool of blood'),
    'Corpse_Merchant': dict(rig=('..', 'Characters/NPC/Merchant', 'SK_Merchant_Photoreal'), hair=(2.2, 1.4, 0.92), who='merchant', fams=['corpse_merchant', '345 people/merchant/death-'], head=205, spr='345_01', seed=345, turn=-30, coat=True,
                            arms=(((0.9, -0.42), (0.6, 0.8)), ((0.6, -0.8), (0.9, -0.4))), legs=(((0.2, -0.98), (0.02, -1.0)), ((0.34, -0.94), (-0.12, -1.0))),
                            open=[(0.10, 0.0, 0.20, 0.040, 0.7, 'ribs'), (-0.05, 0.02, 0.17, 0.050, -0.55, 'gut')], sever=[(('lowerarm', 'hand'), 'l', 0.12, 0.20, 1.1)],
                            dresses='the merchant (blue) hacked down: the chest split to the ribs, the belly cut open with entrails out, a forearm struck off, in his blood'),
    'Corpse_Merchant_Green': dict(rig=('..', 'Characters/NPC/Merchant', 'SK_Merchant_Photoreal'), hair=(2.2, 1.4, 0.92), who='merchant', fams=['corpse_merchant', '385 people/merchant/green/death-'], head=335, spr='385_01', seed=385, turn=40, coat=True, swap=('Outfit,Gear', '../MerchantGreen/Textures/T_MerchantGreen_PR_Outfit_BC.png'),      # boots, pouch and cap show the same map
                                  arms=(((0.7, -0.7), (0.95, -0.3)), ((0.95, -0.3), (0.3, 0.95))), legs=(((0.36, -0.93), (-0.15, -1.0)), ((0.16, -0.99), (0.05, -1.0))),
                                  open=[(-0.05, 0.0, 0.21, 0.055, 1.25, 'gut'), (0.12, -0.03, 0.15, 0.035, -0.5, 'ribs')], sever=[],
                                  dresses='the merchant in green hacked down: the belly cut across with entrails out, the shoulder and chest split to the ribs, in his blood'),
    'Corpse_Peasant': dict(rig=('..', 'Characters/NPC/Peasant', 'SK_Peasant_Photoreal'), hair=(1.9, 1.5, 1.2), who='peasant', fams=['corpse_peasant', '415 people/peasant2/death-'], head=120, spr='415_01', seed=415, turn=-35, lay=[('root', 'flat', -0.05, 0.62, 0.06)],
                           arms=(((0.6, -0.8), (0.3, 0.95)), ((0.95, -0.3), (0.7, -0.7))), legs=(((0.18, -0.98), (0.0, -1.0)), ((0.30, -0.95), (-0.1, -1.0))),
                           open=[(0.18, 0.0, 0.22, 0.045, -0.75, 'ribs'), (-0.05, 0.0, 0.16, 0.05, 0.6, 'gut')], sever=[],
                           dresses='the peasant hacked down: the chest split to the ribs, the belly cut open, his scythe beside him, in his blood'),
    'Corpse_Soldier': dict(rig=('..', 'Characters/Milder', 'SK_Milder_Photoreal'), swap=('Outfit', '../NPC/Soldier/Textures/T_Soldier_PR_Outfit_BC.png'), hair=(0.85, 0.8, 0.75), who='soldier (Milder)', fams=['corpse_soldier', '405 people/soldier/death-'], head=215, spr='405_01', seed=405, turn=30, drench=0.24, vivid=((0.028, 0.0015, 0.0015), (0.20, 0.009, 0.006)), pool_rgb=dict(thin=(150, 12, 8), mid=(108, 6, 5), deep=(58, 3, 3), dried=(92, 16, 10), smear=(122, 14, 9)),
                           arms=(((0.9, -0.42), (0.95, 0.3)), ((0.7, -0.7), (0.5, -0.87))), legs=(((0.22, -0.97), (0.0, -1.0)), ((0.34, -0.94), (-0.14, -1.0))),
                           open=[(0.0, 0.0, 0.20, 0.055, 0.9, 'gut'), (0.22, 0.02, 0.16, 0.035, -0.4, 'ribs')], sever=[],
                           dresses='the soldier hacked through jerkin and mail: the belly cut across with entrails out, the chest split to the ribs, in his blood'),
}


def limb_weight(W, keys, side):
    m = np.zeros(len(next(iter(W.values()))))
    for n, w in W.items():
        if n.endswith('_' + side) and any(n.startswith(k) for k in keys):
            m += w
    return np.clip(m, 0, 1)


def boundary_centre(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data); pts = [v.co[:] for e in bm.edges if e.is_boundary for v in e.verts]; bm.free()
    return np.array(pts).mean(0) if pts else None


def person2(name, prev=False, refit=None):
    v = PEOPLE[name]; asset = 'SM_%s_PR' % name; outdir = os.path.join(CORP, name); foot_m = FOOT[name]
    arm, d = open_src(v['rig'][:2], v['rig'][2] + '.blend'); relink([d, os.path.join(d, 'Textures')] + [os.path.join(L.PP, 'Characters', b, 'Textures') for b in CHAR_TEX]); src = bpy.data.objects[v['rig'][2] + '_LOD0']
    props = []
    for k_, (bone_, how, da, dp, yaw) in enumerate(v.get('lay', ())):       # what the living figure holds or stands beside: taken off before the pose, laid on the ground after it (28 Dec 2026)
        gi = [g.index for g in src.vertex_groups if g.name == bone_]; ms = {i for i, m in enumerate(src.data.materials) if m and 'Gear' in m.name}; own = np.zeros(len(src.data.vertices), bool)
        for p in src.data.polygons:
            if p.material_index in ms:
                own[list(p.vertices)] = True
        own &= np.array([sum(g.weight for g in vx.groups if g.group in gi) > 0.5 for vx in src.data.vertices])
        if own.any():
            o = split_verts(src, own, 'prop_%d' % k_); o.vertex_groups.clear(); o.modifiers.clear(); props.append((o, how, da, dp, yaw))
    if v.get('drop_tool'):                           # a long tool skinned to a hand (the peasant's scythe) would stand in the air: his sickle is laid beside him instead
        lab, k = islands(src); P0 = L.co(src); names = [g.name for g in src.vertex_groups]; hands = [names.index(n) for n in ('hand_l', 'hand_r') if n in names]
        hw = np.array([max([g.weight for g in vx.groups if g.group in hands] or [0.0]) for vx in src.data.vertices]); tool = np.zeros(len(P0), bool)
        for i in range(k):
            m = lab == i
            if hw[m].mean() > 0.5 and np.ptp(P0[m], axis=0).max() > 0.6:
                tool |= m
        if tool.any():
            bpy.data.objects.remove(split_verts(src, tool, 'tool_junk'))
    # ---- dead weight: arms and legs in the plane of the back so they lie on the ground, bent at elbow and knee, the head rolled over
    for side, (au, al), (lu, ll) in (('l', v['arms'][0], v['legs'][0]), ('r', v['arms'][1], v['legs'][1])):
        sx = 1.0 if bone_pos(arm, 'upperarm_' + side)[0] > 0 else -1.0
        for b, d_ in (('upperarm_', au), ('lowerarm_', al), ('thigh_', lu), ('calf_', ll)):
            x, y, z = (d_[0], 0.0, d_[1]) if len(d_) == 2 else d_       # (x, z) lies in the plane of the back; (x, y, z) with y < 0 lifts the limb off the ground (knees drawn up)
            aim(arm, b + side, (sx * x, y, z))
    world_rot(arm, 'head', 'Z', v.get('turn', 30)); world_rot(arm, 'neck_01', 'Y', v.get('turn', 30) * 0.3)
    body, W = posed_copy(src, name.lower()); drop_everything_but([body] + [p_[0] for p_ in props]); body.hide_render = False; body.hide_viewport = False
    for w in list(bpy.data.worlds):
        bpy.data.worlds.remove(w)
    if v.get('swap'):
        for slot in v['swap'][0].split(','):
            m = next(m for m in body.data.materials if slot in m.name); n = next(n for n in m.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.name.upper().split('.')[0].endswith('_BC'))
            im = bpy.data.images.load(os.path.join(d, v['swap'][1])); im.colorspace_settings.name = 'sRGB'; n.image = im
    lay_down(body, 0.0); P = L.co(body); c0 = P.mean(0); hd = P[W['head'] > 0.5].mean(0) - c0
    spin_z([body], mesh_dir(v['head']) - math.atan2(hd[1], hd[0]), pivot=c0[:2]); P = L.co(body); P[:, :2] -= (P[:, :2].min(0) + P[:, :2].max(0)) / 2; P[:, 2] -= P[:, 2].min()
    torso = (W['spine_02'] + W['spine_03'] + W['pelvis']) > 0.5; tc = P[torso].mean(0)
    if v.get('skirt'):                               # a wide skirt would hold the body off the ground: fold it towards the plane of the body, then rest the back on the ground
        k_ = v['skirt']; lg = np.clip(limb_weight(W, LEG_KEYS, 'l') + limb_weight(W, LEG_KEYS, 'r') + W['pelvis'], 0, 1); zm = float(np.median(P[torso][:, 2])); P[:, 2] = P[:, 2] - lg * (P[:, 2] - zm) * (1 - k_)
        P[:, 2] -= np.percentile(P[torso][:, 2], 2); tc = P[torso].mean(0)
    for keys in (ARM_KEYS, LEG_KEYS):                # each limb sinks to the ground towards its end
        for side in 'lr':
            m = limb_weight(W, keys, side); sel = m > 0.5
            if sel.sum() < 10:
                continue
            dist = np.linalg.norm(P[:, :2] - tc[:2], axis=1); d0 = dist[sel].min(); t_ = np.clip((dist - d0) / max(dist[sel].max() - d0, 1e-6), 0, 1)
            drop = P[sel & (t_ > 0.7)][:, 2].min() - 0.004; P[:, 2] -= m * t_ * drop
    if v.get('flat'):                                # a skirt standing out round the legs settles flat
        zc, k_ = v['flat']; lg = np.clip(limb_weight(W, LEG_KEYS, 'l') + limb_weight(W, LEG_KEYS, 'r') + W['pelvis'], 0, 1); z = P[:, 2]; P[:, 2] = np.where(z > zc, z - lg * (z - zc) * (1 - k_), z)
    if v.get('coat'):
        P = coat_falls(body, P, W, v['head'])
    if v.get('knees'):                               # knees drawn up (picture 436 frame 16): the thigh turns up about the hip, the shin comes back down to the foot
        def rot(Q, o, ax, an):
            q = Q - o; c_, s_ = math.cos(an), math.sin(an); return o + q * c_ + np.cross(ax, q) * s_ + np.outer(q @ ax, ax) * (1 - c_)
        for side, kh in zip('lr', v['knees']):
            wt = np.clip(sum(w for n, w in W.items() if n.startswith('thigh') and n.endswith('_' + side)), 0, 1); wc = np.clip(sum(w for n, w in W.items() if n.startswith(('calf', 'foot', 'ball')) and n.endswith('_' + side)), 0, 1)
            if kh <= 0 or (wt > 0.5).sum() < 10 or (wc > 0.5).sum() < 10:
                continue
            F = P[np.clip(sum(w for n, w in W.items() if n.startswith(('foot', 'ball')) and n.endswith('_' + side)), 0, 1) > 0.5].mean(0); T = P[wt > 0.5]; C = P[wc > 0.5]
            ax_l = F - T.mean(0); ax_l[2] = 0; ax_l /= np.linalg.norm(ax_l); st = T @ ax_l; sc_ = C @ ax_l
            H = T[st < np.percentile(st, 12)].mean(0); K = np.vstack([T[st > np.percentile(st, 92)], C[sc_ < np.percentile(sc_, 8)]]).mean(0); Lt = float(np.linalg.norm(K - H)); Lc = float(np.linalg.norm(F - K))
            th = math.asin(min(kh / Lt, 0.95)); ps = math.asin(min(kh / Lc, 0.95)); ax_r = np.cross(ax_l, (0, 0, 1.0)); ax_r /= np.linalg.norm(ax_r)
            if rot((K - H)[None, :] + H, H, ax_r, th)[0][2] < K[2]:
                ax_r = -ax_r
            wl = np.clip(wt + wc, 0, 1)[:, None]; P = P + wl * (rot(P, H, ax_r, th) - P); K2 = rot(K[None, :], H, ax_r, th)[0]; P = P + wc[:, None] * (rot(P, K2, ax_r, -(th + ps)) - P)
            print('KNEE %s %s up %.2f m: thigh %.2f m turned %.0f deg, shin %.2f m' % (name, side, kh, Lt, math.degrees(th), Lc))
    P[:, 2] = np.maximum(P[:, 2], 0.002)
    ext = float(max(np.ptp(P[:, 0]), np.ptp(P[:, 1]))); s = min(1.0, (foot_m - 0.10) / ext); print('FIT %s body extent %.2f m -> scale %.3f for a %.2f m footprint' % (name, ext, s, foot_m)); P *= s; L.set_co(body, P)
    c = P[torso].mean(0); a = mesh_dir(v['head']); axis = np.array([math.cos(a), math.sin(a)]); perp = np.array([-axis[1], axis[0]]); rng = np.random.default_rng(v['seed'])
    flesh = m_flesh('flesh_' + name, k=3.0); bone = m_bone('bone_' + name); gut = m_gut('gut_' + name); hi = [body]; lo_x = []; wounds = []

    def both(fn, mat_):
        h = fn(True); l_ = fn(False)
        for o in (h if isinstance(h, list) else [h]):
            L.assign(o, mat_); hi.append(o)
        for o in (l_ if isinstance(l_, list) else [l_]):
            unwrap(o); lo_x.append(o)
    # ---- severed parts: struck off, thrown a little way, a stump of raw flesh and bone at both ends
    parts = []; lab = np.zeros(len(P), np.int32)
    for k_, (keys, side, da, dp, yaw) in enumerate(v.get('sever', ())):
        lab[limb_weight(W, keys, side) > 0.5] = k_ + 1
    at = body.data.attributes.new('dink_sever', 'INT', 'POINT'); at.data.foreach_set('value', lab)       # the label rides through the splits (vertex order changes)
    for k_, (keys, side, da, dp, yaw) in enumerate(v.get('sever', ())):
        cur = np.zeros(len(body.data.vertices), np.int32); body.data.attributes['dink_sever'].data.foreach_get('value', cur)
        part = split_verts(body, cur == k_ + 1, 'part_%s_%s' % (keys[0], side))
        cut = boundary_centre(part)
        if cut is None:
            continue
        Pp = L.co(part); pc = Pp.mean(0); cy, sy = math.cos(yaw), math.sin(yaw); R = np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]]); mv = np.array([*(axis * da + perp * dp), 0.0])
        Pp = (Pp - pc) @ R.T + pc + mv; Pp[:, 2] -= Pp[:, 2].min() - 0.003; L.set_co(part, Pp); cut2 = (cut - pc) @ R.T + pc + mv; cut2[2] = max(cut2[2] - (cut[2] - 0.03), 0.02)
        parts.append(part); hi.append(part)
        for j, q in enumerate((cut, cut2)):
            r = 0.034 * s; q = np.array([q[0], q[1], max(q[2], r * 0.7)]); wounds.append((q, 0.16))
            both(lambda dense, q=q, r=r, j=j: lump('stump_%d_%d_%s' % (len(parts), j, dense), q, (r * 1.2, r * 1.2, r), v['seed'] + j, 4 if dense else 2, amp=0.4, freq=3.0, flat=0.003), flesh)
            dq = (q - (pc if j == 0 else pc + mv)); dq[2] = 0; dq = dq / max(np.linalg.norm(dq), 1e-6) * (-1 if j == 0 else 1)       # out of the stump
            both(lambda dense, q=q, dq=dq, j=j: L.tube('stumpbone_%d_%d_%s' % (len(parts), j, dense), np.array([q - dq * 0.02, q + dq * 0.035]), 0.010 * s, sides=10 if dense else 5), bone)
    for o, how, da, dp, yaw in props:
        Q = L.co(o); Q = (Q - (Q.min(0) + Q.max(0)) / 2) * s
        if how == 'flat':                            # its longest line along the ground, its thinnest side up
            e = np.linalg.svd(Q - Q.mean(0), full_matrices=False)[2]; e[2] = np.cross(e[0], e[1]); Q = Q @ e.T
        else:                                        # tipped over on its side by so many degrees
            t_ = math.radians(how); Q = Q @ np.array([[1, 0, 0], [0, math.cos(t_), -math.sin(t_)], [0, math.sin(t_), math.cos(t_)]]).T
        cy, sy = math.cos(a + yaw), math.sin(a + yaw); Q = Q @ np.array([[cy, -sy, 0], [sy, cy, 0], [0, 0, 1]]).T; Q[:, 2] -= Q[:, 2].min() - 0.003
        Q[:, :2] += c[:2] + (axis * da + perp * (1 if perp[1] < 0 else -1) * dp) * s; o.matrix_world.identity(); L.set_co(o, Q); o.hide_render = False; o.hide_viewport = False; parts.append(o); hi.append(o)       # dp > 0: towards the camera
    # ---- the body opened: the front cut away over a ragged patch, the edge turned in as raw flesh, and what lies inside
    bvh = bvh_of(body); body.data.materials.append(flesh); slot = len(body.data.materials) - 1
    for i, (ta, tp, ha, hb, turn, inside) in enumerate(v.get('open', ())):
        ha *= s; hb *= s; q = c[:2] + axis * ta * s + perp * tp * s; ang = a + turn; ca, sa_ = math.cos(ang), math.sin(ang); top = drop_on(bvh, q[0], q[1])
        if top is None:
            continue
        ztop = float(top[0][2]); zin = max(ztop * 0.38, 0.03 * s); seedi = v['seed'] + 10 * i

        def inside_patch(C, q=q, ca=ca, sa_=sa_, ha=ha, hb=hb, ztop=ztop, seedi=seedi):
            dx = C[:, 0] - q[0]; dy = C[:, 1] - q[1]; u = (dx * ca + dy * sa_) / ha; w_ = (-dx * sa_ + dy * ca) / hb
            rag = 1.0 + 0.28 * L.fbm(C * 38.0, seedi, 1.0, 3)
            return (u * u + w_ * w_ < rag * rag) & (C[:, 2] > ztop * 0.45)
        delete_faces(body, inside_patch); wounds.append((np.array([q[0], q[1], ztop]), max(ha, hb) + 0.10))
        both(lambda dense, q=q, ha=ha, hb=hb, ang=ang, zin=zin, seedi=seedi: lump('cavity_%d_%s' % (i, dense), (q[0], q[1], zin * 0.6), (ha * 1.15, hb * 1.25, zin * 0.9), seedi, 4 if dense else 2, amp=0.30, freq=2.6, rot=ang, flat=0.004), flesh)
        d_ = np.array([ca, sa_]); p_ = np.array([-sa_, ca])
        if 'ribs' in inside:                          # ribs across the opening, some snapped and standing up
            def ribs(dense, q=q, ha=ha, hb=hb, d_=d_, p_=p_, ztop=ztop, seedi=seedi):
                out = []; n = max(3, int(ha * 2 / (0.045 * s)))
                for r_ in range(n):
                    u = -0.8 + 1.6 * r_ / max(n - 1, 1); snapped = L._hash(r_, seedi, 1, 7) > 0.55; m_ = 12 if dense else 5; half = hb * (1.25 if not snapped else 0.75)
                    ws = np.linspace(-half, half * (1.0 if not snapped else 0.25), m_); base = q + d_ * u * ha
                    pts = np.array([[*(base + p_ * w_ + d_ * 0.012 * math.sin(w_ * 30 + r_)), ztop - 0.018 * s - 0.03 * s * (w_ / max(half, 1e-6)) ** 2 + (0.035 * s * (w_ + half) / (2 * half) if snapped else 0.0)] for w_ in ws])
                    out.append(L.tube('rib_%d_%d_%s' % (i, r_, dense), pts, np.linspace(0.0075, 0.0055, m_) * s, sides=8 if dense else 4))
                return out
            both(ribs, bone)
        if 'gut' in inside:                           # entrails pulled out over the side onto the ground
            def guts(dense, q=q, ha=ha, hb=hb, d_=d_, p_=p_, zin=zin, ztop=ztop, seedi=seedi):
                out = []; side_ = p_ if p_[1] < 0 else -p_                                   # towards the camera
                for j in range(4):
                    m_ = 70 if dense else 16; u = np.linspace(0, 1, m_); ph = seedi * 0.7 + j * 2.1; reach = (0.26 + 0.07 * j) * s + hb
                    st = q + d_ * (j - 1) * ha * 0.45; path = st[None, :] + np.outer(u * reach, side_) + np.outer(np.sin(u * 13.0 + ph) * 0.045 * s * u ** 0.5 + (j - 1) * 0.05 * s * u, d_)
                    rr = 0.0115 * s * (1 + 0.18 * np.sin(u * 50 + ph)); zz = np.maximum(ztop * 0.85 * (1 - np.clip(u * 2.4, 0, 1)) ** 2, 0.0) + rr + 0.004 * np.sin(u * 37 + ph)
                    for k_ in range(m_):                # ride over the body where it is still under the path
                        hsurf = drop_on(bvh, path[k_, 0], path[k_, 1]); zz[k_] = max(zz[k_], (float(hsurf[0][2]) + rr[k_] * 0.8) if (hsurf is not None and u[k_] > 0.12) else 0.0)
                    st_ = np.append(0.0, np.linalg.norm(np.diff(path, axis=0), axis=1))
                    for k_ in range(1, m_):             # it slides down the flank, it does not drop from it like a pole
                        zz[k_] = max(zz[k_], zz[k_ - 1] - 1.7 * st_[k_])
                    out.append(L.tube('gut_%d_%d_%s' % (i, j, dense), np.column_stack([path, zz]), rr, sides=12 if dense else 6))
                return out
            both(guts, gut)
    lab_, n_ = islands(body); Pb = L.co(body); cnt = np.bincount(lab_, minlength=n_); cloth = np.zeros(len(Pb), int); ms = {i: 40 if 'Outfit' in m.name else 160 for i, m in enumerate(body.data.materials) if m and ('Outfit' in m.name or 'Skin' in m.name)}      # a pouch or button of the outfit stays
    for p in body.data.polygons:
        if p.material_index in ms:
            cloth[list(p.vertices)] = ms[p.material_index]
    scrap = np.zeros(len(Pb), bool)                  # a shred of cloth cut free by the opening would hang in the air
    for i in np.nonzero(cnt < 160)[0]:
        m_ = lab_ == i; q = Pb[m_].mean(0)
        if cnt[i] < cloth[m_].min() and any(np.linalg.norm(q - w_) < r_ + 0.06 for w_, r_ in wounds):
            scrap |= m_
    if scrap.any():
        bpy.data.objects.remove(split_verts(body, scrap, 'scrap')); print('SCRAPS', name, int(scrap.sum()), 'vertices')
    torn_rim(body, 0.016 * s, slot, seed=v['seed'], near=[(np.array(q_), r_ + 0.06) for q_, r_ in wounds] if v.get('coat') else None)
    # ---- blood round the wounds, soaked in where the body lies in the pool, a few thrown spots: the clothes keep their colour
    for m in list(body.data.materials) + [p.data.materials[0] for p in parts if p.data.materials]:
        ensure_principled(m)
        if v.get('hair') and '_Hair' in m.name:
            m['dink_tint'] = list(v['hair'])
        if any(n.type == 'TEX_IMAGE' and n.image and n.image.name.upper().split('.')[0].endswith('_BC') for n in m.node_tree.nodes) and not m.get('dink_bloodied') and 'Eyes' not in m.name:
            bloody(m, wounds or [(np.array([c[0], c[1], 0.1]), 0.2)], ground=0.07 * s, amount=1.0, spatter=0.63, drench=v.get('drench', 0.17), char=v.get('char', 0.0), vivid=v.get('vivid'), living=True); m['dink_bloodied'] = True      # soaked in patches, as the pictures are red in patches
    extra_pts = None
    if v.get('pole'):
        side = perp * (1 if perp[1] < 0 else -1); p0 = c[:2] + axis * 0.80 * s + side * 0.34 * s; p1 = c[:2] - axis * 0.90 * s + side * 0.42 * s; wood = m_pole('pole_' + name)

        def pole(dense):
            n = 40 if dense else 6; pts = np.array([[*(p0 + (p1 - p0) * t_), 0.020 + 0.003 * math.sin(t_ * 9)] for t_ in np.linspace(0, 1, n)]); return L.tube('pole_%s' % dense, pts, 0.015 * s, sides=14 if dense else 6)

        def blade(dense):
            m2 = 24 if dense else 7; r = 0.21 * s; cen = p0 + axis * 0.02 - side * r; bl = np.array([[*(cen + r * (math.cos(t_) * side + math.sin(t_) * axis)), 0.012] for t_ in np.linspace(0, 2.3, m2)]); return L.tube('sickle_%s' % dense, bl, np.linspace(0.014, 0.003, m2) * s, sides=8 if dense else 4)
        both(pole, wood); both(blade, m_iron('iron_' + name)); extra_pts = np.array([p0 + (p1 - p0) * t_ for t_ in np.linspace(0, 1, 30)])
        bloody(wood, [(np.array([c[0], c[1], 0.0]), 0.6 * s)], ground=0.03, amount=0.9, spatter=0.5)
    if prev:
        for o in lo_x:
            o.hide_render = True
        preview(hi, name, [dict(az=0, el=52, fill=1.0, lens=60), dict(az=-35, el=24, fill=1.6, lens=70), dict(az=150, el=30, fill=1.6, lens=70)]); return
    if refit:
        source = L.dup(body,asset+'_source')
        source.hide_render = False
        parts_lo = [source]+[L.dup(part,part.name+'_copy') for part in parts]+lo_x
        return refit(name,L.join(parts_lo,asset+'_source'),hi)
    lo_parts = [L.dup(p_, p_.name + '_lo') for p_ in parts]; lo = body_lo(body, lo_parts + lo_x, asset + '_lo', big=('Hair', 'Eyes'))
    allp = np.vstack([L.co(body)] + [L.co(p_) for p_ in parts]); xp = np.vstack([L.co(p_)[::7, :2] for p_ in parts] + ([extra_pts] if extra_pts is not None else [])) if (parts or extra_pts is not None) else None
    sheet, size = person_pool(allp, c, v['seed'], pool=1.0, extra_pts=xp, fit_m=foot_m, sprite=v.get('spr'), colours=v.get('pool_rgb'), under=v.get('pool_under', False), stamp_fill=v.get('pool_fill', 0)); cfiles = write_sheet(sheet, outdir, name + '_Pool'); card = sheet_card(name + '_Pool', size, cfiles)
    weak = ('The body is the rigged %s of PhotorealPass/Unclaimed posed by rule (limbs aimed into the plane of the back and sunk to the ground, no cloth simulation: the clothes follow the skin weights), baked again onto one %d px atlas, so face, hands and hair are softer than on the living character and the hair is a hard cut-out. '
            'The openings are cut by a ragged ellipse and their inside is a displaced lump of muscle with plain rib rods and three loops of gut: no organs, no anatomy beyond that; severed ends are a lump and a rod of bone. '
            'Scaled by %.2f to keep body and pool inside the %.2f m footprint of the 1997 picture. The pool, the drops and the soaked fringe are a flat alpha-tested card 6 mm above the ground. Static.' % (v['who'], 2048, s, foot_m))
    finish(asset, 'prop', outdir, v['fams'], v['dresses'], weak, body=lo, hi=hi, card=(card, cfiles), px=2048, ss=2, alpha=True, extrude=0.005, maxdist=0.02, third_party=PEOPLE_TP,
           extra={'derived_from': 'Unclaimed/%s/%s (%s LOD0), posed dead, opened, bloodied and baked again' % v['rig'], 'sprite_footprint_m': foot_m, 'body_scale': round(s, 3), 'pool_extent_m': round(sheet.get('extent_m', 0.0), 2), 'pool_area_m2': round(sheet.get('area_m2', 0.0), 2), 'sprite_red_area_m2': round(sheet.get('sprite_red_m2', 0.0), 2),
                  'gore_in_mesh': 'opened body with flesh rims, ribs and entrails as the picture shows, severed parts with stumps, blood round the wounds; pool card with drops and a soaked fringe (no companion decal)', 'pool_card_m': size})



def m_pole(name='pole'):
    t = L.NT(name); g = t.mapping(t.obj, scale=(3, 60, 60)); n = t.noise(8, 5, 0.6, vec=g); col = t.mix(n, (0.16, 0.085, 0.04), (0.34, 0.20, 0.10))
    t.set(base=col, rough=0.62, normal=t.bump(n, 0.3, 0.001)); return t.mat


def m_iron(name='iron_blade'):
    t = L.NT(name); n = t.noise(40, 4, 0.6); col = t.mix(n, (0.20, 0.21, 0.23), (0.42, 0.44, 0.47)); t.set(base=col, rough=t.maprange(n, 0.3, 0.7, 0.3, 0.5), metal=1.0, normal=t.bump(n, 0.2, 0.0006)); return t.mat


# ================================================================================================ the knight
def lay_down(ob, yaw=0.0, axis='X', angle=-90.0):
    """turn the standing mesh onto its back, resting on z = 0, centred"""
    ob.matrix_world = Matrix.Rotation(math.radians(yaw), 4, 'Z') @ Matrix.Rotation(math.radians(angle), 4, axis); L.apply_xf(ob)
    P = L.co(ob); c = (P.min(0) + P.max(0)) / 2; c[2] = P[:, 2].min(); ob.matrix_world = Matrix.Translation(tuple(-c)); L.apply_xf(ob); return ob


def islands(ob):
    bm = bmesh.new(); bm.from_mesh(ob.data); bm.verts.ensure_lookup_table(); lab = np.full(len(bm.verts), -1); k = 0
    for v in bm.verts:
        if lab[v.index] >= 0:
            continue
        st = [v]; lab[v.index] = k
        while st:
            x = st.pop()
            for e in x.link_edges:
                w = e.other_vert(x)
                if lab[w.index] < 0:
                    lab[w.index] = k; st.append(w)
        k += 1
    bm.free(); return lab, k


def splinters(name, tip, axis, r, seed, long=0.11, n=8):
    """the torn end of a snapped pole: long thin slivers of uneven length standing round the break"""
    rg = np.random.default_rng(seed); ax = np.asarray(axis, float); ax /= np.linalg.norm(ax); e = np.cross(ax, [0.3, 0.9, 0.2]); e /= np.linalg.norm(e); f = np.cross(ax, e); V, F = [], []
    for i in range(n):
        a = 2 * math.pi * (i + rg.uniform(-.25, .25)) / n; q = r * (0.62 if i % 3 else 0.25); m = tip + (e * math.cos(a) + f * math.sin(a)) * q; h = long * rg.uniform(0.18, 1.0); w = r * rg.uniform(0.38, 0.60); k = len(V)
        for j in range(3):
            b = a + 2 * math.pi * j / 3; V.append(m + (e * math.cos(b) + f * math.sin(b)) * w - ax * 0.012)
        V.append(m + ax * h + (e * math.cos(a) + f * math.sin(a)) * r * rg.uniform(-.1, .5)); F += [(k, k + 1, k + 3), (k + 1, k + 2, k + 3), (k + 2, k, k + 3)]
    me = bpy.data.meshes.new(name); me.from_pydata([tuple(v) for v in V], [], F); me.update(); ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob); return ob


def knight(prev=False):
    name = 'Corpse_Knight'; asset = 'SM_%s_PR' % name; outdir = os.path.join(CORP, name)
    arm, kd = open_src(('npc_knight_blue', 'Knight'), 'SK_Knight_PR.blend'); src = bpy.data.objects['SK_Knight_PR_LOD0']
    # the halberd is skinned to the right hand: its islands reach above the helmet in the rest pose
    lab, k = islands(src); P0 = L.co(src); names = [g.name for g in src.vertex_groups]; gi = names.index('hand_r'); hw = np.array([max([g.weight for g in v.groups if g.group == gi] or [0.0]) for v in src.data.vertices])
    hal = np.zeros(len(P0), bool)
    for i in range(k):
        m = lab == i
        if hw[m].mean() > 0.5 and (P0[m, 2].max() > 1.8 or np.ptp(P0[m, 2]) > 1.2):
            hal |= m
    shaft_isl = max(range(k), key=lambda i: np.ptp(P0[lab == i, 2]) if hal[lab == i].all() else -1.0); is_shaft = lab == shaft_isl
    for i in range(k):                                                       # the iron foot of the pole goes with the pole
        if hw[lab == i].mean() > 0.5 and P0[lab == i, 2].max() < 0.5:
            is_shaft |= lab == i; hal |= lab == i
    # dead weight on his back (+Y is down): feet fall outwards, one knee stands a little, arms lie on the ground beside him
    down = np.percentile(P0[~hal & (P0[:, 2] > 1.0) & (np.abs(P0[:, 0]) < 0.2)][:, 1], 99)
    world_rot(arm, 'thigh_l', 'Z', 38); world_rot(arm, 'thigh_r', 'Z', -24); world_rot(arm, 'head', 'Z', 30)

    def lay(bone, child, out, up):
        """the bone lies `out` degrees away from the feet, its far joint `up` metres above the ground"""
        h = np.array(bone_pos(arm, bone)); L_ = np.linalg.norm(np.array(bone_pos(arm, child)) - h); dy = float(np.clip((down - up) - h[1], -0.95 * L_, 0.95 * L_)); flat = math.sqrt(L_ * L_ - dy * dy); a = math.radians(out)
        aim(arm, bone, (math.sin(a) * flat, dy, -math.cos(a) * flat))
    for bone, child, out, up in [('thigh_l', 'calf_l', 15, .10), ('calf_l', 'foot_l', 13, .075), ('thigh_r', 'calf_r', -13, .24), ('calf_r', 'foot_r', -9, .075),
                                 ('upperarm_l', 'lowerarm_l', 58, .075), ('lowerarm_l', 'hand_l', 84, .065), ('upperarm_r', 'lowerarm_r', -48, .075), ('lowerarm_r', 'hand_r', -98, .065)]:
        lay(bone, child, out, up)
    skin, W = posed_copy(src, 'knight'); drop_everything_but([skin]); mat = skin.data.materials[0]
    ensure_principled(mat); worn_steel(mat, os.path.join(kd, 'T_Knight_PR_Silver_BC.png'), grime_k=0.34, tar_k=0.42, dent_k=0.35)      # sprite 275: grey-brown steel, not a red harness
    lay_down(skin, 0.0); P = L.co(skin); headw = W['head'] > 0.5; c0 = P[~hal].mean(0); hd = P[headw].mean(0) - c0
    spin_z([skin], mesh_dir(204) - math.atan2(hd[1], hd[0]), pivot=c0[:2]); P = L.co(skin); off = np.array([*(P[~hal][:, :2].min(0) + P[~hal][:, :2].max(0)) / 2, P[~hal][:, 2].min()]); P -= off
    ext = float(max(np.ptp(P[~hal][:, 0]), np.ptp(P[~hal][:, 1]))); s = min(1.0, (FOOT['Corpse_Knight'] - 0.10) / ext); print('FIT knight extent %.2f m -> scale %.3f' % (ext, s)); P *= s; L.set_co(skin, P)
    chest = P[(W['spine_03'] > 0.5) & ~hal].mean(0); ctop = P[(W['spine_03'] > 0.5) & ~hal][:, 2].max(); c = P[~hal].mean(0); a = mesh_dir(204); axis = np.array([math.cos(a), math.sin(a)])
    # take the halberd apart: the shaft is replaced by a snapped one standing in the chest; the head is laid flat in the blood
    head_m = hal & ~is_shaft; shaft_ax = P[is_shaft]; u, s_, vt = np.linalg.svd(shaft_ax - shaft_ax.mean(0), full_matrices=False); sa = vt[0]
    if (P[head_m].mean(0) - shaft_ax.mean(0)) @ sa < 0:
        sa = -sa
    hpart = split_verts(skin, head_m, 'halberd_head'); junk = split_verts(skin, _mask_after(is_shaft, head_m), 'old_shaft'); bpy.data.objects.remove(junk)
    Ph = L.co(hpart); hc = Ph.mean(0); u, s_, vt = np.linalg.svd(Ph - hc, full_matrices=False); nb = vt[2]                 # the blade is flat: its thin direction becomes up
    nb = nb - sa * (nb @ sa); nb /= np.linalg.norm(nb); e2 = np.cross(nb, sa); src_f = np.stack([sa, e2, nb], 1)
    side = np.array([-axis[1], axis[0]]); side = side if side[1] < 0 else -side                                               # towards the camera
    dgo = np.array([*(axis * -0.25 + side * 0.97), 0.0]); dgo /= np.linalg.norm(dgo); dst_f = np.stack([dgo, np.cross([0, 0, 1.0], dgo), [0, 0, 1.0]], 1); Rm = dst_f @ src_f.T
    tgt = np.array([*(c[:2] - axis * 0.42 + side * 0.50), 0.0]); Ph = (Ph - hc) @ Rm.T; Ph += tgt - np.array([0, 0, Ph[:, 2].min() - 0.010]); L.set_co(hpart, Ph)
    # blood where it would be: welling round the wound, run down the plates from it, soaked where the harness lies in the pool, a few thrown spots
    wound = np.array([chest[0], chest[1], ctop])
    bloody(mat, [(wound, 0.32), (np.array([c[0], c[1], 0.02]), 0.34)], ground=0.10, amount=1.0, spatter=0.66, use_link=True, runs=(wound, 0.60), living=True, patch=0.95); hi_g, lo_g = [], []
    hpart.data.materials.clear(); hpart.data.materials.append(mat)
    wood = m_pole('shaft'); bloody(wood, [(np.array([chest[0], chest[1], ctop]), 0.45)], ground=0.03, amount=1.0, spatter=0.55); fl = m_flesh('entry', k=2.5); hi = [skin, hpart]; lo_x = []
    lean = np.array([0.10, -0.06, 1.0]); lean /= np.linalg.norm(lean); base = np.array([chest[0], chest[1], ctop - 0.07]); q0 = float(((Ph - tgt) @ dgo).min()); stub0 = tgt + dgo * (q0 + 0.03) + np.array([0, 0, 0.022]); stub1 = tgt - dgo * 0.62 + np.array([0, 0, 0.020])
    for dense in (True, False):
        n = 30 if dense else 5; t = np.linspace(0, 1, n); pts = base[None, :] + np.outer(t * 0.98, lean); rr = np.full(n, 0.0165)
        if dense:
            pts[-3:, :2] += RNG.normal(0, 0.004, (3, 2))
        s1 = L.tube('shaft_up_' + str(dense), pts, rr, sides=14 if dense else 7)
        pts2 = np.array([stub0 + (stub1 - stub0) * q for q in np.linspace(0, 1, 12 if dense else 3)]); r2 = np.full(len(pts2), 0.0165); s2 = L.tube('shaft_stub_' + str(dense), pts2, r2, sides=14 if dense else 7)
        en = lump('entry_' + str(dense), (chest[0], chest[1], ctop - 0.006), (0.060, 0.050, 0.016), 9, 4 if dense else 2, amp=0.35, freq=3.0)
        j1 = splinters('snap_up_' + str(dense), pts[-1], lean, 0.0165, 5); j2 = splinters('snap_stub_' + str(dense), pts2[-1], pts2[-1] - pts2[-2], 0.0165, 8)
        if dense:
            L.assign(j1, wood); L.assign(j2, wood); hi += [j1, j2]; L.assign(s1, wood); L.assign(s2, wood); L.assign(en, fl); hi += [s1, s2, en]
        else:
            for o in (s1, s2, en, j1, j2):
                unwrap(o)
            lo_x += [s1, s2, en, j1, j2]
    if prev:
        for o in lo_x:
            o.hide_render = True
        preview(hi, name, [dict(az=0, el=52, fill=1.15, lens=60), dict(az=-35, el=24, fill=1.15, lens=70), dict(az=150, el=30, fill=1.15, lens=70), dict(az=20, el=85, fill=1.15, lens=70)]); return
    hl = L.dup(hpart, 'head_lo'); lo = body_lo(skin, [hl] + lo_x, asset + '_lo')
    foot_x = np.vstack([np.array([tgt[:2] + dgo[:2] * q for q in np.linspace(-0.6, 0.25, 12)])])
    # 16 Nov: the pool in the bright red of picture 275 (the default pool colours were darker than 1997). 23 Nov: one flat bright red read as
    # paint in the game; GS.FRESH_1997 with look 'fresh' keeps that red where the blood is thin and goes deep where it is thick.
    sheet, size = person_pool(L.co(skin), c, 275, pool=1.0, extra_pts=foot_x, fit_m=FOOT['Corpse_Knight'], sprite='275_01',
                              colours=dict(GS.FRESH_1997, look='fresh', deep_m=0.11, soak_rim=0.09)); cfiles = write_sheet(sheet, outdir, name + '_Pool'); card = sheet_card(name + '_Pool', size, cfiles)      # soak_rim: the edge wicks into the dirt (kind 'soak', 23 Nov review)
    if os.environ.get('DINK_POOL_ONLY'):             # look iterations: the pool sheet alone (same body, same card, no bake)
        print('POOL ONLY: wrote', cfiles); return
    weak = ('The knight is the plate harness of Unclaimed/npc_knight_blue (silver set) with procedural wear (grime, scratches, dents as a bump): closed plates over mail, nobody inside; the wound is a ring of raw flesh round the shaft. '
            'The halberd head is the knight\'s own, laid flat; the shafts are plain turned poles, each snapped into a handful of slivers. The pool, drops and mist are a flat alpha-tested card 6 mm above the ground. Static.')
    finish(asset, 'prop', outdir, ['corpse_knight', '275 people/knight/red/death-'], 'the knight dead on his back in worn steel plate, lying in his blood, drops thrown round it, the snapped shaft of his halberd standing in his chest and its head lying in the blood beside him',
           weak, body=lo, hi=hi, card=(card, cfiles), px=2048, ss=2, alpha=False, third_party=('park_dirt (render ground)',), card_kind='soak',
           extra={'derived_from': 'Unclaimed/npc_knight_blue/Knight (SK_Knight_PR LOD0, silver set), posed, worn, the halberd broken, bloodied and baked again', 'sprite_footprint_m': FOOT['Corpse_Knight'], 'pool_extent_m': round(sheet['extent_m'], 2), 'pool_area_m2': round(sheet['area_m2'], 2), 'sprite_red_area_m2': round(sheet['sprite_red_m2'], 2), 'gore_in_mesh': 'blood welling round the wound and run down the plates, soaked underside, entry wound, pool with thrown drops and mist (no companion decal)', 'pool_card_m': size})


def _mask_after(mask, removed):
    """a per-vertex mask of the mesh after the vertices of `removed` were split away (vertex order is kept)"""
    return mask[~removed]


# ================================================================================================ sheets without a body
SHEETS = {
    # sprite 187: a splat with a wet middle; 188 / 189: thrown drops (to the left / to the right); frame 4 of both: a band of drops
    'Blood_Splat_A': dict(kind='blood', size=1.6, fams=['blood_splat', '187 effects/spurt/spurt-'], kw=dict(pools=[(0, 0, 0.30, 0.17, 0.2, [(0.3, 0.3, 0.14), (2.8, 0.25, 0.18)])], n_drops=170, reach=0.40, casts=7, mist=500), seed=1871,
                          dresses='blood thrown on the ground: a wet splat with drops and streaks round it'),
    'Blood_Splat_B': dict(kind='blood', size=1.6, fams=['blood_splat', '187 effects/spurt/spurt-'], kw=dict(pools=[(-0.1, 0, 0.22, 0.13, 1.1, [(4.0, 0.3, 0.2)]), (0.22, 0.08, 0.12, 0.08, 0.4, [])], n_drops=190, reach=0.42, casts=6, mist=500), seed=1872,
                          dresses='blood thrown on the ground: two run-together splats with drops round them'),
    'Blood_Drops_A': dict(kind='blood', size=1.6, fams=['blood_splat', '188 effects/spurt/sprtl-', '189 effects/spurt/sprtr-'], kw=dict(pools=[(0, 0, 0.07, 0.05, 0.3, [])], n_drops=230, reach=0.55, casts=9, mist=600, drop_r=(0.005, 0.034)), seed=1881,
                          dresses='blood thrown on the ground: scattered drops and cast-off lines, no pool'),
    'Blood_Drops_B': dict(kind='blood', size=1.6, fams=['blood_splat', '188 effects/spurt/sprtl-', '189 effects/spurt/sprtr-'], kw=dict(pools=[(0.05, -0.05, 0.09, 0.05, 2.0, [])], n_drops=210, reach=0.55, casts=11, mist=600, drop_r=(0.005, 0.036)), seed=1891,
                          dresses='blood thrown on the ground: scattered drops and cast-off lines, no pool'),
    # picture 158, rebuilt 16 Nov 2026 as holes burnt THROUGH (gore_sheets.pit_sheet + the importer's `pit` material + modelled splinters and charcoal)
    'Burn_Hole_A': dict(kind='pit', size=1.5, fams=['burn_hole_decal', '158 struct/details/damage/hole-'], kw=dict(r=0.27, spikes=20), seed=1581, dresses='a hole burnt through the floor: black void, the charred cut face of the planks, alligator char, ash, burn tongues, scorch'),
    'Burn_Hole_B': dict(kind='pit', size=1.5, fams=['burn_hole_decal', '158 struct/details/damage/hole-'], kw=dict(r=0.25, spikes=24, aspect=1.2, rot=0.6), seed=1582, dresses='a hole burnt through the floor, slightly drawn out'),
    'Burn_Hole_C': dict(kind='pit', size=2.2, fams=['burn_hole_decal', '158 struct/details/damage/hole-'], kw=dict(r=0.30, spikes=20, centres=[(-0.26, 0.30, 1.0), (0.24, -0.28, 1.1)], spike_len=(0.5, 1.4)), seed=1583, dresses='two holes burnt through the floor, run together (picture 3)'),
    # the same two holes burnt through a WALL (S001_P49: 1997 draws it on the front wall face): stands upright, pivot on the wall face at the floor, soot climbing above it
    'Burn_Hole_Wall': dict(kind='pit', size=2.0, fams=['burn_hole_decal', '158 struct/details/damage/hole-'], kw=dict(r=0.21, spikes=18, centres=[(-0.17, -0.38, 1.0), (0.16, -0.62, 1.1)], spike_len=(0.4, 1.1), wall=True, plume=1.0), seed=1584,
                           wall=dict(centre_z=1.35, depth=0.10, below=0.30), dresses='two holes burnt through a plastered wall, run together (picture 3), soot climbing the wall above them'),
}


def pit_card(name, size, files, sh, seed, z=0.006, wall=None):
    """A burnt-through hole as one mesh: the sheet's card, and on it what is NOT flat: splintered, charred plank ends standing over the
    void's rim and (on a floor) lumps of charcoal lying round it. All of it borrows its colour from charred texels of the sheet.
    `wall` stands the whole thing upright (+Y is the room side, the sheet's up is +Z, pivot on the wall face at the floor)."""
    rng = np.random.default_rng(seed); px = sh['void'].shape[0]; h = size / 2; V = []; F = []; UV = []
    zc = wall['centre_z'] if wall else 0.0
    P = (lambda x, y, zl: (x, zl, zc + y)) if wall else (lambda x, y, zl: (x, y, zl))

    def add(verts, faces, uvs):
        base = len(V); V.extend(P(*v) for v in verts); UV.extend(uvs); F.extend(tuple(base + i for i in (f[::-1] if wall else f)) for f in faces)      # upright: the mapping mirrors, so the winding turns
    add([(-h, -h, z), (h, -h, z), (h, h, z), (-h, h, z)], [(0, 1, 2, 3)], [(0, 0), (1, 0), (1, 1), (0, 1)])
    base = len(V); V.extend([(-0.004, -0.004, 0.0), (0.004, -0.004, 0.0), (0.0, 0.004, 0.0)]); UV.extend([(0.002, 0.002)] * 3); F.append((base, base + 1, base + 2))      # the anchor: lowest point at z = 0
    xy = lambda i, j: (((j + 0.5) / px - 0.5) * size, (0.5 - (i + 0.5) / px) * size); uvof = lambda i, j: ((j + 0.5) / px, 1.0 - (i + 0.5) / px)
    void = sh['void']; ci, cj = np.nonzero((sh['char'] > 0.95) & (sh['ash'] < 0.1) & (sh['near'] < 0.3)); k = px / size

    def char_uv():
        n = rng.integers(len(ci)); return uvof(ci[n], cj[n])
    # ---- splinters: where the planks broke off, charred fibres stand out over the void, each a thin wedge rising a little
    vb = GS.blur(void, 0.004 * k); gy, gx = np.gradient(GS.blur(void, 0.012 * k)); ei, ej = np.nonzero((vb > 0.40) & (vb < 0.60)); n_spl = int(60 * float(void.mean()) / 0.10 * (size / 1.5) ** 2 * 0.55) + 14
    for n in rng.choice(len(ei), size=min(n_spl, len(ei)), replace=False):
        i, j = ei[n], ej[n]; d = np.array([gx[i, j], -gy[i, j]]); nd = float(np.linalg.norm(d))
        if nd < 1e-6:
            continue
        a = math.atan2(d[1], d[0]) + rng.normal(0, 0.45); d = np.array([math.cos(a), math.sin(a)]); sd = np.array([-d[1], d[0]])
        Ls = rng.uniform(0.022, 0.075) * (1.6 if rng.random() < 0.15 else 1.0); w = rng.uniform(0.005, 0.014); t = rng.uniform(0.003, 0.007); tilt = math.radians(rng.uniform(3, 30))
        b = np.array(xy(i, j)) - d * 0.012; tip = b + d * (0.012 + Ls * math.cos(tilt)); zt = z + Ls * math.sin(tilt); z0 = z + 0.0004
        u0, v0 = char_uv(); du = 0.5 * Ls / size
        add([(b[0] - sd[0] * w / 2, b[1] - sd[1] * w / 2, z0), (b[0] + sd[0] * w / 2, b[1] + sd[1] * w / 2, z0), (b[0] + sd[0] * w / 2, b[1] + sd[1] * w / 2, z0 + t), (b[0] - sd[0] * w / 2, b[1] - sd[1] * w / 2, z0 + t),
             (tip[0], tip[1], zt), (tip[0], tip[1], zt + t * 0.3)],
            [(3, 2, 5), (0, 4, 1), (0, 3, 5, 4), (1, 4, 5, 2), (0, 1, 2, 3)],
            [(u0, v0), (u0, v0 + 0.004), (u0 + 0.002, v0 + 0.004), (u0 + 0.002, v0), (u0 + du, v0 + 0.002), (u0 + du, v0 + 0.003)])
    # ---- charcoal: blocks broken off the rim, lying on the char and thrown a little way out (a floor only)
    if not wall:
        cover = sh['cover']; oi, oj = np.nonzero((cover > 0.5) & (void < 0.2)); made = 0
        while made < int(46 * (size / 1.5) ** 2 * 0.6 + 12):
            if rng.random() < 0.7:
                n = rng.integers(len(oi)); x, y = xy(oi[n], oj[n]); x += rng.normal(0, 0.02); y += rng.normal(0, 0.02)
            else:
                n = rng.integers(len(oi)); x, y = xy(oi[n], oj[n]); a = rng.uniform(0, 2 * math.pi); r_ = rng.uniform(0.03, 0.16); x += math.cos(a) * r_; y += math.sin(a) * r_
            i = int(np.clip((0.5 - y / size) * px, 0, px - 1)); j = int(np.clip((x / size + 0.5) * px, 0, px - 1))
            if void[i, j] > 0.2 or abs(x) > h * 0.96 or abs(y) > h * 0.96:
                continue
            sx, sy, sz = rng.uniform(0.004, 0.013), rng.uniform(0.004, 0.010), rng.uniform(0.003, 0.009); yaw = rng.uniform(0, math.pi); c_, s_ = math.cos(yaw), math.sin(yaw); u0, v0 = char_uv(); vs = []; us = []
            for q, (ax, ay, az) in enumerate([(-1, -1, 0), (1, -1, 0), (1, 1, 0), (-1, 1, 0), (-1, -1, 1), (1, -1, 1), (1, 1, 1), (-1, 1, 1)]):
                jx, jy, jz = rng.uniform(0.7, 1.15, 3); px_, py_ = ax * sx * jx * (0.8 if az else 1.0), ay * sy * jy * (0.8 if az else 1.0)
                vs.append((x + px_ * c_ - py_ * s_, y + px_ * s_ + py_ * c_, z + 0.0003 + az * sz * 2 * jz)); us.append((u0 + ax * 0.004, v0 + (ay + az) * 0.003))
            add(vs, [(4, 5, 6, 7), (0, 1, 5, 4), (1, 2, 6, 5), (2, 3, 7, 6), (3, 0, 4, 7)], us); made += 1
    ob = L.new_obj(name, V, F, smooth=False); uv = ob.data.uv_layers.new(name='UVMap')
    for lp in ob.data.loops:
        uv.data[lp.index].uv = UV[lp.vertex_index]
    L.assign(ob, L.game_material('MI_' + name, files, alpha='CLIP')); return ob


def sheet_asset(name):
    v = SHEETS[name]; asset = 'SM_%s_PR' % name; outdir = os.path.join(CORP, name); L.reset()
    if v['kind'] == 'pit':
        wall = v.get('wall'); sh = GS.pit_sheet(2048, v['size'], v['seed'], **v['kw']); files = write_sheet(sh, outdir, name); card = pit_card(name, v['size'], files, sh, v['seed'] + 7, wall=wall)
        weak = ('A flat alpha-tested card 6 mm above the ' + ('wall face' if wall else 'floor') + ' with modelled splinters' + ('' if wall else ' and charcoal lumps') + ' on it: nothing is cut out of the ' + ('wall' if wall else 'floor')
                + ' itself. The depth (the cut face of the far side, the dark below) is drawn by the `pit` material of the kit importer from the view direction; it assumes one depth for the whole hole, and its far face has no texture of its own. '
                'The scorch fades by a per-frame dither (needs temporal anti-aliasing to look soft). The Blender renders show the flat sheet without that shader.')
        pit = {'wall_uv': round((wall['depth'] if wall else 0.045) / v['size'], 5), 'floor_uv': round((wall['below'] if wall else 0.16) / v['size'], 5)}
        finish(asset, 'prop_small', outdir, v['fams'], v['dresses'], weak, card=(card, files), card_kind='pit', card_pit=pit, third_party=('park_dirt (render ground)',),
               beauty=dict(az=0, el=55 if not wall else 8, fill=1.0, lens=60), close=dict(az=-30, el=22 if not wall else 5, fill=1.8, lens=70),
               extra={'pool_card_m': v['size'], 'derived_from': 'tools/gore_sheets.py pit_sheet (numpy and PIL, no scan)', 'pit': pit, **({'stands_on_wall': wall} if wall else {})})
        return
    sh = GS.blood_sheet(1024, v['size'], v['seed'], **v['kw']) if v['kind'] == 'blood' else GS.scorch_sheet(1024, v['size'], v['seed'], **v['kw'])
    files = write_sheet(sh, outdir, name); card = sheet_card(name, v['size'], files, anchor=True)
    weak = ('A flat alpha-tested card 6 mm above the ground: the outline is a hard cut-out, nothing soaks into the ground or stains grass blades, and it does not follow uneven ground. '
            + ('The wet look is roughness and a thin normal relief only.' if v['kind'] == 'blood' else 'Depth is painted for the fixed play camera (the far wall of the hole, the plank ends, the dark below): from the side or from the north it is flat.'))
    finish(asset, 'prop_small', outdir, v['fams'], v['dresses'], weak, card=(card, files), third_party=('park_dirt (render ground)',), beauty=dict(az=0, el=55, fill=1.0, lens=60), close=dict(az=-30, el=22, fill=1.8, lens=70),
           extra={'pool_card_m': v['size'], 'derived_from': 'tools/gore_sheets.py (numpy and PIL, no scan)'})


def vattr(ob, name, arr=None):
    """a per-vertex number that survives cuts, splits and subdivision (the skin weights do not: vertex groups are cleared by posed_copy)"""
    a = ob.data.attributes.get(name)
    if arr is not None:
        a = a or ob.data.attributes.new(name, 'FLOAT', 'POINT'); a.data.foreach_set('value', np.asarray(arr, dtype=np.float32)); return None
    out = np.zeros(len(ob.data.vertices), dtype=np.float32)
    if a is not None:
        a.data.foreach_get('value', out)
    return out


def membrane(mat, root, tip):
    """the wing lying on the ground: the membrane (the greener part of the baked colour) keeps its grey-green at the root and goes to the
    flesh tan of picture 216 towards the tip, dark in the creases (vertex attribute `crease` of the dense wing), veined. Leaves the result
    on Base Color for bloody(use_link=True)."""
    nt = mat.node_tree; Lk = nt.links; b = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED'); bc = next(n for n in nt.nodes if n.type == 'TEX_IMAGE' and n.image and n.image.name.upper().split('.')[0].endswith('_BC'))

    def node(typ, **kw):
        n = nt.nodes.new(typ)
        for k_, v in kw.items():
            setattr(n, k_, v)
        return n

    def mth(op, a, b_=None, clamp=False):
        n = node('ShaderNodeMath', operation=op, use_clamp=clamp)
        for i, v in enumerate((a, b_)):
            if v is None:
                continue
            if isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                Lk.new(v, n.inputs[i])
        return n.outputs[0]

    def mixc(fac, a, c2):
        n = node('ShaderNodeMix', data_type='RGBA')
        for i, v in ((0, fac), (6, a), (7, c2)):
            if isinstance(v, tuple):
                n.inputs[i].default_value = v + (1,)
            elif isinstance(v, (int, float)):
                n.inputs[i].default_value = v
            else:
                Lk.new(v, n.inputs[i])
        return n.outputs[2]
    geo = node('ShaderNodeNewGeometry'); sc = node('ShaderNodeSeparateColor'); Lk.new(bc.outputs[0], sc.inputs[0])
    green = mth('MULTIPLY', mth('SUBTRACT', sc.outputs[1], mth('MULTIPLY', sc.outputs[0], 1.04)), 14.0, clamp=True)          # 1 on the membrane, 0 on the brown arm and fingers
    d = np.asarray(tip, float) - np.asarray(root, float); ln = float(np.linalg.norm(d)); d /= ln
    sub = node('ShaderNodeVectorMath', operation='SUBTRACT'); Lk.new(geo.outputs['Position'], sub.inputs[0]); sub.inputs[1].default_value = tuple(float(v) for v in root)
    dot = node('ShaderNodeVectorMath', operation='DOT_PRODUCT'); Lk.new(sub.outputs[0], dot.inputs[0]); dot.inputs[1].default_value = tuple(float(v) for v in d)
    t = mth('DIVIDE', dot.outputs['Value'], ln, clamp=True)
    big = node('ShaderNodeTexNoise'); big.inputs['Scale'].default_value = 5.0; big.inputs['Detail'].default_value = 5.0; Lk.new(geo.outputs['Position'], big.inputs['Vector'])
    towards = mth('MULTIPLY', mth('ADD', mth('SUBTRACT', t, 0.36), mth('MULTIPLY', mth('SUBTRACT', big.outputs['Fac'], 0.5), 0.5)), 2.6, clamp=True)
    col = mixc(mth('MULTIPLY', towards, mth('ADD', mth('MULTIPLY', green, 0.6), 0.3)), bc.outputs[0], (0.50, 0.26, 0.17))                      # tan and pink towards the tip (216: 190, 150, 120)
    vor = node('ShaderNodeTexVoronoi', feature='DISTANCE_TO_EDGE'); vor.inputs['Scale'].default_value = 16.0; Lk.new(geo.outputs['Position'], vor.inputs['Vector'])
    vein = mth('MULTIPLY', mth('MULTIPLY', mth('SUBTRACT', 0.05, vor.outputs['Distance']), 22.0, clamp=True), green)
    col = mixc(mth('MULTIPLY', vein, 0.42), col, (0.10, 0.045, 0.035))
    cr = node('ShaderNodeAttribute'); cr.attribute_name = 'crease'
    col = mixc(mth('MULTIPLY', mth('MULTIPLY', cr.outputs['Fac'], green), 0.78), col, (0.035, 0.040, 0.028))                   # the folds are dark at the bottom
    # 23 Nov 2026, seen in the game on 158 and 238: with the baked colour as it is (sRGB 111, 127, 98) the wing is a cream-white kite in the sun; the dry-earth
    # screens are exposed about two stops up (the brown hide of sRGB 93, 68, 44 shows as orange). The membrane is laid in at 0.16 of its colour and matt (0.3 still showed sRGB 170-185 for the picture's 125-140)
    dk = node('ShaderNodeVectorMath', operation='SCALE'); Lk.new(col, dk.inputs[0]); dk.inputs['Scale'].default_value = 0.16
    col = mixc(green, col, dk.outputs[0]); Lk.new(col, b.inputs['Base Color'])
    r = b.inputs['Roughness']; m2 = node('ShaderNodeMix', data_type='FLOAT'); Lk.new(mth('MULTIPLY', green, 0.9), m2.inputs[0])
    if r.links:
        Lk.new(r.links[0].from_socket, m2.inputs[2])
    else:
        m2.inputs[2].default_value = r.default_value
    m2.inputs[3].default_value = 0.90; Lk.new(m2.outputs[0], r); return mat      # 0.82 still gave a pale sheen on the sunlit grass of 238


# ================================================================================================ the dragon
def dragon(prev=False):
    """v4 (23 Nov 2026), laid out as picture 216 shows the remains: the dragon on its side, back to the north, the belly torn open towards the
    camera, neck and head along the ground to the west, the long tail curled round from the east to the south, ONE wing lying on the ground
    to the south. The hide keeps its own brown and orange: blood only at the wounds and where the body lies in the pool."""
    name = 'Dragon_Corpse'; asset = 'SM_%s_PR' % name; outdir = os.path.join(CORP, name)
    arm, _ = open_src(('dragon', 'Dragon'), 'SK_Dragon_PR.blend'); src = bpy.data.objects['SK_Dragon_PR_LOD1']
    arm.data.pose_position = 'POSE'                  # the source is saved in its rest position: a pose would not show
    if arm.animation_data:
        arm.animation_data.action = None
    for pb in arm.pose.bones:
        pb.matrix_basis.identity()
    bpy.context.view_layer.update()

    def flat(a, z=0.0):                              # a direction on the ground, degrees from the tail's side towards the belly's
        a = math.radians(a); return (math.sin(a), math.cos(a), z)
    arm.pose.bones['wing_01_l'].scale = (1.1, 1.1, 1.1)                        # the wing that is left is as large as the body in picture 216
    world_rot(arm, 'pelvis', 'X', 65); world_rot(arm, 'pelvis', 'Y', -104)       # down on its right side, the belly a little towards the sky
    world_rot(arm, 'tail_01', 'Y', 100); world_rot(arm, 'neck_01', 'Y', 55)      # the tail lies back up (brown, its spines up), the neck half way: only the trunk shows its belly
    for b, a in zip(['tail_0%d' % i for i in range(1, 8)], (0, 10, 28, 52, 82, 112, 142)):
        aim(arm, b, flat(a))
    for b, a in zip(('neck_01', 'neck_02', 'neck_03', 'head'), (178, 170, 158, 142)):
        aim(arm, b, flat(a))
    for b, a, z in (('wing_01_l', 64, -0.40), ('wing_02_l', 92, 0.0), ('wing_f1_l', 134, 0.0), ('wing_f2_l', 98, 0.0), ('wing_f3_l', 60, 0.0),      # fingers spread (23 Nov: 120 / 98 / 76 left a narrow blade, picture 216 has a wing as broad as the body)
                   
                    ('thigh_l', 40, -0.30), ('calf_l', 8, 0.0), ('thigh_r', 62, 0.0), ('calf_r', 28, 0.0), ('upperarm_l', 118, -0.3), ('upperarm_r', 140, 0.0)):
        aim(arm, b, flat(a, z))
    J = {b: bone_pos(arm, b) for b in ('pelvis', 'neck_02', 'head', 'wing_01_r', 'wing_01_l', 'wing_f1_l')}; J['neck_end'] = bone_pos(arm, 'neck_01', tail=True)
    J['tip'] = bone_pos(arm, 'wing_f2_l', tail=True); J['head_end'] = bone_pos(arm, 'head', tail=True)
    seg = (bone_pos(arm, 'wing_01_l'), bone_pos(arm, 'wing_01_l', tail=True))
    skin, W = posed_copy(src, 'hide'); drop_everything_but([skin]); mat = skin.data.materials[0]; names = list(W); Wm = np.stack([W[n] for n in names], 1); dom = Wm.argmax(1)
    torso_w = W['pelvis'] + W['spine_01'] + W['spine_02']; wl = sum(W[n] for n in names if n.startswith('wing') and n.endswith('_l')); wr = sum(W[n] for n in names if n.startswith('wing') and n.endswith('_r'))
    # ---- on the ground: the trunk's lowest side is z = 0; the neck, the tail and every limb sink until they lie on it too (each bone by its own
    #      lowest point, blended by the skin weights), except the three bones that run down from the upper side; the wing is a sheet and lies flat
    P = L.co(skin); ab = seg[1] - seg[0]; tt = np.clip(((P - seg[0]) @ ab) / (ab @ ab), 0, 1); m1 = (W['wing_01_l'] > 0.45) & (np.linalg.norm(P - (seg[0] + np.outer(tt, ab)), axis=1) > 0.085)
    g = float(np.percentile(P[torso_w > 0.6, 2], 2)); P[:, 2] -= g; drop = np.zeros(len(P))
    for i, n in enumerate(names):
        m = dom == i
        if m.sum() < 8 or n in ('root', 'pelvis', 'spine_01', 'spine_02', 'wing_01_l', 'thigh_l', 'upperarm_l'):
            continue
        drop += Wm[:, i] * (-float(np.percentile(P[m, 2], 3)))
    P[:, 2] += drop; lying = np.clip((wl - W['wing_01_l'] * 0.9 - 0.3) / 0.4, 0, 1); P[:, 2] = P[:, 2] * (1 - lying) + np.minimum(P[:, 2], 0.045 + 0.22 * P[:, 2]) * lying; P[:, 2] = np.maximum(P[:, 2], 0.0)
    # ---- turned as the picture: head to the west (-X), tail to the east, belly to the south (-Y)
    turn = lambda p: np.stack([p[..., 1], -p[..., 0], p[..., 2]], -1); P = turn(P); L.set_co(skin, P); J = {k: turn(v - np.array([0, 0, g])) for k, v in J.items()}
    for n_, a_ in (('wl', wl), ('wr', np.maximum(wr, m1)), ('tw', torso_w)):
        vattr(skin, n_, a_)
    off = split_verts(skin, vattr(skin, 'wr') > 0.5, 'wing_off'); bpy.data.objects.remove(off, do_unlink=True)                # the right wing is gone: torn off at the shoulder
    drop_small_islands(skin, 10)
    # ---- final size: neck, body and curled tail about as wide as the sprite card
    Pb = L.co(skin); ext = float(max(np.ptp(Pb[:, 0]), np.ptp(Pb[:, 1]))); S = 2.70 / ext; scale_all([skin], S); Pb = L.co(skin); d = -np.array([(Pb[:, 0].min() + Pb[:, 0].max()) / 2, (Pb[:, 1].min() + Pb[:, 1].max()) / 2, 0.0]); shift_all([skin], d)
    J = {k: v * S + d for k, v in J.items()}; stump = J['wing_01_r']                # in the final frame from here on: the remains in the middle of the pool card
    # ---- the trunk's frame: its middle line on the ground plan, the belly's side (south) and up
    Pb = L.co(skin); tw = vattr(skin, 'tw'); Pt = Pb[tw > 0.7]; c0 = Pt.mean(0); axis = J['neck_end'] - J['pelvis']; axis[2] = 0.0; length = float(np.linalg.norm(axis)) * 1.25; axis /= np.linalg.norm(axis)
    A = c0 - axis * length / 2; B = c0 + axis * length / 2; right = np.array([0.0, -1.0, 0.0]); right = right - axis * (right @ axis); right /= np.linalg.norm(right); upv = np.array([0, 0, 1.0])
    r0 = Pt - A; al0 = r0 @ axis; core_r = float(np.median(np.linalg.norm(r0 - np.outer(al0, axis), axis=1)[(al0 > 0.2 * length) & (al0 < 0.8 * length)])); cz = float(c0[2])
    belly = right * 0.94 + upv * 0.34

    def torn(C):                                     # the belly and the lower chest are open from hip to shoulder; the back and the upper flank keep their hide
        r_ = C - A; al = r_ @ axis; rd = r_ - np.outer(al, axis); t = al / length; inside = (t > 0.02) & (t < 0.98) & (np.linalg.norm(rd, axis=1) < core_r * 2.0)
        n = L.fbm(C * 4.2, 11, 1.0, 4); edge = 0.5 - np.abs(t - 0.5); fr = (rd @ belly) / (core_r + 1e-9)
        open_ = (fr > 0.42 + 0.55 * n + 0.6 * np.clip(0.12 - edge, 0, 1) * 8) | ((n > 0.50) & (fr > 0.05))
        return inside & open_ & (C[:, 2] > 0.015)
    delete_faces(skin, torn)
    nA = J['neck_02'].copy(); Pn = L.co(skin); nn = np.linalg.norm(Pn[:, :2] - nA[:2], axis=1) < core_r * 0.5; nA[2] = float(np.percentile(Pn[nn, 2], 80)) if nn.any() else 0.1      # the neck sank to the ground: its upper side there
    delete_faces(skin, lambda C: (np.linalg.norm(C - nA, axis=1) < core_r * (0.50 + 0.35 * L.fbm(C * 6.0, 23, 1.0, 3))) & (C[:, 2] > 0.03))      # the throat is ripped out
    drop_small_islands(skin, 10)
    wing = split_verts(skin, vattr(skin, 'wl') > 0.5, 'wing'); Pw = L.co(wing); root = Pw[np.argmax(Pw[:, 2])].copy(); far = Pw[np.argmax(np.linalg.norm(Pw[:, :2] - root[:2], axis=1))].copy()
    reach_ = float(np.linalg.norm(far[:2] - root[:2]))
    # 23 Nov 2026, review of #235 in the game: the wing was the source's flat panel (a pale kite; its folds only a normal map). The membrane is now
    # cut fine enough to carry real pleats: it lies collapsed on the ground in a fan of folds running out from the wrist, a hand high, sagging
    # between them, so the sun draws light and shadow on it from the play camera
    wrist = J['wing_f1_l'].copy(); wrist[2] = 0.0; tip = J['tip'].copy(); tip[2] = 0.0
    bm = bmesh.new(); bm.from_mesh(wing.data)        # the membrane is a few large triangles in the source: every edge longer than 6.6 cm is cut until none is left
    for _ in range(7):
        long_ = [e for e in bm.edges if e.calc_length() > 0.066]
        if not long_:
            break
        bmesh.ops.subdivide_edges(bm, edges=long_, cuts=1, use_grid_fill=False); bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bm.to_mesh(wing.data); bm.free(); wing.data.update(); print('WING cut to %d vertices, %d triangles' % (len(wing.data.vertices), len(wing.data.polygons))); lv = 2
    delete_faces(wing, lambda C: (np.linalg.norm(C[:, :2] - root[:2], axis=1) > reach_ * (0.84 + 0.30 * L.fbm(C * 4.0, 31, 1.0, 4))) | ((L.fbm(C * 2.6, 37, 1.0, 3) > 0.47) & (C[:, 2] < 0.05)))     # the far edge in rags, holes in the membrane
    drop_small_islands(wing, 12)

    def pleats(Pq):                                  # (height above the lying sheet in metres, 0..1 crest measure) of the fan of folds at each point
        dx = Pq[:, 0] - wrist[0]; dy = Pq[:, 1] - wrist[1]; th = np.arctan2(dy, dx); rr_ = np.hypot(dx, dy)
        wob = 2.2 * L.fbm(Pq * np.array([2.2, 2.2, 0.0]), 51, 1.0, 3); crest = (0.5 + 0.5 * np.cos(th * 27.0 + 2.4 * wob)) ** 0.8
        amp = 0.060 * (0.35 + 0.65 * L.smoothstep(0.08, 0.40, rr_)) * (0.55 + 0.9 * L.fbm(Pq * np.array([1.9, 1.9, 0.0]), 61, 1.0, 2))
        return crest * amp + 0.022 * L.fbm(Pq * np.array([1.5, 1.5, 0.0]), 63, 1.0, 2) * L.smoothstep(0.05, 0.3, rr_), crest
    Pw = L.co(wing); vattr(wing, 'z0', Pw[:, 2].copy())
    memw = np.clip((vattr(wing, 'wl') - 0.5) * 4, 0, 1) * L.smoothstep(0.06, 0.30, np.linalg.norm(Pw - root, axis=1))      # nothing moves where the wing joins the shoulder
    hz, _ = pleats(Pw); Pw[:, 2] += hz * memw; L.set_co(wing, Pw); vattr(wing, 'memw', memw)
    flesh = m_flesh(); mwing = mat.copy(); mwing.name = 'hide_wing'; wing.data.materials.clear(); wing.data.materials.append(mwing)
    skin.data.materials.append(flesh); wing.data.materials.append(flesh); torn_rim(skin, 0.05, 1); torn_rim(wing, 0.012, 1)
    fresh = ((0.019, 0.0015, 0.0015), (0.085, 0.005, 0.004))            # the game's own blood numbers (FRESH_1997 body and deep): brighter reds clip to poster red in the sun
    wound = (A + B) / 2 + belly * core_r * 0.9
    bloody(mat, [(wound, core_r * 1.9), (nA, core_r * 1.2), (stump, core_r * 1.1)], ground=0.035, amount=1.0, spatter=0.70, drench=0.0, vivid=fresh)     # the hide keeps its brown: no drench
    membrane(mwing, root, far); bloody(mwing, [(far, 0.42), (root, core_r * 0.9)], ground=0.004, amount=1.0, spatter=0.66, drench=0.0, vivid=fresh, use_link=True)
    # dense wing for the bake: the game wing's own pleats, with the small folds and wrinkles of slack skin pressed into them (always below the game
    # surface: raised detail lies outside the bake's cage and bakes black); the valleys of both are dark (attribute `crease`)
    wing_hi = L.dup(wing, 'wing_hi'); L.mod(wing_hi, 'SUBSURF', subdivision_type='SIMPLE', levels=2); L.apply_mods(wing_hi); Pw = L.co(wing_hi); mem = vattr(wing_hi, 'memw')
    dx = Pw[:, 0] - wrist[0]; dy = Pw[:, 1] - wrist[1]; th = np.arctan2(dy, dx); rr_ = np.hypot(dx, dy); wob = 2.2 * L.fbm(Pw * 3.0, 51, 1.0, 3)
    ridge = (0.5 + 0.5 * np.cos(th * 81.0 + 2.5 * wob)) ** 1.4 * (0.55 + 0.9 * (L.fbm(Pw * 4.0, 57, 1.0, 3) + 0.5)); ramp_ = np.clip(rr_ / 0.22, 0, 1) * mem      # three small folds to each pleat
    _, crest = pleats(Pw); topside = L.vnormals(wing_hi)[:, 2] > 0
    Pw[:, 2] -= (0.007 * (1 - np.clip(ridge, 0, 1)) * ramp_ + 0.003 * (L.fbm(Pw * 7.0, 53, 1.0, 3) + 0.5) * mem) * topside
    Pw[:, 2] = np.where(topside & (mem > 0), np.maximum(Pw[:, 2], 0.004), Pw[:, 2]); L.set_co(wing_hi, Pw)
    vattr(wing_hi, 'crease', np.clip(0.75 * (1 - crest) ** 1.6 + 0.45 * np.clip(1 - ridge, 0, 1) ** 2.2, 0, 1) * ramp_)
    bm = bmesh.new(); bm.from_mesh(wing_hi.data); bm.normal_update(); lay = bm.verts.layers.float.get('wl'); lz0 = bm.verts.layers.float.get('z0')
    bmesh.ops.delete(bm, geom=[f for f in bm.faces if f.normal.z < -0.2 and max(v[lz0] for v in f.verts) < 0.05 and all(v[lay] > 0.6 for v in f.verts)], context='FACES'); bm.to_mesh(wing_hi.data); bm.free()   # the membrane's underside: in the valleys it would lie above the upper side and the bake would see its back
    wing_hi.data.polygons.foreach_set('use_smooth', [True] * len(wing_hi.data.polygons))
    # ---- what is inside: the carcass core along the spine, heaps of torn muscle, the rib cage standing over the opened belly, entrails run out to the south
    bone = m_bone(); gut = m_gut(); hi = [skin, wing_hi]; lo = []

    def both(fn, mat_, top=False):                   # build a gore part twice: dense for the bake, light for the game
        h = fn(True); l = fn(False)
        for o in (h if isinstance(h, list) else [h]):
            L.assign(o, mat_); hi.append(o)
        for o in (l if isinstance(l, list) else [l]):
            unwrap(o, top=top); lo.append(o)

    def core(dense):
        n = 40 if dense else 10; pts = np.array([A + (B - A) * t for t in np.linspace(0.04, 0.96, n)]); pts[:, 2] = cz * 0.92
        rr = core_r * 0.62 * (0.14 + 0.86 * np.sin(np.linspace(0.03, 0.97, n) * math.pi) ** 0.7); ob = L.tube('core', pts, rr, sides=48 if dense else 14)
        if dense:
            L.subsurf(ob, 1)
        Pc = L.co(ob); N = L.vnormals(ob); Pc = Pc + N * (0.035 * L.fbm(Pc * 7.0, 3, 1.0, 4))[:, None]; Pc[:, 2] = np.maximum(Pc[:, 2], 0.004); L.set_co(ob, Pc); return ob
    both(core, flesh)
    rng = np.random.default_rng(216); heaps = []
    for i in range(13):                              # in the opened belly
        t = rng.uniform(0.10, 0.90); c = A + axis * length * t + right * core_r * rng.uniform(0.35, 1.0); c[2] = cz * rng.uniform(0.35, 0.95); r = core_r * rng.uniform(0.28, 0.48)
        heaps.append((c, (r * rng.uniform(0.9, 1.5), r, r * rng.uniform(0.55, 0.85)), 40 + i, rng.uniform(0, 3.1)))
    for i in range(9):                               # slumped out of it onto the ground
        t = rng.uniform(0.12, 0.88); d = rng.uniform(1.1, 2.3); r = core_r * rng.uniform(0.22, 0.40); c = A + axis * length * t + right * core_r * d; c[2] = r * 0.45
        heaps.append((c, (r * 1.4, r, r * 0.6), 70 + i, rng.uniform(0, 3.1)))

    def meat(dense):                                 # one torn mass, not a heap of separate lumps: the union of the heaps under one skin
        parts = [lump('meat_%02d' % i, c, r, sd, 4 if dense else 3, amp=0.30, freq=2.2, rot=ro, flat=0.003) for i, (c, r, sd, ro) in enumerate(heaps)]; ob = L.join(parts, 'meat_hi' if dense else 'meat_lo')
        L.mod(ob, 'REMESH', mode='VOXEL', voxel_size=0.011 if dense else 0.022, adaptivity=0.0, use_smooth_shade=True); L.apply_mods(ob); L.mod(ob, 'SMOOTH', factor=0.5, iterations=4 if dense else 2); L.apply_mods(ob)
        if dense:                                    # torn fibre: ridges along the bundles, pits between them
            Pm = L.co(ob); Nm = L.vnormals(ob); Pm = Pm + Nm * (0.012 * L.fbm(Pm * np.array([9.0, 9.0, 30.0]), 5, 1.0, 4) + 0.006 * L.fbm(Pm * 55.0, 8, 1.0, 3))[:, None]; Pm[:, 2] = np.maximum(Pm[:, 2], 0.003); L.set_co(ob, Pm)
        else:
            L.mod(ob, 'DECIMATE', ratio=min(1.0, 3200 / max(1, L.tri_count(ob)))); L.apply_mods(ob); L.clean_mesh(ob)
        ob.data.polygons.foreach_set('use_smooth', [True] * len(ob.data.polygons)); return ob
    both(meat, flesh)

    def ribs(dense):                                 # the backbone runs along the back (north); the upper ribs stand in an arch over the open belly, the lower ones lie broken on the ground
        out = []; n = 7; back = -right
        for i in range(n):
            t = 0.16 + 0.70 * i / (n - 1); base = A + axis * length * t + back * core_r * 0.62; base[2] = cz; rr = core_r * (0.80 + 0.30 * math.sin(t * math.pi))
            for sgn in (1, -1):
                broken = sgn < 0 or i in (2, 5); a1 = math.radians(52 if sgn < 0 else (84 if broken else 132)) * (0.85 + 0.3 * L._hash(i, sgn + 2, 0, 5)); splay = (0.10 if sgn > 0 else 0.5) + 0.25 * L._hash(i, sgn + 2, 1, 5); m = 16 if dense else 6; pts = []
                for a in np.linspace(math.radians(8), a1, m):
                    rad_ = rr * (1.0 + splay * (a / a1) ** 2); p = base + upv * sgn * math.sin(a) * rad_ + back * (math.cos(a) * rad_ - rr * 0.92) + axis * 0.05 * length * (a / a1) * (L._hash(i, sgn + 2, 2, 5) - 0.3); pts.append(p)
                pts = np.array(pts); pts[:, 2] = np.maximum(pts[:, 2], 0.012); th_ = np.linspace(0.030, 0.014, m) * (core_r / 0.3) ** 0.5
                out.append(L.tube('rib_%d_%d' % (i, sgn), pts, th_, sides=10 if dense else 5))
        m = 30 if dense else 8; pts = np.array([A + axis * length * t + back * core_r * 0.66 for t in np.linspace(0.08, 0.92, m)]); pts[:, 2] = cz + 0.012 * np.sin(np.linspace(0, 16 * math.pi, m)) * (1 if dense else 0)
        out.append(L.tube('backbone', pts, 0.034 * (core_r / 0.3) ** 0.5, sides=10 if dense else 6)); return out
    both(ribs, bone)

    def guts(dense):
        out = []
        for j, (t0, reach, ph) in enumerate(((0.30, 2.4, 0.0), (0.46, 3.0, 1.7), (0.60, 2.1, 3.1))):
            m = 90 if dense else 22; u = np.linspace(0, 1, m); st = A + axis * length * t0 + right * core_r * 0.5; st[2] = cz * 0.8
            path = st[None, :] + np.outer(u * reach * core_r, right) + np.outer(np.sin(u * 9.0 + ph) * 0.34 * core_r * u ** 0.5 + (j - 1) * 0.25 * core_r * u, axis)
            path[:, 2] = np.maximum(cz * 0.8 * (1 - np.clip(u * 3.2, 0, 1)) ** 2, 0.0) + 0.036 * (core_r / 0.3) + 0.012 * np.sin(u * 40 + ph); rr = 0.036 * (core_r / 0.3) * (1 + 0.18 * np.sin(u * 55 + ph))
            out.append(L.tube('gut_%d' % j, path, rr, sides=12 if dense else 6))
        return out
    both(guts, gut)
    # ---- flesh thrown clear of it (the red blocks round picture 216)
    ctr = ((A + B) / 2 + right * core_r * 1.0)[:2]; chunks = []
    for i in range(14):
        a = rng.uniform(0, 2 * math.pi); d = rng.uniform(0.75, 1.30) * (1.0 if math.sin(a) < 0.3 else 0.8); r = rng.uniform(0.035, 0.07) * (1.5 if i < 4 else 1.0)
        chunks.append(((ctr[0] + math.cos(a) * d * 1.05, ctr[1] + math.sin(a) * d * 0.9, r * 0.42), (r * rng.uniform(1.0, 1.7), r, r * 0.62), 100 + i, a))
    both(lambda dense: [lump('chunk_%02d' % i, c, (r[0] * 1.25, r[1], r[2] * 0.55), sd, 4 if dense else 2, amp=0.55, freq=2.9, rot=ro, flat=0.002) for i, (c, r, sd, ro) in enumerate(chunks)], flesh)
    # ---- everything on its final place: the remains in the middle of a pool card of 3.1 m (the grass clearing opens only under props up to 3.2 m)
    size = 3.1
    keep_in = size / 2 - 0.05; chunks_ok = [o for o in hi + lo if not o.name.startswith('chunk') or np.abs(L.co(o)[:, :2]).max() < keep_in]
    for o in [o for o in hi + lo if o not in chunks_ok]:
        (hi if o in hi else lo).remove(o); bpy.data.objects.remove(o, do_unlink=True)
    cc = (float(ctr[0]), float(ctr[1])); wound2 = wound[:2]
    foot = np.vstack([L.co(skin)[::25, :2], L.co(wing)[::10, :2]]); foot = foot[(np.linalg.norm(foot - wound2, axis=1) < 0.95) & (np.abs(foot).max(1) < keep_in - 0.25)]
    sheet = GS.blood_sheet(2048, size, 216, pools=[(cc[0], cc[1], 0.80, 0.50, 0.0, [(-1.4, 0.40, 0.30), (-2.5, 0.22, 0.32), (0.5, 0.2, 0.25)])], foot=foot, grow=0.09,
                           n_drops=260, reach=0.42, casts=9, mist=900, drop_r=(0.006, 0.04), centre=cc,
                           look='fresh', deep_m=0.14, soak_rim=0.11, **GS.FRESH_1997)      # the one blood look of the pools and decals (23 Nov): bright where thin, deep where thick
    cfiles = write_sheet(sheet, outdir if not prev else REVIEW, name + '_Pool')
    card = sheet_card(name + '_Pool', size, cfiles, z=0.035)      # 3.5 cm up: at 6 mm the 3.1 m card lay under the ground's own relief on screen 158, at 2 cm its east side still did (seen in the game); the stained, dithered rim hides the step
    if os.environ.get('DINK_POOL_ONLY'):             # look iterations: the pool sheet alone (same carcass, same card, no bake)
        print('POOL ONLY: wrote', cfiles); return
    if prev:
        for o in lo:                                 # the game parts would shine through the dense ones
            o.hide_render = True
        shots = [dict(az=0, el=50, fill=0.95, lens=60), dict(az=0, el=28, fill=1.25, lens=70), dict(az=-62, el=20, fill=1.2, lens=70), dict(az=150, el=35, fill=1.0, lens=60)]
        sel = os.environ.get('DINK_SHOTS'); shots = [shots[int(i)] for i in sel.split(',')] if sel else shots
        preview(hi + [card], os.environ.get('DINK_TAG', 'dragon_hi'), shots); return
    sk = L.dup(skin, 'hide_lo'); unwrap(sk); wg = wing; wg.name = 'wing_lo'; unwrap(wg); game = game_mesh([sk, wg] + lo, asset)
    c = L.co(game); c[:, 2] = np.maximum(c[:, 2], 0.0); L.set_co(game, c)      # nothing under the ground: the family layer stands a mesh on its lowest point (ribs and rims reached 1.3 cm below)
    weak = ('The hide is the rigged dragon of Unclaimed/dragon (its baked LOD1) posed, laid on the ground bone by bone and cut by rule, so the torn edges follow its triangles and the flesh behind them is one procedural muscle material: '
            'no anatomy beyond a rib cage, a backbone and three loops of gut; the raw mass is a displaced union of lumps, not modelled muscle groups. The wing is the panel of the source cut finer and laid in a fan of pleats a hand high (real geometry), with small folds as a normal map and dark creases; it has no finger bones of its own under the skin. '
            'The second wing is simply gone. The pool, the drops and the mist are a flat card 3.5 cm above the ground whose stained rim is dithered into the ground (it does not follow uneven ground). Built to the size of the sprite card (about 2.7 m; the pool card 3.1 m), far smaller than the living dragon of the source (6.7 m). Static, as the sprite.')
    finish(asset, 'prop_large', outdir, ['dragon_corpse', '212 foes/dragon/f2-x3-', '216 foes/dragon/f2-x7-'],
           'the dragon dead on its side as picture 216 shows it: back to the north with the hide still brown and orange, the belly torn open towards the camera with ribs standing over raw muscle and entrails run out on the ground, neck and head along the ground to the west, the long tail curled round from the east to the south, one grey-green wing lying on the ground to the south, the other torn off, flesh thrown around, all of it in a pool of its own blood',
           weak, body=game, hi=hi, card=(card, cfiles), px=2048, ss=2, alpha=False, extrude=0.006, maxdist=0.03, card_kind='soak', third_party=('park_dirt (render ground)',), beauty=dict(az=0, el=50, fill=1.0, lens=60), close=dict(az=-50, el=22, fill=1.5, lens=70),
           extra={'derived_from': 'Unclaimed/dragon/Dragon (SK_Dragon_PR, LOD1), posed, cut and baked again with the gore', 'gore_in_mesh': 'torn hide with flesh rims, carcass core, raw muscle mass, ribs, backbone, entrails, thrown chunks; pool card with drops and mist (no companion decal)', 'pool_card_m': size,
                  'layout': 'as picture 216 (+X screen right, +Y north): the 216 row needs no turn, the 212 row turns it half round'})


if __name__ == '__main__':
    a = L.args(); groups = {'people': list(PEOPLE), 'sheets': list(SHEETS), 'all': ['Dragon_Corpse', 'Corpse_Knight'] + list(HUMANS) + list(SHEETS)}
    names = groups.get(a[0]) or a[0].split(','); prev = 'preview' in a[1:]
    for n in names:
        print('=== BUILD', n); sys.stdout.flush()
        if n == 'Dragon_Corpse':
            dragon(prev)
        elif n == 'Corpse_Knight':
            knight(prev)
        elif n in PEOPLE:
            person2(n, prev)
        elif n in HUMANS:
            person(n, prev)
        else:
            sheet_asset(n)
