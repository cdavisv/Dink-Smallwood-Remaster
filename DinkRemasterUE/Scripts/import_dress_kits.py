"""Dressing kits: the snowfields (SourceAssets/Art/PhotorealPass/SnowDress) and the underground rooms (CaveDress) ->
/Game/Dink/Photoreal/SnowDress and /CaveDress. The snow is the fresh snow of the terrain, laid by world position, so a drift carries the ground's own grain; the stones are
the kit's field boulders with their own materials. shore_dressing.py places the snow pieces, assemble_structures.py --cave-dressing the
cave pieces. Re-runnable.
  UnrealEditor-Cmd DinkRemaster.uproject -run=pythonscript -script=Scripts/import_dress_kits.py -nullrhi -unattended"""
import hashlib
import json
import re
from pathlib import Path
import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
SOURCES = ROOT / 'SourceAssets/Art/PhotorealPass'
FOLDER = '/Game/Dink/Photoreal/SnowDress'
LIB = unreal.EditorAssetLibrary
EDIT = unreal.MaterialEditingLibrary
MESHES = (unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem) or unreal.get_default_object(unreal.StaticMeshEditorSubsystem))
TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
MP = unreal.MaterialProperty
ST = unreal.MaterialSamplerType
TILE_CM = 600.0


def save(asset):
    if not LIB.save_loaded_asset(asset, only_if_is_dirty=False):
        raise RuntimeError('Cannot save ' + asset.get_path_name())


def snow():
    path = FOLDER + '/M_SnowDress'
    mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else TOOLS.create_asset('M_SnowDress', FOLDER, unreal.Material, unreal.MaterialFactoryNew())
    for _ in range(64):
        if EDIT.get_num_material_expressions(mat) == 0:
            break
        EDIT.delete_all_material_expressions(mat)

    def node(cls, x, y, **props):
        made = EDIT.create_material_expression(mat, cls, x, y)
        for key, value in props.items():
            made.set_editor_property(key, value)
        return made

    def link(a, out, b, pin):
        if not EDIT.connect_material_expressions(a, out, b, pin):
            raise RuntimeError('cannot connect ' + pin)

    def root(a, out, prop):
        if not EDIT.connect_material_property(a, out, prop):
            raise RuntimeError('cannot connect ' + str(prop))

    where = node(unreal.MaterialExpressionWorldPosition, -1300, 0)
    flat = node(unreal.MaterialExpressionComponentMask, -1100, 0, r=True, g=True, b=False, a=False)
    link(where, '', flat, '')
    uv = node(unreal.MaterialExpressionDivide, -900, 0, const_b=TILE_CM)
    link(flat, '', uv, 'A')
    def tex(kind, y, sampler):
        t = node(unreal.MaterialExpressionTextureSample, -650, y, texture=LIB.load_asset('/Game/Dink/Textures/Environment/T_Env_Snow_' + kind), sampler_type=sampler)
        link(uv, '', t, 'UVs')
        return t
    colour = node(unreal.MaterialExpressionMultiply, -300, -200)
    link(tex('BC', -200, ST.SAMPLERTYPE_COLOR), 'RGB', colour, 'A')
    link(node(unreal.MaterialExpressionVectorParameter, -650, -420, parameter_name='Tint', default_value=unreal.LinearColor(0.97, 0.985, 1.0, 1)), '', colour, 'B')
    root(colour, '', MP.MP_BASE_COLOR)
    root(tex('N', 60, ST.SAMPLERTYPE_NORMAL), 'RGB', MP.MP_NORMAL)
    orm = tex('ORM', 320, ST.SAMPLERTYPE_MASKS)
    root(orm, 'G', MP.MP_ROUGHNESS)
    root(orm, 'R', MP.MP_AMBIENT_OCCLUSION)
    root(node(unreal.MaterialExpressionConstant, -300, 520, r=0.2), '', MP.MP_SPECULAR)
    # The rim dissolves: vertex red against a dither that the temporal filter turns into a soft edge.
    mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property('dither_opacity_mask', True)
    root(node(unreal.MaterialExpressionVertexColor, -900, 700), 'R', MP.MP_OPACITY_MASK)
    mat.set_editor_property('used_with_instanced_static_meshes', True)
    EDIT.recompile_material(mat)
    save(mat)
    return mat


def slot_name(slot):
    return re.sub(r'[._]0\d\d$', '', str(slot.get_editor_property('material_slot_name')))   # Blender numbers the copies in the LODs


def slots(mesh):
    return [slot_name(s) for s in mesh.get_editor_property('static_materials')]


def mesh(row, folder):
    name, fbx = row['name'], SOURCES / folder.rsplit('/', 1)[1] / '_build' / row['fbx']
    key, target, temp = hashlib.md5(fbx.read_bytes()).hexdigest() + ':1', f'{folder}/{name}', folder + '/_Import'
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
    size, want = parts[0].get_bounding_box().max - parts[0].get_bounding_box().min, row['size_cm']   # of the full mesh alone: the rims of a drift's LODs dip deeper
    if max(abs(size.x - want[0]), abs(size.y - want[1]), abs(size.z - want[2])) > 2:   # removing slivers trims the needle tips by a centimetre
        raise RuntimeError(f"{name}: {size} against {want}")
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


own = {'M_SnowDress': snow()}
changed = total = 0
for folder in (FOLDER, '/Game/Dink/Photoreal/CaveDress'):
    for row in json.loads((SOURCES / folder.rsplit('/', 1)[1] / '_build/modules.json').read_text()):
        asset, new = mesh(row, folder)
        changed += new
        total += 1
        listed = list(asset.get_editor_property('static_materials'))
        for slot in listed:
            name = slot_name(slot)
            found = own.get(name) or LIB.load_asset('/Game/Dink/Photoreal/Structures/' + name)
            if found is None:
                raise RuntimeError(f"{row['name']}: no material {name}")
            slot.set_editor_property('material_interface', found)
        asset.set_editor_property('static_materials', listed)
        save(asset)
unreal.log(f'DINK DRESS KITS IMPORT OK: {total} meshes, {changed} new or changed')
