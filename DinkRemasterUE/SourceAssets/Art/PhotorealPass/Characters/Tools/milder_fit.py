"""Rebuild Milder's upper harness after physique fitting, before FBX export.

The soldier uses the same atlas layout, mannequin and mesh. Dimensions in
the pattern tables are millimetres, measured on the assembled rest body.
"""

import sys
from itertools import pairwise
from math import cos, pi, sin, tau
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parent))
from garment_fit import pieces, smooth


def mix(a, b, t):
    return a * (1 - t) + b * t


def profile(table, x):
    for (a, *first), (b, *last) in pairwise(table):
        if x <= b:
            break
    t = max(0.0, min(1.0, (x - a) / (b - a)))
    return tuple(mix(f, g, t) for f, g in zip(first, last))


def weights(v):
    x, _, z = v
    if z < 1350:
        rows = (
            (948, 0.85, 0.11, 0.04, 0, 0),
            (1020, 0.74, 0.12, 0.11, 0.03, 0),
            (1080, 0.43, 0.17, 0.30, 0.10, 0),
            (1140, 0.13, 0.07, 0.31, 0.42, 0.07),
            (1200, 0, 0, 0.12, 0.39, 0.49),
            (1260, 0, 0, 0.04, 0.23, 0.73),
            (1350, 0, 0, 0, 0, 1),
        )
        return dict(zip(('pelvis', 'spine_01', 'spine_02', 'spine_03', 'spine_04'), profile(rows, z)))
    side = 'l' if x > 0 else 'r'
    arm = smooth(94, 235, abs(x)) * smooth(1350, 1430, z)
    neck = 0.32 * smooth(1490, 1575, z) * (1 - smooth(62, 140, abs(x)))
    return {
        'spine_04': 1 - arm - neck,
        'clavicle_' + side: 0.75 * arm,
        'upperarm_' + side: 0.25 * arm,
        'neck_01': neck,
    }


def old_parts(mesh):
    for tag, vs in pieces(mesh):
        z = [v.co.z for v in vs]
        if tag == 'Outfit' and max(z) > 1.23:
            yield from vs
        if tag == 'Gear' and max(z) > 1.23:
            # Exclude the vambraces and retain the metal loops on the straps.
            buckle = (
                min(z) > 1.28
                and max(z) < 1.335
                and (
                    max(abs(v.co.x) for v in vs) < 0.06
                    or min(v.co.y for v in vs) > 0.10
                    or min(v.co.y for v in vs) > -0.061
                    and max(v.co.y for v in vs) < -0.044
                )
            )
            if not buckle:
                yield from vs


def far_body():
    # The stock reduction gives the last level fewer than 100 skin
    # triangles and leaves long spikes from wrist to shoulder. Retain the
    # penultimate body. Thin entire lock cards over the opaque scalp.
    source = bpy.data.objects['SK_Milder_Photoreal_LOD2']
    target = bpy.data.objects['SK_Milder_Photoreal_LOD3']
    assert source.vertex_groups.keys() == target.vertex_groups.keys()
    old = target.data
    name = old.name
    target.data = source.data.copy()
    if not old.users:
        bpy.data.meshes.remove(old)
    target.data.name = name


def accessories(mesh, lod):
    # Individual straps collapse to disconnected triangles when the
    # entire dressed body is decimated at once. Identify whole islands.
    for tag, vs in pieces(mesh):
        if tag not in ('Gear', 'Skin'):
            continue
        x = min(abs(v.co.x) for v in vs)
        hi = max(v.co.z for v in vs)
        lo = min(v.co.z for v in vs)
        if lod == 1:
            # The two broad leather rings over the vambraces.
            if tag == 'Gear' and x > 0.32 and 1.06 < lo < 1.10 and 1.17 < hi < 1.2:
                yield from vs
        elif (
            tag == 'Skin'
            and x > 0.4
            and 0.90 < lo < 1.0
            and hi < 1.1
            or tag == 'Gear'
            and 0.62 < lo
            and 0.96 < hi < 1.23
        ):
            yield from vs


def replace_details(bm, obj, lod):
    # Copy complete parts from the preceding reduction, retaining their
    # UVs, split normals and rig. Both lower levels use the same hands.
    donor = bpy.data.objects[f'SK_Milder_Photoreal_LOD{min(1, lod - 1)}']
    assert obj.vertex_groups.keys() == donor.vertex_groups.keys()
    mesh = donor.data
    keep = {v.index for v in accessories(mesh, lod)}
    assert keep
    deform = bm.verts.layers.deform.active
    uv = bm.loops.layers.uv.active
    normals = bm.loops.layers.float_vector['_harness_normals']
    verts = {}
    for i in sorted(keep):
        v = mesh.vertices[i]
        copy = verts[i] = bm.verts.new(v.co)
        for group in v.groups:
            copy[deform][group.group] = group.weight
    for poly in mesh.polygons:
        if poly.vertices[0] not in keep:
            continue
        if bm.faces.get([verts[i] for i in poly.vertices]):
            # Two sides of a collapsed buckle tongue share one face.
            continue
        face = bm.faces.new([verts[i] for i in poly.vertices])
        face.material_index = poly.material_index
        face.smooth = poly.use_smooth
        for loop, index in zip(face.loops, poly.loop_indices):
            loop[normals] = mesh.corner_normals[index].vector
            loop[uv].uv = mesh.uv_layers.active.data[index].uv


def thin_locks(mesh, lod):
    layer = mesh.attributes['hl'].data
    card = 0
    for tag, vs in pieces(mesh):
        if tag != 'Hair':
            continue
        level = round(layer[vs[0].index].value)
        if level == 3:
            card += 1
        if level == 2 or lod == 3 and level == 3 and card % 3:
            yield from vs


def duplicate_skin(bm):
    # The two arm patches were stitched over existing skin. At the weld
    # there are pairs of vertices spanning exactly the same boundary.
    # Retain the more complete fan, breaking ties by original vertex order.
    candidates = set()
    for edge in bm.edges:
        if len(edge.link_faces) > 2 or edge.is_manifold and not edge.is_contiguous:
            candidates.update(
                v for f in edge.link_faces if f.material_index == 0 for v in f.verts if v not in edge.verts
            )
    fans = {v: {frozenset(p for p in f.verts if p != v) for f in v.link_faces} for v in candidates}
    for v, fan in fans.items():
        if any(fan < other or (fan == other and v.index > w.index) for w, other in fans.items()):
            yield v


def seat_shoulders(bm):
    # Flatten the hidden shoulder pad underneath the steel. Fade back
    # into the exposed arm below the deltoid and clear the neck entirely.
    for v in bm.verts:
        x, y, z = v.co
        if not (1.36 < z < 1.56 and 0.080 < abs(x) < 0.315):
            continue
        if not all(f.material_index == 0 for f in v.link_faces):
            continue
        t = smooth(0.080, 0.131, abs(x)) * smooth(1.36, 1.47, z)
        v.co.z -= 0.030 * t
        v.co.y = mix(y, 0.025 + 0.78 * (y - 0.025), t)


class Harness:
    def __init__(self, obj, lod):
        self.obj = obj
        self.lod = lod
        self.mesh = obj.data
        self.bm = bm = bmesh.new()
        self.slots = {
            mat.name.split('_PR_')[-1].split('.')[0]: i for i, mat in enumerate(self.mesh.materials)
        }
        bm.from_mesh(self.mesh)
        # Carry imported custom normals through the topology edit by loop,
        # including split corners on eyes, eyebrows and the strand cards.
        layer = bm.loops.layers.float_vector.new('_harness_normals')
        for f, poly in zip(bm.faces, self.mesh.polygons):
            for l, i in zip(f.loops, poly.loop_indices):
                l[layer] = self.mesh.corner_normals[i].vector
        verts = list(bm.verts)
        discard = list(old_parts(self.mesh))
        if lod >= 2:
            discard.extend(thin_locks(self.mesh, lod))
        if lod:
            discard.extend(accessories(self.mesh, lod))
        bmesh.ops.delete(
            bm, geom=list(set(duplicate_skin(bm)) | {verts[v.index] for v in discard}), context='VERTS'
        )
        if lod:
            replace_details(bm, obj, lod)
        self.buckles = [
            v
            for v in bm.verts
            if 1.28 < v.co.z < 1.335
            and abs(v.co.x) > 0.2
            and all(f.material_index == self.slots['Gear'] for f in v.link_faces)
        ]
        seat_shoulders(bm)
        self.deform = bm.verts.layers.deform.active
        self.uv = bm.loops.layers.uv.active
        self.tags = bm.faces.layers.int.get('harness_piece') or bm.faces.layers.int.new('harness_piece')

    def vertex(self, p, bones=None):
        v = self.bm.verts.new(Vector(p) * 0.001)
        if bones is None:
            bones = weights(p)
        joints = sorted(((w, k) for k, w in bones.items() if w > 0.0001), reverse=True)[:4]
        total = sum(w for w, k in joints)
        for w, k in joints:
            v[self.deform][self.obj.vertex_groups[k].index] = w / total
        return v

    def quad(self, vs, uv, tag, reverse=False):
        for tri in ((0, 1, 2), (0, 2, 3)):
            order = tri[::-1] if reverse else tri
            f = self.bm.faces.new([vs[i] for i in order])
            f.material_index = self.slots['Outfit' if tag in (1, 2, 8) else 'Gear']
            f[self.tags] = tag
            f.smooth = True
            for l, i in zip(f.loops, order):
                l[self.uv].uv = uv[i]

    def grid(self, rows, mapping, tag, reverse=False, closed=False):
        for j, (a, b) in enumerate(pairwise(rows)):
            for i in range(len(a) if closed else len(a) - 1):
                h = (i + 1) % len(a)
                uv = [mapping(i + di, j + dj, i, j) for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1))]
                self.quad([a[i], a[h], b[h], b[i]], uv, tag, reverse)

    def finish(self):
        bm, mesh = self.bm, self.mesh
        bm.normal_update()
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        layer = mesh.attributes['_harness_normals']
        normals = [
            v.vector.copy() if v.vector.length_squared > 0.1 else mesh.vertices[l.vertex_index].normal.copy()
            for l, v in zip(mesh.loops, layer.data)
        ]
        mesh.attributes.remove(layer)
        mesh.normals_split_custom_set(normals)
        assert all(
            0 < len(v.groups) <= 4 and abs(sum(g.weight for g in v.groups) - 1) < 0.001 for v in mesh.vertices
        )
        print('[PR]', self.obj.name, len(mesh.loop_triangles), 'triangles')


# Horizontal sections through the original leather, from the belt to the
# rolled neckline. Keep the centre of the chest full under the buckle.
CHEST = (
    (955, 176, -58, 140),
    (985, 177, -56, 139),
    (1025, 173, -60, 133),
    (1050, 172, -62, 132),
    (1074, 174, -57, 138),
    (1115, 173, -39, 155),
    (1170, 175, -26, 167),
    (1220, 183, -24, 170),
    (1270, 192, -25, 173),
    (1310, 198, -25, 174),
    (1345, 201, -24, 174),
    (1370, 205, -22, 170),
    (1395, 206, -11, 162),
    (1425, 205, 3, 148),
    (1455, 195, 10, 135),
)


def chest(a, z):
    width, y, depth = profile(CHEST, z)
    c, s = cos(a), sin(a)
    width *= 1 + 0.09 * s * s * c * c
    return Vector((width * s, y - depth * c, z))


def jerkin(h):
    n = (36, 28, 22, 14)[h.lod]
    indices = (
        range(15),
        (0, 1, 2, 4, 5, 6, 7, 8, 10, 11, 12, 14),
        (0, 2, 4, 6, 8, 10, 12, 14),
        (0, 2, 5, 8, 11, 14),
    )[h.lod]
    levels = [CHEST[i][0] for i in indices]
    rows = []
    for z in levels:
        row = []
        for i in range(n):
            a = tau * i / n - pi / 2
            p = chest(a, z)
            p.z += (3 * sin(3 * a + 1) + 2 * sin(7 * a)) * (1 - smooth(955, 1010, z))
            row.append(h.vertex(p))
        rows.append(row)

    def mapping(i, j, k, l):
        u = (i % (n // 2)) / (n // 2)
        if i > k and not u:
            u = 1.0
        v = (levels[j] - 955) / 500
        if k < n // 2:
            return (0.337 + 0.262 * u, 0.563 - 0.205 * v)
        return (0.547 - 0.207 * v, 0.157 + 0.127 * u)

    h.grid(rows, mapping, 1, closed=True)


def collar(h):
    # The underside of the hem turns back onto the jerkin. The outer
    # sweep bends up over the trapezius, then curls into the neck band.
    n = (32, 26, 20, 14)[h.lod]
    rows = []
    levels = (
        (0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11),
        (0, 1, 2, 3, 5, 6, 7, 8, 9, 10, 11),
        (0, 1, 2, 4, 6, 8, 9, 10, 11),
        (0, 1, 3, 6, 8, 10, 11),
    )[h.lod]
    for j in levels:
        row = []
        for i in range(n):
            a = tau * i / n - pi / 2
            s, c = sin(a), cos(a)
            front = max(0, c)
            back = max(0, -c)
            hem = 1.419 - 0.046 * front**2 - 0.037 * back**2
            t = max(0, min(1, (j - 2) / 6))
            top = max(0, (j - 8) / 3)
            z = hem + (1.530 - hem) * (1 - (1 - t) ** 1.25) + (0.029 - 0.015 * front**2) * top
            z += 0.032 * s * s * t + 0.022 * back * t + 0.012 * sin(pi * t) * s * s
            tuck = (0.038, 0.003, 0)[min(j, 2)]
            z += (0.007, -0.002, 0)[min(j, 2)] - (0.007 if j == 11 else 0)
            width = 0.243 - (0.243 - 0.093) * t**2.11
            depth = 0.167 + 0.040 * front - (0.073 + 0.043 * front) * t**1.85
            roll = (0, 0.004, 0.001, -0.036)[max(0, j - 8)]
            fold = 0.002 * cos(a * 12 + 2 * t) * (1 - t) * (0.4 + 0.6 * front)
            p = Vector(((width + fold - tuck + roll) * s, 0.007 - (depth + fold - tuck + roll) * c, z)) * 1000
            row.append(h.vertex(p))
        rows.append(row)

    def mapping(i, j, k, l):
        # Keep the piping inside the clean seam next to the quilted
        # panels. The old bake folds back on itself at the shoulder.
        if levels[l] >= 8:
            return (0.754 + 0.010 * (levels[j] - 8) / 3, 0.595 + 0.30 * i / n)
        u = mix(0.633, 0.719, levels[j] / 8)
        v = 0.733 + 0.125 * (2 * i / n) if k < n // 2 else 0.554 + 0.071 * (2 * i / n - 1)
        return (u, v)

    h.grid(rows, mapping, 2, closed=True)


def baldric(h):
    # Trace the belt around the torso in cylindrical coordinates. Turn
    # under at both ends inside the cowl, and round the two leather edges.
    guide = (
        (-0.42, 1416),
        (-0.13, 1310),
        (0.06, 1240),
        (0.46, 1125),
        (0.89, 1054),
        (1.29, 1035),
        (1.64, 1033),
        (2.0, 1043),
        (2.52, 1110),
        (2.97, 1218),
        (3.22, 1320),
        (3.58, 1422),
    )

    def point(t):
        k = int(t)
        a, b, c, d = [Vector(guide[max(0, min(i, len(guide) - 1))]) for i in range(k - 1, k + 3)]
        f = t - k
        return b + (0.5 * f) * ((c - a) + f * ((2 * a - 5 * b + 4 * c - d) + f * (3 * (b - c) + d - a)))

    n = (44, 33, 27, 22)[h.lod]
    rows = []
    section = ((-17, -2, 0.0055), (-17, 5, 0.007), (17, 5, 0.028), (17, -2, 0.030))
    for j in range(n + 1):
        t = (len(guide) - 1) * j / n
        a, z = point(t)
        da, dz = point(t + 0.01) - point(t - 0.01)
        dx, dh = Vector((-dz, 180 * da)).normalized()
        row = []
        for w, r, u in section:
            phi = a + w * dx / 180
            p = chest(phi, z + w * dh)
            p += Vector((sin(phi), -cos(phi), 0)) * (r + (0, 1, 3, 5)[h.lod])
            row.append(h.vertex(p))
        rows.append(row)
    h.grid(rows, lambda i, j, k, l: (section[i][2], 0.086 + 0.789 * j / n), 3, reverse=True)


def plate_uv(chart, levels, length, width, rotated):
    u, v, x, y = chart

    def mapping(i, j, k, l):
        along, across = levels[j] / length, i / width
        if rotated:
            along, across = across, along
        return (mix(u, x, across), mix(v, y, along))

    return mapping


def shoulder(h, sign):
    side = 'l' if sign == 1 else 'r'
    origin = Vector((190 * sign, 25.6, 1435.8))
    axis = (Vector((350 * sign, 19, 1209)) - origin).normalized()
    up = (Vector((0, 0, 1)) - axis * axis.z).normalized()
    forward = sign * axis.cross(up)

    def vertex(s, r, a, cap=False):
        p = origin + axis * s + (up * cos(a) + forward * sin(a)) * r
        clav = 0.68 * (1 - smooth(-54, 73, s)) if cap else 0.0
        return h.vertex(p, {'upperarm_' + side: 1 - clav, 'clavicle_' + side: clav})

    # Rolled edge at the base of each plate. Shorten the sides near the
    # armpit to keep the cap in front of the leather armhole.
    cap = (
        (-76, 24),
        (-85, 55),
        (-68, 82),
        (-46, 102),
        (-21, 111),
        (4, 115),
        (28, 116),
        (52, 115),
        (72, 112),
        (76, 113),
        (80, 112),
        (81, 109),
        (80, 104),
    )
    first = ((55, 102), (73, 103), (94, 102), (115, 100), (119, 102), (123, 100), (123, 96))
    last = ((102, 94), (117, 94), (135, 92), (152, 91), (155, 93), (159, 91), (156, 53))
    charts = (
        ((0.164, 0.868, 0.347, 0.956), (0.311, 0.640, 0.341, 0.780), (0.613, 0.875, 0.735, 0.904))
        if sign > 0
        else ((0.363, 0.823, 0.546, 0.911), (0.937, 0.008, 0.968, 0.148), (0.613, 0.915, 0.735, 0.944))
    )
    for ix, pattern in enumerate((cap, first, last)):
        n = ((16, 14, 12, 10) if not ix else (14, 12, 10, 8))[h.lod]
        levels = (
            (range(13), (0, 1, 2, 3, 4, 6, 8, 10, 12), (0, 2, 3, 5, 7, 10, 12), (0, 2, 4, 6, 10, 12))
            if not ix
            else (range(7), (0, 1, 3, 4, 6), (0, 2, 5, 6), (0, 5, 6))
        )[h.lod]
        rows = []
        for j in levels:
            s, r = pattern[j]
            row = []
            for i in range(-1, n + 2):
                a = (2 * min(n, max(0, i)) / n - 1) * (2.22 - 0.09 * ix)
                turn = i < 0 or i > n
                if turn:
                    a *= 1.026
                edge = smooth(1.0, 2.0, abs(a))
                t = s + edge * 30 * (1 - smooth(-90, 45, s))
                radius = r + (0, 1, 2, 4)[h.lod] - edge * 2
                if turn:
                    radius *= 0.64 if not ix else 0.81
                row.append(vertex(t, radius, a, ix == 0))
            rows.append(row)
        mapping = plate_uv(charts[ix], levels, len(pattern) - 1, n + 2, ix == 1)
        h.grid(rows, mapping, 4 + ix, reverse=sign < 0)

    # Under the steel the leather cap returns into the arm. This
    # closes the old cut along the rear of both shoulders on the walk.
    n = (18, 16, 14, 12)[h.lod]
    rows = []
    lining = ((-60, 60), (-24, 86), (20, 96), (62, 92), (84, 84), (96, 53))
    for s, r in lining:
        row = []
        for i in range(n):
            a = tau * i / n
            inside = max(0, -cos(a))
            row.append(vertex(s, r - (22 if s > 35 else 8) * inside, a, True))
        rows.append(row)
    u = 0.034 if sign == 1 else 0.094
    h.grid(
        rows, lambda i, j, k, l: (u + 0.051 * j / 5, 0.510 + 0.201 * i / n), 8, reverse=sign < 0, closed=True
    )

    # Position each iron buckle on the outside of the lower lame.
    for v in h.buckles:
        if v.co.x * sign < 0.2:
            continue
        p = v.co * 1000 - origin
        s = axis.dot(p)
        radial = p - axis * s
        r = radial.length + (9 if sign == 1 else 17) + (0, 1, 2, 4)[h.lod]
        v.co = (origin + axis * s + radial.normalized() * r) * 0.001
        v[h.deform].clear()
        v[h.deform][h.obj.vertex_groups['upperarm_' + side].index] = 1.0

    n = (32, 24, 20, 16)[h.lod]
    band = ((-9, -5), (-8, 0), (8, 0), (9, -5))
    rows = []
    for ds, dr in band:
        row = []
        for i in range(n):
            a = tau * i / n
            bend = smooth(2.12, 2.94, min(a, tau - a))
            r = mix(97, 68, bend)
            row.append(vertex(138 + ds, r + dr + (0, 1, 2, 4)[h.lod], a))
        rows.append(row)
    u = 0.897 if sign > 0 else 0.916
    h.grid(
        rows, lambda i, j, k, l: (u + 0.012 * j / 3, 0.009 + 0.241 * i / n), 7, reverse=sign < 0, closed=True
    )


def fit():
    bodies = [bpy.data.objects[f'SK_Milder_Photoreal_LOD{lod}'] for lod in range(4)]
    if any(obj.data.get('dink_harness_fitted') for obj in bodies):
        raise ValueError('Use the unfitted Milder source')
    far_body()
    for lod, obj in enumerate(bodies):
        h = Harness(obj, lod)
        jerkin(h)
        collar(h)
        baldric(h)
        for sign in (1, -1):
            shoulder(h, sign)
        h.finish()
        obj.data['dink_harness_fitted'] = True


if __name__ == '__main__':
    fit()
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath)
