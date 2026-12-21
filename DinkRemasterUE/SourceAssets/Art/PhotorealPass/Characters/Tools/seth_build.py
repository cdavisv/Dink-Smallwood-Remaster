"""Seth, the last enemy (script s7-boss, made in Milder's scene s7-mil on SCR_086): the last stage of his build.

His 1997 pictures are not the green gnome that dink.ini loads at 581-589: Milder's script replaces those sequences with
graphics/effects/magic/seth1w, seth3w, seth7w, seth9w and adds the standing picture `pose` as 580 (s7-mil.c main, init
"load_sequence_now ..."). They show the hero's own body model, a head taller than Dink, in a dark red jerkin over
slate-blue mail sleeves and trousers, dark gloves, with a head about twice the size a man's should be: a long hard
face under a tall crest of brown hair.

He is a character of his own in the character pipeline, standing in the hero's clothes (the hero's garment and gear
stages are not run again):
    python3 -I seth_outfit.py                                                          his outfit maps (dark red, slate mail)
    blender -b -t 4 --python dink_04_head.py -- <abs>/NPC/Seth/cfg/head.json           his own face (facelib ops)
    python3 -I eye_tex.py <abs>/NPC/Seth/Textures/T_Seth_PR_Eyes 62,48,34 7
    blender -b -t 4 --python dink_05b_skin.py -- <abs>/NPC/Seth/cfg/skin.json          older skin, stubble, gloved hands
    blender -b -t 4 --python hair_groom.py -- Seth atlas,save s1                       the crest (hair_styles.py 'Seth', kind 'crest')
    blender -b -t 4 --python dink_06_assemble.py -- <abs>/NPC/Seth/cfg/assemble.json
    blender -b -t 4 <Characters>/NPC/Seth/SK_Seth_Photoreal.blend --python seth_build.py [-- <head scale>]     THIS FILE
    blender -b -t 4 <Characters>/NPC/Seth/SK_Seth_Photoreal.blend --python export_char.py -- <abs>/NPC/Seth/Export <abs>/NPC/Seth/export_report.json character_hero
    python3 -I seth_manifest.py

This stage grows the head about the base of the neck (1997: the head is a quarter of his height; a man's is between a
seventh and an eighth) on every LOD, hair and all, and saves the file in place."""
import bpy, sys
import numpy as np
from pathlib import Path

from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from garment_fit import pieces, smooth


# Edge coordinates in mm, from the back over the clavicle to the chest.
# Each row runs from the arm side of the leather to the neck side.
BEND = [
    ((100, 111, 1490), (71, 108, 1494)),
    ((105, 95, 1511), (76, 90, 1517)),
    ((110, 73, 1523), (81, 68, 1531)),
    ((114, 49, 1527), (87, 45, 1538)),
    ((117, 27, 1525), (92, 22, 1537)),
    ((119, 9, 1520), (94, 4, 1529)),
    ((121, -6, 1511), (95, -11, 1516)),
    ((124, -20, 1500), (96, -24, 1501)),
    ((126, -33, 1489), (97, -36, 1488)),
    ((127, -46, 1476), (98, -49, 1476)),
    ((127, -58, 1463), (98, -62, 1463)),
    ((127, -69, 1449), (99, -74, 1449)),
    ((128, -79, 1433), (100, -83, 1433)),
    ((129, -87, 1416), (101, -91, 1416)),
    ((131, -92, 1399), (103, -99, 1399)),
    ((133, -95, 1384), (105, -104, 1384)),
]


def drape(verts):
    vs = sorted(verts, key=lambda v: v.index)
    # The original pack loft has 44 six-point rings and two end caps.
    if len(vs) != 266:
        raise ValueError('Unexpected pack strap topology')
    sign = 1 if vs[0].co.x > 0 else -1
    for t, (outer, inner) in enumerate(BEND, 4):
        row = vs[t * 6 : t * 6 + 6]
        if sign > 0:
            row.reverse()
        a = Vector(outer)
        b = Vector(inner)
        mid = (a + b) * 0.5
        axis = (b - a).normalized()
        n = Vector((0, mid.y - 30, mid.z - 1410))
        n = (n - axis * n.dot(axis)).normalized()
        for v, f, h in zip(row, (0, 0, 0.15, 0.85, 1, 1), (0, 2.72, 3.4, 3.4, 2.72, 0)):
            p = a.lerp(b, f) + n * h
            p.x *= sign
            v.co = p * 0.001


def fit_pack(mesh, reference=None):
    """Transfer the detailed strap bend to the same surface on the three reductions."""
    from mathutils.bvhtree import BVHTree
    from mathutils.geometry import barycentric_transform

    straps = [vs for slot, vs in pieces(mesh) if slot == 'Gear' and max(v.co.z for v in vs) > 1.48]
    if len(straps) != 2:
        raise ValueError('Expected both shoulder straps on ' + mesh.name)
    indices = {v.index for strap in straps for v in strap}
    if reference is None:
        faces = [t.vertices[:] for t in mesh.loop_triangles if t.vertices[0] in indices]
        old = {i: mesh.vertices[i].co.copy() for i in indices}
        tree = BVHTree.FromPolygons([v.co for v in mesh.vertices], faces, all_triangles=True)
        for strap in straps:
            # Ease the rear anchor and the underarm clear of the coat.
            for v in strap:
                x, y, z = v.co
                shoulder = smooth(1.23, 1.36, z)
                normal = Vector(
                    (x * (1 - 0.81 * shoulder), y - 0.025 * shoulder, max(0, z - 1.388))
                ).normalized()
                v.co += normal * 0.007 * smooth(1.18, 1.27, z)
            drape(strap)
        reference = (tree, faces, old, {i: mesh.vertices[i].co.copy() for i in indices})
    else:
        tree, faces, old, new = reference
        for i in indices:
            v = mesh.vertices[i]
            point, _, face, _ = tree.find_nearest(v.co)
            a, b, c = faces[face]
            target = barycentric_transform(point, old[a], old[b], old[c], new[a], new[b], new[c])
            v.co += target - point
    mesh.update()
    return reference


argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
HEAD = float(argv[0]) if argv else 1.8
# how much of the growth each bone's skin takes: the head all of it, the neck less towards the shoulders, so the collar stays
SHARE = {'head': 1.0, 'neck_02': 0.62, 'neck_01': 0.22}

arm = bpy.data.objects['Armature']
pivot = np.array(arm.matrix_world @ arm.data.bones['neck_01'].head_local, np.float64)
lods = sorted((o for o in bpy.data.objects if o.type == 'MESH' and '_LOD' in o.name), key=lambda o: o.name)
assert len(lods) == 4, [o.name for o in lods]
if arm.get('seth_head_scale'):
    raise SystemExit('seth_build: the head of this file is already grown (x%s); assemble again first' % arm['seth_head_scale'])
reference = None
for o in lods:
    me = o.data
    assert not me.shape_keys, o.name
    n = len(me.vertices)
    index = {g.index: SHARE[g.name] for g in o.vertex_groups if g.name in SHARE}
    w = np.zeros(n, np.float64)
    for v in me.vertices:
        total = sum(g.weight for g in v.groups)
        if total > 0:
            w[v.index] = sum(g.weight * index.get(g.group, 0.0) for g in v.groups) / total
    w = np.clip(w, 0.0, 1.0) ** 0.85     # a little fuller at the jaw line than a linear blend
    factor = (1.0 + (HEAD - 1.0) * w)[:, None]
    world = np.array(o.matrix_world, np.float64); inverse = np.linalg.inv(world)
    local_pivot = (inverse @ np.append(pivot, 1.0))[:3]
    co = np.empty(n * 3, np.float64); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
    co = local_pivot + (co - local_pivot) * factor
    me.vertices.foreach_set('co', co.reshape(-1))
    me.update()
    reference = fit_pack(me, reference)
    print('SETH', o.name, 'vertices', n, 'grown', int((w > 0.01).sum()), 'top z', round(float((world @ np.append(co.max(axis=0), 1.0))[2]), 3))
arm['seth_head_scale'] = HEAD
bpy.ops.file.make_paths_relative()
bpy.ops.wm.save_mainfile(compress=True, relative_remap=True)
print('SETH saved', Path(bpy.data.filepath).name, 'head x', HEAD)
