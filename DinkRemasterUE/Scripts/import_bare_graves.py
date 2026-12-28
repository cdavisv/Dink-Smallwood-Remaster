"""Bare-earth copies of the three gravestones (SM_Gravestone_*_Bare_PR) for graves that lie on a floor, a path or sand.

The stones' moss and the turf of the mound are the Moss colour of the weathering layer, painted by vertex. A copy of each
mesh gets instances of the same materials with that colour set to dug earth. Geometry, LODs and collision are the originals'.
Run: UnrealEditor-Cmd <project> -run=pythonscript -script=<this file> -nullrhi
"""
import unreal
LIB, EDIT = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary
ROOT = '/Game/Dink/Photoreal/Props'
EARTH = unreal.LinearColor(0.060, 0.042, 0.026, 1.0)


def bare_material(source):
    name = source.get_name() + '_Bare'
    path = f'{ROOT}/{name}'
    mi = LIB.load_asset(path) if LIB.does_asset_exist(path) else LIB.duplicate_asset(source.get_path_name().split('.')[0], path)
    if 'Moss' not in [str(n) for n in EDIT.get_vector_parameter_names(mi)]:
        raise RuntimeError(f'{source.get_name()} has no Moss colour')
    EDIT.set_material_instance_vector_parameter_value(mi, 'Moss', EARTH)
    EDIT.update_material_instance(mi)
    LIB.save_loaded_asset(mi, False)
    return mi


made = {}
for shape in ('Round', 'Pointed', 'Broken'):
    source = f'{ROOT}/SM_Gravestone_{shape}_PR'
    path = f'{ROOT}/SM_Gravestone_{shape}_Bare_PR'
    if LIB.does_asset_exist(path):
        LIB.delete_asset(path)
    mesh = LIB.duplicate_asset(source, path)
    slots = []
    for index, slot in enumerate(mesh.static_materials):
        base = slot.material_interface
        names = [str(n) for n in EDIT.get_vector_parameter_names(base)]
        if 'Moss' in names:
            made.setdefault(base.get_name(), None)
            made[base.get_name()] = made[base.get_name()] or bare_material(base)
            mesh.set_material(index, made[base.get_name()])
        slots.append(f'{slot.material_slot_name}={mesh.get_material(index).get_name()}')
    LIB.save_loaded_asset(mesh, False)
    unreal.log(f'BARE GRAVE {shape}: {slots}')
unreal.log(f'DINK BARE GRAVES OK: 3 meshes, {len(made)} materials')
