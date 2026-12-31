"""Refresh the installed roof or all four fieldstone house finishes without touching the meshes."""
import importlib.util
import os
from pathlib import Path

import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
spec = importlib.util.spec_from_file_location('dink_house_finish', ROOT / 'Scripts/thatch_weathering.py')
house = importlib.util.module_from_spec(spec)
spec.loader.exec_module(house)
lib = unreal.EditorAssetLibrary
edit = unreal.MaterialEditingLibrary
mp = unreal.MaterialProperty
usage = unreal.MaterialUsage
surfaces = ('Thatch', 'Rubble', 'WeatheredOak', 'LeadedGlass') if os.getenv('DINK_440_HOUSE_SURFACES') == '1' else ('Thatch',)
for name in surfaces:
    path = '/Game/Dink/Materials/Stonebrook440/MI_S440_' + name
    mat = lib.load_asset(path)
    if not isinstance(mat, unreal.Material):
        raise RuntimeError('Missing installed material ' + path)
    edit.delete_all_material_expressions(mat)
    node, _, _ = house.graph.expressions(mat)
    channels = house.samples(node, '/Game/Dink/Textures/Stonebrook440/T_S440_' + name + '_')
    house.finish(mat, channels, name)
    specular = node(unreal.MaterialExpressionConstant, -200, 500, r=.92 if name == 'LeadedGlass' else .35)
    if not edit.connect_material_property(specular, '', mp.MP_SPECULAR):
        raise RuntimeError('Cannot connect specular on ' + path)
    edit.set_base_material_usage(mat, usage.MATUSAGE_NANITE, True)
    edit.set_base_material_usage(mat, usage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
    edit.recompile_material(mat)
    if not lib.save_loaded_asset(mat, only_if_is_dirty=False):
        raise RuntimeError('Cannot save ' + path)
    unreal.log('DINK HOUSE FINISH OK: ' + path)
unreal.log('DINK THATCH WEATHERING OK: ' + ', '.join(surfaces))
