"""Rebuild the three straw levels around the original 440 stack and collision hull."""
from math import copysign, cos, sin, tau
from pathlib import Path
from random import Random
import sys

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from finish_tools import common, library_material, publish, read, update_geometry

NAME = 'SM_HayBale_01'
STRAW = 'MI_S440_FieldStraw'
# Millimetres. The footprint includes stray ends. Only the compressed core bears weight.
HALF = (468, 242, 180)
BANDS = (-119, 119)
FOLDS = (-358, -251, -156, -29, 68, 195, 274, 381)


def point(x, y, z):
    """A rounded block with shallow tilted flake breaks and indented ties."""
    p = Vector((x, y, z))
    core = Vector(tuple(max(53-r, min(r-53, c)) for r, c in zip(HALF, p)))
    normal = (p-core).normalized()
    fold = max(0., 1.-min(abs(x-i) for i in FOLDS)/20)
    groove = max(0., 1.-abs(abs(y)-119)/22)
    # The same surface function drives the binding and the compressed fibre.
    wobble = sin(.029*x + .017*z) + .65*sin(.031*y - .023*z + .01*x)
    relief = 2.6*wobble - 6.*fold - 10.*groove
    p = core + normal*(53.+relief)
    # Centre of the cut face springs out between the two pressed shoulders.
    p.y += normal.y * (9.5*(1.-(x/468)**2)*(1.-(z/180)**2) - 2.)
    p.x += max(0., 1.-abs(x)/430)*(9.*sin(z*.014+x*.01)+.038*y)
    if abs(z) == 180:
        # Preserve the 360 mm stacking pitch without flattening the shoulders.
        p.z = copysign(min(abs(p.z), 180.), z)
    p.z += 180.
    light = (1.16+.12*wobble-.49*fold-.54*groove)*(.76 if abs(x) == HALF[0] else 1.)
    return p, max(.27, light)


class Bale:
    def __init__(self, level):
        self.level = level
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.mask = self.bm.loops.layers.uv.new('UVMask')
        self.strands = 0

    def face(self, verts, st, *, smooth=True):
        face = self.bm.faces.new([v for v, light in verts])
        face.smooth = smooth
        for loop, (v, light), (u, w) in zip(face.loops, verts, st):
            loop[self.uv].uv = u/2000, w/2000
            loop[self.mask].uv = light, 0.

    def body(self):
        # UV0 has one island per face. The long dimension follows V in the shared scan.
        x = [-468, -454, -432, 432, 454, 468]
        for fold in FOLDS:
            x += [fold-20, fold, fold+20] if not self.level else [fold, fold+24]
        y = [-242, -228, -206, 0, 206, 228, 242]
        for band in BANDS:
            y += [band-22, band, band+22]
        z = [-180, -166, -144, 0, 144, 166, 180]
        if not self.level:
            y.extend((-65, 65))
            z.extend((-80, 80))
        if self.level == 2:
            x = [-468, -432, -384, -275, -172, -56, 27, 105, 226, 320, 402, 432, 468]
            y = sorted([t for t in y if abs(t) != 228] + [-81, 81])
            z = [t for t in z if abs(t) != 166]
        axes = (sorted(x), sorted(y), sorted(z))
        shared = {}
        for axis, across, along, u0, v0, span in (
                (1, 2, 0, 8, 8, 368), (2, 1, 0, 744, 8, 492), (0, 1, 2, 8, 952, 492)):
            for side in (0, 1):
                u = u0 + side*span
                for i in range(len(axes[across])-1):
                    for j in range(len(axes[along])-1):
                        verts, uv = [], []
                        for di, dj in ((0, 0), (1, 0), (1, 1), (0, 1)):
                            p = [0, 0, 0]
                            p[axis] = HALF[axis] if side else -HALF[axis]
                            p[across] = axes[across][i+di]
                            p[along] = axes[along][j+dj]
                            key = tuple(p)
                            if key not in shared:
                                pos, light = point(*p)
                                shared[key] = self.bm.verts.new(pos), light
                            verts.append(shared[key])
                            uv.append((u+p[across]+HALF[across], v0+p[along]+HALF[along]))
                        self.face(verts, uv)

    def strand(self, pts, radius, tint, sides=3, band=None):
        """Run a capped, tapered stem or a seamless closed binding along a bent axis."""
        closed = band is not None
        if closed:
            u, v, width, height = 1740 + band*56, 8, 42, 1984
        else:
            u, v = 8 + self.strands%100*17, 1330 + self.strands//100*218
            self.strands += 1
            width, height = 14, 194
        rings = []
        pointed = not closed and sides == 3
        for i, centre in enumerate(pts[:-1] if pointed else pts):
            prev = pts[i-1] if closed or i > 0 else centre
            nxt = pts[(i+1) % len(pts)] if closed or i+1 < len(pts) else centre
            tangent = (nxt-prev).normalized()
            if closed:
                first = Vector((0, 1, 0))
            elif i == 0:
                first = tangent.orthogonal().normalized()
            second = tangent.cross(first).normalized()
            first = second.cross(tangent).normalized()
            r = radius if closed else radius*(1.-.65*i/(len(pts)-1))
            rings.append([(self.bm.verts.new(centre+r*(cos(tau*k/sides)*first + sin(tau*k/sides)*second)),
                           tint*(1.+.16*cos(tau*k/sides))) for k in range(sides)])
        if closed:
            rings.append(rings[0])
        steps = len(rings)-1 + int(pointed)
        for i, (a, b) in enumerate(zip(rings, rings[1:])):
            lo, hi = v+height*i/steps, v+height*(i+1)/steps
            for j in range(sides):
                k = (j+1) % sides
                left, right = u+width*j/sides, u+width*(j+1)/sides
                self.face([a[j], a[k], b[k], b[j]], [(left, lo), (right, lo), (right, hi), (left, hi)],
                          smooth=not pointed)
        if pointed:
            # Three converging faces keep distant stalk tips from acquiring
            # tiny end caps with an unstable tangent basis in the FBX importer.
            tip = self.bm.verts.new(pts[-1]), tint
            for j in range(sides):
                left, right = u+width*j/sides, u+width*(j+1)/sides
                self.face([rings[-1][j], rings[-1][(j+1) % sides], tip],
                          [(left, hi), (right, hi), ((left+right)/2, v+height)], smooth=False)
        if not closed:
            for end, ring in enumerate([rings[0]] if pointed else [rings[0], rings[-1]]):
                self.face(ring, [(u+7+5*cos(tau*j/sides), v+201+11*end+5*sin(tau*j/sides))
                                 for j in range(sides)], smooth=False)

    def ties(self):
        for index, y in enumerate(BANDS):
            # The loop dips into the recess and rises over each rounded corner.
            path = []
            for s in (1, -1):
                for x in (-432, -355, -252, -156, -40, 66, 196, 280, 380, 432):
                    p, _ = point(x*s, y, 180*s)
                    p.z = 180 + 174.75*s
                    path.append(p)
                for x, z in ((454, 166), (468, 144), (468, 70), (468, 0),
                             (468, -70), (468, -144), (454, -166)):
                    p, _ = point(s*x, y, s*z)
                    p += Vector((s, 0, 0 if x == 468 else copysign(1, s*z))).normalized()*5
                    path.append(p)
            self.strand(path, 5.2, .26, (7, 5, 4)[self.level], band=index)
            # Cinch the cut ends on the shoulder, away from the top bearing area.
            knot = Vector((462., y, 288.-index*53))
            for j in (-1, 1):
                self.strand([knot+Vector(v) for v in ((-5, -7*j, -8), (7, 0, 5*j),
                             (4, 13*j, 2), (2, 24*j, -12), (8, 35*j, -51+13*j))], 4.7, .42, 5)

    def fibres(self, size):
        rng = Random(440)
        ex, ey, ez = size[0]*500, size[1]*500, size[2]*1000
        # Preserve a few silhouette stems at every distance. The roots start in
        # the body and run roughly parallel to the folded sheaves as they emerge.
        tips = [((-424, 30, 143), (-ex, -11, 104)), ((417, -53, 225), (ex, -16, 180)),
                ((-188, 217, 280), (-112, ey, 259)), ((298, -216, 90), (198, -ey, 73)),
                ((-263, -176, 330), (-147, -194, ez))]
        for i in range(162):
            s = rng.choice((-1, 1))
            x = rng.uniform(-380, 380)
            y = rng.uniform(-192, 192)
            z = rng.uniform(46, 317)
            dx = rng.choice((-1, 1))*rng.uniform(43, 131)
            if i % 7 < 3:
                tips.append(((x, s*216, z), (x+dx, s*rng.uniform(255, 308), z+rng.uniform(-44, 26))))
            elif i % 7 < 5:
                tips.append(((s*445, y, z), (s*rng.uniform(483, 550), y+rng.uniform(-43, 43), z+rng.uniform(-45, 26))))
            else:
                tips.append(((x, y, 335), (x+dx, y+rng.uniform(-38, 38), rng.uniform(375, 431))))
        # Generate all endpoints first. Reuse the same bends and radii on
        # every surviving stem so that tips cannot jump during a transition.
        for start, tip in tips[:(167, 87, 32)[self.level]]:
            a, b = Vector(start), Vector(tip)
            bend = Vector((0, rng.uniform(-6, 6), rng.uniform(3, 13)))
            self.strand([a, a.lerp(b, .63)+bend, b], rng.uniform(1.15, 1.95), rng.uniform(1.3, 2.55))

    def install(self, obj, mat, size):
        self.body()
        self.ties()
        self.fibres(size)
        bm = self.bm
        # Only loose tips can exceed the old envelope. Never scale the core to fit.
        for v in bm.verts:
            for i, length in enumerate(size):
                lo = -length/2 if i < 2 else 0.
                v.co[i] = max(lo, min(lo+length, v.co[i]/1000))
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
        if any(not e.is_manifold for e in bm.edges):
            raise ValueError('Open straw surface')
        mesh = bpy.data.meshes.new(obj.name)
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(mat)
        mesh.update()
        old = obj.data
        obj.data = mesh
        if not old.users:
            bpy.data.meshes.remove(old)
        mesh.name = obj.name


def assemble():
    manifest = read('art_manifest.json')
    blend = ROOT / manifest['source']
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    asset, = [a for a in common.find_assets() if a.name == NAME]
    row = manifest['assets'][NAME]
    folder = '../PhotorealPass/Structures/Sets/'
    source = read(folder+'Thatch/set.json')
    maps = {k: folder+source['files'][k] for k in ('BC', 'N', 'ORM')}
    mat = library_material(manifest, STRAW, maps, 'Photoreal/Structures/Textures',
                           .58, 5.2/source['tile_size_m'], wear_uv1=True,
                           fibre_colour=[.175, .096, .026], fibre_blend=.31)
    for node in mat.node_tree.nodes:
        if node.type == 'TEX_IMAGE':
            node.image.name = Path(node.image.filepath).stem
    if len(asset.renders) != 3:
        raise ValueError(NAME)
    for level, obj in enumerate(asset.renders):
        if obj.name != f'{NAME}_LOD{level}':
            raise ValueError(obj.name)
        Bale(level).install(obj, mat, row['dimensions_m'])
    row['description'] = 'Compressed field straw with two knotted sisal loops and loose stalks'
    row['import_normals'] = True
    row['materials'] = [STRAW]
    row.pop('bake', None)
    manifest['materials'].pop('MI_S440_HayBale_01', None)
    asset.coll['dink_source'] = 'Original straw geometry in finish_straw.py. Structures Thatch set (CC0).'
    update_geometry(manifest, asset)
    publish(manifest, [asset], blend, shared_maps=True)


if __name__ == '__main__':
    assemble()
