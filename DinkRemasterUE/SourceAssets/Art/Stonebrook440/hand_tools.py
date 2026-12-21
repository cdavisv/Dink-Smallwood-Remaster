"""Three loose hand tools on 440, authored in millimetres on one trim sheet."""

import itertools
from math import copysign, cos, pi, sin, tau

import bmesh
import bpy

TOOLS = ('SM_Axe_Felling_01', 'SM_Hatchet_01', 'SM_Tongs_Iron_01')
MATERIAL = 'MI_S440_HandTools'


def rounded(value, exponent):
    return copysign(abs(value) ** exponent, value)


class Tool:
    def __init__(self, level):
        self.level = level
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')

    def face(self, ring, chart, smooth=True):
        face = self.bm.faces.new(ring)
        face.smooth = smooth
        for loop, (u, v) in zip(face.loops, chart):
            loop[self.uv].uv = u / 1024, 1 - v / 1024

    def loft(self, rows, rect, caps, stations=None):
        """Unroll the skin along U. Keep both cut ends on their own discs."""
        u, v, w, h = rect
        rings = [[self.bm.verts.new(point) for point in row] for row in rows]
        n = len(rows[0])
        if stations is None:
            distance = [0.0]
            for a, b in itertools.pairwise(rings):
                distance.append(distance[-1] + sum((p.co - q.co).length for p, q in zip(a, b)) / n)
            stations = [d / distance[-1] for d in distance]
        lengths = [0.0]
        for j in range(n):
            lengths.append(lengths[-1] + sum((row[j].co - row[(j + 1) % n].co).length for row in rings))
        for i, (a, b) in enumerate(itertools.pairwise(rings)):
            lo, hi = [u + w * t for t in stations[i : i + 2]]
            for j in range(n):
                k = (j + 1) % n
                y, z = [v + h * d / lengths[-1] for d in lengths[j : j + 2]]
                self.face([a[j], a[k], b[k], b[j]], [(lo, y), (lo, z), (hi, z), (hi, y)])
        for ring, (cx, cy, rx, ry) in zip((rings[0], rings[-1]), caps):
            self.face(
                ring, [(cx + rx * cos(tau * j / n), cy + ry * sin(tau * j / n)) for j in range(n)], False
            )

    def axe(self, small):
        level = self.level
        length = 400 if small else 860
        eye = length - 55
        sides = ((14, 10, 8) if small else (20, 14, 10))[level]

        def haft(x, ry, rz):
            t = x / length
            centre = 11 * sin(t * pi) - 18 * (max(0, 1 - x / (length * 0.24))) ** 2
            z = -2 * (1 - t) ** 3
            return [
                (x, centre + ry * cos(tau * j / sides), z + rz * sin(tau * j / sides)) for j in range(sides)
            ]

        # Swept heel, palm swell and oval neck. The wedge is driven into
        # the exposed cut end beyond the cheeks, along the haft grain.
        profile = [
            (0, 13, 9),
            (2, 18, 13),
            (6, 21, 15),
            (13, 21, 15),
            (0.063 * length, 18, 13),
            (0.11 * length, 16, 12),
            (0.16 * length, 15, 11.6),
            (0.23 * length, 15, 11.6),
            (0.32 * length, 15.5, 11.7),
            (0.48 * length, 16, 12.1),
            (0.62 * length, 16.4, 12.2),
            (eye - 86, 16.6, 12.2),
            (eye - 57, 17, 12.6),
            (eye - 35, 18, 13.1),
            (eye, 17, 12),
            (length - 6, 16, 11.7),
            (length - 2, 15, 11),
            (length, 13, 9),
        ]
        if level:
            profile = [p for i, p in enumerate(profile) if i not in (1, 5, 7, 9, 12, 15)]
        self.loft(
            [haft(*row) for row in profile], (12, 12, 1000, 138), [(65, 232, 52, 49), (192, 232, 52, 49)]
        )
        if level < 2:
            wedge = [
                [(x, y, z) for y, z in [(-10, -1.8), (10, -1.8), (10, 1.8), (-10, 1.8)]]
                for x in (length - 3, length + 1.6)
            ]
            self.loft(wedge, (254, 178, 25, 53), [(262, 259, 7, 8), (262, 283, 7, 8)])
        # A few turns of waxed leather protect the wood just below the eye.
        count = 3 if small else 4
        for index in range(count):
            x = eye - 44 - index * 9
            r = 18.9 - index * 0.25
            roll = [(x - 8.9, r - 0.75), (x - 7.5, r), (x - 1.6, r + 0.08), (x, r - 0.74)]
            if level == 2:
                roll = roll[::2]
            self.loft(
                [haft(at, radius, radius * 0.747) for at, radius in roll],
                (316 + index * 70, 177, 48, 120),
                [(655 + index * 86, 207, 28, 27), (655 + index * 86, 272, 28, 27)],
            )
        # The poll and the blade form one forging. A convex grind runs
        # into a thin, curved cutting edge along the bright metal strip.
        depth = 130 if small else 200
        height = 110 if small else 170
        profile = [
            (62, 58, 11),
            (60, 64, 14),
            (56, 67, 15),
            (40, 66, 15.2),
            (24, 66, 15.6),
            (14, 68, 16.9),
            (3, 70, 17.55),
            (-12, 69, 16.9),
            (-23, 66, 14.3),
            (-36, 65, 11.6),
        ]
        for s in (0.12, 0.25, 0.42, 0.57, 0.69, 0.79, 0.87, 0.93, 0.976, 1):
            profile.append(
                (-36 - s * (depth - 71), 65 + (height - 65) * s**1.66, 11.6 * (1 - s) ** 0.68 + 0.46 * s)
            )
        if level:
            omit = (3, 5, 8, 10, 12, 14, 17) if level == 1 else (1, 3, 5, 7, 8, 10, 11, 13, 14, 15, 17, 18)
            profile = [p for i, p in enumerate(profile) if i not in omit]
        n = ((16, 12, 8) if small else (24, 16, 12))[level]
        rings = []
        us = []
        for y, width, half in profile:
            t = max(0, (-36 - y) / (depth - 71))
            row = []
            for j in range(n):
                a = tau * j / n
                u = rounded(cos(a), 0.45)
                z = rounded(sin(a), 0.45)
                curve = 12 * (1 - u * u) * t**5
                row.append((eye - 20 * t * t + u * width / 2, y - curve, z * half))
            rings.append(row)
            us.append((62 - y) / (depth + 27))
        self.loft(rings, (22, 331, 953, 362), [(100, 891, 76, 70), (318, 891, 103, 12)], us)

    def tongs(self):
        # Split the reins into two offset cheeks at the pivot. The lips
        # turn in and flatten against the work at the end of the jaws.
        n = (10, 8, 6)[self.level]
        path = [
            (0, 28, 0, 3, 3),
            (1, 28, 0, 5.4, 4.8),
            (4, 28, 0, 6.3, 5.5),
            (17, 27, 0, 6, 5.1),
            (64, 25, 0, 5.8, 4.8),
            (138, 21, 0, 5.6, 4.7),
            (211, 16, 0, 5.4, 4.5),
            (264, 12, 0.6, 5.5, 4.5),
            (285, 10, 1.4, 5.4, 4.4),
            (300, 8, 2.6, 5.6, 4.1),
            (312, 5.5, 3.8, 6.9, 3.5),
            (320, 2, 3.8, 10, 3.4),
            (326, 0.5, 3.8, 12.8, 3.5),
            (332, 0, 3.8, 13, 3.5),
            (338, -1, 3.8, 11.4, 3.5),
            (346, -4, 3.8, 8, 3.4),
            (357, -9, 3.5, 6, 3.8),
            (376, -15, 2, 5.6, 4.2),
            (394, -17, 0.8, 5.3, 4.7),
            (410, -15, 0, 5.2, 5.4),
            (425, -10, 0, 4.3, 6.8),
            (434, -6.5, 0, 4.1, 7.6),
            (443, -5.7, 0, 4.1, 7.8),
            (446, -5.7, 0, 3, 6.5),
        ]
        if self.level:
            omit = (
                (2, 4, 6, 8, 12, 14, 16, 20)
                if self.level == 1
                else (1, 3, 4, 6, 8, 10, 12, 14, 15, 17, 20, 22)
            )
            path = [p for i, p in enumerate(path) if i not in omit]
        for k, sign in enumerate((-1, 1)):
            rings = []
            for x, y, z, r, h in path:
                row = []
                for j in range(n):
                    a = tau * j / n
                    row.append(
                        (x, y * sign + r * rounded(cos(a), 0.64), z * sign + h * rounded(sin(a), 0.64))
                    )
                rings.append(row)
            self.loft(
                rings,
                (18, 338 + k * 217, 850, 150),
                [(900, 385 + k * 217, 25, 24), (963, 385 + k * 217, 25, 24)],
            )
        # Domed peen on both faces with a narrow collar that catches light.
        n = (14, 10, 8)[self.level]
        half = [(0, 4.8), (7.2, 4.8), (7.4, 9.8), (8.3, 10.1), (9, 9.5), (9.2, 7), (10.4, 6.1), (11, 3.8)]
        if self.level:
            half = half[:3] + [half[4], half[-1]]
        rings = []
        for z, r in [(-z, r) for z, r in half[:0:-1]] + half:
            rings.append([(330 + r * cos(tau * j / n), r * sin(tau * j / n), z) for j in range(n)])
        self.loft(rings, (45, 792, 506, 194), [(649, 904, 62, 61), (866, 904, 62, 61)])

    def install(self, obj, material, dimensions):
        if 'Tongs' in obj.name:
            self.tongs()
        else:
            self.axe('Hatchet' in obj.name)
        bm = self.bm
        # Keep exactly the existing envelope, terrain contact and pivot
        # for every LOD. Leave the authored UCX hulls untouched.
        for axis, size in enumerate(dimensions):
            values = [v.co[axis] for v in bm.verts]
            low, high = min(values), max(values)
            for v in bm.verts:
                v.co[axis] = size * ((v.co[axis] - low) / (high - low) - (0 if axis == 2 else 0.5))
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        for edge in bm.edges:
            if not edge.is_manifold:
                raise ValueError(f'Open edge on {obj.name}')
            if edge.calc_face_angle() > pi / 3:
                edge.smooth = False
        me = bpy.data.meshes.new(obj.name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(material)
        me.update()
        old = obj.data
        obj.data = me
        if not old.users:
            bpy.data.meshes.remove(old)
        me.name = obj.name
