"""Import a fresh floor module or verify its saved package in a clean Unreal process."""
from pathlib import Path
import json
import hashlib
import os

import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
SOURCE = ROOT/'SourceAssets/Art/Stonebrook/Refinements/LaidOak'
SPEC = json.loads((SOURCE/'art_manifest.json').read_text())
DEST = SPEC['content_path']
BASE = '/Game/Dink/Kits/Stonebrook/Refinements/FloorOakV1/SM_Floor_Oak_2m_01'
LIB = unreal.EditorAssetLibrary


def import_floor(original):
    if LIB.does_asset_exist(DEST):
        raise RuntimeError('Use a fresh project for import or set DINK_OAK_MODE=verify')
    world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
    unreal.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX 0')
    options = unreal.FbxImportUI()
    for key, val in dict(automated_import_should_detect_type=False, import_mesh=True,
                         mesh_type_to_import=unreal.FBXImportType.FBXIT_STATIC_MESH,
                         import_materials=False, import_textures=False, import_animations=False).items():
        options.set_editor_property(key,val)
    for key, val in dict(combine_meshes=True, import_mesh_lods=False, auto_generate_collision=False,
                         generate_lightmap_u_vs=False, convert_scene=True, convert_scene_unit=True,
                         import_uniform_scale=1., one_convex_hull_per_ucx=True,
                         normal_import_method=unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS).items():
        options.static_mesh_import_data.set_editor_property(key,val)
    task = unreal.AssetImportTask()
    task.filename = str(SOURCE/SPEC['fbx'])
    task.destination_path, task.destination_name = DEST.rsplit('/',1)
    task.automated = True
    task.replace_existing = False
    task.save = False
    task.factory = unreal.FbxFactory()
    task.options = options
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    assert list(task.imported_object_paths)==[DEST+'.'+task.destination_name]
    mesh = unreal.load_asset(DEST)
    for i,slot in enumerate(mesh.get_editor_property('static_materials')):
        assert str(slot.get_editor_property('imported_material_slot_name'))==SPEC['materials'][i]
        mesh.set_material(i,original.get_material(i))
    mesh.set_editor_property('nanite_settings',original.get_editor_property('nanite_settings'))
    mesh.set_editor_property('has_navigation_data',original.get_editor_property('has_navigation_data'))
    body = mesh.get_editor_property('body_setup')
    old = original.get_editor_property('body_setup')
    body.set_editor_property('collision_trace_flag',old.get_editor_property('collision_trace_flag'))
    body.set_editor_property('agg_geom',old.get_editor_property('agg_geom'))
    return mesh


def verify(mesh, original):
    desc = mesh.get_static_mesh_description(0)
    points = [desc.get_vertex_position(unreal.VertexID(i)) for i in range(desc.get_vertex_count())]
    limits = [[op(v) for v in zip(*[(p.x,p.y,p.z) for p in points])] for op in (min,max)]
    assert desc.get_triangle_count()==SPEC['triangles']==896
    # Keep every visible plank in its own patch of the original bake.
    # UE has flipped FBX V. These are the upper-left UVs in the bake.
    starts = ((.0719,.505),(.3393,.505),(.473,.505),(.2056,.755),
              (.3393,.255),(.473,.255),(.6067,.755),(.2056,.255))
    counts = [0,0]
    for i in range(desc.get_triangle_count()):
        tri = unreal.TriangleID(i)
        slot = desc.get_triangle_polygon_group(tri).get_editor_property('id_value')
        counts[slot] += 1
        if slot==0:
            corners = [desc.get_vertex_instance_uv(v,0) for v in desc.get_triangle_vertex_instances(tri)]
            assert any(all(x<uv.x<x+.0568 and y<uv.y<y+.24 for uv in corners)
                       for x,y in starts), (i,[(v.x,v.y) for v in corners])
    assert counts==[320,576]
    for actual,expected in zip(limits,[[0,-199.6,-11],[199.4,.4,0]]):
        assert all(abs(a-b)<.01 for a,b in zip(actual,expected)),limits
    assert len(mesh.get_editor_property('static_materials'))==2
    for i,name in enumerate(SPEC['materials']):
        assert mesh.get_material(i)==original.get_material(i)
        assert mesh.get_material(i).get_name()==name
    assert mesh.get_editor_property('nanite_settings').export_text()==original.get_editor_property('nanite_settings').export_text()
    assert mesh.get_editor_property('has_navigation_data')==original.get_editor_property('has_navigation_data')
    body = mesh.get_editor_property('body_setup')
    old = original.get_editor_property('body_setup')
    assert body.get_editor_property('collision_trace_flag')==old.get_editor_property('collision_trace_flag')
    hull = body.get_editor_property('agg_geom').export_text()
    assert hull==old.get_editor_property('agg_geom').export_text()
    return {'mesh':DEST,'limits_cm':limits,'triangles':desc.get_triangle_count(),'collision':hull,
            'materials':[mesh.get_material(i).get_path_name() for i in range(2)]}


mode = os.environ.get('DINK_OAK_MODE','verify')
assert mode in ('import','verify')
original = unreal.load_asset(BASE)
asset = import_floor(original) if mode=='import' else unreal.load_asset(DEST)
report = verify(asset,original)
if mode=='import':
    assert LIB.save_loaded_asset(asset,only_if_is_dirty=False)
package = ROOT/'Content'/(DEST[6:]+'.uasset')
report['sha256'] = {p.name:hashlib.sha256(p.read_bytes()).hexdigest()
                    for p in (package,SOURCE/SPEC['fbx'],SOURCE/'art_manifest.json')}
(ROOT/'Saved'/('laid_oak_'+mode+'.json')).write_text(json.dumps(report,indent=2))
unreal.log('LAID OAK OK '+mode)
