"""Import the water plants and bank track into a fresh destination, or verify them on disk."""
import json
import os
from pathlib import Path

import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
MODE = os.environ.get('DINK_PLANTS_MODE','verify')
SHORE = MODE in ('shore','verify_shore')
KIT = ROOT/'SourceAssets/Art/StonebrookFields'/('ShorePlants' if SHORE else 'WaterPlants')
LIB = unreal.EditorAssetLibrary
EDITOR = (unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
          or unreal.get_default_object(unreal.StaticMeshEditorSubsystem))
SLOT = 'MI_Veg_GroundCover'
MATS = {SLOT: LIB.load_asset('/Game/Dink/Photoreal/Vegetation/'+SLOT),
        'MI_Env_Terrain_EarthLane': LIB.load_asset('/Game/Dink/Materials/Environment/MI_Env_Terrain_EarthLane')}


def build(name, row):
    ui = unreal.FbxImportUI()
    for key, value in dict(automated_import_should_detect_type=False, import_mesh=True,
                           mesh_type_to_import=unreal.FBXImportType.FBXIT_STATIC_MESH,
                           import_materials=False, import_textures=False, import_animations=False).items():
        ui.set_editor_property(key, value)
    for key, value in dict(auto_generate_collision=False, generate_lightmap_u_vs=False,
                           combine_meshes=True, import_mesh_lods=False, convert_scene=True,
                           convert_scene_unit=True, import_uniform_scale=1.,
                           vertex_color_import_option=unreal.VertexColorImportOption.REPLACE,
                           normal_import_method=unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS).items():
        ui.static_mesh_import_data.set_editor_property(key, value)
    task = unreal.AssetImportTask()
    task.options, task.factory = ui, unreal.FbxFactory()
    task.automated, task.save = True, False
    task.destination_path, task.destination_name = row['content_path'].rsplit('/', 1)
    task.filename = str(KIT/row['lods'][0]['fbx'])
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    mesh = LIB.load_asset(row['content_path'])
    assert mesh and mesh.get_name() == name
    for i, lod in enumerate(row['lods'][1:], 1):
        assert EDITOR.import_lod(mesh, i, str(KIT/lod['fbx'])) == i
    mesh.set_material(0, MATS[row['materials'][0]])
    opts = mesh.get_editor_property('nanite_settings')
    opts.set_editor_property('enabled', False)
    mesh.set_editor_property('nanite_settings', opts)
    if len(row['lods']) == 3:
        diameter = 16./9. * mesh.get_bounds().sphere_radius
        assert EDITOR.set_lod_screen_sizes(mesh, [1., diameter/550., diameter/1350.])
    assert LIB.save_loaded_asset(mesh, only_if_is_dirty=False)


def verify(name, row):
    mesh = LIB.load_asset(row['content_path'])
    material = MATS[row['materials'][0]]
    count = len(row['lods'])
    assert mesh and mesh.get_name() == name and EDITOR.get_lod_count(mesh) == count
    assert not mesh.get_editor_property('nanite_settings').get_editor_property('enabled')
    assert len(mesh.get_editor_property('static_materials')) == 1 and mesh.get_material(0) == material
    assert EDITOR.get_simple_collision_count(mesh) == 0 and EDITOR.get_convex_collision_count(mesh) == 0
    counts = [mesh.get_num_triangles(i) for i in range(count)]
    assert counts == [lod['triangles'] for lod in row['lods']], (name, counts)
    box = mesh.get_bounding_box()
    dims = [round(v/100., 6) for v in (box.max-box.min).to_tuple()]
    assert abs(box.min.z) < .05 and max(abs(a-b) for a,b in zip(dims,row['dimensions_m'])) < .001, dims
    sizes = list(EDITOR.get_lod_screen_sizes(mesh))
    assert len(sizes) == count, sizes
    if count > 1:
        assert sizes[0] > sizes[1] > sizes[2] > 0., sizes
    else:
        # A single surface has no switch distance. Auto screen size is assigned on reload.
        sizes = []
    return dict(triangles=counts, dimensions=dims, sizes=sizes, material=material.get_path_name())


def main():
    mode = MODE
    assert all(MATS.values()) and mode in ('import','verify','track','shore','verify_shore')
    rows = json.loads((KIT/'art_manifest.json').read_text())['assets']
    if SHORE:
        assert set(rows) == {f'SM_StreamPlant_{i:02}' for i in (2,3,4)}
    else:
        assert sorted(row['origin'] for row in rows.values()) == ['S471_P05','S471_P06','S471_P07']
        track = json.loads((KIT/'track_manifest.json').read_text())
        track['lods'] = [dict(fbx=track['fbx'], triangles=track['triangles'])]
        rows[track['name']] = track
    if mode in ('import','track','shore'):
        selected = {track['name']:track} if mode=='track' else rows
        assert all(not LIB.does_asset_exist(row['content_path']) for row in selected.values())
        world = unreal.get_editor_subsystem(unreal.UnrealEditorSubsystem).get_editor_world()
        unreal.SystemLibrary.execute_console_command(world,'Interchange.FeatureFlags.Import.FBX 0')
        for name,row in selected.items():
            build(name,row)
    report = {name:verify(name,row) for name,row in rows.items()}
    (ROOT/'Saved'/('plants_'+mode+'.json')).write_text(json.dumps(report,indent=2))
    unreal.log('PLANTS OK '+mode)


if __name__ == '__main__':
    main()
