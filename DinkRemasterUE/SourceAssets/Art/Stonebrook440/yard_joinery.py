"""Stonebrook yard. Millimetres in the original asset frames, timber grain along V."""
from math import atan2, cos, sin, tau

import bmesh
import bpy
from mathutils import Vector, Matrix

OAK, IRON, WATER = range(3)
X, Y, Z = (Vector(axis) for axis in ((1, 0, 0), (0, 1, 0), (0, 0, 1)))


def rectangle(width, height, bevel):
    x, y = width / 2, height / 2
    if not bevel:
        return [(-x, -y), (x, -y), (x, y), (-x, y)]
    return [(-x+bevel, -y), (x-bevel, -y), (x, -y+bevel), (x, y-bevel),
            (x-bevel, y), (-x+bevel, y), (-x, y-bevel), (-x, -y+bevel)]


class Joinery:
    def __init__(self, level):
        self.level = level
        self.wheel_top = None
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.frame = Matrix.Identity(4)
        self.wear = self.bm.loops.layers.uv.new('UVMask')
        self.charts = []
        self.finish = 1.

    def chart(self, width, height):
        loops = []
        self.charts.append((width, height, loops))
        return loops

    def surface(self, vertices, coords, chart, slot, smooth=False):
        f = self.bm.faces.new(vertices)
        f.material_index, f.smooth = slot, smooth
        chart.extend(zip(f.loops, coords))
        for loop in f.loops:
            x, y, z = loop.vert.co
            value = self.finish
            if self.wheel_top:
                # Soil on the feet, handled ends and the inside of the tray.
                if z < 75:
                    value *= .5
                if abs(x) > 244 and y > 665:
                    value *= .72
                if abs(x) < 222 and -365 < y < 345 and z > 280:
                    value *= .79
            else:
                if z < 105:
                    value *= .48
                if 268 <= abs(y) and z < 235:
                    value *= .68
                if abs(y) <= 227 and abs(x) < 705 and z < 415:
                    value *= .46
            loop[self.wear].uv = value if slot == OAK else 1., 0.

    def sweep(self, rows, section, material=OAK, closed=False, smooth=False):
        """Unroll the perimeter across the grain. Give each cut end its own island."""
        rings = [[self.bm.verts.new(self.frame @ Vector(p)) for p in row] for row in rows]
        n = len(section)
        if closed:
            rings.append(rings[0])
        u = [0.]
        for j in range(n):
            u.append(u[-1] + (Vector(section[j])-Vector(section[(j+1) % n])).length)
        v = [0.]
        for a, b in zip(rings, rings[1:]):
            v.append(v[-1] + sum((p.co-q.co).length for p, q in zip(a, b))/n)
        # Seed each piece by its place in the assembly, stable across LODs.
        self.finish = .76 + .204*sin(len(self.charts)*2.73)
        strip = self.chart(u[-1], v[-1])
        for i, (a, b) in enumerate(zip(rings, rings[1:])):
            for j in range(n):
                k = (j+1) % n
                self.surface([a[j], a[k], b[k], b[j]],
                             ((u[j], v[i]), (u[j+1], v[i]), (u[j+1], v[i+1]), (u[j], v[i+1])),
                             strip, material, smooth)
        if not closed:
            self.finish *= .76  # cut ends take up more stain
            xs, ys = zip(*section)
            coords = [(x-min(xs), y-min(ys)) for x, y in section]
            for ring in (rings[0], rings[-1]):
                cap = self.chart(max(xs)-min(xs), max(ys)-min(ys))
                self.surface(ring, coords, cap, material)

    def beam(self, a, b, width, height, across, bevel=3, mat=OAK):
        a, b = Vector(a), Vector(b)
        axis = (b-a).normalized()
        up = axis.cross(across).normalized()
        right = up.cross(axis)
        if right.length < .99:
            raise ValueError('Invalid grain frame')
        section = rectangle(width, height, bevel if self.level < 2 else 0)
        self.sweep([[p+right*x+up*y for x, y in section] for p in (a, b)], section, mat)

    def turn(self, p, axis, profile, mat=IRON, sides=(16, 10, 6)):
        n = sides[self.level]
        axis = axis.normalized()
        right = axis.cross(Z if abs(axis.z) < .9 else X).normalized()
        up = axis.cross(right)
        section = [(cos(i*tau/n), sin(i*tau/n)) for i in range(n)]
        radius = max(r for _, r in profile)
        rows = [[p + axis*h + (right*x+up*y)*r for x, y in section] for h, r in profile]
        self.sweep(rows, [(x*radius, y*radius) for x, y in section], mat, smooth=True)

    def stud(self, p, axis, r=7):
        if self.level < 2:
            profile = [(-1, r), (2, r), (4, .72*r), (5, .26*r)] if not self.level else [(-1, r), (4, .7*r)]
            self.turn(Vector(p), axis, profile, IRON, (8, 6, 4))

    def pack(self, reference):
        # Share island locations across the detail levels. Charts omitted at distance
        # have no effect on the remaining wood grain.
        if not reference:
            pad = 5.
            order = sorted(range(len(self.charts)), key=lambda i: -self.charts[i][1])
            side = max(max(w, h) for w, h, _ in self.charts)
            while True:
                side += 25
                x = y = pad
                bottom = pad
                layout = {}
                for i in order:
                    w, h, _ = self.charts[i]
                    if x+w+pad > side:
                        x, y = pad, bottom
                    layout[i] = x/side, y/side, w/side, h/side
                    x += w+pad
                    bottom = max(bottom, y+h+pad)
                if bottom <= side:
                    reference.update(layout)
                    break
        for i, (w, h, loops) in enumerate(self.charts):
            u, v, du, dv = reference[i]
            for loop, (x, y) in loops:
                loop[self.uv].uv = u + x/w*du, v + y/h*dv

    def install(self, obj, materials, size, layout):
        self.pack(layout)
        bm = self.bm
        # Use one scale for both axes of the wheel, and fit the upper box
        # to the original envelope above the tyre.
        longitudinal = size[1] / (max(v.co.y for v in bm.verts) - min(v.co.y for v in bm.verts))
        for axis, length in enumerate(size):
            values = [v.co[axis] for v in bm.verts]
            low, high = min(values), max(values)
            if axis == 2 and self.wheel_top:
                top = self.wheel_top
                factor = (length - top*longitudinal) / (high-top)
                for v in bm.verts:
                    v.co.z = min(v.co.z, top)*longitudinal + max(0, v.co.z-top)*factor
                continue
            for v in bm.verts:
                v.co[axis] = length*((v.co[axis]-low)/(high-low) - (0 if axis == 2 else .5))
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        for edge in bm.edges:
            if not edge.is_manifold:
                raise ValueError('Open edge on ' + obj.name)
            if edge.calc_face_angle() > tau/6:
                edge.smooth = False
        mesh = bpy.data.meshes.new(obj.name)
        bm.to_mesh(mesh)
        bm.free()
        for mat in materials:
            mesh.materials.append(mat)
        mesh.update()
        old = obj.data
        obj.data = mesh
        if not old.users:
            bpy.data.meshes.remove(old)
        mesh.name = obj.name


def trough(j):
    # The rails and end boards close against the floor. The beveled seams are
    # shallow grooves, with continuous solid wood behind them all the way up.
    for x in (-520, 520):
        j.beam((x, -330, 42.5), (x, 330, 42.5), 100, 85, X, 10)
    for y in (-150, 0, 150):
        j.beam((-709, y, 107), (709, y, 107), 151, 45, Y, 3)
    for s in (-1, 1):
        for z in (154, 292, 430):
            j.beam((-750, s*247.5, z), (750, s*247.5, z), 45, 139, Y, 4)
            j.beam((s*725, -226, z), (s*725, 226, z), 47, 139, X, 4)
    # Continuous wrought hoops, clenched to the outer faces.
    for x in (-460, 460):
        j.beam((x, -277, 81), (x, 277, 81), 42, 9, X, 2, IRON)
        for s in (-1, 1):
            j.beam((x, s*273, 81), (x, s*273, 505), 42, 8, X, 2, IRON)
            j.beam((x, s*223, 501), (x, s*276, 501), 42, 8, X, 2, IRON)
            j.beam((x, s*224, 449), (x, s*224, 502), 42, 7, X, 2, IRON)
    # Set the water slightly into the sides. A thin, closed volume keeps
    # the top intact through the bevels and avoids z-fighting on the floor.
    j.beam((-704, 0, 399), (704, 0, 399), 454, 12, Y, 1, WATER)
    for s in (-1, 1):
        for x in (-460, 460):
            for z in (141, 291, 453):
                j.stud((x, s*277, z), s*Y, 9)
            j.stud((x, s*221, 467), -s*Y)
        for x in (-726, 726):
            for z in (157, 290, 437):
                j.stud((x, s*270, z), s*Y, 6)


def wheel(j, centre):
    # The inner oak felloe bears directly on the spokes. The tyre is shrunk
    # onto it. Keep a continuous ring through the UV seam.
    for radius, width, thickness, mat in ((186, 57, 51, OAK), (216, 60, 13, IRON)):
        section = rectangle(width, thickness, 2 if j.level < 2 else 0)
        n = (48, 32, 20)[j.level]
        rows = []
        for i in range(n):
            a = i*tau/n
            radial = Y*cos(a) + Z*sin(a)
            rows.append([centre + X*x + radial*(radius+y) for x, y in section])
        j.sweep(rows, section, mat, closed=True, smooth=True)
    j.turn(centre, X, [(-76, 41), (-56, 53), (56, 53), (76, 41)], OAK, (20, 14, 10))
    for i in range(8):
        a = tau*i/8+.2
        d = Y*cos(a)+Z*sin(a)
        j.beam(centre + d*46, centre + d*165, 30, 23, X, 5)
    j.turn(centre, X, [(-205, 13), (205, 13)])
    for s in (-1, 1):
        for start, end, radius in ((58, 70, 50), (78, 98, 29), (172, 185, 28)):
            j.turn(centre, X*s, [(start, radius-2), (start+2, radius), (end-2, radius), (end, radius-2)])
        j.turn(centre + X*(193*s), Z, [(-20, 4), (21, 4), (23, 7)], IRON, (8, 6, 5))


def barrow(j):
    axle = Vector((0, -600, 222.5))
    j.wheel_top = 2*axle.z
    wheel(j, axle)
    slope = atan2(337.5, 1460)
    for s in (-1, 1):
        start = Vector((135*s, -660, 222.5-60*337.5/1460))
        end = Vector((300*s, 800, 560))
        direction = (end-start).normalized()
        j.beam(start, end-direction*123, 51, 70, X, 6)
        j.turn(end, direction, [(-138, 23), (-117, 24), (-85, 21), (28, 18), (56, 22), (67, 21), (70, 18)], OAK)
        j.turn(end, direction, [(-124, 25), (-110, 25)])
        j.beam((s*143, -663, 223), (s*143, -524, 223), 56, 57, X, 5)
        # Cut the leg soles parallel to the ground.
        sole = rectangle(49, 49, 5 if j.level < 2 else 0)
        j.sweep([[(s*cx+x, cy+y, z) for x, y in sole]
                 for cx, cy, z in ((258, 398, 457), (270, 430, 0))], sole)
        j.beam((s*246, 180, 407), (s*265, 422, 155), 30, 35, X, 3)
    j.beam((-278, 420, 171), (278, 420, 171), 38, 41, Y, 3)
    # Box in the rail frame. Splayed cheek boards, a raked front and a low
    # rear gate. The floor starts behind the tyre's swept envelope.
    j.frame = Matrix.Translation((0, -40, 222.5+560*337.5/1460+35)) @ Matrix.Rotation(slope, 4, 'X')
    for x in (-146, 0, 146):
        j.beam((x, -330, 14), (x, 408, 14), 146.8, 28, X, 3)
    rake, flare = .53, .36
    def side(s, z):
        return s*(222 + z*flare)
    def nose(z):
        return -325 - z*rake
    for s in (-1, 1):
        for low, high in ((5, 137.4), (136.6, 272)):
            profile = rectangle(24, high-low, 3 if j.level < 2 else 0)
            rows = []
            for front in (True, False):
                row = []
                for x, dz in profile:
                    z = (low+high)/2+dz
                    row.append((side(s, z)+x, nose(z)-12 if front else 411, z))
                rows.append(row)
            j.sweep(rows, profile)
        for front in (True, False):
            y0, y1 = (nose(0)+32, nose(270)+32) if front else (373, 373)
            j.beam((side(s, 11)+s*15, y0, 11), (side(s, 270)+s*15, y1, 270),
                   34, 8, Y, 1.8, IRON)
        j.beam((side(s, 272), nose(272)-15, 274), (side(s, 272), 414, 274), 29, 10, X, 2, IRON)
    for front in (True, False):
        for lo, hi in ([(18, 144.4), (143.6, 271)] if front else [(15, 157)]):
            profile = rectangle(24, hi-lo, 3 if j.level < 2 else 0)
            rows = []
            for s in (-1, 1):
                row = []
                for y, dz in profile:
                    z = (lo+hi)/2+dz
                    row.append((side(s, z)-s*9, y+(nose(z) if front else 394), z))
                rows.append(row)
            j.sweep(rows, profile)
    for s in (-1, 1):
        for z in (52, 104, 171, 243):
            for y in (nose(z)+32, 373):
                j.stud((side(s, z)+s*18, y, z), Vector((s, 0, -flare)).normalized(), 7)
        for z in (64, 126):
            j.stud((side(s, z)-s*30, 406, z), Y)
