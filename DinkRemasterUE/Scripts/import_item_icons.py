"""SourceAssets/Art/PhotorealPass/ItemIcons/T_Item_*.png -> /Game/Dink/Photoreal/Icons (the icon column of Data/Presentation/items.csv).
  UnrealEditor-Cmd DinkRemaster.uproject -run=pythonscript -script=Scripts/import_item_icons.py -nullrhi -unattended"""
from pathlib import Path
import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
FOLDER = '/Game/Dink/Photoreal/Icons'
files = sorted((ROOT / 'SourceAssets/Art/PhotorealPass/ItemIcons').glob('T_Item_*.png'))
if len(files) != 17:
    raise RuntimeError(f'{len(files)} pictures')
for f in files:
    task = unreal.AssetImportTask()
    for k, v in dict(filename=str(f), destination_path=FOLDER, destination_name=f.stem, automated=True, replace_existing=True, save=False).items():
        task.set_editor_property(k, v)
    unreal.AssetToolsHelpers.get_asset_tools().import_asset_tasks([task])
    t = unreal.load_asset(f'{FOLDER}/{f.stem}')
    if t is None:
        raise RuntimeError('not imported: ' + f.name)
    # Drawn between 30 and 90 pixels: the mips keep thin blades clean, and nothing waits for the streamer.
    for k, v in dict(srgb=True, compression_settings=unreal.TextureCompressionSettings.TC_BC7, mip_gen_settings=unreal.TextureMipGenSettings.TMGS_SHARPEN2, never_stream=True,
                     address_x=unreal.TextureAddress.TA_CLAMP, address_y=unreal.TextureAddress.TA_CLAMP).items():
        t.set_editor_property(k, v)
    if not unreal.EditorAssetLibrary.save_loaded_asset(t, only_if_is_dirty=False):
        raise RuntimeError('not saved: ' + f.stem)
unreal.log(f'DINK ITEM ICONS IMPORT OK: {len(files)}')
