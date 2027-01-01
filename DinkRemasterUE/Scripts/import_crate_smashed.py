"""The smashed packing crates (SM_Crate_Large_Smashed_PR, SM_Crate_Small_Smashed_PR): SourceAssets/Art/PhotorealPass/Props/Crate_Smashed,
built by Props/tools/build_crate_smashed.py, on the material of the whole crate. No collision: 1997's hardness decides where Dink walks.
Run: UnrealEditor-Cmd <project> -run=pythonscript -script=<this file> -nullrhi
"""
import json
from pathlib import Path

import unreal

LIB = unreal.EditorAssetLibrary
MESHES = unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem) or unreal.get_default_object(unreal.StaticMeshEditorSubsystem)
SOURCE = Path(__file__).resolve().parents[1] / 'SourceAssets/Art/PhotorealPass/Props'
ROOT = '/Game/Dink/Photoreal/Props'

rows = json.loads((SOURCE / 'Crate_Smashed/manifest.json').read_text())['assets']
for row in rows:
    options = unreal.FbxImportUI()
    for k, v in dict(automated_import_should_detect_type=False, mesh_type_to_import=unreal.FBXImportType.FBXIT_STATIC_MESH, import_mesh=True,
                     import_materials=False, import_textures=False, import_animations=False).items():
        options.set_editor_property(k, v)
    for k, v in dict(combine_meshes=True, import_mesh_lods=False, remove_degenerates=True, auto_generate_collision=False, generate_lightmap_u_vs=False,
                     convert_scene=True, convert_scene_unit=True, normal_import_method=unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS).items():
        options.static_mesh_import_data.set_editor_property(k, v)
    task = unreal.AssetImportTask()
    for k, v in dict(filename=str(SOURCE / row['fbx']), destination_path=ROOT, destination_name=row['name'], automated=True, replace_existing=True,
                     save=False, options=options, factory=unreal.FbxFactory()).items():
        task.set_editor_property(k, v)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    mesh = LIB.load_asset(f"{ROOT}/{row['name']}")
    box = mesh.get_bounding_box()
    size = box.max - box.min
    want = [100 * (b - a) for a, b in zip(row['bounds_min_m'], row['bounds_max_m'])]
    if max(abs(size.x - want[0]), abs(size.y - want[1]), abs(size.z - want[2])) > 1 or abs(box.min.z) > .5:
        raise RuntimeError(f"{row['name']}: {box} against {want} cm")
    mesh.set_material(0, LIB.load_asset(row['material']))
    MESHES.remove_collisions(mesh)
    mesh.set_editor_property('has_navigation_data', False)
    LIB.save_loaded_asset(mesh, False)
    unreal.log(f"SMASHED CRATE {row['name']}: {mesh.get_num_triangles(0)} triangles, {mesh.get_material(0).get_name()}")
unreal.log(f'DINK SMASHED CRATES OK: {len(rows)} meshes')
