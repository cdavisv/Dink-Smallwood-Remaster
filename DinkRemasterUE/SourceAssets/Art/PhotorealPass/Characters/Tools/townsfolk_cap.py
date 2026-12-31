"""A soft cloth cap on a townsman's head (townsfolk.py `cap`, the merchant): one stage after the assembly.

    blender -b -t 4 <Characters>/NPC/<Name>/SK_<Name>_Photoreal.blend --python townsfolk_cap.py -- <Name>

The 1997 merchants in blue, green and purple (pictures 371-399) wear a small round cap of the coat's colour; the red one
(341-349) is bare-headed. The cap is made over the finished head: from a point inside the skull the farthest skin and
hair in every direction is measured on LOD0 (the hull of the head WITH its hair), and the cap is that hull a little
further out, above a tilted rim plane, puffed like a soft cap, with a rolled band at the rim whose edge turns in under
the hair. So no card comes through the cloth, and the same hair serves the bare-headed twin.

It goes on every LOD (fewer segments on the lower ones) as faces of the Gear slot, rigid on the head bone. Its UVs lie
in a disc inside an island of the coat's own cloth (`uv`: centre and radius), so it is cloth of the coat, takes the twins'
colours with it, and needs no room in the atlas. The Gear material of such a figure is masked (townsfolk_manifest.py):
the bare-headed twin shows a Gear colour map whose alpha is 0 outside the boots and the pouch (npc_variants.py)."""
import bpy, sys, os, math
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from townsfolk import TOWNSFOLK

argv = sys.argv[sys.argv.index('--') + 1:]
NAME = argv[0]; CAP = TOWNSFOLK[NAME]['cap']
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
if arm.get('cap'): raise SystemExit('townsfolk_cap: this file already has its cap; assemble again first')
lods = sorted((o for o in bpy.data.objects if o.type == 'MESH' and '_LOD' in o.name), key=lambda o: o.name)
assert len(lods) == 4, [o.name for o in lods]
C = np.array(CAP['centre'], np.float64)
f_ = os.path.join(os.path.dirname(os.path.abspath(__file__)), f'../NPC/{NAME}/cfg/cap_uv.json')      # the round piece of cloth of a simulated coat (robe_pack.py)
if os.path.exists(f_): import json; CAP = dict(CAP, uv=json.load(open(f_)))

# ---- the hull of head and hair about C, on LOD0
o0 = lods[0]; me = o0.data
slot = [m.material.name.rsplit('_', 1)[-1] if m.material else '' for m in o0.material_slots]
use = np.zeros(len(me.vertices), bool)
for p in me.polygons:
    if slot[p.material_index] in ('Skin', 'Hair'): use[list(p.vertices)] = True
co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
P = co[use]; P = P[(P[:, 2] > C[2] - 0.06) & (np.abs(P[:, 0]) < 0.25)] - C
dist = np.linalg.norm(P, axis=1); U = P / dist[:, None]
NA, NE = 72, 40
az = np.arange(NA) * 2 * math.pi / NA; el = np.linspace(math.radians(-30), math.pi / 2, NE)
D = np.stack([np.cos(el)[None, :] * np.cos(az)[:, None], np.cos(el)[None, :] * np.sin(az)[:, None], np.sin(el)[None, :] * np.ones(NA)[:, None]], -1)      # NA, NE, 3
cone = math.cos(math.radians(CAP.get('cone', 9.0)))
R = np.zeros((NA, NE))
for i in range(NA):
    dots = U @ D[i].T      # verts, NE
    R[i] = np.where(dots > cone, dist[:, None], 0.0).max(axis=0)
R[R == 0] = np.nan
if np.isnan(R).any():      # a direction with nothing in its cone takes its neighbours'
    for _ in range(8):
        nb = np.nanmean(np.stack([np.roll(R, 1, 0), np.roll(R, -1, 0), np.pad(R, ((0, 0), (1, 0)), mode='edge')[:, :-1], np.pad(R, ((0, 0), (0, 1)), mode='edge')[:, 1:]]), axis=0)
        R = np.where(np.isnan(R), nb, R)
for _ in range(CAP.get('smooth', 3)):      # the hull must not dip between two locks: smooth, and never go under the measured one
    S = (np.roll(R, 1, 0) + np.roll(R, -1, 0) + np.pad(R, ((0, 0), (1, 0)), mode='edge')[:, :-1] + np.pad(R, ((0, 0), (0, 1)), mode='edge')[:, 1:] + 2 * R) / 6
    R = np.maximum(R, S)
# Three passes left every lock's bump in the cloth: a lumpy, faceted beret (28 Dec 2026). The cloth is the hull made really smooth,
# lifted, again smoothly, wherever the hair would come through.
def soft(A, n):
    for _ in range(n): A = (np.roll(A, 1, 0) + np.roll(A, -1, 0) + np.pad(A, ((0, 0), (1, 0)), mode='edge')[:, :-1] + np.pad(A, ((0, 0), (0, 1)), mode='edge')[:, 1:] + 2 * A) / 6
    return A
# below the rim nothing counts (the hair flares over the ears and pushed the cloth out like a mushroom): each direction keeps its rim value
rz, rs = CAP['rim']
for i in range(NA):
    z = C[2] + R[i] * np.sin(el) - rz - rs * (C[1] + R[i] * np.cos(el) * math.sin(az[i])); j = int(np.argmax(z > 0)); R[i, :j] = R[i, j]
base = soft(R, 60); lack = np.maximum(R - base, 0)
for _ in range(3): lack = np.maximum.reduce([lack, np.roll(lack, 1, 0), np.roll(lack, -1, 0), np.pad(lack, ((0, 0), (1, 0)), mode='edge')[:, :-1], np.pad(lack, ((0, 0), (0, 1)), mode='edge')[:, 1:]])
R = np.maximum(base + soft(lack, 14), R)
pole = R[:, -1].mean(); w = np.clip((el - math.radians(58)) / math.radians(32), 0, 1) ** 2; R = R * (1 - w) + pole * w      # one height at the crown, not one per direction (it came to a peak)
R += CAP.get('margin', 0.007)


def hull(a, e):
    """radius of the hull at azimuth a (radians) and elevation e, bilinear on the grid"""
    fa = (a % (2 * math.pi)) / (2 * math.pi) * NA; i0 = int(fa) % NA; i1 = (i0 + 1) % NA; ta = fa - int(fa)
    fe = (e - el[0]) / (el[-1] - el[0]) * (NE - 1); fe = min(max(fe, 0.0), NE - 1.001); j0 = int(fe); te = fe - j0
    return ((R[i0, j0] * (1 - te) + R[i0, j0 + 1] * te) * (1 - ta) + (R[i1, j0] * (1 - te) + R[i1, j0 + 1] * te) * ta)


def point(a, e, grow=0.0):
    r = hull(a, e) + grow
    return C + r * np.array([math.cos(e) * math.cos(a), math.cos(e) * math.sin(a), math.sin(e)])


RIM_Z, RIM_SLOPE = CAP['rim']      # the rim plane: z = RIM_Z + RIM_SLOPE * y  (y < 0 is the face)


def rim_elev(a):
    lo, hi = el[0], math.radians(80)
    for _ in range(30):
        mid = (lo + hi) / 2; p = point(a, mid)
        if p[2] < RIM_Z + RIM_SLOPE * p[1]: lo = mid
        else: hi = mid
    return (lo + hi) / 2


def build(ns, nr):
    """rings from under the rim to the apex: 0 = the edge turned in under the hair, 1 = the rim, 2..3 the rolled band, then the crown"""
    verts = []; uvs = []; faces = []
    uc, ur = CAP['uv'][:2], CAP['uv'][2]; puff = CAP.get('puff', 0.012); band = CAP.get('band', 0.006); top = CAP.get('top', 0.010)
    # the profile from under the rim to the crown: (t along the elevation above the rim, growth over the hull, degrees below the rim)
    roll = [(-.022, 3.2), (-.008, 3.0), (-.001, 2.2)] if ns > 40 else [(-.022, 3.0)]; crown = [((k + .35) / nr) ** 1.25 for k in range(nr)]
    rings = [(None, g, dn) for g, dn in roll] + [(t, 0, 0) for t in crown]
    for t, g0, dn in rings:
        for j in range(ns):
            a = 2 * math.pi * j / ns; e0 = rim_elev(a)
            if t is None: p = point(a, e0 - math.radians(dn), g0); rho = 1.05
            else:
                e = e0 + (math.pi / 2 - e0) * t; hoop = math.exp(-((t - .035) / .045) ** 2)      # the band: a soft roll just over the rim, then the cloth swells out of it
                g = band * hoop + puff * math.sin(math.pi * min(1.0, t * 1.05) ** .75) ** .9 * (1 - .4 * t) + top * t ** 2
                pl = sum(w * math.cos(f * a + q) for w, f, q in ((.5, 17, .3), (.35, 23, 1.9), (.25, 9, 4.0)))      # gathers: drawn into the band, dying out towards the crown; the crown slumps a little to one side
                g += CAP.get('pleat', .0022) * pl * max(0.0, min(1.0, (t - .07) / .10)) * (1 - t) ** 1.3 + .003 * math.sin(math.pi * t) * math.cos(a - 2.4) + .0014 * math.sin(3 * a + 5 * t) * math.sin(math.pi * t); p = point(a, e, g); rho = 1.0 - t
            verts.append(tuple(p)); uvs.append((uc[0] + ur * rho * math.cos(a), uc[1] + ur * rho * math.sin(a)))
    apex = point(0.0, math.pi / 2, top); verts.append(tuple(apex)); uvs.append(tuple(uc))
    n = len(rings)
    for k in range(n - 1):
        for j in range(ns):
            faces.append((k * ns + j, k * ns + (j + 1) % ns, (k + 1) * ns + (j + 1) % ns, (k + 1) * ns + j))
    for j in range(ns): faces.append(((n - 1) * ns + j, (n - 1) * ns + (j + 1) % ns, len(verts) - 1))
    return verts, uvs, faces


RES = [(88, 16), (44, 9), (24, 6), (12, 4)]
for o, (ns, nr) in zip(lods, RES):
    verts, uvs, faces = build(ns, nr)
    m = bpy.data.meshes.new('Cap'); m.from_pydata(verts, [], faces); m.update()
    # faces look outwards
    ctr = np.mean(np.array(verts), axis=0)
    if sum(1 for p in m.polygons if (np.array(p.center) - ctr) @ np.array(p.normal) < 0) > len(m.polygons) / 2: m.flip_normals()
    uvl = m.uv_layers.new(name=o.data.uv_layers.active.name)
    for l in m.loops: uvl.data[l.index].uv = uvs[l.vertex_index]
    for p in m.polygons: p.use_smooth = True
    gear = next(s.material for s in o.material_slots if s.material and s.material.name.endswith('_Gear'))
    m.materials.append(gear)
    c = bpy.data.objects.new('Cap', m); bpy.context.scene.collection.objects.link(c)
    c.vertex_groups.new(name='head').add(list(range(len(verts))), 1.0, 'REPLACE')
    tris = sum(len(p.vertices) - 2 for p in m.polygons)
    bpy.ops.object.select_all(action='DESELECT'); c.select_set(True); o.select_set(True); bpy.context.view_layer.objects.active = o
    hidden = o.hide_get(); o.hide_set(False); bpy.ops.object.join(); o.hide_set(hidden)
    print('[PR] townsfolk_cap', o.name, 'cap triangles', tris, 'LOD triangles', sum(len(p.vertices) - 2 for p in o.data.polygons), 'top z', round(max(v[2] for v in verts), 3),
          'rim z front/back', round(point(-math.pi / 2, rim_elev(-math.pi / 2))[2], 3), round(point(math.pi / 2, rim_elev(math.pi / 2))[2], 3))
arm['cap'] = 1
out = os.environ.get('CAP_OUT')
if out: bpy.ops.wm.save_as_mainfile(filepath=out, compress=True, copy=True)
else:
    bpy.ops.file.make_paths_relative(); bpy.ops.wm.save_mainfile(compress=True, relative_remap=True)
print('[PR] townsfolk_cap saved', NAME)
