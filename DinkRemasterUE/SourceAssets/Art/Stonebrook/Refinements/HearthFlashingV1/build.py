"""Blender background build of the folded lead lining around the starting-house flue."""
import json
from pathlib import Path

import bmesh
import bpy

ROOT = Path(__file__).resolve().parent
NAME = 'SM_Chimney_Flashing_01'
MATERIAL = 'MI_Shared_IronLead2m'
# Half widths and vertical drops in cm. The inner fold turns down against
# the brick. The far edge laps inside the timber on all four sides.
PROFILE = [
    (44, 24, -5.0), (45.6, 25.6, -5.0), (46, 26, -4.6), (46, 26, -1.2),
    (46.8, 26.8, -.4), (48, 28, -.4), (48.4, 28.4, -.8), (49, 29, -.8),
    (49.4, 29.4, -.4), (71, 53, -.4), (71, 53, .4), (44, 24, .4),
]
# Rise of the north roof boards over their enlarged run.
PITCH = 32 / 66 * 7 / 8

bpy.ops.wm.read_factory_settings(use_empty=True)
vertices, faces = [], []
for width, depth, height in PROFILE:
    for x, y in [(-width, -depth), (width, -depth), (width, depth), (-width, depth)]:
        vertices.append((x / 100, y / 100, (height - PITCH * y) / 100))
for start in range(0, len(vertices), 4):
    end = (start + 4) % len(vertices)
    for i in range(4):
        j = (i + 1) % 4
        faces.append((start+i, start+j, end+j, end+i))

mesh = bpy.data.meshes.new(NAME)
mesh.from_pydata(vertices, [], faces)
mesh.update()
bm = bmesh.new()
bm.from_mesh(mesh)
bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
assert all(edge.is_manifold for edge in bm.edges) and bm.calc_volume() > 0
bmesh.ops.triangulate(bm, faces=list(bm.faces))
bm.to_mesh(mesh)
bm.free()

obj = bpy.data.objects.new(NAME, mesh)
bpy.context.collection.objects.link(obj)
bpy.context.view_layer.objects.active = obj
obj.select_set(True)
mesh.materials.append(bpy.data.materials.new(MATERIAL))
mesh.uv_layers.new(name='Surface')
mesh.uv_layers.new(name='Finish')
mesh.uv_layers.active_index = 0
colour = mesh.color_attributes.new(name='Color', type='BYTE_COLOR', domain='CORNER')
for face in mesh.polygons:
    # Metre projection on the dominant plane. UV1.x selects dull lead.
    axes = [i for i in range(3) if i != max(range(3), key=lambda j: abs(face.normal[j]))]
    for loop in face.loop_indices:
        position = mesh.vertices[mesh.loops[loop].vertex_index].co
        mesh.uv_layers[0].data[loop].uv = tuple(.5 + position[i] / 2 for i in axes)
        mesh.uv_layers[1].data[loop].uv = (1, 0)
        colour.data[loop].color = (.76, .73, .70, .06)
mesh.update()
mesh.calc_tangents(uvmap='Surface')
bpy.context.view_layer.update()
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / (NAME + '.blend')), compress=True)
bpy.ops.export_scene.fbx(filepath=str(ROOT / (NAME + '.fbx')), use_selection=True,
                         object_types={'MESH'}, axis_forward='-Y', axis_up='Z',
                         apply_unit_scale=True, apply_scale_options='FBX_SCALE_NONE',
                         mesh_smooth_type='FACE', use_tspace=True, bake_anim=False, path_mode='RELATIVE')
asset = dict(name=NAME, content_path='/Game/Dink/Refinements/HearthFlashingV1/' + NAME,
             dimensions_m=[round(d, 6) for d in obj.dimensions], triangles=len(mesh.polygons),
             fbx=NAME+'.fbx', materials=[MATERIAL], textures=[dict(library_material=MATERIAL, size=[1024, 1024])],
             authored_architecture=dict(screens=[1], purpose='Close the enlarged roof opening around the fixed-width brick flue.'))
asset['class'] = 'kit_piece'
(ROOT / 'manifest.json').write_text(json.dumps({'assets': [asset]}, indent=2)+'\n')
