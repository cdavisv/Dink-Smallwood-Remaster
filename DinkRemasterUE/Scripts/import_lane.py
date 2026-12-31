"""Build the Stonebrook vista's path from the outdoor worn-earth instance."""

from pathlib import Path
import sys
import unreal

root = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
sys.path.insert(0, str(root / "Scripts"))
from import_terrain_layer import import_texture, save
from lane_weights import SIZE, write_mask

lib = unreal.EditorAssetLibrary
edit = unreal.MaterialEditingLibrary
folder = "/Game/Dink/Materials/Environment"
name = "MI_Env_Terrain_EarthLane"
source = root / "Saved" / "T_Env_LaneWeights.tga"
write_mask(source)
mask = import_texture(source, source.stem, "Mask")
parent = lib.load_asset(folder + "/MI_Env_Terrain_EarthWorn")
if not parent or not mask:
    raise RuntimeError("Missing path layers")
path = folder + "/" + name
if lib.does_asset_exist(path):
    lane = lib.load_asset(path)
else:
    lane = unreal.AssetToolsHelpers.get_asset_tools().create_asset(
        name, folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew()
    )
edit.clear_all_material_instance_parameters(lane)
edit.set_material_instance_parent(lane, parent)
edit.set_material_instance_texture_parameter_value(lane, "LayerMask", mask)
scalars = {
    "MaskTexelsX": SIZE,
    "MaskTexelsY": SIZE,
    "MaskWarp": 0.017,
    "MaskWarpFine": 0.014,
    "MaskRimFade": 0.024,
    "ProcPatch": 0,
    "ShoreWet": 0,
    "HeightBlend": 0.81,
    "HeightBlendDepth": 0.19,
    "EdgeBreak": 1.29,
}
for key, value in scalars.items():
    edit.set_material_instance_scalar_parameter_value(lane, key, float(value))
edit.update_material_instance(lane)
for key, value in scalars.items():
    if abs(edit.get_material_instance_scalar_parameter_value(lane, key) - value) > 1e-5:
        raise RuntimeError("Lane parameter mismatch for " + key)
for key, expected in (
    ("LayerMask", source.stem),
    ("BCA", "T_Env_EarthPath_BC"),
    ("BCB", "T_Env_MeadowTurf_BC"),
):
    if edit.get_material_instance_texture_parameter_value(lane, key).get_name() != expected:
        raise RuntimeError("Lane layer mismatch for " + key)
save(lane)
unreal.log("DINK LANE IMPORT OK: " + path)
