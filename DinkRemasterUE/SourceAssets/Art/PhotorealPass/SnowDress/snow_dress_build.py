"""Dressing of the snowfields and lake ice: low wind drifts and field stones with a cap of settled snow.
  cd SourceAssets/Art/PhotorealPass; blender -b -t 6 --python-exit-code 1 --python SnowDress/snow_dress_build.py
Writes _build/SM_Snow*.fbx (three detail levels each) and _build/modules.json. Metres, Z up, pivot at snow level; the skirts
run below it, so a piece sits closed on uneven ground. The stones are the kit's own field boulders at stone size."""
import json
import math
from pathlib import Path
import bmesh
import bpy
import numpy as np
from mathutils import Vector, noise

HERE = Path(__file__).resolve().parent
OUT = HERE / '_build'
BOULDERS = HERE.parent / 'Structures/Stonebrook'


def clear():
    bpy.ops.wm.read_factory_settings(use_empty=True)


def material(name):
    return bpy.data.materials.get(name) or bpy.data.materials.new(name)


def fbm(x, y, seed, octaves=4):
    v, a = 0.0, 1.0
    for i in range(octaves):
        v += a * noise.noise(Vector((x + seed * 7.13, y - seed * 3.7, seed + i * 11.0)))
        x, y, a = x * 2.03, y * 2.03, a * 0.5
    return v


def drift(name, length, width, height, seed, step):
    """A barchan-like drift: long windward back (-x), short lee (+x), the crest bent and its ends drawn out downwind."""
    nx, ny = max(8, int(length / step)), max(8, int(width / step))
    bm = bmesh.new()
    grid = []
    for j in range(ny + 1):
        row = []
        for i in range(nx + 1):
            u, v = 2 * i / nx - 1, 2 * j / ny - 1
            x, y = u * length / 2, v * width / 2
            # outline: a lopsided oval, broken up
            edge = 1 + 0.16 * fbm(u * 1.3, v * 1.3, seed)
            crest = 0.30 + 0.34 * v * v + 0.10 * fbm(v * 1.6, 0.3, seed + 5)
            run = (u - crest)
            along = math.exp(-(run / (0.62 if run < 0 else 0.20)) ** 2)
            across = max(0.0, 1 - (abs(v) / edge) ** 2.4)
            rim = max(0.0, 1 - ((u * u + v * v) ** 0.5 / edge) ** 3)
            z = height * along * across ** 1.4 * min(1.0, rim * 1.8)
            # wind ripples across the back, faint
            z += 0.012 * height / 0.2 * math.sin(x * 14 + 2.2 * fbm(x * 0.9, y * 0.9, seed + 9)) * min(1, z / (0.4 * height)) * (run < 0)
            z += 0.05 * height * fbm(x * 2.2, y * 2.2, seed + 2) * min(1, z / (0.3 * height))
            drop = max(0.0, (u * u + v * v) ** 0.5 - 0.80 * edge)
            z -= 0.02 + 0.9 * drop ** 1.5 * 0.35
            row.append(bm.verts.new((x, y, z)))
        grid.append(row)
    for j in range(ny):
        for i in range(nx):
            q = [grid[j][i], grid[j][i + 1], grid[j + 1][i + 1], grid[j + 1][i]]
            if all(p.co.z < -0.07 for p in q):
                continue
            bm.faces.new(q)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me); bm.free()
    ob = bpy.data.objects.new(name, me)
    bpy.context.collection.objects.link(ob)
    me.materials.append(material('M_SnowDress'))
    for p in me.polygons:
        p.use_smooth = True
    me.uv_layers.new(name='UVMap')
    for loop in me.loops:
        c = me.vertices[loop.vertex_index].co
        me.uv_layers[0].data[loop.index].uv = (c.x / 2.0, c.y / 2.0)
    return ob


def stone(name, source, size, seed, faces):
    """One of the kit's field boulders at `size` metres across, half sunk, with snow lying on what faces up and banked
    against its foot."""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=str(BOULDERS / (source + '.fbx')))
    made = [o for o in bpy.data.objects if o not in before]
    rock = next(o for o in made if o.type == 'MESH' and (o.name.endswith('LOD0') or 'LOD' not in o.name) and 'UCX' not in o.name)
    world = rock.matrix_world.copy()
    rock.parent = None
    rock.data.transform(world); rock.matrix_world.identity()
    for o in made:
        if o is not rock:
            bpy.data.objects.remove(o)
    co = np.array([v.co for v in rock.data.vertices])
    span = max(np.ptp(co[:, 0]), np.ptp(co[:, 1]))
    k = size / span
    mid = (co.min(0) + co.max(0)) / 2
    for v in rock.data.vertices:
        v.co = Vector(((v.co.x - mid[0]) * k, (v.co.y - mid[1]) * k, (v.co.z - co[:, 2].min()) * k - 0.22 * size))
    rock.name = rock.data.name = name
    deci = rock.modifiers.new('d', 'DECIMATE'); deci.ratio = min(1.0, faces / max(1, len(rock.data.polygons)))
    bpy.context.view_layer.objects.active = rock
    bpy.ops.object.select_all(action='DESELECT'); rock.select_set(True)
    bpy.ops.object.modifier_apply(modifier='d')
    top = max(v.co.z for v in rock.data.vertices)
    # the cap: a height field over the stone, thickest on the flat top, thinning out where the stone gets steep
    from mathutils.bvhtree import BVHTree
    tree = BVHTree.FromPolygons([v.co for v in rock.data.vertices], [p.vertices for p in rock.data.polygons])
    n = 34 if faces > 900 else 18 if faces > 300 else 9
    bm = bmesh.new(); rows = []
    reach = size * 0.62
    for j in range(n + 1):
        row = []
        for i in range(n + 1):
            x, y = (2 * i / n - 1) * reach, (2 * j / n - 1) * reach
            hit, normal, _, _ = tree.ray_cast(Vector((x, y, top + 1)), Vector((0, 0, -1)))
            r = math.hypot(x, y) / reach
            foot = 0.045 * size * (1 + fbm(x * 5 / size, y * 5 / size, seed)) * max(0, 1 - r ** 4) - 0.03 * r ** 3
            if hit is not None and hit.z > foot:
                up = min(1.0, max(0.0, (normal.z - 0.50) / 0.42))
                up = up * up * (3 - 2 * up)
                lies = 0.075 * size * (0.8 + 0.35 * fbm(x * 4 / size, y * 4 / size, seed + 3))
                # where the stone gets steep the sheet dives into it, so the edge of the cap is the line where they meet
                z = max(foot, hit.z - 0.07 * size + up * (lies + 0.07 * size))
            else:
                z = foot
            row.append((x, y, z))
        rows.append(row)
    z = np.array([[p[2] for p in r] for r in rows])
    for _ in range(1):          # settled snow has no sharp folds
        pad = np.pad(z, 1, mode='edge')
        soft = (pad[1:-1, 1:-1] * 4 + pad[:-2, 1:-1] + pad[2:, 1:-1] + pad[1:-1, :-2] + pad[1:-1, 2:]) / 8
        z = soft
    vs = [[bm.verts.new((rows[j][i][0], rows[j][i][1], z[j, i])) for i in range(n + 1)] for j in range(n + 1)]
    for j in range(n):
        for i in range(n):
            q = [vs[j][i], vs[j][i + 1], vs[j + 1][i + 1], vs[j + 1][i]]
            zs = [p.co.z for p in q]
            if max(zs) < -0.02:
                continue
            bm.faces.new(q)
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    me = bpy.data.meshes.new(name + '_cap'); bm.to_mesh(me); bm.free()
    cap = bpy.data.objects.new(name + '_cap', me); bpy.context.collection.objects.link(cap)
    me.materials.append(material('M_SnowDress'))
    me.uv_layers.new(name=rock.data.uv_layers[0].name)
    for p in me.polygons:
        p.use_smooth = True
    for m in rock.data.materials:
        m.name = 'MI_' + source[3:]
    bpy.ops.object.select_all(action='DESELECT'); cap.select_set(True); rock.select_set(True)
    bpy.context.view_layer.objects.active = rock
    bpy.ops.object.join()
    while len(rock.data.uv_layers) > 1:
        rock.data.uv_layers.remove(rock.data.uv_layers[-1])
    while rock.data.color_attributes:
        rock.data.color_attributes.remove(rock.data.color_attributes[0])
    return rock


PIECES = {
    'SM_SnowDrift_A': lambda l: drift('x', 3.4, 2.3, 0.21, 3, (0.07, 0.15, 0.34)[l]),
    'SM_SnowDrift_B': lambda l: drift('x', 2.5, 3.1, 0.17, 8, (0.07, 0.15, 0.34)[l]),
    'SM_SnowDrift_C': lambda l: drift('x', 1.9, 1.2, 0.12, 15, (0.05, 0.11, 0.24)[l]),
    'SM_SnowStone_A': lambda l: stone('x', 'SM_Boulder_Field_A_PR', 0.62, 4, (2200, 700, 180)[l]),
    'SM_SnowStone_B': lambda l: stone('x', 'SM_Boulder_Field_B_PR', 0.44, 9, (1600, 500, 140)[l]),
    'SM_SnowStone_C': lambda l: stone('x', 'SM_Boulder_Field_C_PR', 0.88, 13, (2600, 800, 200)[l]),
}


def main():
    rows = []
    for name, make in PIECES.items():
        clear()
        obs = []
        for lod in range(3):
            ob = make(lod)
            ob.name = ob.data.name = f'{name}_LOD{lod}'
            obs.append(ob)
        for o in list(bpy.data.objects):
            if o not in obs:
                bpy.data.objects.remove(o)
        for ob in obs:      # red: how solid the snow is, from nothing where it meets the ground to whole a few centimetres up (M_SnowDress dissolves the rim)
            whole = 0.055 if 'Drift' in name else 0.035
            tint = ob.data.color_attributes.new(name='Rim', type='FLOAT_COLOR', domain='POINT')
            stone = {i for f in ob.data.polygons if ob.data.materials[f.material_index].name.startswith('MI_') for i in f.vertices}
            for v, c in zip(ob.data.vertices, tint.data):
                if v.index in stone:
                    c.color = (1.0, 1.0, 1.0, 1.0)
                    continue
                k = min(1.0, max(0.0, v.co.z / whole))
                k = k * k * (3 - 2 * k)
                c.color = (k, k, k, 1.0)
        bpy.ops.object.select_all(action='SELECT')
        OUT.mkdir(exist_ok=True)
        bpy.ops.export_scene.fbx(filepath=str(OUT / (name + '.fbx')), use_selection=True, apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL',
                                 mesh_smooth_type='FACE', use_mesh_modifiers=True, add_leaf_bones=False, path_mode='STRIP', use_tspace=False, colors_type='LINEAR')
        co = np.array([v.co for v in obs[0].data.vertices])
        rows.append(dict(name=name, fbx=name + '.fbx', triangles=[sum(len(p.vertices) - 2 for p in o.data.polygons) for o in obs],
                         size_cm=[round(float(v) * 100, 1) for v in np.ptp(co, axis=0)], materials=[m.name for m in obs[0].data.materials]))
        print('SNOW', rows[-1])
        bpy.ops.wm.save_as_mainfile(filepath=str(OUT / (name + '.blend')), compress=True)
    (OUT / 'modules.json').write_text(json.dumps(rows, indent=1) + '\n')


main()
