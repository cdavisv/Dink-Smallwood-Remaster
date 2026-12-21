"""Build a render-only pile of bent hoops and oak staves from the editable Stonebrook study."""
from pathlib import Path
import hashlib
import json

import bpy
import bmesh

HERE = Path(__file__).resolve().parent
ART = HERE.parents[1]
SOURCE = ART / 'Stonebrook/Refinements/PhotorealBrokenBarrelV4Study/portable.source.blend'
NAME = 'SM_Barrel_Staves'
COLLECTION = 'V4_AsymmetricRigidVariant_Editable'
FOLDERS = {
    'MI_Shared_OakLonggrain2m': 'Shared',
    'MI_Shared_OakEndgrain2m': 'Shared',
    'MI_Stonebrook_WroughtIron': 'Stonebrook',
}


def level(parts, lod, ratio):
    # Decimate the pieces independently so a thin iron band cannot fuse to a
    # stave. Retain the end-grain slots and the transforms of the settled pile.
    bpy.ops.object.select_all(action='DESELECT')
    objects = []
    for source in parts:
        obj = source.copy()
        obj.data = source.data.copy()
        bpy.context.scene.collection.objects.link(obj)
        obj.hide_set(False)
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        modifier = obj.modifiers.new('Reduce', 'DECIMATE')
        modifier.ratio = max(ratio, .30) if "Split_head" in source.name else ratio
        modifier.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=modifier.name)
        check = bmesh.new()
        check.from_mesh(obj.data)
        if any(not e.is_manifold for e in check.edges):
            raise ValueError(f'{source.name} LOD{lod} has an open edge')
        check.free()
        if {m.name for m in source.data.materials} != {obj.data.materials[p.material_index].name for p in obj.data.polygons}:
            raise ValueError(f'{source.name} LOD{lod} lost a material')
        obj.select_set(False)
        objects.append(obj)
    for obj in objects:
        obj.select_set(True)
    bpy.ops.object.join()
    obj = bpy.context.object
    obj.name = NAME + f'_LOD{lod}'
    obj.data.name = obj.name
    return obj


def build():
    bpy.ops.wm.open_mainfile(filepath=str(SOURCE))
    parts = sorted(bpy.data.collections[COLLECTION].all_objects, key=lambda obj: obj.name)
    if len(parts) != 25 or any(obj.type != 'MESH' or obj.modifiers or obj.parent for obj in parts):
        raise ValueError('Review the editable collection before rebuilding')
    models = [level(parts, i, ratio) for i, ratio in enumerate((.37, .18, .08))]
    bpy.context.view_layer.update()
    bpy.ops.object.select_all(action='DESELECT')
    triangles = {}
    for i, obj in enumerate(models):
        obj.select_set(True)
        triangles[f'lod{i}_triangles'] = len(obj.data.loop_triangles)
        print(obj.name, len(obj.data.loop_triangles), tuple(obj.dimensions), min(v.co.z for v in obj.data.vertices))
    slots = [m.name for m in models[0].data.materials]
    if set(slots) != set(FOLDERS) or triangles['lod0_triangles'] > 6000:
        raise ValueError(f'Check the reduction and material slots {slots} {triangles}')
    bpy.ops.export_scene.fbx(filepath=str(HERE / (NAME+'.fbx')), use_selection=True, object_types={'MESH'},
        apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
        mesh_smooth_type='EDGE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
    row = dict(name=NAME, fbx=NAME+'.fbx', source_blend=SOURCE.relative_to(ART).as_posix(),
               source_sha256=hashlib.sha256(SOURCE.read_bytes()).hexdigest(), collection=COLLECTION,
               families=['barrel_broken'], materials=slots, collision_hulls=0, pieces=len(parts),
               dimensions_m=[round(x,5) for x in models[0].dimensions], **triangles)
    row['class'] = 'prop'
    integration = dict(materials={m: dict(existing=True, folder='/Game/Dink/Materials/'+f) for m,f in FOLDERS.items()})
    (HERE/'manifest.json').write_text(json.dumps(dict(modules=[row], integration=integration), indent=2)+'\n')


if __name__ == '__main__':
    build()
