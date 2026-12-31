"""Dripstone and fallen rock for the underground rooms: stalagmite groups, stalactite groups, two grown-together columns and
rockfall, in the shale of the cave walls (MI_Cave_Shale, 0.5 repeats a metre).
  cd SourceAssets/Art/PhotorealPass; blender -b -t 6 --python-exit-code 1 --python CaveDress/cave_dress_build.py
Writes _build/SM_Cave_*.fbx (three detail levels) and _build/modules.json. Metres, Z up. Floor pieces have their pivot at the
floor, hanging pieces at the ceiling; both reach a little beyond it."""
import json
import math
import random
from pathlib import Path
import bmesh
import bpy
import numpy as np
from mathutils import Matrix, Vector, noise

OUT = Path(__file__).resolve().parent / '_build'


def fbm(p, octaves=4):
    v, a = 0.0, 1.0
    for _ in range(octaves):
        v += a * noise.noise(p); p = p * 2.07 + Vector((3.1, 1.7, 5.3)); a *= 0.5
    return v


def spike(bm, at, height, radius, seed, sides, rings, up=True, lean=(0, 0), blunt=0.10, power=1.25):
    """One dripstone: a flared foot, slow swellings where the drip paused, a rounded tip."""
    rows = []
    for j in range(rings + 1):
        t = j / rings
        r = radius * ((1 - t) ** power * (1 + 0.55 * math.exp(-t * 9)) + blunt * (1 - t ** 6))
        r *= 1 + 0.13 * math.sin(t * height * 11 + seed) + 0.10 * math.sin(t * height * 23 + seed * 2.3)
        row = []
        for i in range(sides):
            a = 2 * math.pi * i / sides
            d = Vector((math.cos(a), math.sin(a), 0))
            z = t * height - 0.10 * (1 - t)
            flute = 0.10 * noise.noise(Vector((d.x * 2.4, d.y * 2.4, seed + z * 0.6))) + 0.10 * fbm(Vector((d.x * 1.3 + seed, d.y * 1.3, z * 4.5)))
            p = d * (r * (1 + 1.3 * flute))
            p.x += lean[0] * t * t * height + 0.02 * height * noise.noise(Vector((seed, z * 1.6, 0)))
            p.y += lean[1] * t * t * height + 0.02 * height * noise.noise(Vector((0, z * 1.6, seed)))
            p.z = z if up else -z
            row.append(bm.verts.new(p + Vector(at)))
        rows.append(row)
    tip = bm.verts.new(sum((v.co for v in rows[-1]), Vector()) / sides + Vector((0, 0, (1 if up else -1) * radius * blunt * 0.7)))
    for j in range(rings):
        for i in range(sides):
            q = [rows[j][i], rows[j][(i + 1) % sides], rows[j + 1][(i + 1) % sides], rows[j + 1][i]]
            bm.faces.new(q if up else q[::-1])
    for i in range(sides):
        q = [rows[-1][i], rows[-1][(i + 1) % sides], tip]
        bm.faces.new(q if up else q[::-1])


def rock(bm, at, size, seed, cuts):
    """A broken block: a hull of few points, its edges worn, a little grain."""
    rng = random.Random(seed)
    hull = bmesh.new()
    for _ in range(13):
        v = Vector((rng.gauss(0, 1), rng.gauss(0, 1), rng.gauss(0, 1))).normalized()
        hull.verts.new(Vector((v.x * size[0], v.y * size[1], v.z * size[2])) * rng.uniform(0.78, 1.0))
    bmesh.ops.convex_hull(hull, input=hull.verts)
    bmesh.ops.delete(hull, geom=[v for v in hull.verts if not v.link_faces], context='VERTS')
    if cuts:
        bmesh.ops.bevel(hull, geom=hull.edges[:] + hull.verts[:], offset=0.05 * min(size), segments=1, affect='EDGES', profile=0.6)
        bmesh.ops.triangulate(hull, faces=hull.faces[:])
        for _ in range(cuts):
            long = [e for e in hull.edges if e.calc_length() > 0.22 * max(size)]
            bmesh.ops.subdivide_edges(hull, edges=long, cuts=1, use_grid_fill=False)
            bmesh.ops.triangulate(hull, faces=hull.faces[:])
    hull.normal_update()
    turn = Matrix.Rotation(rng.uniform(0, 6.3), 3, 'Z')
    made = {}
    for v in hull.verts:
        n = v.normal
        made[v] = bm.verts.new(turn @ (v.co + n * 0.05 * min(size) * fbm(v.co * (2.6 / max(size)) + Vector((seed, 0, 0)))) + Vector(at))
    for f in hull.faces:
        bm.faces.new([made[v] for v in f.verts])
    hull.free()


def finish(bm, name, angle=38):
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
    me = bpy.data.meshes.new(name); bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me); bpy.context.collection.objects.link(ob)
    me.materials.append(bpy.data.materials.get('MI_Cave_Shale') or bpy.data.materials.new('MI_Cave_Shale'))
    uv = me.uv_layers.new(name='UVMap')
    for p in me.polygons:
        p.use_smooth = True
        n = [abs(c) for c in p.normal]
        for k in p.loop_indices:
            c = me.vertices[me.loops[k].vertex_index].co
            uv.data[k].uv = ((c.y, c.z) if n[0] >= max(n[1:]) else (c.x, c.z) if n[1] >= n[2] else (c.x, c.y))
            uv.data[k].uv *= 0.5
    # As on the cave walls: R dirt, G moss (none: without colours the surface would be all moss), B pale stone.
    tint = me.color_attributes.new(name='Col', type='FLOAT_COLOR', domain='POINT')
    for v, c in zip(me.vertices, tint.data):
        n = noise.noise(v.co * 2.3 + Vector((3.1, 0, 7.7)))
        low = max(0., .25 - abs(v.co.z)) * 1.2
        c.color = (min(.9, max(.05, .22 + .30 * n + low)), 0., max(0., .16 - .3 * n), 1.)
    bpy.context.view_layer.objects.active = ob
    bpy.ops.object.select_all(action='DESELECT'); ob.select_set(True)
    bpy.ops.object.shade_smooth_by_angle(angle=math.radians(angle))
    return ob


def group(name, lod, seed, count, height, radius, spread, up):
    rng = random.Random(seed)
    sides, rings = ((18, 26), (10, 12), (6, 5))[lod]
    bm = bmesh.new()
    for i in range(count):
        big = 1.0 if i == 0 else rng.uniform(0.18, 0.72)
        a, d = rng.uniform(0, 6.3), 0 if i == 0 else rng.uniform(0.35, 1.0)
        at = (d * spread[0] * math.cos(a), d * spread[1] * math.sin(a), 0)
        s = max(6, int(sides * (0.55 + 0.45 * big))) if lod < 2 else (6 if big > 0.4 else 5)
        spike(bm, at, height * big * rng.uniform(0.85, 1.1), radius * (0.45 + 0.55 * big), seed + i * 3.7, s, max(3, int(rings * (0.4 + 0.6 * big))), up,
              lean=(rng.uniform(-0.05, 0.05), rng.uniform(-0.05, 0.05)), power=rng.uniform(1.05, 1.45))
    if up:      # they stand on their own spilled flowstone
        n = (26, 14, 8)[lod]; rows = []
        for j in range(1, 5 if lod < 2 else 3):
            t = j / (4 if lod < 2 else 2); row = []
            for i in range(n):
                a = 2 * math.pi * i / n; w = 1 + 0.22 * noise.noise(Vector((math.cos(a) * 1.4, math.sin(a) * 1.4, seed)))
                row.append(bm.verts.new((t * w * (spread[0] + radius * 1.5) * math.cos(a), t * w * (spread[1] + radius * 1.5) * math.sin(a), 0.16 * (1 - t ** 1.6) - 0.05 * t + 0.02 * noise.noise(Vector((a * 3, t * 4, seed))))))
            rows.append(row)
        top = bm.verts.new((0, 0, 0.17))
        for i in range(n):
            bm.faces.new([top, rows[0][i], rows[0][(i + 1) % n]])
            for j in range(len(rows) - 1):
                bm.faces.new([rows[j][i], rows[j + 1][i], rows[j + 1][(i + 1) % n], rows[j][(i + 1) % n]])
    return finish(bm, name)


def column(name, lod, seed, height, radius):
    sides, rings = ((24, 34), (12, 14), (7, 6))[lod]
    bm = bmesh.new(); rows = []
    for j in range(rings + 1):
        t = j / rings; z = -0.08 + t * (height + 0.16)
        waist = 0.34 + 1.05 * abs(2 * t - 1.06) ** 2.6
        r = radius * waist * (1 + 0.10 * math.sin(z * 7 + seed) + 0.06 * math.sin(z * 17))
        row = []
        for i in range(sides):
            a = 2 * math.pi * i / sides; d = Vector((math.cos(a), math.sin(a), 0))
            k = 1 + 0.32 * noise.noise(Vector((d.x * 2.0, d.y * 2.0, seed + z * 0.35))) + 0.12 * fbm(Vector((d.x + seed, d.y, z * 3)))
            row.append(bm.verts.new((d.x * r * k + 0.05 * math.sin(z * 1.3 + seed), d.y * r * k, z)))
        rows.append(row)
    for j in range(rings):
        for i in range(sides):
            bm.faces.new([rows[j][i], rows[j][(i + 1) % sides], rows[j + 1][(i + 1) % sides], rows[j + 1][i]])
    rng = random.Random(seed)
    for i in range((5, 4, 2)[lod]):
        a = rng.uniform(0, 6.3); s = max(5, sides // 2)
        spike(bm, (radius * 1.15 * math.cos(a), radius * 1.15 * math.sin(a), height if i % 2 else 0), rng.uniform(0.3, 0.9), radius * 0.30, seed + i, s, max(3, rings // 3), up=not i % 2)
    return finish(bm, name)


def rockfall(name, lod, seed, count, size, spread):
    rng = random.Random(seed); bm = bmesh.new()
    for i in range(count if lod < 2 else max(3, count // 2)):
        k = 1.0 if i == 0 else rng.uniform(0.16, 0.62)
        s = (size * k * rng.uniform(0.8, 1.2), size * k * rng.uniform(0.6, 1.0), size * k * rng.uniform(0.45, 0.8))
        at = (rng.gauss(0, spread[0] * 0.5) if i else 0, rng.gauss(0, spread[1] * 0.5) if i else 0, s[2] * rng.uniform(0.25, 0.6))
        rock(bm, at, s, seed * 31 + i, ((2, 1, 0) if k > 0.4 else (1, 0, 0))[lod])
    return finish(bm, name, 30)


PIECES = {
    'SM_Cave_Stalagmites_A': lambda n, l: group(n, l, 5, 7, 1.25, 0.17, (0.55, 0.34), True),
    'SM_Cave_Stalagmites_B': lambda n, l: group(n, l, 12, 6, 0.62, 0.12, (0.42, 0.28), True),
    'SM_Cave_Stalactites_A': lambda n, l: group(n, l, 21, 11, 1.10, 0.13, (0.85, 0.50), False),
    'SM_Cave_Stalactites_B': lambda n, l: group(n, l, 33, 9, 0.55, 0.08, (0.60, 0.45), False),
    'SM_Cave_Column_A': lambda n, l: column(n, l, 4, 3.56, 0.42),
    'SM_Cave_Rockfall_A': lambda n, l: rockfall(n, l, 7, 12, 0.46, (1.0, 0.45)),
    'SM_Cave_Rockfall_B': lambda n, l: rockfall(n, l, 18, 9, 0.30, (0.7, 0.35)),
}


def main():
    rows = []
    OUT.mkdir(exist_ok=True)
    for name, make in PIECES.items():
        bpy.ops.wm.read_factory_settings(use_empty=True)
        obs = [make(f'{name}_LOD{lod}', lod) for lod in range(3)]
        bpy.ops.object.select_all(action='SELECT')
        bpy.ops.export_scene.fbx(filepath=str(OUT / (name + '.fbx')), use_selection=True, object_types={'MESH'}, apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL',
                                 mesh_smooth_type='FACE', use_mesh_modifiers=True, add_leaf_bones=False, path_mode='STRIP', use_tspace=False)
        co = np.array([v.co for v in obs[0].data.vertices])
        rows.append(dict(name=name, fbx=name + '.fbx', triangles=[sum(len(p.vertices) - 2 for p in o.data.polygons) for o in obs],
                         size_cm=[round(float(v) * 100, 1) for v in np.ptp(co, axis=0)], materials=['MI_Cave_Shale']))
        print('CAVE', rows[-1])
    (OUT / 'modules.json').write_text(json.dumps(rows, indent=1) + '\n')


main()
