"""Shop fittings for sequences 64 and 459. Draw the sections in millimetres."""

import json
import sys
from itertools import pairwise, product
from math import cos, hypot, sin, tau
from pathlib import Path
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT.parent / 'Stonebrook440'), str(ROOT.parents[3] / 'tools/blender')]
import joinery as j
from dinkasset import common, export_ue, validate
from lib440 import collision_hull, new_collection
from mat440 import image_material

MAT = 'MI_Joinery_Oak'
# Mirrored aisle views use the same construction facing opposite directions.
CASES = [
    ('Apothecary', 64, [1], 3820, 560, 2580),
    ('Display', 459, [1], 3840, 646, 2570),
    ('Aisle', 459, [2, 3], 2620, 542, 2580),
    ('Open', 459, [4], 3510, 540, 2550),
]


class Case:
    def __init__(self, lod):
        self.lod = lod
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.islands = {'wood': [], 'end': [], 'iron': []}

    def vert(self, p):
        return self.bm.verts.new(Vector(p) / 1000)

    def face(self, points, coords, smooth=False):
        f = self.bm.faces.new(points)
        f.smooth = smooth
        for loop, co in zip(f.loops, coords):
            loop[self.uv].uv = co
        return f

    def pack(self):
        # First fit decreasing height, no rotation. Keep the rays along each beam.
        for key, start, stop in [('wood', 0, j.WOOD), ('end', j.WOOD, j.END), ('iron', j.END, j.IRON)]:
            row = self.islands[key]
            for ppm in range(270, 75, -5):
                bins = []
                offsets = []
                for w, h, faces in sorted(row, key=lambda rect: -rect[1]):
                    sw, sh = w * ppm / 1000 + 9, h * ppm / 1000 + 9
                    lane = next((b for b in bins if b[0] + sw <= j.SIZE), None)
                    if lane is None:
                        bottom = bins[-1][2] if bins else start
                        if bottom + sh > stop or sw > j.SIZE:
                            break
                        lane = [0, bottom, bottom + sh]
                        bins.append(lane)
                    offsets.append((faces, Vector((lane[0] + 4.5, lane[1] + 4.5))))
                    lane[0] += sw
                else:
                    for faces, offset in offsets:
                        for f in faces:
                            for loop in f.loops:
                                loop[self.uv].uv = (loop[self.uv].uv * (ppm / 1000) + offset) / j.SIZE
                    break
            else:
                raise RuntimeError(key + ' overflow')

    def board(self, center, dims, bevel=7, metal=False, angle=0):
        # Extrude a clipped rectangle along the grain. The end bevel is part
        # of the cut end island so the end rings stop at the arris.
        a = max(range(3), key=lambda i: dims[i])
        b, c = (a + 1) % 3, (a + 2) % 3
        l, w, h = dims[a], dims[b], dims[c]
        r = min(bevel, w * 0.24, h * 0.24) if self.lod < 2 else 0

        def xyz(t, u, v):
            p = [0.0, 0.0, 0.0]
            p[a], p[b], p[c] = t, u - w / 2, v - h / 2
            if angle:
                x, z = p[0], p[2]
                p[0], p[2] = x * cos(angle) - z * sin(angle), x * sin(angle) + z * cos(angle)
            return self.vert(Vector(center) + Vector(p))

        def outline(q):
            if not r:
                return [(0, 0), (w, 0), (w, h), (0, h)]
            k = r + q * 0.55
            return [
                (k, q),
                (w - k, q),
                (w - q, k),
                (w - q, h - k),
                (w - k, h - q),
                (k, h - q),
                (q, h - k),
                (q, k),
            ]

        shape = outline(0)
        n = len(shape)
        bevel_end = r * 0.72 if self.lod == 0 else 0
        sides = []
        for sign in (-1, 1):
            outer = [xyz(sign * (l / 2 - bevel_end), u, v) for u, v in shape]
            sides.append(outer)
            fs = []

            def cap(points, coords, sign=sign, fs=fs):
                if sign < 0:
                    points, coords = points[::-1], coords[::-1]
                fs.append(self.face(points, coords))

            if bevel_end:
                cut = outline(bevel_end)
                inner = [xyz(sign * l / 2, u, v) for u, v in cut]
                for i in range(n):
                    k = (i + 1) % n
                    cap([outer[i], outer[k], inner[k], inner[i]], [shape[i], shape[k], cut[k], cut[i]])
                cap(inner, cut)
            else:
                cap(outer, shape)
            self.islands['iron' if metal else 'end'].append((w, h, fs))
        left, right = sides
        fs = []
        v = 0
        for i in range(n):
            k = (i + 1) % n
            u = v + hypot(shape[i][0] - shape[k][0], shape[i][1] - shape[k][1])
            fs.append(self.face([left[i], left[k], right[k], right[i]], [(0, v), (0, u), (l, u), (l, v)]))
            v = u
        self.islands['iron' if metal else 'wood'].append((l, v, fs))

    def turn(self, pos, profile, n, uv=None):
        # The iron pins and turned pulls face the viewer. The bottle profiles
        # start and finish at the axis and include a pressed cork in the neck.
        rings = []
        x, y, z = pos
        for r, h, t in profile:
            if not r:
                rings.append([self.vert((x, y - h, z) if uv is None else (x, y, z + h))] * n)
                continue
            vs = []
            for i in range(n):
                a = tau * i / n
                u, v = r * cos(a), r * sin(a)
                vs.append(self.vert((x + u, y - h, z + v) if uv is None else (x + u, y + v, z + h)))
            rings.append(vs)
        fs = []
        for k, (lo, hi) in enumerate(pairwise(rings)):
            a, b = profile[k][2], profile[k + 1][2]
            for i in range(n):
                m = (i + 1) % n
                u, v = [t / n * (280 if uv else 86) for t in (i, i + 1)]
                if k == 0:
                    points, coords = [lo[i], hi[m], hi[i]], [((u + v) / 2, a), (v, b), (u, b)]
                elif k == len(rings) - 2:
                    points, coords = [lo[i], lo[m], hi[i]], [(u, a), (v, a), ((u + v) / 2, b)]
                else:
                    points, coords = [lo[i], lo[m], hi[m], hi[i]], [(u, a), (v, a), (v, b), (u, b)]
                if uv:
                    coords = [((uv[0] + s) / j.SIZE, (uv[1] + t) / j.SIZE) for s, t in coords]
                fs.append(self.face(points, coords, True))
        if not uv:
            self.islands['iron'].append((86, profile[-1][2], fs))

    def pin(self, x, y, z):
        if self.lod == 0:
            self.turn((x, y, z), [(0, -3, 0), (14, -3, 14), (14, 4, 21), (9, 9, 29), (0, 10, 38)], 8)

    def bottles(self, z, row):
        # Each row uses different shoulder widths, foot heights and neck lengths.
        widths = (
            (133, 91, 142, 108, 129, 152, 93),
            (91, 118, 157, 93, 124, 153, 97),
            (104, 155, 115, 132, 102, 149, 116),
        )
        heights = (
            (382, 437, 360, 428, 379, 392, 434),
            (449, 423, 364, 447, 416, 373, 455),
            (419, 370, 428, 396, 457, 372, 409),
        )
        for i, (r, h) in enumerate(zip(widths[row], heights[row])):
            x = (i - 3) * 523 + 49 * sin(4 * i + row * 3)
            y = -22 + 39 * cos(i * 3 + row * 2)
            b = 0.68 * r
            t = 40 if r < 120 else 48
            shoulder = 0.61 if r < 120 else 0.50
            profile = [
                (0, 0, 7),
                (b, 0, 15),
                (b + 4, 9, 19),
                (b, 21, 25),
                (0.9 * r, h * 0.19, 35),
                (r, h * 0.33, 45),
                (0.99 * r, h * shoulder, 61),
                (0.92 * r, h * (shoulder + 0.07), 71),
                (0.72 * r, h * (shoulder + 0.135), 82),
                (t + 5, h - 92, 93),
                (t, h - 79, 99),
                (t, h - 61, 102),
                (t + 9, h - 56, 105),
                (t + 10, h - 42, 108),
                (t + 6, h - 35, 111),
                (t - 8, h - 35, 115),
                (t - 10, h - 40, 117),
                (t - 13, h - 40, 120),
                (t - 5, h - 4, 130),
                (t - 8, h, 132),
                (0, h, 137),
            ]
            # Thick clay lip around a narrower cork.
            if self.lod == 0:
                profile = [v for k, v in enumerate(profile) if k not in (2, 10)]
            if self.lod == 1:
                profile = [profile[k] for k in (0, 1, 3, 5, 6, 7, 8, 9, 11, 13, 14, 15, 17, 18, 20)]
            if self.lod == 2:
                profile = [profile[k] for k in (0, 1, 5, 6, 8, 9, 13, 17, 18, 20)]
            self.turn((x, y, z), profile, (16, 12, 9)[self.lod], (6 + 292 * i, j.IRON + 144 * row))

    def doors(self, w, d):
        # Two pairs of framed doors, each hung from short forged straps.
        board = self.board
        y = -d / 2
        span = (w - 210) / 4
        for i in range(4):
            x = span * (i - 1.5)
            sign = 1 if i % 2 else -1
            board((x, y + 62, 508), (span - 124, 34, 568))
            for s in (-1, 1):
                board((x + s * (span / 2 - 42), y + 30, 508), (76, 58, 706))
                board((x, y + 30, 508 + s * 309), (span - 156, 58, 86))
                if self.lod < 2:
                    board((x + s * (span / 2 - 93), y + 27, 508), (30, 34, 530), 6)
                    board((x, y + 27, 508 + s * 249), (span - 218, 34, 30), 6)
                    hx = x + sign * (span / 2 - 118)
                    z = 508 + s * 269
                    board((hx, y - 5, z), (229, 14, 44), 3, True)
                    self.pin(hx - sign * 81, y - 11, z)
                    self.pin(hx + sign * 79, y - 11, z)
            if self.lod < 2:
                self.turn(
                    (x - sign * (span / 2 - 43), y, 567),
                    [
                        (0, -4, 0),
                        (32, -4, 22),
                        (32, 6, 29),
                        (14, 11, 40),
                        (14, 31, 49),
                        (24, 39, 58),
                        (24, 55, 66),
                        (17, 63, 72),
                        (0, 66, 84),
                    ],
                    (12, 8)[self.lod],
                )

    def construct(self, kind, w, d, h):
        board = self.board
        stocked = kind == 'Apothecary'
        open_back = kind == 'Open'
        top = h if open_back else h - 89
        inner = w - 212
        levels = (
            [940, 1470, 2000]
            if stocked
            else ([143, 1020, 1560, 2090] if kind == 'Display' else [145, 772, 1399, 2026])
        )
        # Front and rear legs, shouldered plinth and paired stringers.
        for s in (-1, 1):
            x = s * (w / 2 - 69)
            for side in (-1, 1):
                y = side * (d / 2 - 52)
                board((x, y, top / 2), (94, 94, top), 10)
                board((x, y, 70), (113, 104, 92), 9)
            if not open_back:
                board((x, 0, top / 2 + 32), (58, d - 190, top - 64))
            for z in levels:
                board((x, 0, z - 52), (85, d - 155, 92))
                self.pin(x, -d / 2 + 4, z - 31)
            if not self.lod:
                for z in (236, top - 128):
                    board((x, -d / 2 + 1, z), (58, 12, 72), 4, True)
                    self.pin(x, -d / 2 - 4, z)
        if not open_back:
            n = round(inner / 224)
            for i in range(n):
                board(
                    ((i - (n - 1) / 2) * inner / n, d / 2 - 24, top / 2 + 32), (inner / n - 2, 40, top - 65), 5
                )
            board((0, 0, h - 32), (w, d, 64), 11)
            board((0, 0, h - 77), (w - 42, d - 24, 30), 5)
        else:
            # Open back with paired diagonal braces tenoned into the end posts.
            for s in (-1, 1):
                x = s * (w / 2 - 69)
                board((x, 0, top - 65), (94, d - 154, 90))
                board((x - s * 280, d / 2 - 83, 1710), (792, 52, 73), 6, angle=-s * tau / 8)
                board((x - s * 280, d / 2 - 83, 419), (792, 52, 73), 6, angle=s * tau / 8)
                self.pin(x, -d / 2 + 4, top - 65)
            board((0, d / 2 - 48, top - 111), (inner, 60, 132))
        board((0, -d / 2 + 54, 86), (inner, 70, 138 if stocked else 110))
        if stocked:
            self.doors(inner, d)
            board((0, -d / 2 + 42, 875), (inner, 58, 46))
        for i, z in enumerate(levels):
            depth = d - 51
            board((0, -20, z - 28), (inner, depth, 56), 8)
            board((0, -d / 2 + 28, z - 67), (inner, 56, 26), 5)
            if stocked:
                self.bottles(z, i)
            if self.lod < 2 and i > 0:
                for s in (-1, 1):
                    board((s * (inner / 2 - 76), -d / 2 + 63, z - 135), (244, 52, 52), 7, angle=-s * tau / 8)

    def finish(self, coll, mat):
        self.pack()
        bm = self.bm
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        name = f'{coll.name}_LOD{self.lod}'
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(mat)
        me.update()
        ob = bpy.data.objects.new(name, me)
        coll.objects.link(ob)
        return ob


def write(file, data):
    (ROOT / file).write_text(json.dumps(data, indent=2) + '\n')


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'
    bpy.context.preferences.filepaths.save_version = 0
    j.generate(ROOT)
    blend = 'ShopShelves.blend'
    spec = {'source': blend, 'materials': {MAT: {'textures': j.MAPS, 'normal_strength': 0.83}}, 'assets': {}}
    mat = image_material(MAT, {k: ROOT / v for k, v in j.MAPS.items()}, normal_strength=0.83)
    for image in bpy.data.images:
        if image.filepath:
            image.name = Path(image.filepath).stem
    (ROOT / 'Export').mkdir(exist_ok=True)
    for kind, seq, frames, w, d, h in CASES:
        name = f'SM_Shelf_{kind}_01'
        family = '64 inside/details/inacc-' if seq == 64 else '459 inner/shelf-'
        coll = new_collection(name, 'prop_large', 'ShopShelves', family)
        coll['dink_tex_px'] = j.SIZE
        coll['dink_nanite'] = 'no'
        models = []
        for lod in range(3):
            case = Case(lod)
            case.construct(kind, w, d, h)
            models.append(case.finish(coll, mat))
        collision_hull(
            coll, models[0].name, 0, product((-w / 2000, w / 2000), (-d / 2000, d / 2000), (0, h / 1000))
        )
        lods = [f'Export/{o.name}.fbx' for o in models]
        bpy.context.view_layer.update()
        spec['assets'][name] = {
            'class': 'prop_large',
            'families': [family],
            'frames': frames,
            'content_path': '/Game/Dink/Kits/ShopShelves/' + name,
            'materials': [MAT],
            'lod_screen_sizes': [1.0, 0.21, 0.078],
            'tex_px': j.SIZE,
            'expected_lods': 3,
            'nanite': False,
            'textures': j.MAPS,
            'dimensions_m': [round(x, 7) for x in models[0].dimensions],
            'collision_mode': 'simple',
            'triangles_per_lod': {o.name: common.tri_count(o) for o in models},
            'fbx': lods[0],
            'lod_fbx': lods,
        }
    result = validate.validate_scene()
    result['file'] = blend
    write('validation.json', result)
    print(result['summary'])
    if not result['passed']:
        raise ValueError(result['summary'])
    for asset in common.find_assets():
        row = spec['assets'][asset.name]
        for level, obj in enumerate(asset.renders):
            assert obj.name == f'{asset.name}_LOD{level}'
            proxy = SimpleNamespace(
                renders=[obj], collision=[] if level else asset.collision, armatures=[], sockets=[]
            )
            export_ue.export_fbx(proxy, str(ROOT / row['lod_fbx'][level]), 'all', None)
            if level:
                obj.hide_set(True)
                obj.hide_render = True
    for image in bpy.data.images:
        if image.filepath:
            image.filepath = '//Textures/' + Path(image.filepath).name
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / blend), compress=True, relative_remap=False)
    write('art_manifest.json', spec)


if __name__ == '__main__':
    build()
