"""Rebuild the weathered stone lip and inset opening of picture 89/9 in Blender."""
import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import noise, Vector

HERE = Path(__file__).resolve().parent
NAME = 'SM_Sinkhole_PR'
ROCK = 'MI_Sinkhole_Shale'
PIT = 'M_Sinkhole_Depth'
# Start just inside the undercut, follow the crown out to the broken edge and
# close the skirt below ground. Keep the mouth planar at all distances.
PROFILE = [(1.16, .12), (1.19, .22), (1.24, .31), (1.33, .40), (1.47, .36),
           (1.57, .32), (1.67, .23), (1.78, .15), (1.94, .06), (2.09, -.04), (2.13, -.42)]


def build(level, count, rows):
    points, colors, faces = [], [], []
    for j, row in enumerate(rows):
        r, z = PROFILE[row]
        for i in range(count):
            a = i * math.tau / count
            x, y = math.cos(a), math.sin(a)

            def sample(scale, h):
                return noise.noise(Vector((scale * x, scale * y, h)), noise_basis='PERLIN_NEW')

            cut = (a * 21 / math.tau + .23 * sample(3, 1) + .087 * row) % 1
            seam = math.exp(-min(cut, 1 - cut) * 15)
            mass = sample(3.1, .51)
            tooth = sample(10, .32 * row)
            radius = r + min(1, row / 6) * (.28 * mass + .15 * tooth - .095 * seam)
            height = z
            if 0 < row < 10:
                height += min(1, row / 3) * (.20 * mass + .11 * tooth - .17 * seam + .057 * sample(19, row))
            points.append((radius * x, radius * y, height))
            colors.append((min(1, .22 + .5 * seam + .68 * (row < 2) + .49 * (row > 7)), 0, .17 * (row == 3), 1))
            if j:
                k = (i + 1) % count
                b = j * count
                faces.append((b - count + i, b + i, b + k, b - count + k))
    for z in (.12, -.42):
        points.append((0, 0, z))
        colors.append((0, 0, 0, 1))
    top, base = len(points) - 2, len(points) - 1
    start = len(faces)
    for i in range(count):
        k = (i + 1) % count
        faces.append((top, i, k))
        faces.append((base, top - count + k, top - count + i))
    mesh = bpy.data.meshes.new(NAME)
    mesh.from_pydata(points, [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    assert bm.calc_volume(signed=True) > 0
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert min(f.calc_area() for f in bm.faces) > 1e-8
    bm.free()
    obj = bpy.data.objects.new(NAME + '_LOD%d' % level, mesh)
    bpy.context.collection.objects.link(obj)
    for name in (ROCK, PIT):
        mesh.materials.append(bpy.data.materials[name])
    uv = mesh.uv_layers.new(name='UVMap')
    tint = mesh.color_attributes.new(name='Weathering', type='BYTE_COLOR', domain='CORNER')
    for f in mesh.polygons:
        mouth = f.index >= start and (f.index - start) % 2 == 0
        f.material_index = int(mouth)
        f.use_smooth = f.index < start
        for k in f.loop_indices:
            v = mesh.loops[k].vertex_index
            x, y, z = points[v]
            # Cylindrical UVs on the throat, top projection on the rubble.
            if mouth:
                coords = (.5 + x / 2.32, .5 + y / 2.32)
            elif f.index < start and (rows[f.index // count + 1] <= 3 or rows[f.index // count + 1] == 10):
                i = v % count or (count if f.index % count == count - 1 else 0)
                coords = (4 * i / count, z * .5)
            else:
                coords = (x * .5, y * .5)
            uv.data[k].uv = coords
            tint.data[k].color = colors[v]
    mesh.calc_loop_triangles()
    obj.select_set(True)
    return obj


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
for label in (ROCK, PIT):
    mat = bpy.data.materials.new(label)
    mat.diffuse_color = (.16, .14, .12, 1) if label == ROCK else (.002, .001, .001, 1)
lods = [build(0, 144, range(11)), build(1, 96, [0, 2, 3, 5, 7, 8, 9, 10]), build(2, 60, [0, 3, 5, 8, 10])]
bpy.context.view_layer.objects.active = lods[0]
bpy.context.view_layer.update()
bpy.ops.export_scene.fbx(filepath=str(HERE / (NAME + '.fbx')), use_selection=True, object_types={'MESH'},
                         apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                         mesh_smooth_type='EDGE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
for obj in lods[1:]:
    obj.hide_render = True
    obj.hide_set(True)
bpy.ops.wm.save_as_mainfile(filepath=str(HERE / 'Sinkhole.blend'), compress=True)
module = dict(name=NAME, fbx=NAME + '.fbx', source_blend='Sinkhole.blend', materials=[ROCK, PIT],
              dimensions_m=[round(d, 4) for d in lods[0].dimensions], families=['ground_hole_dark'],
              collision_hulls=0, open_edges=0, pivot='Centre of the throat, 42 cm above the bottom of the skirt.')
module['class'] = 'kit_floor'
for i, obj in enumerate(lods):
    module['lod%d_triangles' % i] = len(obj.data.loop_triangles)
files = {role: '/Game/Dink/Photoreal/Structures/Textures/T_Terrain_FieldBoulder_' + role
         for role in ('BC', 'N', 'ORM', 'H', 'Macro')}
rock = dict(files=files, tint=[.39, .32, .26], dirt=[.08, .055, .045], dirt_amount=.99, macro=.28,
            pale=[.37, .34, .29], pale_amount=.32)
data = dict(schema='dink-structures/1', modules=[module], source_blend='Sinkhole.blend',
            lod_note='The close view needs extra radial segments for broken stone edges and a smooth mouth silhouette.',
            source='Shared FieldBoulder textures. See Structures/Sets/FieldBoulder/set.json for attribution.',
            integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface',
                             materials={ROCK: rock, PIT: dict(procedural='sinkhole')}))
(HERE / 'manifest.json').write_text(json.dumps(data, indent=1) + '\n')
