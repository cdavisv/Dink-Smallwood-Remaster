"""Fit the hero's pack after body reduction and before physique and blink keys.

Dimensions are millimetres. Texture coordinates below refer to a 1024 square
view of the original Gear atlas. The coat and trousers share a bend at the hip.
"""

import math
from itertools import accumulate, pairwise
from math import cos, pi, sin

import bmesh
from garment_fit import bind, pieces, smooth
from mathutils import Vector
from mathutils.bvhtree import BVHTree

# Inside and outside edges of the harness on the right of the model. Both
# ends turn onto the bag instead of following the body underneath it.
HARNESS = (
    ((58, 154, 1413), (87, 154, 1413)),
    ((60, 149, 1438), (90, 149, 1436)),
    ((64, 138, 1456), (94, 139, 1454)),
    ((68, 125, 1475), (98, 127, 1472)),
    ((72, 108, 1496), (102, 110, 1492)),
    ((76, 90, 1516), (106, 93, 1511)),
    ((80, 68, 1531), (110, 72, 1525)),
    ((84, 44, 1537), (113, 48, 1527)),
    ((88, 22, 1536), (116, 26, 1525)),
    ((90, 4, 1527), (118, 10, 1519)),
    ((92, -11, 1515), (120, -5, 1510)),
    ((94, -26, 1503), (122, -19, 1499)),
    ((95, -39, 1490), (124, -33, 1487)),
    ((96, -52, 1477), (125, -46, 1473)),
    ((97, -64, 1462), (126, -58, 1460)),
    ((98, -75, 1447), (127, -69, 1447)),
    ((99, -83, 1432), (128, -76, 1432)),
    ((101, -91, 1416), (130, -83, 1417)),
    ((103, -99, 1399), (132, -89, 1400)),
    ((106, -105, 1382), (134, -93, 1385)),
    ((110, -111, 1365), (137, -96, 1371)),
    ((115, -113, 1349), (140, -96, 1357)),
    ((120, -112, 1333), (145, -95, 1344)),
    ((127, -109, 1317), (149, -91, 1331)),
    ((135, -103, 1301), (153, -85, 1319)),
    ((143, -93, 1286), (157, -76, 1307)),
    ((150, -80, 1274), (161, -64, 1297)),
    ((155, -65, 1263), (164, -49, 1287)),
    ((158, -47, 1253), (166, -34, 1279)),
    ((161, -29, 1245), (167, -18, 1272)),
    ((162, -9, 1239), (168, -2, 1268)),
    ((161, 10, 1235), (167, 16, 1264)),
    ((159, 28, 1232), (165, 34, 1261)),
    ((155, 46, 1229), (162, 52, 1258)),
    ((150, 64, 1226), (156, 71, 1255)),
    ((143, 81, 1223), (149, 89, 1252)),
    ((135, 98, 1221), (141, 105, 1250)),
    ((128, 115, 1219), (133, 121, 1248)),
    ((124, 132, 1217), (128, 137, 1246)),
    ((122, 149, 1215), (125, 152, 1244)),
    ((121, 165, 1213), (124, 168, 1242)),
    ((120, 181, 1211), (123, 185, 1240)),
    ((116, 195, 1209), (121, 200, 1238)),
    ((108, 207, 1208), (115, 213, 1237)),
)


def chart(x, y):
    return x / 1024, 1 - y / 1024


class Pack:
    def __init__(self, obj, lod):
        self.lod = lod
        self.obj = obj
        mesh = obj.data
        self.slot = mesh.materials.find('MI_Dink_PR_Gear')
        self.bone = obj.vertex_groups['spine_04'].index
        self.rigid = {self.bone: 1.0}
        # Keep the fitted sack itself. Replace the flap, its clasps, and
        # both harness straps. The bracers sit on the outstretched arms.
        drop = set()
        bag = set()
        for tag, vs in pieces(mesh):
            if tag != 'Gear' or max(v.co.z for v in vs) < 1.10 or min(abs(v.co.x) for v in vs) > 0.27:
                continue
            sack = (
                min(v.co.y for v in vs) > 0.06
                and min(v.co.z for v in vs) < 1.18
                and max(v.co.z for v in vs) > 1.4
            )
            (bag if sack else drop).update(v.index for v in vs)
        if not bag or not drop or self.slot < 0:
            raise ValueError('Dink needs his original pack and gear atlas')
        self.fit_waist(mesh)
        self.bm = bmesh.new()
        self.bm.from_mesh(mesh)
        self.bm.verts.ensure_lookup_table()
        self.uv = self.bm.loops.layers.uv.active
        self.weights = self.bm.verts.layers.deform.active
        self.skin = {}
        self.coords = [v.co * 1000 for v in mesh.vertices]
        self.cloth = [tuple(t.vertices) for t in mesh.loop_triangles if t.material_index == 3]
        self.surface = BVHTree.FromPolygons(self.coords, self.cloth, all_triangles=True)
        self.links = [{g.group: g.weight for g in v.groups} for v in mesh.vertices]
        bmesh.ops.delete(self.bm, geom=[self.bm.verts[i] for i in drop], context='VERTS')
        self.faces = []

    def fit_waist(self, mesh):
        # The tunic extends below the belt. Set the waistband underneath
        # the hem and draw the leather in gently under the belt, keeping
        # the visible trouser legs, buckle and boot fit untouched.
        for slot, vs in pieces(mesh):
            bottom = min(v.co.z for v in vs)
            top = max(v.co.z for v in vs)
            if slot == 'Outfit' and bottom < 0.4 and 0.90 < top < 1:
                zone = 'waistband'
            elif slot == 'Outfit' and 0.8 < bottom < 0.9 and top > 1.48:
                zone = 'coat'
            elif slot == 'Gear' and 0.8 < bottom < 0.9 and 1 < top < 1.03:
                zone = 'tail'
            elif slot == 'Gear' and 0.97 < bottom < 0.98 and 1.02 < top < 1.04:
                zone = 'belt'
            else:
                continue
            for v in vs:
                x, y, z = v.co
                # A sharp transition between thigh and pelvis folds the
                # trousers through the front during the high running step.
                # Ease both layers through the same arc, fading into the
                # original skin at the knee and above the belt.
                if 0.50 < z < 1.12:
                    t = 1 - smooth(0.54, 1.13, z)
                    left = smooth(-0.064, 0.064, x)
                    bind(
                        self.obj,
                        v,
                        {'pelvis': 1 - t, 'thigh_twist_01_l': t * left, 'thigh_twist_01_r': t * (1 - left)},
                        smooth(0.50, 0.69, z) * (1 - smooth(1.04, 1.12, z)),
                    )
                radial = Vector((x, y + 0.044, 0)).normalized()
                if zone == 'waistband':
                    offset = -(13 + 2 * self.lod) * smooth(0.765, 0.868, z)
                elif zone == 'coat':
                    offset = -(6 + 2 * self.lod) * smooth(0.925, 0.975, z) * (1 - smooth(1.03, 1.09, z))
                elif zone == 'belt':
                    # The band rides higher at the back. Flare the lower
                    # rim over the hips and roll the upper one inwards.
                    row = z * 1000 - 975 - 20 * smooth(-0.20, 0.11, y)
                    side = smooth(0.032, 0.116, abs(x)) if y < -0.02 else 0.58
                    offset = (7.2 - 1.5 * self.lod) * side * (1 - smooth(4, 22, row))
                    offset -= (5.5 + 1.25 * self.lod) * smooth(15, 35, row) * (0.42 + 0.58 * side)
                else:
                    # Continue past the hem. The old tip doubled back
                    # through the coat, pulling out a thin black sliver.
                    if z < 0.869:
                        v.co.x += 0.029
                        v.co.y -= 0.009
                    offset = (5 + self.lod) * (1 - smooth(0.945, 1, z))
                    offset -= (1 + self.lod) * (1 - smooth(0.91, 0.96, z))
                v.co += radial * (offset * 0.001)
        mesh.update()

    def bind(self, point, follow):
        """Move the exposed strap with the cloth. Both end tabs ride the pack."""
        hit, _, idx, _ = self.surface.find_nearest(point)
        a, b, c = self.cloth[idx]
        p, q, r = [self.coords[i] for i in (a, b, c)]
        weights = {self.bone: 1 - follow}
        areas = [
            (q - hit).cross(r - hit).length,
            (r - hit).cross(p - hit).length,
            (p - hit).cross(q - hit).length,
        ]
        for i, area in zip((a, b, c), areas):
            for key, w in self.links[i].items():
                weights[key] = weights.get(key, 0) + follow * w * area / sum(areas)
        top = sorted(weights.items(), key=lambda it: -it[1])[:4]
        total = sum(w for _, w in top)
        return {key: w / total for key, w in top if w > 0}

    def point(self, p, uv, w=None):
        v = self.bm.verts.new(Vector(p) * 0.001)
        for bone, value in (w if w is not None else self.rigid).items():
            v[self.weights][bone] = value
        self.skin[v] = chart(*uv)
        return v

    def face(self, ring):
        f = self.bm.faces.new(ring)
        f.material_index = self.slot
        f.smooth = True
        for loop in f.loops:
            loop[self.uv].uv = self.skin[loop.vert]
        self.faces.append(f)

    def loft(self, rows, closed=False):
        # Rings run around each cross section. End caps are triangulated
        # below with the rest of the new geometry.
        if not closed:
            self.face(rows[0][::-1])
            self.face(rows[-1])
        for a, b in zip(rows, rows[1:] + (rows[:1] if closed else [])):
            for j in range(len(a)):
                self.face((a[j - 1], a[j], b[j], b[j - 1]))

    def strip(self, path, depth=3.8, side=1, panel='harness'):
        # The leather has a rolled edge with the two stitch lines inboard.
        rows = []
        for a, b, n, t, follow in path:
            axis = (b - a).normalized()
            n = (n - axis * axis.dot(n)).normalized()
            row = []
            shape = [(0, 0), (0, 0.76), (0.09, 1), (0.91, 1), (1, 0.76), (1, 0)]
            if self.lod >= 2:
                shape = [(0, 0), (0, 1), (1, 1), (1, 0)]
            for u, h in shape:
                p = a.lerp(b, u)
                # The vertical and horizontal atlas strips each have a face
                # and a lining. Keep the seam on the underside of the welt.
                across = 7.3 + 24.2 * u if h else 5.5 + 28 * u
                if panel == 'clasp':
                    across = 17.4 + 15 * u if h else 15.4 + 18.8 * u
                    uv = (across, (57 + 79 * t) if side > 0 else (156 + 91 * t))
                elif panel == 'handle':
                    uv = (across, 283 + 92 * t)
                else:
                    uv = (across, 1004 - 619 * t) if side > 0 else (142 + 634 * t, 1024 - across)
                row.append(self.point(p + n * (depth * h), uv, self.bind(p, follow) if follow else None))
            rows.append(row)
        start = len(self.faces)
        self.loft(rows)
        for i in range(1, len(rows)):
            back = self.faces[start + 2 + (i - 1) * len(rows[0])]
            for loop in back.loops:
                u, v = loop[self.uv].uv
                if panel == 'clasp':
                    u = (70 / 1024) - u
                elif side > 0:
                    u = (67 / 1024) - u
                else:
                    v = (67 / 1024) - v
                loop[self.uv].uv = u, v

    def harness(self, side):
        path = []
        for i, (p, q) in enumerate(HARNESS):
            if self.lod >= 2 and i % 2 and i not in (1, 5, 7, 9, 13, 15, 23, 27, 37, 41, 43):
                continue
            a, b = Vector(p), Vector(q)
            a.x *= side
            b.x *= side
            m = (a + b) * 0.5
            if i < 17:
                n = Vector((side * 18, m.y - 25, max(0, m.z - 1390)))
            elif i < 35:
                n = Vector((m.x, m.y, 0))
            else:
                n = Vector((side * 100, max(0, m.y - 170) * 2, 0))
            # Follow the outward surface of the convex chest instead of
            # leaving a straight span of leather above the curved jerkin.
            if 15 <= i <= 35:
                radial = n.normalized()
                clearance = (2.65, 4.7, 5.9, 6.0)[self.lod]
                for edge in (a, b):
                    hit, _, _, distance = self.surface.ray_cast(edge + radial * 20, -radial, 36)
                    if hit is not None:
                        edge += radial * max(-7, min(2, 20 + clearance - distance)) * smooth(14, 17, i)
            elif self.lod >= 2 and 2 <= i <= 13:
                a += n.normalized() * 2.9
                b += n.normalized() * 2.9
            follow = smooth(1, 5, i) * (1 - smooth(32, 39, i))
            path.append((a, b, n, i / (len(HARNESS) - 1), follow))
        self.strip(path, side=side)
        if self.lod < 2:
            self.metal(Vector((side * 122, 196, 1224)), Vector((side, 0.35, -0.08)), 3.5)

    def flap(self):
        # A single returned sheet folds over the crown of the sack.
        # (depth, height, half-width, edge setback, edge rise)
        curve = [
            (138, 1425, 83, 0, -3),
            (141, 1437, 87, 0, -3),
            (151, 1442, 90, 0, -3),
            (169, 1443, 92, -1, -3),
            (182, 1442, 93, -2, -3),
            (197, 1438, 94, -4, -3),
            (211, 1431, 95, -4, -3),
            (222, 1421, 95, -6, -2),
            (228, 1408, 95, -6, -1),
            (232, 1391, 95, -6, 0),
            (236, 1372, 95, -6, 0),
            (240, 1352, 95, -6, 0),
            (244, 1332, 95, -6, 0),
            (248, 1312, 95, -6, 1),
            (251, 1293, 95, -7, 2),
            (253, 1275, 94, -8, 5),
            (252, 1259, 93, -8, 10),
            (251, 1247, 90, -8, 14),
            (250, 1241, 85, -8, 14),
        ]
        if self.lod > 1:
            curve = [r for i, r in enumerate(curve) if i not in (2, 4, 6, 9, 11, 13, 15)]
        steps = (16, 12, 8, 6)[self.lod]
        rows = []
        # Follow the length of the leather around the bend. Projecting
        # the return onto the depth axis stretches the grain at the crown.
        # The clean band on the old atlas ends before the baked crease.
        distances = [math.dist(a[:2], b[:2]) for a, b in pairwise(curve)]
        arc = list(accumulate(distances, initial=0.0))
        for i, (y, z, w, sy, sz) in enumerate(curve):
            y0, z0 = curve[max(0, i - 1)][:2]
            y1, z1 = curve[min(i + 1, len(curve) - 1)][:2]
            norm = Vector((0, z0 - z1, y1 - y0)).normalized()
            # The original AO has two strap shadows up to row 216.
            # Keep those under the closing tabs, then spend the rest of
            # the clean leather on the bend. The inner return is hidden.
            length = arc[-1] - arc[i]
            v = 119 + 1.04 * min(length, 94) + 0.405 * max(0, min(length, 256) - 94)
            v += 0.12 * max(0, length - 256)
            row = []
            for j in range(steps + 1):
                x = 2 * j / steps - 1
                p = Vector((w * x, y + sy * x**4, z + sz * x * x))
                # Allow for the high centre of the sack on the broad build.
                p.z += 5 * smooth(1410, 1436, z) * smooth(138, 163, y)
                if self.lod == 3 and i > 1:
                    p += norm * 2.1
                p += norm * (0.85 * sin(4 * x + z * 0.025) + 0.7 * cos(9 * x + z * 0.011))
                row.append(self.point(p, (733 + 83 * x, v)))
            # Return the edges around the silhouette. The lining sits
            # against the sack, with its own UV strip under the leather.
            for j in range(steps, -1, -1):
                p = row[j].co * 1000 - norm * 3.2
                row.append(self.point(p, (651 + 164 * j / steps, 366 - 65 * i / (len(curve) - 1))))
            rows.append(row)
        start = len(self.faces)
        self.loft(rows)
        # Cap the sheet with its own 3 mm welt. Reusing the front/lining
        # UVs here would project the entire flap onto the cut edge.
        for cap, ring, shift in ((self.faces[start], rows[0], 3), (self.faces[start + 1], rows[-1], -3)):
            for loop in cap.loops:
                j = ring.index(loop.vert)
                if j > steps:
                    u, v = self.skin[ring[-1 - j]]
                    loop[self.uv].uv = u, v - shift / 1024
        # Each cut edge has a narrow strip outside the stitch line. Mapping
        # it across the entire lining would bleed the lining into the welt.
        for i in range(len(rows) - 1):
            for j, shift in ((0, -3), (steps + 1, 3)):
                edge = self.faces[start + 2 + len(rows[0]) * i + j]
                for loop in edge.loops:
                    for ring in rows[i : i + 2]:
                        if loop.vert == ring[j - 1 if j == 0 else j]:
                            u, v = self.skin[ring[0 if j == 0 else steps]]
                            loop[self.uv].uv = u + shift / 1024, v

    def metal(self, centre, axis, radius, brass=True):
        n = axis.normalized()
        u = n.orthogonal().normalized()
        v = n.cross(u)
        count = (12, 8, 6, 5)[self.lod]
        rings = []
        for rise, r in [(-0.6, 0.93), (0.2, 1), (0.53, 0.65)]:
            ring = []
            for j in range(count):
                a = 2 * pi * j / count
                p = centre + (u * (r * cos(a)) + v * (r * sin(a)) + n * rise) * radius
                ring.append(
                    self.point(
                        p, ((148 if brass else 944) + 6 * r * cos(a), (22 if brass else 664) + 6 * r * sin(a))
                    )
                )
            rings.append(ring)
        self.loft(rings)

    def clasp(self, side):
        x = side * 55
        # Raised tab on the flap, angled over the rim and buckled to
        # the lower strap sewn into the body of the pack.
        path = []
        for y, z, w in [
            (243, 1342, 6),
            (244, 1339, 10),
            (247, 1322, 10),
            (250, 1300, 10),
            (253, 1278, 10),
            (253, 1255, 10),
            (251, 1246, 10),
            (248, 1240, 10),
            (241, 1233, 10),
            (235, 1225, 10),
            (232, 1219, 10),
            (227, 1211, 10),
            (219, 1201, 10),
            (209, 1192, 10),
            (206, 1190, 7),
            (202, 1189, 3),
        ]:
            y += (1.4 if self.lod < 3 else 3.5) * smooth(1206, 1240, z)
            path.append(
                (
                    Vector((x - w, y, z)),
                    Vector((x + w, y, z)),
                    Vector((0, 1, min(0, (1245 - z) * -0.02))),
                    (1342 - z) / 153,
                    0,
                )
            )
        self.strip(path, 3.1, side, 'clasp')
        if self.lod < 3:
            self.metal(Vector((x, 250, 1330)), Vector((0, 1, 0.2)), 3.3)
        mid = Vector((x, 236 + (2 if self.lod == 3 else 0), 1217))
        up = Vector((0, 0.55, 0.835)).normalized()
        out = Vector((0, up.z, -up.y))
        right = Vector((1, 0, 0))
        rings = []
        count = (24, 16, 12, 8)[self.lod]
        sides = (7, 5, 4, 4)[self.lod]
        for j in range(count):
            a = 2 * pi * j / count

            def sp(t):
                return math.copysign(abs(t) ** 0.5, t)

            offset = right * (14 * sp(cos(a))) + up * (11 * sp(sin(a)))
            axis = (right * sp(cos(a)) ** 3 + up * sp(sin(a)) ** 3).normalized()
            rings.append(
                [
                    self.point(
                        mid + offset + (axis * cos(b) + out * sin(b)) * 2.2,
                        (934 + offset.x + 2 * cos(b), 665 + offset.z + 2 * sin(b)),
                    )
                    for b in [2 * pi * k / sides for k in range(sides)]
                ]
            )
        self.loft(rings, True)
        if self.lod < 3:
            pin = []
            for t in (-11, 11):
                pin.append(
                    [
                        self.point(
                            mid + up * t + out * 1.7 + (right * cos(a) + out * sin(a)) * 1.45,
                            (940 + 3 * cos(a), 662 + t),
                        )
                        for a in [2 * pi * k / 6 for k in range(6)]
                    ]
                )
            self.loft(pin)

    def grip(self):
        # A short folded carry loop with a riveted foot at either end.
        if self.lod == 3:
            return
        path = []
        half = [(0, 1468), (18, 1468), (28, 1466), (35, 1460), (39, 1453), (43, 1449), (50, 1448), (58, 1447)]
        for x, z in [(-x, z) for x, z in half[:0:-1]] + half:
            width = 9 if abs(x) < 39 else 10
            path.append(
                (
                    Vector((x, 167 - width, z)),
                    Vector((x, 167 + width, z)),
                    Vector((0, 0, 1)),
                    0.5 + x / 116,
                    0,
                )
            )
        self.strip(path, 4, panel='handle')
        if self.lod < 2:
            for side in [-1, 1]:
                self.metal(Vector((50 * side, 167, 1452)), Vector((0, 0, 1)), 3.3)

    def finish(self):
        self.flap()
        self.grip()
        for side in (-1, 1):
            self.harness(side)
            self.clasp(side)
        bmesh.ops.triangulate(self.bm, faces=self.faces)
        bmesh.ops.recalc_face_normals(self.bm, faces=[f for f in self.bm.faces if f.verts[0] in self.skin])
        self.bm.to_mesh(self.obj.data)
        self.bm.free()
        self.obj.data.update()
