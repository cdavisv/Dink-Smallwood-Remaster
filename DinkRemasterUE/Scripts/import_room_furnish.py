"""Room furnishings of the plaster interiors (SourceAssets/Art/PhotorealPass/RoomFurnish: room_furnish_build.py, textures.py)
-> /Game/Dink/Photoreal/Rooms. The wood, iron, pottery and wool are the prop kit's materials; the hangings, rugs and
window panes have materials of their own. Re-runnable; an unchanged FBX is left alone.
  UnrealEditor-Cmd DinkRemaster.uproject -run=pythonscript -script=Scripts/import_room_furnish.py -nullrhi -unattended"""
import hashlib
import json
from pathlib import Path
import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
SRC = ROOT / 'SourceAssets/Art/PhotorealPass/RoomFurnish'
FOLDER = '/Game/Dink/Photoreal/Rooms'
SHARED = ('/Game/Dink/Photoreal/Props', '/Game/Dink/Photoreal/Structures')
LIB = unreal.EditorAssetLibrary
EDIT = unreal.MaterialEditingLibrary
MESHES = (unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem) or unreal.get_default_object(unreal.StaticMeshEditorSubsystem))
TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
MP = unreal.MaterialProperty
ST = unreal.MaterialSamplerType
REGISTRY = unreal.AssetRegistryHelpers.get_asset_registry()


def save(asset):
    if not LIB.save_loaded_asset(asset, only_if_is_dirty=False):
        raise RuntimeError('Cannot save ' + asset.get_path_name())


def texture(stem, kind):
    name = f'T_Room_{stem}_{kind}'
    task = unreal.AssetImportTask()
    for k, v in dict(filename=str(SRC / 'Textures' / (name + '.png')), destination_path=FOLDER + '/Textures', destination_name=name, automated=True, replace_existing=True, save=False).items():
        task.set_editor_property(k, v)
    TOOLS.import_asset_tasks([task])
    tex = LIB.load_asset(f'{FOLDER}/Textures/{name}')
    if tex is None:
        raise RuntimeError('Texture import failed: ' + name)
    tex.set_editor_property('srgb', kind == 'BC')
    if kind == 'N':
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property('flip_green_channel', True)   # sources are OpenGL (green up)
    elif kind == 'ORM':
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_MASKS)
    save(tex)
    return tex


def master(name):
    path = FOLDER + '/' + name
    mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else TOOLS.create_asset(name, FOLDER, unreal.Material, unreal.MaterialFactoryNew())
    for _ in range(64):
        if EDIT.get_num_material_expressions(mat) == 0:
            break
        EDIT.delete_all_material_expressions(mat)
    return mat


def node(mat, cls, x, y, **props):
    made = EDIT.create_material_expression(mat, cls, x, y)
    for key, value in props.items():
        made.set_editor_property(key, value)
    return made


def pin(source, name, prop):
    if not EDIT.connect_material_property(source, name, prop):
        raise RuntimeError('cannot connect ' + str(prop))


def finish(mat):
    mat.set_editor_property('used_with_instanced_static_meshes', True)
    EDIT.recompile_material(mat)
    save(mat)
    return mat


def woven(stem):
    mat = master('M_Room_' + stem)
    pin(node(mat, unreal.MaterialExpressionTextureSample, -500, -300, texture=texture(stem, 'BC'), sampler_type=ST.SAMPLERTYPE_COLOR), 'RGB', MP.MP_BASE_COLOR)
    pin(node(mat, unreal.MaterialExpressionTextureSample, -500, 0, texture=texture(stem, 'N'), sampler_type=ST.SAMPLERTYPE_NORMAL), 'RGB', MP.MP_NORMAL)
    orm = node(mat, unreal.MaterialExpressionTextureSample, -500, 300, texture=texture(stem, 'ORM'), sampler_type=ST.SAMPLERTYPE_MASKS)
    pin(orm, 'G', MP.MP_ROUGHNESS)
    pin(orm, 'R', MP.MP_AMBIENT_OCCLUSION)
    pin(node(mat, unreal.MaterialExpressionConstant, -500, 520, r=0.2), '', MP.MP_SPECULAR)
    return finish(mat)


def pane():
    mat = master('M_Room_Pane')
    bc = node(mat, unreal.MaterialExpressionTextureSample, -700, -200, texture=texture('Pane', 'BC'), sampler_type=ST.SAMPLERTYPE_COLOR)
    gain = node(mat, unreal.MaterialExpressionScalarParameter, -700, 100, parameter_name='Daylight', default_value=PANE)
    lit = node(mat, unreal.MaterialExpressionMultiply, -400, -100)
    EDIT.connect_material_expressions(bc, 'RGB', lit, 'A')
    EDIT.connect_material_expressions(gain, '', lit, 'B')
    pin(lit, '', MP.MP_EMISSIVE_COLOR)
    pin(node(mat, unreal.MaterialExpressionConstant3Vector, -400, 100, constant=unreal.LinearColor(0.02, 0.025, 0.025, 1)), '', MP.MP_BASE_COLOR)
    pin(node(mat, unreal.MaterialExpressionConstant, -400, 260, r=0.12), '', MP.MP_ROUGHNESS)
    return finish(mat)


PANE = 1.6          # emissive gain of the daylight picture under the rooms' fixed exposure


def shared(name):
    for folder in SHARED:
        if LIB.does_asset_exist(f'{folder}/{name}'):
            return LIB.load_asset(f'{folder}/{name}')
    found = [a for a in REGISTRY.get_assets_by_path('/Game/Dink/Photoreal', recursive=True) if str(a.asset_name) == name]
    if len(found) != 1:
        raise RuntimeError(f'{name}: {len(found)} assets of that name')
    return found[0].get_asset()


def slots(mesh):
    return [str(s.get_editor_property('material_slot_name')).split('.')[0] for s in mesh.get_editor_property('static_materials')]


def mesh(row):
    name, fbx = row['name'], SRC / '_build' / row['fbx']
    key, target, temp = hashlib.md5(fbx.read_bytes()).hexdigest() + ':1', f'{FOLDER}/{name}', FOLDER + '/_Import'
    old = LIB.load_asset(target) if LIB.does_asset_exist(target) else None
    if old is not None and LIB.get_metadata_tag(old, 'DinkSource') == key:
        return old, False
    options = unreal.FbxImportUI()
    for k, v in dict(automated_import_should_detect_type=False, mesh_type_to_import=unreal.FBXImportType.FBXIT_STATIC_MESH, import_mesh=True, import_materials=False, import_textures=False, import_animations=False).items():
        options.set_editor_property(k, v)
    data = options.static_mesh_import_data
    for k, v in dict(combine_meshes=False, import_mesh_lods=False, remove_degenerates=True, auto_generate_collision=False, generate_lightmap_u_vs=False, convert_scene=True, convert_scene_unit=True,
                     vertex_color_import_option=unreal.VertexColorImportOption.REPLACE, normal_import_method=unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS).items():
        data.set_editor_property(k, v)
    task = unreal.AssetImportTask()
    for k, v in dict(filename=str(fbx), destination_path=temp, destination_name=name, automated=True, replace_existing=True, save=False, options=options, factory=unreal.FbxFactory()).items():
        task.set_editor_property(k, v)
    TOOLS.import_asset_tasks([task])
    parts = {}
    for path in task.get_editor_property('imported_object_paths'):
        asset = unreal.load_object(None, str(path))
        for lod in (0, 1, 2):
            if asset is not None and asset.get_name().endswith(f'LOD{lod}'):
                parts[lod] = asset
    if sorted(parts) != [0, 1, 2]:
        raise RuntimeError(f'{name}: LODs {sorted(parts)} in {fbx}')
    if old is not None:
        LIB.delete_asset(target)
    made = LIB.duplicate_loaded_asset(parts[0], target)
    names = slots(made)
    for lod in (1, 2):
        MESHES.set_lod_from_static_mesh(made, lod, parts[lod], 0, True)
        theirs = slots(parts[lod])
        for section in range(parts[lod].get_num_sections(0)):   # the LOD objects list their materials in their own order
            MESHES.set_lod_material_slot(made, names.index(theirs[MESHES.get_lod_material_slot(parts[lod], 0, section)]), lod, section)
    MESHES.set_lod_screen_sizes(made, [1.0, 0.22, 0.09])
    MESHES.remove_collisions(made)
    LIB.set_metadata_tag(made, 'DinkSource', key)
    LIB.delete_directory(temp)
    return made, True


own = {'MI_Room_' + s: woven(s) for s in ('Tapestry_A', 'Tapestry_B', 'RagRug', 'Runner')}
own['MI_Room_Pane'] = pane()
changed = 0
rows = json.loads((SRC / '_build/modules.json').read_text())
for row in rows:
    asset, new = mesh(row)
    changed += new
    listed = list(asset.get_editor_property('static_materials'))
    for slot in listed:
        name = str(slot.get_editor_property('material_slot_name')).split('.')[0]
        slot.set_editor_property('material_interface', own.get(name) or shared(name))
    asset.set_editor_property('static_materials', listed)
    size = asset.get_bounding_box().max - asset.get_bounding_box().min
    want = row['dimensions_m']
    if max(abs(size.x / 100 - want[0]), abs(size.y / 100 - want[1]), abs(size.z / 100 - want[2])) > 0.02:
        raise RuntimeError(f"{row['name']}: {size} against {want}")
    save(asset)
unreal.log(f'DINK ROOM FURNISH IMPORT OK: {len(rows)} meshes, {changed} new or changed, {len(own)} materials')
