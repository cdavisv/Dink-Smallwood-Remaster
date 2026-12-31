"""Import the render-only starting-house flashing into an empty destination or verify it on reload."""
import json
import os
from pathlib import Path

import unreal as U


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def main():
    root = Path(U.Paths.convert_relative_path_to_full(U.Paths.project_dir())).resolve()
    source = root / 'SourceAssets/Art/Stonebrook/Refinements/HearthFlashingV1'
    row, = json.loads((source / 'manifest.json').read_text())['assets']
    name = 'SM_Chimney_Flashing_01'
    dest = '/Game/Dink/Refinements/HearthFlashingV1/' + name
    require(row['content_path'] == dest and row['fbx'] == name + '.fbx', 'Unexpected flashing package')
    fbx = source / row['fbx']
    mode = os.environ.get('DINK_FLASHING_MODE', 'verify')
    require(mode in ('verify', 'import'), 'Expected verify or import')
    require('-run=pythonscript' in U.SystemLibrary.get_command_line().lower().split(), 'Commandlet only')
    lead = U.load_asset('/Game/Dink/Refinements/FireplaceFiredClayV4/Materials/MI_Shared_IronLead2m')
    require(lead and lead.get_name() == row['materials'][0], 'Missing shared iron and lead material')
    if mode == 'import':
        path = root / 'Content' / (dest.removeprefix('/Game/') + '.uasset')
        require(not path.exists() and not U.EditorAssetLibrary.does_asset_exist(dest), 'Refusing existing flashing')
        world = U.get_editor_subsystem(U.UnrealEditorSubsystem).get_editor_world()
        U.SystemLibrary.execute_console_command(world, 'Interchange.FeatureFlags.Import.FBX 0')
        options = U.FbxImportUI()
        for key, value in dict(automated_import_should_detect_type=False, mesh_type_to_import=U.FBXImportType.FBXIT_STATIC_MESH,
                               import_mesh=True, import_materials=False, import_textures=False, import_animations=False).items():
            options.set_editor_property(key, value)
        for key, value in dict(combine_meshes=True, import_mesh_lods=False, auto_generate_collision=False,
                               generate_lightmap_u_vs=False, convert_scene=True, convert_scene_unit=True,
                               vertex_color_import_option=U.VertexColorImportOption.REPLACE,
                               normal_import_method=U.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS).items():
            options.static_mesh_import_data.set_editor_property(key, value)
        task = U.AssetImportTask()
        task.filename = str(fbx)
        task.destination_path, task.destination_name = dest.rsplit('/', 1)
        task.automated, task.replace_existing, task.save, task.options = True, False, False, options
        U.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
        require(list(task.imported_object_paths) == [dest + '.' + name], 'Unexpected imported objects')
    mesh = U.load_asset(dest)
    require(isinstance(mesh, U.StaticMesh), 'Missing flashing')
    body = mesh.get_editor_property('body_setup')
    flag = U.CollisionTraceFlag.CTF_USE_SIMPLE_AS_COMPLEX
    if mode == 'import':
        mesh.set_material(0, lead)
        mesh.set_editor_property('has_navigation_data', False)
        body.set_editor_property('collision_trace_flag', flag)
    subsystem = U.get_editor_subsystem(U.StaticMeshEditorSubsystem) or U.get_default_object(U.StaticMeshEditorSubsystem)
    require(subsystem.get_simple_collision_count(mesh) == 0 and subsystem.get_convex_collision_count(mesh) == 0
            and body.get_editor_property('collision_trace_flag') == flag, 'Collision on roof flashing')
    require(not mesh.get_editor_property('has_navigation_data'), 'Flashing contributes to navigation')
    require(len(mesh.get_editor_property('static_materials')) == 1 and mesh.get_material(0) == lead, 'Wrong material')
    desc = mesh.get_static_mesh_description(0)
    require(desc.get_triangle_count() == row['triangles'], 'Triangle count changed')
    pts = [desc.get_vertex_position(U.VertexID(id_value=i)) for i in range(desc.get_vertex_count())]
    sizes = [max(values) - min(values) for values in zip(*[(p.x, p.y, p.z) for p in pts])]
    require(all(abs(a-b*100) < .05 for a,b in zip(sizes, row['dimensions_m'])), 'Incorrect scale')
    require(all(-5.1 < p.z - p.y * 14 / 33 < .5 for p in pts), 'Flashing must follow the north roof slope')
    sources = mesh.get_editor_property('asset_import_data').extract_filenames()
    require(len(sources) == 1 and Path(sources[0]).resolve() == fbx, 'Unexpected source path')
    if mode == 'import':
        require(U.EditorAssetLibrary.save_loaded_asset(mesh, only_if_is_dirty=False), 'Save failed')
    print('FLASHING OK', mode, desc.get_triangle_count(), sizes)


if __name__ == '__main__':
    main()
