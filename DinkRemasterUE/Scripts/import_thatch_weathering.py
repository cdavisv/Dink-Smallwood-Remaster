"""Run inside UnrealEditor's Python commandlet via import_thatch_weathering.sh.

Rebuilds the graph of /Game/Dink/Materials/Stonebrook440/MI_S440_Thatch alone, from its installed BC / N / ORM textures,
with the weathered straw colour of Scripts/thatch_weathering.py: the same graph Scripts/import_stonebrook440.sh builds on a
full import of the kit, without re-importing its thirteen meshes. Keep ROW in step with that script.
"""
import importlib.util
from pathlib import Path
import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
ROW = {'tint': [0.74, 0.66, 0.56], 'grey': 0.62, 'damp': 0.55, 'occlusion': 0.75}
NORMAL = 1.6
MAT, TEX = '/Game/Dink/Materials/Stonebrook440/MI_S440_Thatch', '/Game/Dink/Textures/Stonebrook440/T_S440_Thatch_'
LIB, EDIT, MP, ST = unreal.EditorAssetLibrary, unreal.MaterialEditingLibrary, unreal.MaterialProperty, unreal.MaterialSamplerType
spec = importlib.util.spec_from_file_location('dink_thatch_weathering', ROOT / 'Scripts/thatch_weathering.py')
tw = importlib.util.module_from_spec(spec); spec.loader.exec_module(tw)


def expression(material, cls, x=0, y=0, **properties):
    node = EDIT.create_material_expression(material, cls, x, y)
    for key, value in properties.items():
        node.set_editor_property(key, value)
    return node


mat = LIB.load_asset(MAT)
tex = {k: LIB.load_asset(TEX + k) for k in ('BC', 'N', 'ORM')}
if mat is None or any(t is None for t in tex.values()):
    raise RuntimeError('Import the Stonebrook440 kit first (Scripts/import_stonebrook440.sh)')
EDIT.delete_all_material_expressions(mat)
ch = {k: expression(mat, unreal.MaterialExpressionTextureSample, -600, i * 240, texture=tex[k],
                    sampler_type={'BC': ST.SAMPLERTYPE_COLOR, 'N': ST.SAMPLERTYPE_NORMAL, 'ORM': ST.SAMPLERTYPE_MASKS}[k]) for i, k in enumerate(('BC', 'N', 'ORM'))}
EDIT.connect_material_property(tw.colour(mat, ch['BC'], ch['ORM'], ROW, expression), '', MP.MP_BASE_COLOR)
for output, prop in (('R', MP.MP_AMBIENT_OCCLUSION), ('G', MP.MP_ROUGHNESS), ('B', MP.MP_METALLIC)):
    EDIT.connect_material_property(ch['ORM'], output, prop)
strength = expression(mat, unreal.MaterialExpressionConstant3Vector, -350, 650, constant=unreal.LinearColor(NORMAL, NORMAL, 1.0, 1.0))
multiply = expression(mat, unreal.MaterialExpressionMultiply, -150, 650)
normal = expression(mat, unreal.MaterialExpressionNormalize, 50, 650)
EDIT.connect_material_expressions(ch['N'], 'RGB', multiply, 'A')
EDIT.connect_material_expressions(strength, '', multiply, 'B')
EDIT.connect_material_expressions(multiply, '', normal, 'VectorInput')
EDIT.connect_material_property(normal, '', MP.MP_NORMAL)
EDIT.connect_material_property(expression(mat, unreal.MaterialExpressionConstant, -200, 500, r=0.35), '', MP.MP_SPECULAR)
EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_NANITE, True)
EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
EDIT.recompile_material(mat)
if not LIB.save_loaded_asset(mat, only_if_is_dirty=False):
    raise RuntimeError('Cannot save ' + MAT)
unreal.log('DINK THATCH WEATHERING OK: ' + MAT)
