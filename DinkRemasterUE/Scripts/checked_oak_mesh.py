"""Shared FBX import and saved-package checks for the Stonebrook oak, woven and coopered props."""
import hashlib
import json
import os
from pathlib import Path

import unreal

LIB = unreal.EditorAssetLibrary


def import_mesh(original, record, slots, source):
    target = record['content_path']
    if LIB.does_asset_exist(target):
        raise RuntimeError('Import into a fresh destination or run in verification mode')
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
    if record.get('vertex_masks'):
        options.static_mesh_import_data.set_editor_property(
            'vertex_color_import_option', unreal.VertexColorImportOption.REPLACE)
    task = unreal.AssetImportTask()
    task.filename = str(source/record['fbx'])
    task.destination_path, task.destination_name = target.rsplit('/',1)
    task.automated = True
    task.replace_existing = False
    task.save = False
    task.factory = unreal.FbxFactory()
    task.options = options
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    assert list(task.imported_object_paths)==[target+'.'+task.destination_name]
    mesh = unreal.load_asset(target)
    for i,slot in enumerate(mesh.get_editor_property('static_materials')):
        key = str(slot.get_editor_property('imported_material_slot_name'))
        mesh.set_material(i,slots[key])
    # Keep authored details and the original navigation and collision bodies.
    settings = mesh.get_editor_property('nanite_settings')
    settings.set_editor_property('enabled',False)
    mesh.set_editor_property('nanite_settings',settings)
    mesh.set_editor_property('has_navigation_data',original.get_editor_property('has_navigation_data'))
    body = mesh.get_editor_property('body_setup')
    old = original.get_editor_property('body_setup')
    body.set_editor_property('collision_trace_flag',old.get_editor_property('collision_trace_flag'))
    body.set_editor_property('agg_geom',old.get_editor_property('agg_geom'))
    return mesh


def limits(mesh):
    desc = mesh.get_static_mesh_description(0)
    points = [desc.get_vertex_position(unreal.VertexID(i)) for i in range(desc.get_vertex_count())]
    return [[op(v) for v in zip(*[(p.x,p.y,p.z) for p in points])] for op in (min,max)]


def verify(mesh, original, record, slots):
    bounds = limits(mesh)
    for actual,expected in zip(bounds,limits(original)):
        assert all(abs(a-b)<.01 for a,b in zip(actual,expected)),(bounds,limits(original))
    count = mesh.get_static_mesh_description(0).get_triangle_count()
    unreal.log(f"OAK LOD0 {mesh.get_name()} source {count} render {mesh.get_num_triangles(0)} old {original.get_num_triangles(0)} nanite {mesh.get_editor_property('nanite_settings').enabled}")
    assert count==record["triangles"],(count,record["triangles"])
    assert mesh.get_num_lods()==original.get_num_lods()
    names = [str(s.get_editor_property('imported_material_slot_name'))
             for s in mesh.get_editor_property('static_materials')]
    assert sorted(names)==sorted(record['materials'])
    for i,key in enumerate(names):
        assert mesh.get_material(i)==slots[key]
        assert slots[key].get_name()==key
    assert not mesh.get_editor_property('nanite_settings').enabled and not record['nanite']
    assert mesh.get_num_triangles(0)==count
    assert mesh.get_editor_property('has_navigation_data')==original.get_editor_property('has_navigation_data')
    body,old = [m.get_editor_property('body_setup') for m in (mesh,original)]
    assert body.get_editor_property('collision_trace_flag')==old.get_editor_property('collision_trace_flag')
    hull = body.get_editor_property('agg_geom').export_text()
    assert hull==old.get_editor_property('agg_geom').export_text()
    if record.get('render_only'):
        # Family scenery is visual only. Require the original and the new
        # body to match a fresh, empty aggregate, including non-convex shapes.
        assert record['collision_hulls']==0
        assert hull==type(old.get_editor_property('agg_geom'))().export_text()
    else:
        assert 'VertexData=' in hull
    if 'collision_hulls' in record:
        assert hull.count('VertexData=') == record['collision_hulls']
    return {'mesh':record['content_path'],'limits_cm':bounds,'triangles':count,'render_triangles':mesh.get_num_triangles(0),
            'previous_triangles':original.get_static_mesh_description(0).get_triangle_count(),'slots':names,'collision':hull}


def run(*, kit, mode_key, donor, destination, material_dir, report_name):
    root = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
    source = root / 'SourceAssets/Art/Stonebrook/Refinements' / kit
    spec = json.loads((source / 'art_manifest.json').read_text())['assets']
    mode = os.environ.get(mode_key, 'verify')
    if mode not in ('import', 'verify'):
        raise ValueError(f'Invalid {mode_key} value {mode!r}')
    report = {}
    for name, record in spec.items():
        source_dir = donor[name] if isinstance(donor, dict) else donor
        original = unreal.load_asset(source_dir + name)
        if not original:
            raise ValueError(f"Missing collision reference {source_dir}{name}")
        target = record['content_path']
        assert target == destination + name
        slots = {}
        for key in record['materials']:
            folder = material_dir[key] if isinstance(material_dir, dict) else material_dir
            slots[key] = unreal.load_asset(folder + key)
            if not slots[key]:
                raise ValueError(f'Missing material {folder}{key}')
        if mode == 'import':
            mesh = import_mesh(original, record, slots, source)
        else:
            mesh = unreal.load_asset(target)
        row = report[name] = verify(mesh, original, record, slots)
        if mode == 'import':
            assert LIB.save_loaded_asset(mesh, only_if_is_dirty=False)
        paths = [root / 'Content' / (target[6:] + '.uasset'), source / record['fbx'],
                 source / 'art_manifest.json', source / (kit + '.blend')]
        row['sha256'] = {p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in paths}
    (root / 'Saved' / f'{report_name}_{mode}.json').write_text(json.dumps(report, indent=2))
    unreal.log(report_name.upper().replace('_', ' ') + ' OK ' + mode)
