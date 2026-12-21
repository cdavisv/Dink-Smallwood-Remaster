"""Bake four interlocking stretches of fractured rock for the underground chambers.

blender -b --factory-startup -t 4 --python SourceAssets/Art/PhotorealPass/Caverns/build_caverns.py
DINK_KIT=Caverns DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
"""
import json
import math
from pathlib import Path
from random import Random

import bpy
import bmesh
from mathutils import noise, Vector

HERE = Path(__file__).resolve().parent
MAT = 'MI_Cave_Shale'
WIDTH, HEIGHT = 6.0, 4.2
NX, NZ = 68, 46


def ridges(x, z, phase):
    # Tilted bedding planes cross a second set of almost vertical, broken joints.
    def n(f):
        return noise.noise(Vector((f * x, f * z, phase)), noise_basis='PERLIN_NEW')
    large, mid, small = n(.59), n(1.63), n(4.2)
    bed = (z + .19 * x + .17 * large + .033 * small + .05 * math.sin(2 * x)) * 1.29
    joint = (x - .24 * z + .22 * mid + .13 * large) * .66
    a = abs(math.sin(math.pi * bed))
    b = abs(math.sin(math.pi * (joint + .13 * math.floor(bed))))
    fracture = max(math.exp(-a * 6), math.exp(-b * 4.5))
    ledge = .34 * (bed % 1) + .23 * (joint % 1)
    rough = .41 * large + .18 * mid + .078 * small + .028 * n(9)
    # Match the lateral join in all variants. Give the foot and crown more projection.
    edge = min(1., (WIDTH / 2 - abs(x)) * 2.6)
    lip = .23 * math.exp(-max(0., z - .15) * 2.1) + .17 * max(0., z - 3.0)
    depth = .38 + .064 * math.cos(z * 5.6) + edge * (.02 + ledge + rough - .27 * fracture) + lip
    dirt = .34 + .24 * mid + .42 * fracture + .24 * (z < .54)
    pale = max(0., .12 * small + .12 * large - .08)
    return min(1.14, max(.12, depth)), (min(.99, max(0., dirt)), 0., pale, 1.)


def build(index, material):
    rng = Random(67631 + index * 7)
    name = 'SM_Cave_Shale_' + 'ABCD'[index]
    phase = 5.33 + 4.58 * index
    points, faces, tint = [], [], []
    for j in range(NZ + 1):
        for i in range(NX + 1):
            x, z = WIDTH * (i / NX - .5), HEIGHT * j / NZ
            if 0 < i < NX and 0 < j < NZ:
                x += rng.uniform(-.027, .027)
                z += rng.uniform(-.028, .028)
            depth, color = ridges(x, z, phase)
            points.append((x, -depth, z))
            tint.append(color)
            if i and j:
                d = len(points) - 1
                a, b, c = d - NX - 2, d - NX - 1, d - 1
                # Use the less stretched diagonal for the exposed rock.
                if abs(points[a][1] - points[d][1]) < abs(points[b][1] - points[c][1]):
                    faces.extend([(a, b, d), (a, d, c)])
                else:
                    faces.extend([(a, b, c), (c, b, d)])

    # Close the mesh with a planar back. The contour around the front is CCW viewed from -Y.
    row = NX + 1
    rim = list(range(NX)) + [j * row + NX for j in range(NZ)]
    rim += [NZ * row + i for i in range(NX, 0, -1)] + [j * row for j in range(NZ, 0, -1)]
    start = len(points)
    for i, v in enumerate(rim):
        x, _, z = points[v]
        points.append((x, .18, z))
        tint.append((.85, 0, 0, 1))
        f = (i + 1) % len(rim)
        faces.append((rim[f], v, start + i, start + f))
    centre = len(points)
    points.append((0, .18, HEIGHT / 2))
    tint.append((.85, 0, 0, 1))
    for i in range(len(rim)):
        faces.append((start + (i + 1) % len(rim), start + i, centre))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(points, [], faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert bm.calc_volume(signed=True) > 0 and min(f.calc_area() for f in bm.faces) > 1e-8
    bm.free()
    obj = bpy.data.objects.new(name + '_LOD0', mesh)
    bpy.context.collection.objects.link(obj)
    mesh.materials.append(material)
    uv = mesh.uv_layers.new(name='UVMap')
    colors = mesh.color_attributes.new(name='Weathering', type='BYTE_COLOR', domain='CORNER')
    for face in mesh.polygons:
        face.use_smooth = face.index < NX * NZ * 2
        for k in face.loop_indices:
            v = mesh.loops[k].vertex_index
            x, y, z = points[v]
            if face.index < NX * NZ * 2 or abs(face.normal.y) > .9:
                u, t = x, z
            elif abs(face.normal.z) > .9:
                u, t = x, y
            else:
                u, t = y, z
            uv.data[k].uv = (u * .5 + index * .31, t * .5 + .17 * index)
            colors.data[k].color = tint[v]

    bpy.ops.object.select_all(action='DESELECT')
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.context.view_layer.update()
    # Keep the joints aligned at distance. A free reduction in the engine
    # displaced the bounds enough to reveal thin seams between neighbouring bays.
    group = obj.vertex_groups.new(name='Interior')
    perimeter = set(rim)
    group.add([v for v in range(start) if v not in perimeter], 1., 'REPLACE')
    lods = [obj]
    for level, ratio in enumerate((.49, .225), 1):
        part = obj.copy()
        part.name = name + '_LOD%d' % level
        part.data = mesh.copy()
        bpy.context.collection.objects.link(part)
        bpy.context.view_layer.objects.active = part
        part.select_set(True)
        modifier = part.modifiers.new('Simplify interior', 'DECIMATE')
        modifier.vertex_group = group.name
        modifier.vertex_group_factor = 1000
        modifier.ratio = ratio
        modifier.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=modifier.name)
        for v in part.data.vertices:
            v.co.y = min(.18, max(-1.14, v.co.y))
        part.data.update()
        part.data.calc_loop_triangles()
        lods.append(part)
    bpy.context.view_layer.objects.active = obj
    bpy.ops.export_scene.fbx(filepath=str(HERE / (name + '.fbx')), use_selection=True, object_types={'MESH'},
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             mesh_smooth_type='EDGE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
    for part in lods[1:]:
        part.hide_render = True
        part.hide_set(True)
    mesh.calc_loop_triangles()
    return dict(name=name, fbx=name + '.fbx', source_blend='Caverns.blend',
                dimensions_m=[round(v, 4) for v in obj.dimensions], materials=[MAT], families=['cave_wall'],
                lod0_triangles=len(mesh.loop_triangles), lod1_triangles=len(lods[1].data.loop_triangles),
                lod2_triangles=len(lods[2].data.loop_triangles), collision_hulls=0, open_edges=0,
                pivot='Ground centre of the join. Front -Y. Bed and crown overlap the floor and ceiling.',
                **{'class': 'kit_wall'})


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.context.scene.unit_settings.system = 'METRIC'
bpy.context.scene.unit_settings.scale_length = 1
material = bpy.data.materials.new(MAT)
material.diffuse_color = (.10, .095, .09, 1)
modules = [build(i, material) for i in range(4)]
for i, obj in enumerate(sorted(bpy.context.scene.objects, key=lambda o: o.name)):
    obj.location.x = (i // 3 - 1.5) * WIDTH
bpy.ops.wm.save_as_mainfile(filepath=str(HERE / 'Caverns.blend'), compress=True)
files = {role: '/Game/Dink/Photoreal/Structures/Textures/T_Terrain_FieldBoulder_' + role
         for role in ('BC', 'N', 'ORM', 'H', 'Macro')}
row = dict(files=files, tint=[.39, .42, .46], dirt=[.18, .145, .11], dirt_amount=.95, macro=.23,
           pale=[.34, .32, .28], pale_amount=.42, alpha_lead=False)
out = dict(schema='dink-structures/1', modules=modules, source_blend='Caverns.blend',
           source='Shared FieldBoulder set from Structures/Sets/FieldBoulder. See its set.json for attribution.',
           lod_note='Rock joints use a fine triangular surface. The FBX includes two reduced meshes with matching joins.',
           integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface', materials={MAT: row}))
(HERE / 'manifest.json').write_text(json.dumps(out, indent=1) + '\n')
