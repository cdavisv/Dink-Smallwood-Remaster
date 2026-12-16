"""Refresh speech morphs on the imported photoreal characters in Unreal Editor."""
import json
from pathlib import Path
import unreal

root = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_content_dir()))
lib = unreal.EditorAssetLibrary
# Only the skin sections use the new morphs. Save this permutation for
# cooked games too, where the editor cannot add a missing usage flag.
for path in sorted((root / 'Dink/Photoreal/Characters').rglob('M_*_PR_Skin.uasset')):
    mat = lib.load_asset('/Game/' + path.relative_to(root).with_suffix('').as_posix())
    if not mat.get_editor_property('used_with_morph_targets'):
        unreal.MaterialEditingLibrary.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_MORPH_TARGETS, True)
        unreal.MaterialEditingLibrary.recompile_material(mat)
        if not lib.save_loaded_asset(mat, only_if_is_dirty=False):
            raise RuntimeError('Failed saving ' + path.name)

built = []
failed = []
for path in sorted((root / 'Dink/Photoreal/Characters').rglob('SK_*_Photoreal.uasset')):
    if path.stem.startswith('SK_Knight'):  # closed helmet, no face mesh
        continue
    asset = '/Game/' + path.relative_to(root).with_suffix('').as_posix()
    mesh = lib.load_asset(asset)
    if not mesh or not unreal.DinkCharacterArtLibrary.build_speech_shapes(mesh):
        failed.append(path.stem)
        continue
    rig = json.loads(unreal.DinkCharacterArtLibrary.inspect_rig(mesh))
    shapes = {m['name']: m['lod_moved_vertices'] for m in rig['morph_targets']}
    unreal.log(f'Speech keys {path.stem} {shapes}')
    if not lib.save_loaded_asset(mesh, only_if_is_dirty=False):
        raise RuntimeError('Failed saving ' + asset)
    built.append(path.stem)
if failed or not built:
    raise RuntimeError(f'Speech bake failed for {failed}')
unreal.log(f'DINK SPEECH SHAPES built {len(built)} skipped {failed}')
