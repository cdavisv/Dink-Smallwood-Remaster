"""Interior dressing that is not a wall-kit mesh (art-rooms, 23 Dec 2026): the blast-hole decals of screen 066
(SourceAssets/Art/PhotorealPass/WallKits/Decals, made by WallKits/tools/wall_blast_decals.py) as deferred decals
/Game/Dink/Photoreal/WallKits/M_Wall_BlastHole_<A|B>. Re-runnable.
  UnrealEditor-Cmd DinkRemaster.uproject -run=pythonscript -script=Scripts/import_room_dress.py -nullrhi -unattended"""
from pathlib import Path
import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
SRC = ROOT / 'SourceAssets/Art/PhotorealPass/WallKits/Decals'
FOLDER = '/Game/Dink/Photoreal/WallKits'
LIB = unreal.EditorAssetLibrary
EDIT = unreal.MaterialEditingLibrary
TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
MP = unreal.MaterialProperty
ST = unreal.MaterialSamplerType


def save(asset):
    if not LIB.save_loaded_asset(asset, only_if_is_dirty=False):
        raise RuntimeError('Cannot save ' + asset.get_path_name())


def texture(name, kind):
    task = unreal.AssetImportTask()
    task.filename = str((SRC / (name + '.png')).resolve())
    task.destination_path = FOLDER + '/Textures'
    task.destination_name = name
    task.automated = True
    task.replace_existing = True
    task.save = False
    TOOLS.import_asset_tasks([task])
    tex = LIB.load_asset(FOLDER + '/Textures/' + name)
    if tex is None:
        raise RuntimeError('Texture import failed: ' + name)
    tex.set_editor_property('srgb', kind == 'BC')
    if kind == 'N':
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property('flip_green_channel', True)  # sources are OpenGL (green up)
    elif kind == 'ORM':
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_MASKS)
    else:
        tex.set_editor_property('compression_no_alpha', False)
    tex.set_editor_property('address_x', unreal.TextureAddress.TA_CLAMP)
    tex.set_editor_property('address_y', unreal.TextureAddress.TA_CLAMP)
    save(tex)
    return tex


def node(mat, cls, x, y, **props):
    made = EDIT.create_material_expression(mat, cls, x, y)
    for key, value in props.items():
        made.set_editor_property(key, value)
    return made


for letter in 'AB':
    name = 'M_Wall_BlastHole_' + letter
    path = FOLDER + '/' + name
    mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else TOOLS.create_asset(name, FOLDER, unreal.Material, unreal.MaterialFactoryNew())
    for _ in range(64):
        if EDIT.get_num_material_expressions(mat) == 0:
            break
        EDIT.delete_all_material_expressions(mat)
    mat.set_editor_property('material_domain', unreal.MaterialDomain.MD_DEFERRED_DECAL)
    mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_TRANSLUCENT)
    stem = 'T_Wall_BlastHole_' + letter
    bc = node(mat, unreal.MaterialExpressionTextureSample, -600, -300, texture=texture(stem + '_BC', 'BC'), sampler_type=ST.SAMPLERTYPE_COLOR)
    nm = node(mat, unreal.MaterialExpressionTextureSample, -600, 0, texture=texture(stem + '_N', 'N'), sampler_type=ST.SAMPLERTYPE_NORMAL)
    orm = node(mat, unreal.MaterialExpressionTextureSample, -600, 300, texture=texture(stem + '_ORM', 'ORM'), sampler_type=ST.SAMPLERTYPE_MASKS)
    for source, pin, prop in ((bc, 'RGB', MP.MP_BASE_COLOR), (bc, 'A', MP.MP_OPACITY), (nm, 'RGB', MP.MP_NORMAL), (orm, 'G', MP.MP_ROUGHNESS), (orm, 'R', MP.MP_AMBIENT_OCCLUSION)):
        if not EDIT.connect_material_property(source, pin, prop):
            raise RuntimeError('cannot connect ' + str(prop))
    # soot and char have no sheen: the default specular greyed a black decal under the lamps
    if not EDIT.connect_material_property(node(mat, unreal.MaterialExpressionConstant, -600, 520, r=0.08), '', MP.MP_SPECULAR):
        raise RuntimeError('cannot connect specular')
    EDIT.recompile_material(mat)
    save(mat)
unreal.log('DINK ROOM DRESS IMPORT OK: blast holes A, B')
