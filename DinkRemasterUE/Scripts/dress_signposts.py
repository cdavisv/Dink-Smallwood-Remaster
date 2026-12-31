"""The boards and post of the three signposts take the weathered oak instead of the dark oak: indoors (screen 65) and
on the shaded side outdoors the dark oak read as black planks (30 Dec 2026). Run after a re-import of the structures kit.
  UnrealEditor-Cmd DinkRemaster.uproject -run=pythonscript -script=Scripts/dress_signposts.py -nullrhi -unattended"""
import unreal

LIB = unreal.EditorAssetLibrary
FOLDER = '/Game/Dink/Photoreal/Structures/'
oak = LIB.load_asset(FOLDER + 'MI_Struct_OakWeathered')
for kind in ('Single', 'Double', 'Triple'):
    mesh = LIB.load_asset(f'{FOLDER}SM_SignPost_{kind}_PR')
    for i, slot in enumerate(mesh.get_editor_property('static_materials')):
        if slot.material_interface.get_name() == 'MI_Struct_OakDark':
            mesh.set_material(i, oak)
            LIB.save_loaded_asset(mesh, only_if_is_dirty=False)
            unreal.log(f'SIGNPOST {kind}: slot {i} -> {oak.get_name()}')
