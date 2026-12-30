"""Freeze two strides from the source knight rig for the background pictures on 149."""
import json
from math import radians
from pathlib import Path

import bmesh
import bpy
from mathutils import Euler, Matrix, Vector

ROOT = Path(__file__).resolve().parent
SOURCE = ROOT.parent/'Unclaimed/npc_knight_blue/Knight'
MATERIAL = 'MI_LedgeGuard_Red'
# Local adjustments in the armature's rest axes. Lower legs swing back from the knee.
# The hand rotation carries the shaft and head as a unit.
STRIDES = {
    'SouthEast': {
        'spine_01': (-6,0,6), 'head': (2,-2,7),
        'thigh_l': (-21,0,-3), 'calf_l': (16,0,0), 'foot_l': (5,0,0),
        'thigh_r': (14,0,0), 'calf_r': (21,0,0), 'foot_r': (-13,0,0),
        'upperarm_l': (21,-4,0), 'lowerarm_l': (-24,0,0),
        'upperarm_r': (-17,4,0), 'lowerarm_r': (-31,0,0), 'hand_r': (82,-8,0)},
    'NorthEast': {
        'spine_01': (-3,0,-7), 'head': (0,0,-11),
        'thigh_r': (-14,0,0), 'calf_r': (9,0,0), 'foot_r': (5,0,0),
        'thigh_l': (10,0,0), 'calf_l': (14,0,0), 'foot_l': (-9,0,0),
        'upperarm_l': (-12,-5,0), 'lowerarm_l': (-25,0,0), 'hand_l': (8,-7,6),
        'upperarm_r': (9,4,0), 'lowerarm_r': (-13,0,0), 'hand_r': (20,-7,0)}
}


def pose(rig, angles):
    for bone in rig.pose.bones:
        rest = bone.bone.matrix_local.to_3x3()
        delta = Euler(tuple(radians(a) for a in angles.get(bone.name,(0,0,0)))).to_matrix()
        bone.matrix_basis = (rest.inverted() @ delta @ rest).to_4x4()
    bpy.context.view_layer.update()


def freeze(rig, name, level):
    # Seen from afar on 149: the knight's second detail level is the first one here.
    original = bpy.data.objects[f'SK_Knight_PR_LOD{level+1}']
    data = original.data.copy()
    # The source uses rigid plate groups. Freeze before export so hidden LODs
    # use exactly the same pose as the visible skin.
    bones = rig.pose.bones
    transforms = {g.index: bones[g.name].matrix @ bones[g.name].bone.matrix_local.inverted()
                  for g in original.vertex_groups if g.name in bones}
    for v in data.vertices:
        weights = [(g.weight, transforms[g.group]) for g in v.groups if g.group in transforms and g.weight > 0]
        assert abs(sum(w for w,_ in weights)-1) < .001
        v.co = sum((w*(mat @ v.co) for w,mat in weights), Vector())
    # A plate reduced to two opposing copies of one triangle has normals that cancel on import.
    bm = bmesh.new()
    bm.from_mesh(data)
    collapsed = [v for v in bm.verts if not v.link_faces or (len(v.link_faces)==2 and
                 set(v.link_faces[0].verts)==set(v.link_faces[1].verts))]
    bmesh.ops.delete(bm,geom=collapsed,context='VERTS')
    bm.to_mesh(data)
    bm.free()
    data.update()
    assert all(v.normal.length > .99 for v in data.vertices)
    data.materials.clear()
    data.materials.append(bpy.data.materials[MATERIAL])
    ob = bpy.data.objects.new(f'{name}_LOD{level}',data)
    bpy.context.collection.objects.link(ob)
    return ob


bpy.ops.wm.open_mainfile(filepath=str(SOURCE/'SK_Knight_PR.blend'))
rig = bpy.data.objects['SK_Knight_PR_Armature']
bpy.data.materials.new(MATERIAL).diffuse_color = (.29,.034,.046,1.)
rows = []
for facing, angles in STRIDES.items():
    name = 'SM_LedgeGuard_'+facing+'_PR'
    pose(rig, angles)
    bpy.ops.object.select_all(action='DESELECT')
    objects = [freeze(rig, name, i) for i in range(3)]
    triangles = {}
    for i, ob in enumerate(objects):
        ob.data.transform(Matrix.Translation((0,0,-min(v.co.z for v in ob.data.vertices))))
        ob.data.calc_loop_triangles()
        triangles[f'lod{i}_triangles'] = len(ob.data.loop_triangles)
        ob.select_set(True)
    bpy.context.view_layer.objects.active = objects[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.fbx(filepath=str(ROOT/(name+'.fbx')), use_selection=True, object_types={'MESH'},
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             mesh_smooth_type='EDGE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
    rows.append({'name': name, 'fbx': name+'.fbx', 'source_blend': (SOURCE/'SK_Knight_PR.blend').relative_to(ROOT.parents[4]).as_posix(),
                 'class': 'character_humanoid', 'materials': [MATERIAL], 'families': ['npc_knight_red'],
                 'dimensions_m': [round(v,4) for v in objects[0].dimensions], 'collision_hulls': 0,
                 'material_exception': 'Source knight red armour bake shared by both static poses.', **triangles})
(ROOT/'guards.json').write_text(json.dumps(rows,indent=1)+'\n')
