"""Refresh one terrain layer and its preview tile size without rebuilding shared materials."""
import json
import os
from pathlib import Path
import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
ENV = ROOT / 'SourceAssets/Art/PhotorealPass/Environment'
TERRAIN = ROOT / 'SourceAssets/Art/PhotorealPass/Terrain'
TEX = '/Game/Dink/Textures/Environment'
LIB = unreal.EditorAssetLibrary
TOOLS = unreal.AssetToolsHelpers.get_asset_tools()

def save(asset):
    if not LIB.save_loaded_asset(asset, only_if_is_dirty=False):
        raise RuntimeError('Cannot save ' + asset.get_path_name())


def import_texture(path, name, kind):
    """kind: BC, N, ORM, H, Macro, Mask."""
    path = Path(path)
    stamp = f'{path.stat().st_size}:{int(path.stat().st_mtime)}'
    existing = LIB.load_asset(TEX + '/' + name) if LIB.does_asset_exist(TEX + '/' + name) else None
    if existing is not None and (os.environ.get('DINK_ENV_MATERIALS_ONLY') == '1' or LIB.get_metadata_tag(existing, 'DinkEnvSource') == stamp):
        return existing
    task = unreal.AssetImportTask()
    task.filename = str(path.resolve())
    task.destination_path = TEX
    task.destination_name = name
    task.automated = True
    task.replace_existing = True
    task.save = False
    TOOLS.import_asset_tasks([task])
    tex = LIB.load_asset(TEX + '/' + name)
    if tex is None:
        raise RuntimeError('Import failed: ' + str(path))
    tex.set_editor_property('srgb', kind == 'BC')
    tex.set_editor_property('lod_group', unreal.TextureGroup.TEXTUREGROUP_WORLD)
    if kind == 'N':
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property('flip_green_channel', True)  # sources are OpenGL (green up)
    elif kind == 'ORM':
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_MASKS)
    elif kind == 'H':
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_GRAYSCALE)
    elif kind in ('Macro', 'Mask', 'E'):
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_MASKS)
    if kind == 'Mask':
        tex.set_editor_property('address_x', unreal.TextureAddress.TA_CLAMP)
        tex.set_editor_property('address_y', unreal.TextureAddress.TA_CLAMP)
    LIB.set_metadata_tag(tex, 'DinkEnvSource', stamp)
    save(tex)
    return tex


def refresh(layer):
    if os.environ.get('DINK_ENV_MATERIALS_ONLY') == '1':
        raise ValueError('Cannot request a texture import in materials-only mode')
    source = json.loads((ENV/'terrain_layers.json').read_text())['layers'][layer]
    if source['source'] != 'terrain':
        raise ValueError('Expected a terrain set')
    rows = json.loads((TERRAIN/'manifest.json').read_text())['sets']
    row, = [r for r in rows if r['name'] == source['set']]
    for kind, name in row['files'].items():
        if kind in ('BC','N','H','ORM','Macro','E'):
            asset = 'T_Env_'+layer+'_'+kind
            import_texture(TERRAIN/name,asset,kind)
    # Keep the single-layer preview at the same physical scale that
    # export_import_bundle writes to each screen's terrain instance.
    tile_cm = float(row['tile_size_m']) * float(source.get('tile_scale', 1.0)) * 100.
    path = '/Game/Dink/Materials/Environment/MI_Env_Terrain_' + layer
    if LIB.does_asset_exist(path):
        preview = LIB.load_asset(path)
        edit = unreal.MaterialEditingLibrary
        if abs(edit.get_material_instance_scalar_parameter_value(preview, 'TileACm') - tile_cm) > .01:
            edit.set_material_instance_scalar_parameter_value(preview, 'TileACm', tile_cm)
            edit.update_material_instance(preview)
            save(preview)
    unreal.log(f'DINK ENV IMPORT OK: refreshed {layer} textures at {tile_cm:g} cm')


if __name__ == '__main__':
    refresh(os.environ['DINK_ENV_LAYER'])
