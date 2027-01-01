"""Run inside UnrealEditor's Python commandlet via import_photoreal_art.sh.

Imports the photoreal pass deliveries into /Game/Dink/Photoreal (re-runnable; re-exports from the art
agents are picked up by file size and time):
  Vegetation   SourceAssets/Art/PhotorealPass/Vegetation/manifest.json   -> /Game/Dink/Photoreal/Vegetation
  Scatter      SourceAssets/Art/PhotorealPass/Terrain/manifest.json (scatter_meshes, the names in SCATTER_ALLOW)
                                                                          -> /Game/Dink/Photoreal/Scatter
  Walls        SourceAssets/Art/PhotorealPass/WallKits/manifest.json (the names in WALL_ALLOW) -> /Game/Dink/Photoreal/WallKits
  Hero         SourceAssets/Art/PhotorealPass/Characters/Dink/manifest.json -> /Game/Dink/Photoreal/Characters/Dink
DINK_PHOTOREAL_ONLY=vegetation,scatter,hero limits the run. Use clams, conch, pebbles or starfish for a single scatter family.
Use canopy alone for living tree materials or shrubs alone for sequence 179.
Report: Saved/PhotorealPass/import_photoreal.json.
"""
import json
import math
import os
from pathlib import Path
import sys
import unreal
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import world_life_wind  # noqa: E402  (shared foliage wind node)

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
PASS = ROOT / 'SourceAssets/Art/PhotorealPass'
BASE = '/Game/Dink/Photoreal'
ONLY = {s.strip() for s in os.environ.get('DINK_PHOTOREAL_ONLY', 'vegetation,scatter,hero,walls').split(',') if s.strip()}
if 'vines' in ONLY and ONLY != {'vines'}:
    raise RuntimeError('Use vines alone or the full vegetation import')
if 'tufts' in ONLY and ONLY != {'tufts'}:
    raise RuntimeError('Use tufts alone or the full vegetation import')
if 'ferns' in ONLY and ONLY != {'ferns'}:
    raise RuntimeError('Use ferns alone or the full vegetation import')
if 'flowers' in ONLY and ONLY != {'flowers'}:
    raise RuntimeError('Use flowers alone or the full vegetation import')
if 'herbs' in ONLY and ONLY != {'herbs'}:
    raise RuntimeError('Use herbs alone or the full vegetation import')
if 'deadwood' in ONLY and ONLY != {'deadwood'}:
    raise RuntimeError('Use deadwood alone or the full vegetation import')
if 'stumps' in ONLY and ONLY != {'stumps'}:
    raise RuntimeError('Use stumps alone or the full vegetation import')
if 'canopy' in ONLY and ONLY != {'canopy'}:
    raise RuntimeError('Use canopy alone or the full vegetation import')
if 'shrubs' in ONLY and ONLY != {'shrubs'}:
    raise RuntimeError('Use shrubs alone or the full vegetation import')
WALL_ALLOW = {'SM_Wall_Dungeon_Straight_A', 'SM_Wall_Dungeon_Straight_B', 'SM_Wall_Dungeon_Half', 'SM_Wall_Dungeon_Curve', 'SM_Wall_Dungeon_Arch',
              'SM_Wall_Plaster_Straight_A', 'SM_Wall_Plaster_Straight_B', 'SM_Wall_Plaster_CornerPost_L', 'SM_Wall_Plaster_CornerPost_R',
              'SM_Wall_Plaster_End_L', 'SM_Wall_Plaster_End_R', 'SM_Wall_Plaster_DoorJamb_L', 'SM_Wall_Plaster_DoorJamb_R', 'SM_Wall_Plaster_DoorHeader',
              # interior dressing, 23 Dec 2026 (WallKits/tools/interior_dress_build.py)
              'SM_Wall_Dungeon_Straight_C', 'SM_Wall_Dungeon_Straight_D', 'SM_Wall_Dungeon_Head', 'SM_Wall_Dungeon_Head_B', 'SM_Wall_Dungeon_Head_Half',
              'SM_Wall_Dungeon_Head_Curve', 'SM_Wall_Dungeon_Curve_NE', 'SM_Wall_Dungeon_Curve_NW', 'SM_Wall_Dungeon_Curve_SE', 'SM_Wall_Dungeon_Curve_SW',
              'SM_Wall_Dungeon_Head_Curve_NE', 'SM_Wall_Dungeon_Head_Curve_NW', 'SM_Wall_Dungeon_Head_Curve_SE', 'SM_Wall_Dungeon_Head_Curve_SW',
              'SM_Dungeon_Rubble_A', 'SM_Dungeon_Rubble_B', 'SM_Dungeon_Rubble_C', 'SM_Wall_Plaster_Straight_C', 'SM_Wall_Plaster_Straight_D',
              'SM_Ceil_Beam_Oak_A', 'SM_Ceil_Beam_Oak_B', 'SM_Ceil_Joist_Oak_A', 'SM_Ceil_Joist_Oak_B'}
SEA_STARS = {'SM_Starfish_Large_' + letter for letter in 'AB'}
CLAMS = {'SM_ClamShell_Cluster_' + letter for letter in 'ABC'}
SCATTER_ALLOW = {'SM_BeachPebbles_A', 'SM_BeachPebbles_B', 'SM_BeachPebbles_C', 'SM_BeachPebbles_D',
                 'SM_Pebbles_A', 'SM_Pebbles_B', 'SM_Pebbles_C'}
LIB = unreal.EditorAssetLibrary
EDIT = unreal.MaterialEditingLibrary
TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
MP = unreal.MaterialProperty
ST = unreal.MaterialSamplerType
F1 = unreal.CustomMaterialOutputType.CMOT_FLOAT1
F3 = unreal.CustomMaterialOutputType.CMOT_FLOAT3
MESHES = (unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem) or unreal.get_default_object(unreal.StaticMeshEditorSubsystem))
try:
    IMPORT_CAPS = {str(k): int(v) for k, v in json.loads((ROOT / 'Content/Dink/Data/Art/texture_import_caps.json').read_text()).get('caps', {}).items()}
except (OSError, ValueError):
    IMPORT_CAPS = {}
report = {'vegetation': [], 'scatter': [], 'walls': [], 'hero': {}, 'warnings': []}  # 'pillbug' is added by its section
FROZEN = False  # set while a source export is newer than its manifest
FORCE = os.environ.get('DINK_PHOTOREAL_FORCE') == '1'  # re-import static meshes even when the source is unchanged


def warn(text):
    report['warnings'].append(text)
    unreal.log_warning('DINK PHOTOREAL: ' + text)


def save(asset):
    if not LIB.save_loaded_asset(asset, only_if_is_dirty=False):
        raise RuntimeError('Cannot save ' + asset.get_path_name())


def stamp_of(path):
    path = Path(path)
    return f'{path.stat().st_size}:{int(path.stat().st_mtime)}'


def import_texture(path, folder, kind, wrap=True, max_size=0):
    """kind: BC, BCA (colour with alpha coverage), N, ORM, SSS."""
    path = Path(path)
    name = path.stem
    target = folder + '/' + name
    existing = LIB.load_asset(target) if LIB.does_asset_exist(target) else None
    if existing is not None and (FROZEN or LIB.get_metadata_tag(existing, 'DinkSource') == stamp_of(path)):
        return existing
    task = unreal.AssetImportTask()
    task.filename = str(path.resolve())
    task.destination_path = folder
    task.destination_name = name
    task.automated = True
    task.replace_existing = True
    task.save = False
    TOOLS.import_asset_tasks([task])
    tex = LIB.load_asset(target)
    if tex is None:
        raise RuntimeError('Texture import failed: ' + str(path))
    tex.set_editor_property('srgb', kind in ('BC', 'BCA', 'SSS'))
    if kind == 'N':
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property('flip_green_channel', True)  # sources are OpenGL (green up)
    elif kind == 'ORM':
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_MASKS)
    elif kind == 'BCA':
        tex.set_editor_property('compression_no_alpha', False)
        tex.set_editor_property('do_scale_mips_for_alpha_coverage', True)
        tex.set_editor_property('alpha_coverage_thresholds', unreal.Vector4(0.0, 0.0, 0.0, 0.33))
    if max_size:
        tex.set_editor_property('max_texture_size', int(max_size))
    if not wrap:
        tex.set_editor_property('address_x', unreal.TextureAddress.TA_CLAMP)
        tex.set_editor_property('address_y', unreal.TextureAddress.TA_CLAMP)
    LIB.set_metadata_tag(tex, 'DinkSource', stamp_of(path))
    save(tex)
    return tex


def expr(mat, cls, x=0, y=0, **props):
    node = EDIT.create_material_expression(mat, cls, x, y)
    for key, value in props.items():
        node.set_editor_property(key, value)
    return node


def link(a, a_out, b, b_in):
    if not EDIT.connect_material_expressions(a, a_out, b, b_in):
        raise RuntimeError(f'cannot connect {a.get_name()}.{a_out} -> {b.get_name()}.{b_in}')


def out(node, pin, prop):
    if not EDIT.connect_material_property(node, pin, prop):
        raise RuntimeError(f'cannot connect {node.get_name()} to {prop}')


def custom(mat, x, y, code, output_type, inputs, description):
    node = expr(mat, unreal.MaterialExpressionCustom, x, y, code=code, output_type=output_type, description=description)
    pins = []
    for n in inputs:
        pin = unreal.CustomInput()
        pin.set_editor_property('input_name', n)
        pins.append(pin)
    node.set_editor_property('inputs', pins)
    return node


def new_material(folder, name):
    path = folder + '/' + name
    mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
    if mat is None:
        mat = TOOLS.create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
    for _ in range(64):  # the library call skips nodes while deleting: repeat until empty
        if EDIT.get_num_material_expressions(mat) == 0:
            break
        EDIT.delete_all_material_expressions(mat)
    return mat


def instance(folder, name, parent, textures=None, scalars=None):
    path = folder + '/' + name
    mi = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
    if mi is None:
        mi = TOOLS.create_asset(name, folder, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    EDIT.clear_all_material_instance_parameters(mi)
    EDIT.set_material_instance_parent(mi, parent)
    for k, v in (textures or {}).items():
        EDIT.set_material_instance_texture_parameter_value(mi, k, v)
    for k, v in (scalars or {}).items():
        EDIT.set_material_instance_scalar_parameter_value(mi, k, float(v))
    EDIT.update_material_instance(mi)
    save(mi)
    return mi


def meadow_normals(mat, normal):
    # Unreal flips backface normals. The blades' authored normals already
    # point up on both faces. Use a static switch so tree shading stays intact.
    switch = expr(mat, unreal.MaterialExpressionStaticSwitchParameter, 220, 15,
                  parameter_name='UprightBlades', default_value=False)
    sign = expr(mat, unreal.MaterialExpressionTwoSidedSign, -130, 110)
    same = expr(mat, unreal.MaterialExpressionMultiply, 50, 55)
    link(normal, '', same, 'A')
    link(sign, '', same, 'B')
    link(same, '', switch, 'True')
    link(normal, '', switch, 'False')
    return switch


def light_meadow(mi):
    if not EDIT.get_material_instance_static_switch_parameter_value(mi, 'UprightBlades'):
        # UE 5.8's static-switch setter always returns false. Read back the actual setting.
        EDIT.set_material_instance_static_switch_parameter_value(mi, 'UprightBlades', True)
        EDIT.update_material_instance(mi)
        if not EDIT.get_material_instance_static_switch_parameter_value(mi, 'UprightBlades'):
            raise RuntimeError('Missing meadow backface switch')
        save(mi)


def surface_material(folder, name, defaults, foliage=False, wind=None, skeletal=False, shading='lit', two_sided=False, masked=False, profile=None,
                     scatter=False, blend=None, blend_channel='r', ground_blend=False, timber=False, morph=False, vertex_tint=False, skirt=False, cards=False, membrane=False):
    """One parent material: BC/N/ORM (+SSS) texture parameters, optional alpha mask, optional wind offset."""
    mat = new_material(folder, name)
    bc = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, -300, parameter_name='BC', texture=defaults['BC'], sampler_type=ST.SAMPLERTYPE_COLOR)
    nm = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, 0, parameter_name='N', texture=defaults['N'], sampler_type=ST.SAMPLERTYPE_NORMAL)
    orm = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, 300, parameter_name='ORM', texture=defaults['ORM'], sampler_type=ST.SAMPLERTYPE_MASKS)
    tint_param = expr(mat, unreal.MaterialExpressionVectorParameter, -700, -1100, parameter_name='Tint', default_value=unreal.LinearColor(1, 1, 1, 1))
    base = expr(mat, unreal.MaterialExpressionMultiply, -550, -300)
    link(bc, 'RGB', base, 'A'); link(tint_param, '', base, 'B')
    base_pin = ''
    if vertex_tint:
        # per-card tint painted into the mesh (the duck's feather cards: cream staining, belly soil, value jitter)
        vtint = expr(mat, unreal.MaterialExpressionVertexColor, -700, -1250)
        tinted = expr(mat, unreal.MaterialExpressionMultiply, -500, -450)
        link(base, '', tinted, 'A'); link(vtint, '', tinted, 'B')
        base = tinted
    bc_rgb = base
    if ground_blend:
        # UVMask (second UV channel): U = 1 at the ground, 0 from 0.9 m up. Soil and moss darken the foot of the
        # trunk so it sits in the ground; GroundBlend 0 turns it off (meshes without the channel must leave it 0).
        uv1 = expr(mat, unreal.MaterialExpressionTextureCoordinate, -1000, -1300, coordinate_index=1)
        amount = expr(mat, unreal.MaterialExpressionScalarParameter, -1000, -1220, parameter_name='GroundBlend', default_value=0.0)
        # Soil: the mean terrain colour under the tree. The family layer writes it into custom primitive data 0-2
        # (UDinkEnvironmentSubsystem::GroundColourAt); anything else gets the default, a meadow soil.
        soil = expr(mat, unreal.MaterialExpressionVectorParameter, -1000, -1140, parameter_name='GroundColour', default_value=unreal.LinearColor(0.093, 0.13, 0.045, 1.0))
        try:
            soil.set_editor_property('use_custom_primitive_data', True)
            soil.set_editor_property('primitive_data_index', 0)
        except Exception as error:
            warn(f'{name}: GroundColour cannot read custom primitive data ({error}); trunks use the default soil colour')
        grounded = custom(mat, -450, -1300, '''
// bark darkened and stained at the foot, then taken over by the soil colour itself in the last third (splash, moss, litter)
float w = saturate(UV.x) * saturate(Amount);
float3 stained = lerp(C, C * float3(0.46, 0.44, 0.30), w * w * 0.85);
float lum = dot(C, float3(0.3, 0.59, 0.11)) / max(dot(Soil, float3(0.3, 0.59, 0.11)), 0.02);
float3 earth = Soil * clamp(lerp(1.0, lum, 0.35), 0.6, 1.3) * 0.85;
return lerp(stained, earth, smoothstep(0.45, 1.0, w) * 0.8);''', F3, ['C', 'UV', 'Amount', 'Soil'], 'Ground blend')
        link(base, '', grounded, 'C'); link(uv1, '', grounded, 'UV'); link(amount, '', grounded, 'Amount'); link(soil, '', grounded, 'Soil')
        base = grounded
    if timber:
        # timber vertex colours: B limewash (pale plate, posts, rails), R dark sill and handling, G soot
        vct = expr(mat, unreal.MaterialExpressionVertexColor, -1000, -1500)
        timbered = custom(mat, -450, -1500, '''
// as the wall kit's Blender timber: limewash worn through on the grain lows, dark handling and sill, soot, occlusion in the colour
float lum = dot(C, float3(0.2126, 0.7152, 0.0722));
float3 c = lerp(C, float3(0.42, 0.41, 0.36), saturate(V.b) * saturate(lum * 2.0 + 0.55) * 0.95);
c *= lerp(float3(1.0, 1.0, 1.0), float3(0.10, 0.07, 0.05), saturate(V.r) * 0.95);
c *= lerp(float3(1.0, 1.0, 1.0), float3(0.20, 0.19, 0.18), saturate(V.g) * 0.8);
return c * lerp(1.0, AO, 0.5);''', F3, ['C', 'V', 'AO'], 'Timber grime')
        link(base, '', timbered, 'C'); link(vct, '', timbered, 'V'); link(orm, 'R', timbered, 'AO')
        base = timbered
    if blend is not None:
        # second texture set blended in by vertex colour R (damp masonry), vertex colour G darkens (soot)
        vcb = expr(mat, unreal.MaterialExpressionVertexColor, -1000, -600)
        bc2 = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1000, -300, parameter_name='BC2', texture=blend['BC'], sampler_type=ST.SAMPLERTYPE_COLOR)
        nm2 = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1000, 0, parameter_name='N2', texture=blend['N'], sampler_type=ST.SAMPLERTYPE_NORMAL)
        orm2 = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1000, 300, parameter_name='ORM2', texture=blend['ORM'], sampler_type=ST.SAMPLERTYPE_MASKS)
        # As the wall kit's Blender material (WallKits/tools/wallkit_build.py blend_material): the hand-over to the
        # second set is height-aware (weight * 2.2 - 0.6 - height, so a low weight shows nothing of it and the edge
        # follows the relief; a plain lerp ghosts the broken-plaster patches over the whole wall), damp multiplies a
        # green-brown tint in, soot multiplies towards dark grey, and 45 % of the occlusion goes into the colour.
        height = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1000, 600, parameter_name='H', texture=blend.get('H') or defaults['ORM'], sampler_type=ST.SAMPLERTYPE_MASKS)
        fac = custom(mat, -800, -600, f'return saturate(saturate(V.{blend_channel}) * 2.2 - 0.6 - H);', F1, ['V', 'H'], 'Height-aware blend weight')
        link(vcb, '', fac, 'V'); link(height, 'R', fac, 'H')
        damp = 'c *= lerp(float3(1.0, 1.0, 1.0), float3(0.30, 0.29, 0.20), saturate(V.r) * 0.95);' if blend_channel != 'r' else ''
        blended = custom(mat, -450, -300, f'''
float3 c = lerp(A, B, F);
{damp}
c *= lerp(float3(1.0, 1.0, 1.0), float3(0.20, 0.19, 0.18), saturate(V.g) * 0.8 * Soot);
return c * lerp(1.0, lerp(OA, OB, F), 0.45);''', F3, ['A', 'B', 'V', 'Soot', 'F', 'OA', 'OB'], 'Blend by vertex colour')
        link(base, '', blended, 'A'); link(bc2, 'RGB', blended, 'B'); link(vcb, '', blended, 'V'); link(fac, '', blended, 'F')
        link(orm, 'R', blended, 'OA'); link(orm2, 'R', blended, 'OB')
        soot_base = base
        base = blended
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -700, -520, parameter_name='Soot', default_value=1.0), '', base, 'Soot')
    if scatter:
        # scatter instances take the ground's field-scale colour drift (same lookup as the terrain material)
        macro_tex = LIB.load_asset('/Game/Dink/Textures/Environment/T_Env_MacroDefault')
        obj0 = expr(mat, unreal.MaterialExpressionObjectPositionWS, -1000, -900)
        big_uv = custom(mat, -850, -900, 'return P.xy / 11000.0;', unreal.CustomMaterialOutputType.CMOT_FLOAT2, ['P'], 'Field UV')
        link(obj0, '', big_uv, 'P')
        big = expr(mat, unreal.MaterialExpressionTextureSample, -700, -900, texture=macro_tex, sampler_type=ST.SAMPLERTYPE_MASKS,
                   sampler_source=unreal.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS)
        link(big_uv, '', big, 'UVs')
        match = expr(mat, unreal.MaterialExpressionScalarParameter, -700, -1180, parameter_name='GroundMatch', default_value=0.0)
        matched = custom(mat, -450, -900, '''
float3 c = C;
float3 g = c * (1.0 + 0.3 * (Big.r * 2.0 - 1.0));
float lum = dot(g, float3(0.3, 0.59, 0.11));
g = lerp(g, lum * float3(1.16, 1.04, 0.74), 0.3 * smoothstep(0.45, 0.8, Big.g * 0.7 + Big.b * 0.3));
// dry, straw-coloured stretches in drifts (the macro map's third channel), never evenly
float dry = saturate(Dry) * smoothstep(0.52, 0.78, Big.b * 0.6 + Big.r * 0.4);
g = lerp(g, dot(g, float3(0.3, 0.59, 0.11)) * float3(1.75, 1.42, 0.72), dry);
return lerp(c, g, saturate(Match));''', F3, ['C', 'Big', 'Match', 'Dry'], 'Ground colour match')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -700, -1260, parameter_name='DryPatches', default_value=0.0), '', matched, 'Dry')
        link(base, base_pin, matched, 'C'); link(big, 'RGB', matched, 'Big'); link(match, '', matched, 'Match')
        base, base_pin = matched, ''
    if not foliage:
        out(base, base_pin, MP.MP_BASE_COLOR)
    strength = expr(mat, unreal.MaterialExpressionScalarParameter, -700, 200, parameter_name='NormalStrength', default_value=1.0)
    normal = custom(mat, -400, 0, 'return normalize(float3(N.xy * S, N.z));', F3, ['N', 'S'], 'Normal strength')
    link(nm, 'RGB', normal, 'N'); link(strength, '', normal, 'S')
    if blend is not None:
        normal2 = custom(mat, -400, 80, 'return normalize(lerp(A, B, F));', F3, ['A', 'B', 'F'], 'Blend normal')
        link(normal, '', normal2, 'A'); link(nm2, 'RGB', normal2, 'B'); link(fac, '', normal2, 'F')
        normal = normal2
        damp_rough = 'o.g = saturate(o.g - 0.12 * saturate(V.r));' if blend_channel != 'r' else ''
        ormb = custom(mat, -400, 300, f'float3 o = lerp(A, B, F); {damp_rough} return o;', F3, ['A', 'B', 'F', 'V'], 'Blend ORM')
        link(orm, 'RGB', ormb, 'A'); link(orm2, 'RGB', ormb, 'B'); link(fac, '', ormb, 'F'); link(vcb, '', ormb, 'V')
        for channel, prop in (('r', MP.MP_AMBIENT_OCCLUSION), ('g', MP.MP_ROUGHNESS), ('b', MP.MP_METALLIC)):
            pick = expr(mat, unreal.MaterialExpressionComponentMask, -200, 300, r=channel == 'r', g=channel == 'g', b=channel == 'b', a=False)
            link(ormb, '', pick, '')
            out(pick, '', prop)
    elif shading == 'hair':
        # hair cards: default lit, anisotropic along the strand (card V), never glossier than 0.38
        rough = custom(mat, -400, 300, 'return max(R, 0.38);', F1, ['R'], 'Hair roughness')
        link(orm, 'G', rough, 'R')
        out(rough, '', MP.MP_ROUGHNESS)
        out(orm, 'R', MP.MP_AMBIENT_OCCLUSION)
        out(expr(mat, unreal.MaterialExpressionConstant, -400, 380, r=0.35), '', MP.MP_SPECULAR)
        out(expr(mat, unreal.MaterialExpressionScalarParameter, -400, 460, parameter_name='Anisotropy', default_value=0.55), '', MP.MP_ANISOTROPY)
        if 'FLOW' in defaults:
            # round 6 hair: strand direction in FLOW.rg (tangent space); the cards no longer run along V everywhere
            flow = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, 620, parameter_name='FLOW', texture=defaults['FLOW'], sampler_type=ST.SAMPLERTYPE_LINEAR_COLOR)
            along = custom(mat, -400, 540, 'float2 d = F.rg * 2.0 - 1.0; return normalize(float3(d, 0.0) + float3(0.0, 1e-4, 0.0));', F3, ['F'], 'Strand direction')
            link(flow, 'RGB', along, 'F')
            out(along, '', MP.MP_TANGENT)
        else:
            out(expr(mat, unreal.MaterialExpressionConstant3Vector, -400, 540, constant=unreal.LinearColor(0.0, 1.0, 0.0, 1.0)), '', MP.MP_TANGENT)
    elif shading == 'eye':
        # one shell with a modelled cornea. The clear-coat pins are hidden from the scripting API, so the wet
        # highlight comes from a glossy default-lit surface (roughness capped at 0.1, raised specular).
        out(orm, 'R', MP.MP_AMBIENT_OCCLUSION)
        eye_rough = custom(mat, -400, 300, 'return min(R, 0.045);', F1, ['R'], 'Eye roughness')   # 0.1 spread the sun's reflection into a dull sheen: no wet highlight (14 Nov 2026)
        link(orm, 'G', eye_rough, 'R')
        out(eye_rough, '', MP.MP_ROUGHNESS)
        out(expr(mat, unreal.MaterialExpressionConstant, -400, 380, r=0.5), '', MP.MP_SPECULAR)      # 0.9 laid the sky over the whole iris like a mirror (28 Dec 2026); the cornea itself is about 0.3
    elif foliage:
        # Leaves and needles. Calibrated against the Cycles review renders (Saved/PhotorealPass/lighting/tools/cal.sh):
        # specular well under the 0.5 default, roughness from ORM G never glossy, and the crown interior darkened by
        # the branch-bend wind weight (vertex alpha: 0 at the trunk, 1 at the limb tips) in base colour, subsurface
        # and ambient occlusion, because neither the sky light nor the shadow maps resolve leaf-scale occlusion.
        fvc = expr(mat, unreal.MaterialExpressionVertexColor, -1000, -1700)
        # second proxy, for meshes whose cards all carry the same weight (bushes): depth inside the mesh's own bounds
        bounds = expr(mat, unreal.MaterialExpressionObjectLocalBounds, -1200, -1900)
        local = expr(mat, unreal.MaterialExpressionTransformPosition, -1200, -2050,
                     transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD,
                     transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_INSTANCE)
        link(expr(mat, unreal.MaterialExpressionWorldPosition, -1400, -2050), '', local, '')
        crown = custom(mat, -800, -1700, '''
float a = lerp(saturate(Shade), 1.0, pow(saturate(VA), max(Power, 0.05)));
float3 c = (Mn + Mx) * 0.5;
float3 h = max((Mx - Mn) * 0.5, 1.0);
float3 q = (L - float3(c.xy, Mn.z + h.z * 0.6)) / h;          // the dark core sits a little below the middle
float d = smoothstep(0.25, 0.95, length(q));
// the inner face of a card, seen through the gaps of the cards in front, is the unlit inside of the crown
// grass: dark at the root, lighter at the tip (height inside the patch's own bounds)
float up = saturate((L.z - Mn.z) / max(Mx.z - Mn.z, 1.0));
return a * lerp(saturate(Depth), 1.0, d) * (Side < 0.0 ? saturate(Back) : 1.0) * lerp(Root, Tip, up);''', F1, ['VA', 'Shade', 'Power', 'L', 'Mn', 'Mx', 'Depth', 'Side', 'Back', 'Root', 'Tip'], 'Crown interior shade')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -1000, -1220, parameter_name='RootShade', default_value=1.0), '', crown, 'Root')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -1000, -1140, parameter_name='TipLight', default_value=1.0), '', crown, 'Tip')
        link(expr(mat, unreal.MaterialExpressionTwoSidedSign, -1000, -1380), '', crown, 'Side')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -1000, -1300, parameter_name='BackShade', default_value=1.0), '', crown, 'Back')
        link(fvc, 'A', crown, 'VA'); link(local, '', crown, 'L'); link(bounds, 'Min', crown, 'Mn'); link(bounds, 'Max', crown, 'Mx')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -1000, -1460, parameter_name='DepthShade', default_value=1.0), '', crown, 'Depth')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -1000, -1620, parameter_name='CrownShade', default_value=1.0), '', crown, 'Shade')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -1000, -1540, parameter_name='CrownPower', default_value=1.0), '', crown, 'Power')
        shaded = expr(mat, unreal.MaterialExpressionMultiply, -300, -300)
        link(base, base_pin, shaded, 'A'); link(crown, '', shaded, 'B')
        out(shaded, '', MP.MP_BASE_COLOR)
        ao = custom(mat, -400, 380, 'return saturate(lerp(1.0, A, Strength)) * lerp(saturate(CrownAO), 1.0, C);', F1, ['A', 'C', 'Strength', 'CrownAO'], 'Foliage AO')
        link(orm, 'R', ao, 'A'); link(crown, '', ao, 'C')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -700, 420, parameter_name='AOStrength', default_value=1.0), '', ao, 'Strength')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -700, 500, parameter_name='CrownAO', default_value=1.0), '', ao, 'CrownAO')
        out(ao, '', MP.MP_AMBIENT_OCCLUSION)
        frough = custom(mat, -400, 300, 'return clamp(R * S, 0.35, 1.0);', F1, ['R', 'S'], 'Foliage roughness')
        link(orm, 'G', frough, 'R')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -700, 340, parameter_name='RoughnessScale', default_value=1.0), '', frough, 'S')
        out(frough, '', MP.MP_ROUGHNESS)
        out(expr(mat, unreal.MaterialExpressionScalarParameter, -400, 460, parameter_name='Specular', default_value=0.25), '', MP.MP_SPECULAR)
    else:
        out(orm, 'R', MP.MP_AMBIENT_OCCLUSION)
        out(orm, 'G', MP.MP_ROUGHNESS)
        if membrane:
            # wing skin: ORM's blue channel says how much light passes through (0 on the body, less in the vessels), so a
            # wing against the sun glows and shows its veins. Nothing on such a creature is metal.
            through = custom(mat, -400, 600, 'return C * T * Amount;', F3, ['C', 'T', 'Amount'], 'Light through the wing skin')
            link(base, base_pin, through, 'C'); link(orm, 'B', through, 'T')
            link(expr(mat, unreal.MaterialExpressionScalarParameter, -700, 820, parameter_name='Translucency', default_value=0.9), '', through, 'Amount')
            out(through, '', MP.MP_SUBSURFACE_COLOR)
            mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
            two_sided = True
        else:
            out(orm, 'B', MP.MP_METALLIC)
    if shading == 'hair' or cards:
        # the same normal on both faces of a hair card: the engine flips the normal of a back face, this flips it back
        same = custom(mat, -250, 0, 'return N * S;', F3, ['N', 'S'], 'Same normal on both faces')
        link(normal, '', same, 'N'); link(expr(mat, unreal.MaterialExpressionTwoSidedSign, -400, 120), '', same, 'S')
        normal = same
    if name == 'M_Veg_Foliage' and foliage:
        normal = meadow_normals(mat, normal)
    out(normal, '', MP.MP_NORMAL)
    if masked or foliage:
        mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
        clip = expr(mat, unreal.MaterialExpressionScalarParameter, -700, -420, parameter_name='AlphaClip', default_value=0.33)
        # the clip value is a parameter: remap alpha so the material's fixed 0.5 threshold lands on it
        mask = custom(mat, -400, -420, 'return saturate(A - Clip + 0.5);', F1, ['A', 'Clip'], 'Alpha clip')
        link(bc, 'A', mask, 'A'); link(clip, '', mask, 'Clip')
        out(mask, '', MP.MP_OPACITY_MASK)
        mat.set_editor_property('opacity_mask_clip_value', 0.5)
        mat.set_editor_property('dither_opacity_mask', bool(skeletal))  # not on foliage: the dither pattern survives TSR and the crown turns to stipple (tried 12 Nov 2026)
    if foliage:
        sss = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, 600, parameter_name='SSS', texture=defaults['SSS'], sampler_type=ST.SAMPLERTYPE_COLOR)
        amount = expr(mat, unreal.MaterialExpressionScalarParameter, -700, 820, parameter_name='Translucency', default_value=0.4)
        sub = custom(mat, -400, 600, 'return S * T * Amount * C;', F3, ['S', 'T', 'Amount', 'C'], 'Subsurface colour')
        link(sss, 'RGB', sub, 'S'); link(tint_param, '', sub, 'T'); link(amount, '', sub, 'Amount'); link(crown, '', sub, 'C')
        out(sub, '', MP.MP_SUBSURFACE_COLOR)
        mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_TWO_SIDED_FOLIAGE)
        mat.set_editor_property('two_sided', True)
    elif shading == 'skin':
        sss = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, 600, parameter_name='SSS', texture=defaults['SSS'], sampler_type=ST.SAMPLERTYPE_COLOR)
        if profile is not None:
            # subsurface profile: Opacity is the scatter strength; the map is scatter colour x thickness
            scatter = custom(mat, -400, 600, 'return saturate(dot(S, float3(0.4, 0.35, 0.25)) * Amount);', F1, ['S', 'Amount'], 'Scatter strength')
            link(sss, 'RGB', scatter, 'S')
            link(expr(mat, unreal.MaterialExpressionScalarParameter, -700, 820, parameter_name='ScatterAmount', default_value=0.9), '', scatter, 'Amount')
            out(scatter, '', MP.MP_OPACITY)
            mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_SUBSURFACE_PROFILE)
            mat.set_editor_property('subsurface_profile', profile)
        else:
            out(sss, 'RGB', MP.MP_SUBSURFACE_COLOR)
            out(expr(mat, unreal.MaterialExpressionConstant, -400, 700, r=0.6), '', MP.MP_OPACITY)
            mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_SUBSURFACE)
    if two_sided:
        mat.set_editor_property('two_sided', True)
    if wind is not None:
        # Vertex colour "Wind": R trunk sway (0 ground .. 1 top), G branch phase, B leaf flutter, A branch bend. The node
        # (shared wind direction, gusts and walk-through bend of MPC_Dink_World) lives in Scripts/world_life_wind.py.
        world_life_wind.wire_wind(unreal, mat, expr, custom, link, out, wind, world_life_wind.ensure_world_mpc(unreal, save), push=foliage)
    if skirt:
        skirt_motion(mat)
    EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
    if skeletal:
        EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH, True)
    if morph:
        # without this flag the game draws a mesh whose shape key is active in black or in the default grey material
        EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_MORPH_TARGETS, True)
    EDIT.recompile_material(mat)
    save(mat)
    return mat



# ------------------------------------------------------------------ secondary motion (15 Nov 2026, hair-cloth-physics)
# UDinkSecondaryMotionSubsystem (DinkCore, DinkSecondaryMotion.h) runs a damped spring per hair and skirt and writes its
# state into the body's custom primitive data, in component space (mesh units); these offsets turn it into motion.
# The characters have no hair or skirt bones and no clothing data (89 mannequin bones each), so this is the motion.
# Off at material quality Low (quality switch) and whenever the subsystem writes zeros (dink.Hair.Physics 0 etc.).

def cpd_vector(mat, x, y, index, name):
    node = expr(mat, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name, default_value=unreal.LinearColor(0, 0, 0, 0))
    node.set_editor_property('use_custom_primitive_data', True)
    node.set_editor_property('primitive_data_index', index)
    return node


def motion_space(mat, x, y):
    """(skinned position in component space, mesh units, and a node turning a component-space offset into the world
    offset the WPO pin wants). Object Position would be the bounds centre, not the component origin: the position is
    taken through the primitive's own world-to-local transform."""
    to_local = expr(mat, unreal.MaterialExpressionTransformPosition, x + 150, y,
                    transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD,
                    transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_LOCAL)
    link(expr(mat, unreal.MaterialExpressionWorldPosition, x - 250, y), '', to_local, '')   # the engine names this pin 'Input' but shortens it to none: '' is the first input
    to_world = expr(mat, unreal.MaterialExpressionTransform, x + 900, y,
                    transform_source_type=unreal.MaterialVectorCoordTransformSource.TRANSFORMSOURCE_LOCAL,
                    transform_type=unreal.MaterialVectorCoordTransform.TRANSFORM_WORLD)
    return to_local, to_world


def motion_out(mat, offset_node, to_world, x, y):
    """offset (component space) -> world -> WPO, with nothing at material quality Low."""
    link(offset_node, '', to_world, '')
    result = to_world
    try:
        switch = expr(mat, unreal.MaterialExpressionQualitySwitch, x, y)
        link(to_world, '', switch, 'Default')
        link(expr(mat, unreal.MaterialExpressionConstant3Vector, x - 200, y + 100, constant=unreal.LinearColor(0, 0, 0, 0)), '', switch, 'Low')
        result = switch
    except Exception as error:
        warn(f'{mat.get_name()}: no quality switch on the motion offset ({error}); it also runs at Low')
    out(result, '', MP.MP_WORLD_POSITION_OFFSET)


HAIR_MOTION_HLSL = '''
float u = UV.x, v = UV.y;
float w = 0.0;
if (u >= 0.5 && v <= 0.7505)
{
    // two rows of 16 tiles, each 0.375 tall, root at the top; a vertex exactly on the row seam is either the tip of an
    // upper card or the root of a lower one: give it a little, so that neither a root lifts nor a tip sticks
    float edge = step(abs(v - 0.375), 0.0008);
    float row = step(0.375, v);
    float t = lerp(saturate((v - row * 0.375) / 0.375), Seam, edge);
    float tile = row * 16.0 + clamp(floor((u - 0.5) * 32.0), 0.0, 15.0);
    // default tile kinds (hair_groom.py NT): 0-8 dense, 9-18 mid, 19-25 thin, 26-29 wisp, 30-31 fly
    float kind = tile < 8.5 ? 0.3 : (tile < 18.5 ? 0.55 : (tile < 25.5 ? 0.8 : 1.0));
    w = kind * pow(t, 1.5);
}
// hair held in a bun or a tie does not move where it is held: fade to nothing within PinRadius of PinCentre (bind pose)
w *= PinRadius > 0.0 ? smoothstep(PinRadius, PinRadius + 4.0, distance(Pre, PinCentre)) : 1.0;
float3 r = Rel - Head.xyz;
float3 off = (Tip.xyz + cross(float3(0.0, 0.0, 1.0), float3(r.xy, 0.0)) * Tip.w) * (w * saturate(Head.w) * Amount);
// never into the head (a sphere about its centre): the inward part of the offset is dropped
float3 n = r / max(length(r), 0.001);
off -= n * min(dot(off, n), 0.0);
float len = length(off);
return off * min(1.0, MaxCm / max(len, 0.0001));'''


def hair_motion(mat):
    """Lock cards lag, swing and settle (CPD 0-7). The atlas tells cap, cards and brows apart and how far along a card a
    vertex lies (Characters/Tools/hairlib.py tile_rect: engine v runs down the atlas): the opaque cap shell, the brow and
    lash band and the wide tiles (Dink's under-layer, the Mother's bun core) never move; on the 32 narrow lock tiles the
    offset grows to the tip, and wisps and flyaways (tiles 26-31) move most."""
    rel, to_world = motion_space(mat, -1700, 1300)
    uv = expr(mat, unreal.MaterialExpressionTextureCoordinate, -1500, 1450, coordinate_index=0)
    tip = cpd_vector(mat, -1500, 1530, 0, 'HairTip')
    head = cpd_vector(mat, -1500, 1610, 4, 'HairHead')
    move = custom(mat, -1000, 1300, HAIR_MOTION_HLSL, F3, ['Rel', 'UV', 'Tip', 'Head', 'Seam', 'Amount', 'MaxCm', 'Pre', 'PinCentre', 'PinRadius'], 'Hair motion (component space)')
    link(expr(mat, unreal.MaterialExpressionPreSkinnedPosition, -1500, 1930), '', move, 'Pre')
    link(expr(mat, unreal.MaterialExpressionVectorParameter, -1500, 2010, parameter_name='HairPinCentre', default_value=unreal.LinearColor(0, 0, 0, 0)), '', move, 'PinCentre')
    link(expr(mat, unreal.MaterialExpressionScalarParameter, -1500, 2090, parameter_name='HairPinRadius', default_value=0.0), '', move, 'PinRadius')
    link(rel, '', move, 'Rel'); link(uv, '', move, 'UV')
    link(tip, 'RGBA', move, 'Tip'); link(head, 'RGBA', move, 'Head')
    link(expr(mat, unreal.MaterialExpressionScalarParameter, -1500, 1690, parameter_name='HairMotionSeam', default_value=0.2), '', move, 'Seam')
    link(expr(mat, unreal.MaterialExpressionScalarParameter, -1500, 1770, parameter_name='HairMotion', default_value=1.0), '', move, 'Amount')
    link(expr(mat, unreal.MaterialExpressionScalarParameter, -1500, 1850, parameter_name='HairMotionMaxCm', default_value=2.0), '', move, 'MaxCm')
    motion_out(mat, move, to_world, -300, 1300)


SKIRT_MOTION_HLSL = '''
// custom primitive data 8-35 (DinkSecondaryMotion.h) read as seven aligned float4s: rotation, translation, hip, knee
// and ankle of each leg, sway
float4 q = V0;
float3 T = V1.xyz, HL = float3(V1.w, V2.x, V2.y), KL = float3(V2.z, V2.w, V3.x), AL = V3.yzw;
float3 HR = V4.xyz, KR = float3(V4.w, V5.x, V5.y), AR = float3(V5.z, V5.w, V6.x), Sway = V6.yzw;
if (dot(q, q) < 0.5 || Amount <= 0.0) return float3(0.0, 0.0, 0.0);
float4 qi = float4(-q.xyz, q.w);
#define DINK_ROT(qq, p) ((p) + 2.0 * cross((qq).xyz, cross((qq).xyz, (p)) + (qq).w * (p)))
// legs in the bind frame of the pelvis
float3 hl = DINK_ROT(qi, HL.xyz - T.xyz), kl = DINK_ROT(qi, KL.xyz - T.xyz), al = DINK_ROT(qi, AL.xyz - T.xyz);
float3 hr = DINK_ROT(qi, HR.xyz - T.xyz), kr = DINK_ROT(qi, KR.xyz - T.xyz), ar = DINK_ROT(qi, AR.xyz - T.xyz);
float3 P = Pre;
float hipZ = 0.5 * (hl.z + hr.z), kneeZ = 0.5 * (kl.z + kr.z), ankZ = 0.5 * (al.z + ar.z);
float w = smoothstep(hipZ + Top, lerp(hipZ, kneeZ, Full), P.z);
if (w <= 0.0) return float3(0.0, 0.0, 0.0);
float2 A = 0.5 * (hl.xy + hr.xy);
float2 d = P.xy - A;
float rho = length(d);
float2 u = d / max(rho, 0.001);
float need = 0.0;
for (int i = 0; i < 2; i++)
{
    float3 h = i == 0 ? hl : hr;
    float3 k = i == 0 ? kl : kr;
    float3 a = i == 0 ? al : ar;
    // nine points down the leg, hip to knee to ankle. Below a point the fabric hangs from it (a curtain); above it,
    // it runs straight up to the waist (a tent line), so a heel kicked back lifts the whole back panel, not a fold
    for (int j = 0; j <= 8; j++)
    {
        float f = j / 4.0;
        float3 Ls = f <= 1.0 ? lerp(h, k, f) : lerp(k, a, f - 1.0);
        float rl = (f <= 1.0 ? RKnee : lerp(RKnee, RAnkle, f - 1.0)) + Clear;
        float hang = P.z <= Ls.z ? 1.0 : saturate((hipZ - P.z) / max(hipZ - Ls.z, 1.0));
        float2 g = Ls.xy - A;
        float along = dot(g, u);
        float across = abs(g.x * u.y - g.y * u.x);
        float s = saturate(across / (rl * Spread));
        // a soft tent wider than the leg (zero slope at its edge): the fabric drapes over a knee, it does not dent round it
        float cover = rl * (1.0 - s * s) * (1.0 - s * s);
        need = max(need, (along + cover) * hang);
    }
}
// smooth maximum of the bell radius and what the legs need (2 cm knee)
float rho2 = 0.5 * (rho + need + sqrt((rho - need) * (rho - need) + 4.0));
float push = max(rho2 - rho, 0.0);
// cloth pushed outward rises by the length the push takes up (a pendulum from the hips)
float3 Pb = float3(A + u * rho2, P.z + push * push / (2.0 * max(hipZ - P.z, 10.0)));
float3 S = DINK_ROT(qi, Rel - T.xyz);
float3 B = lerp(S, Pb, w);
float hem = saturate((hipZ - P.z) / max(hipZ - ankZ, 10.0));
float3 target = DINK_ROT(q, B) + T.xyz + Sway.xyz * (hem * hem * w);
#undef DINK_ROT
return (target - Rel) * Amount;'''


def skirt_motion(mat):
    """A floor-length skirt as a bell hung from the pelvis (CPD 8-35). Below the hips the skinned skirt is replaced by
    its bind shape carried rigidly by the pelvis, pushed out wherever a leg would come through it (each leg a capsule
    hip-knee-ankle, with a wider soft tent so the fabric drapes over a knee instead of denting round it), lifted by the
    length that push takes up, and swung behind the hips by the spring. The skinned skirt followed whichever thigh or
    calf it was weighted to, so the hem stretched between the forward and the trailing leg (AnimationPass NOTES 8)."""
    rel, to_world = motion_space(mat, -1700, 1300)
    pre = expr(mat, unreal.MaterialExpressionPreSkinnedPosition, -1500, 1450)
    ins = [('V%d' % i, 8 + 4 * i) for i in range(7)]   # a vector parameter reads 4 floats from an index <= 32
    move = custom(mat, -1000, 1300, SKIRT_MOTION_HLSL, F3,
                  ['Rel', 'Pre', 'V0', 'V1', 'V2', 'V3', 'V4', 'V5', 'V6', 'RKnee', 'RAnkle', 'Clear', 'Spread', 'Top', 'Full', 'Amount'],
                  'Skirt bell (component space)')
    link(rel, '', move, 'Rel'); link(pre, '', move, 'Pre')
    for i, (pin, index) in enumerate(ins):
        link(cpd_vector(mat, -1500, 1530 + 80 * i, index, 'Skirt' + pin), 'RGBA', move, pin)
    for i, (pin, pname, value) in enumerate([('RKnee', 'SkirtKneeRadius', 7.0), ('RAnkle', 'SkirtAnkleRadius', 6.0), ('Clear', 'SkirtClearance', 1.5),
                                             ('Spread', 'SkirtSpread', 2.5), ('Top', 'SkirtTopCm', 2.0), ('Full', 'SkirtFull', 0.55), ('Amount', 'SkirtMotion', 1.0)]):
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -1500, 2300 + 80 * i, parameter_name=pname, default_value=value), '', move, pin)
    motion_out(mat, move, to_world, -300, 1300)


HAIR_MODEL = os.environ.get('DINK_HAIR_MODEL', 'hair')   # 'lit' builds the previous default-lit anisotropic card material (comparison)
# Per-character trim of the hair material instance: 'tint' multiplies the atlas colour, 'scalars' are instance values
# of the parameters hair_material() declares.
# Calibrated in the running game on 14 Nov 2026 (Docs/Verification/CharacterHair_14Nov2026): with the first values
# (root 0.55, depth 0.6) the hero's hair was near black outdoors and Milder's crop was full of dark dashes; the
# Mother's fair hair blew out to straw-white in window light, and any root-to-tip shading drew every painted strand of
# her pulled-back hair as a separate shingle, so she has none.
HAIR_LOOK = {
    # 28 Dec 2026: at Scatter 0.8 his hair took the tone of his skin indoors and from the play camera (he looked bald); seven settings
    # compared live in 66, 257 and 314, near and far: less scatter, a wider and weaker highlight, warmer
    # and darker (from behind, in white light, the paler setting was still grey)
    'Dink': {'tint': (1.7, 0.88, 0.52), 'scalars': {'Scatter': 0.27, 'BrowScatter': 0.3, 'Specular': 0.08, 'Backlit': 0.3, 'RoughnessScale': 1.4, 'BrowGain': 1.6}},
    # the Mother's full golden bob (hair_styles.py 'Mother', pictures 351-359); until 17 Nov 2026 a bun over a painted cap with tint .72/.67/.6.
    # HairPinRadius 0: she has no bun any more, nothing is pinned (the material skips the pin at a radius <= 0; stream motion, Master log 19 Nov 2026)
    'Mother': {'tint': (1.06, 0.84, 0.76), 'vectors': {'HairPinCentre': (0.0, 0.0, 0.0)}, 'scalars': {'BrowScatter': 0.6, 'HairPinRadius': 0.0, 'RootShade': 1.0, 'TipLight': 0.6, 'Scatter': 0.45, 'StrandVariation': 0.12, 'DepthShade': 0.88, 'Specular': 0.12, 'RoughnessScale': 1.3, 'CapShade': 1.0, 'CardShadow': 0.3}},
    'Milder': {'tint': (0.85, 0.8, 0.75), 'scalars': {'BrowScatter': 0.3, 'RootShade': 0.95, 'DepthShade': 0.9, 'Scatter': 0.45, 'Specular': 0.3, 'StrandVariation': 0.12, 'BrowGain': 1.5}},
    # 28 Dec 2026: six settings compared live on three heads (screens 122 and 4). The old tint had next to no blue and fair hair went
    # hay green in the shade; the cards' shadows on one another and the depth shade drew dark dashes over the whole head
    # the maidens' long yellow hair (hair_styles.py 'Maiden'); the twins set their own Tint (npc_variants.py MAIDEN_HAIR)
    'Maiden': {'tint': (1.3, 1.03, 1.0), 'scalars': {'BrowScatter': 0.7, 'RootShade': 0.95, 'TipLight': 1.0, 'Scatter': 0.7, 'Backlit': 0.35, 'StrandVariation': 0.08, 'DepthShade': 0.95, 'Specular': 0.1, 'RoughnessScale': 1.3, 'CapShade': 1.0, 'CardShadow': 0.0}},
    # the girl is the maiden made a child (girl_build.py): the same atlas, the same look
    'Girl': {'tint': (1.3, 1.03, 1.0), 'scalars': {'BrowScatter': 0.7, 'RootShade': 0.95, 'TipLight': 1.0, 'Scatter': 0.7, 'Backlit': 0.35, 'StrandVariation': 0.08, 'DepthShade': 0.95, 'Specular': 0.1, 'RoughnessScale': 1.3, 'CapShade': 1.0, 'CardShadow': 0.0}},
    # Seth's own atlas (hair_styles.py 'Seth'): the dark brown crest of his 1997 pictures
    'Seth': {'tint': (2.3, 1.55, 1.05), 'scalars': {'BrowScatter': 0.3, 'Scatter': 0.5, 'BrowGain': 1.4, 'RootShade': 0.9, 'DepthShade': 0.7, 'Specular': 0.2, 'RoughnessScale': 1.3}},      # a neutral tint read as grey hair under the dim sky of SCR_086
    # the countryman's dark hair going grey (hair_styles.py 'Peasant'); the tint follows Seth's dark atlas and has NOT been calibrated in the running game yet
    'Peasant': {'tint': (1.9, 1.5, 1.2), 'scalars': {'BrowScatter': 0.3, 'Scatter': 0.5, 'BrowGain': 1.4, 'RootShade': 0.9, 'DepthShade': 0.7, 'Specular': 0.2, 'RoughnessScale': 1.3}},
    # the old man's grey-white hair and beard (hair_styles.py 'OldMan'): a near-neutral tint on a light atlas, NOT calibrated in the running game yet
    'OldMan': {'tint': (1.5, 1.48, 1.42), 'scalars': {'BrowScatter': 0.5, 'RootShade': 1.0, 'TipLight': 1.0, 'Scatter': 0.6, 'StrandVariation': 0.12, 'DepthShade': 0.8, 'Specular': 0.25, 'RoughnessScale': 1.3, 'CapShade': 1.0, 'CardShadow': 1.0}},
    # King Daniel: grey-black hair and beard under the crown (picture 421-31)
    'King': {'tint': (1.5, 1.48, 1.42), 'scalars': {'BrowScatter': 0.5, 'RootShade': 1.0, 'TipLight': 1.0, 'Scatter': 0.6, 'StrandVariation': 0.12, 'DepthShade': 0.8, 'Specular': 0.25, 'RoughnessScale': 1.3, 'CapShade': 1.0, 'CardShadow': 1.0}},
    # the gnome's grey-white hair and beard (hair_styles.py 'Gnome'): the old man's values
    'Gnome': {'tint': (1.5, 1.48, 1.42), 'scalars': {'BrowScatter': 0.5, 'BrowGain': 1.5, 'RootShade': 1.0, 'TipLight': 1.0, 'Scatter': 0.6, 'StrandVariation': 0.12, 'DepthShade': 0.8, 'Specular': 0.25, 'RoughnessScale': 1.3, 'CapShade': 1.0, 'CardShadow': 1.0}},
    # the merchants' brown hair (hair_styles.py 'Merchant'; the colour twins copy it): between the hero's and Seth's tint
    'Merchant': {'tint': (2.2, 1.4, 0.92), 'scalars': {'Scatter': 0.4, 'BrowScatter': 0.35, 'BrowGain': 2.0, 'RootShade': 0.9, 'DepthShade': 0.7, 'Specular': 0.2, 'RoughnessScale': 1.3}},
}


# Characters whose outfit carries a floor-length skirt (skirt_motion, bound from the pelvis).
SKIRTS = {'Mother'}


# Skin tint per character (multiplies the base colour). The Mother's fair skin was chalk in the window light of her house.
SKIN_LOOK = {'Mother': (0.72, 0.66, 0.63), 'Seth': (0.84, 0.82, 0.79), 'Peasant': (0.84, 0.80, 0.76)}    # Seth: the pale grey-beige of his 1997 face (his own sallow skin set, taken down a little)


def hair_material(folder, name, defaults, morph=False):
    """Hair cards with the engine's Hair shading model (two highlight lobes and light through the hair), masked,
    two-sided, dithered. Inputs of that model, as the engine names its pins: Base Color, Scatter (the metallic pin),
    Specular, Roughness, Tangent (the normal pin: the strand direction in tangent space) and Backlit (the first custom
    data pin, reached through UDinkCharacterArtLibrary because Python's enum hides it).
    The atlas maps (Characters/Tools/hairlib.py compose_atlas) drive it: BC rgb + alpha; FLOW rg the strand direction
    in the atlas plane, b 0 on the opaque cap and 1 on the cards; MSK r nearness within the lock, g a number per
    strand, b root (0) to tip (1); ORM r occlusion, g roughness."""
    mat = new_material(folder, name)
    bc = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1100, -300, parameter_name='BC', texture=defaults['BC'], sampler_type=ST.SAMPLERTYPE_COLOR)
    orm = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1100, 300, parameter_name='ORM', texture=defaults['ORM'], sampler_type=ST.SAMPLERTYPE_MASKS)
    flow = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1100, 600, parameter_name='FLOW', texture=defaults['FLOW'], sampler_type=ST.SAMPLERTYPE_LINEAR_COLOR)
    msk = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1100, 900, parameter_name='MSK', texture=defaults['MSK'], sampler_type=ST.SAMPLERTYPE_LINEAR_COLOR)
    # the normal map is not read by the Hair model (its normal pin is the tangent); the parameter stays so that the
    # instance can carry the texture of the manifest
    expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1100, 0, parameter_name='N', texture=defaults['N'], sampler_type=ST.SAMPLERTYPE_NORMAL)
    tint = expr(mat, unreal.MaterialExpressionVectorParameter, -1100, -700, parameter_name='Tint', default_value=unreal.LinearColor(1, 1, 1, 1))
    row = [0]
    def param(pname, value):
        row[0] += 80
        return expr(mat, unreal.MaterialExpressionScalarParameter, -1500, -900 + row[0], parameter_name=pname, default_value=value)
    colour = custom(mat, -600, -500, '''
// off the strands the mask is empty: take middle values there so that the texels the alpha edge blends in stay neutral
float on = step(0.004, M.r + M.g + M.b);
float t = lerp(0.5, saturate(M.b), on);
float strand = lerp(0.5, M.g, on);
float depth = lerp(0.7, saturate(M.r), on);
float3 c = C * T;
c *= lerp(RootShade, 1.0, smoothstep(0.0, 0.5, t));              // darker at the root, where hair lies on hair
c *= lerp(1.0, TipLight, smoothstep(0.45, 1.0, t));              // lighter, sun-bleached tips
c *= 1.0 + Variation * (strand * 2.0 - 1.0);                     // strand to strand
c *= lerp(DepthShade, 1.0, depth);                               // strands deep in the lock are in its shade
c *= lerp(CapShade, 1.0, saturate(Card));                        // the opaque cap under the cards is the hair's dark depth
return c;''', F3, ['C', 'T', 'M', 'RootShade', 'TipLight', 'Variation', 'DepthShade', 'CapShade', 'Card'], 'Hair colour: root to tip, strand to strand, depth')
    link(bc, 'RGB', colour, 'C'); link(tint, '', colour, 'T'); link(msk, 'RGB', colour, 'M')
    # CapShade: under a crop the cap was lit paler than the cards standing on it and showed between them as scalp
    # (Milder, 14 Nov 2026); where the cap IS the visible hair (the Mother's drawn-back hair) the instance sets 1
    link(param('CapShade', 0.6), '', colour, 'CapShade'); link(flow, 'B', colour, 'Card')
    link(param('RootShade', 0.85), '', colour, 'RootShade'); link(param('TipLight', 1.1), '', colour, 'TipLight')
    link(param('StrandVariation', 0.18), '', colour, 'Variation'); link(param('DepthShade', 0.8), '', colour, 'DepthShade')
    # ...and no light through them: the scatter and back-light lobes lit the inner end of a brow orange in the sun
    band = custom(mat, -900, 150, 'return 1.0 - step(0.75, UV.y);', F1, ['UV'], 'Scalp hair (1) or brow and lash band (0)')
    link(expr(mat, unreal.MaterialExpressionTextureCoordinate, -1100, 150, coordinate_index=0), '', band, 'UV')
    # Without scatter and back-light a brow of the hair's own colour reads darker than the hair above it: BrowGain lifts
    # the band's base colour per character (the hero's brows were near black under mid-brown hair, 14 Nov 2026)
    brow_colour = custom(mat, -450, -500, 'return C * lerp(Gain, 1.0, B);', F3, ['C', 'Gain', 'B'], 'Brow and lash colour gain')
    link(colour, '', brow_colour, 'C'); link(param('BrowGain', 1.0), '', brow_colour, 'Gain'); link(band, '', brow_colour, 'B')
    out(brow_colour, '', MP.MP_BASE_COLOR)
    # BrowScatter: how much of the scatter the band keeps. At 0.15 a brow has next to no diffuse light of its own and is near
    # black whatever its colour: right for dark brows, a black drawn arc on a grey, fair or light brown head (the gnome and
    # the merchant in the game, 23 Nov 2026). A light-haired figure sets it higher in HAIR_LOOK.
    scat = custom(mat, -600, 150, 'return S * lerp(saturate(Brow), 1.0, B);', F1, ['S', 'Brow', 'B'], 'Hair scatter, damped on brows and lashes')
    link(param('Scatter', 0.7), '', scat, 'S'); link(param('BrowScatter', 0.15), '', scat, 'Brow'); link(band, '', scat, 'B')
    out(scat, '', MP.MP_METALLIC)
    # brows and lashes (the band, see 'Hair coverage') lie on the face in full sun: with the scalp hair's highlight a brow
    # flashed copper at its inner end
    spec = custom(mat, -600, 220, 'return S * lerp(1.0, saturate(BandSpec), step(0.75, UV.y));', F1, ['S', 'BandSpec', 'UV'], 'Hair specular, damped on brows and lashes')
    uv_s = expr(mat, unreal.MaterialExpressionTextureCoordinate, -1100, 220, coordinate_index=0)
    link(param('Specular', 0.5), '', spec, 'S'); link(param('BrowSpecular', 0.15), '', spec, 'BandSpec'); link(uv_s, '', spec, 'UV')
    out(spec, '', MP.MP_SPECULAR)
    rough = custom(mat, -600, 300, 'return clamp(R * S, 0.3, 1.0);', F1, ['R', 'S'], 'Hair roughness')
    link(orm, 'G', rough, 'R'); link(param('RoughnessScale', 1.0), '', rough, 'S')
    out(rough, '', MP.MP_ROUGHNESS)
    ao = custom(mat, -600, 420, 'return lerp(1.0, A, saturate(S));', F1, ['A', 'S'], 'Hair occlusion')
    link(orm, 'R', ao, 'A'); link(param('AOStrength', 1.0), '', ao, 'S')
    out(ao, '', MP.MP_AMBIENT_OCCLUSION)
    # strand direction: FLOW.rg is in the atlas plane with v up (a Blender image); the engine's tangent space has
    # its second axis down the texture, so the second component changes sign (FlowFlip -1 restores the old reading)
    along = custom(mat, -600, 600, 'float2 d = F.rg * 2.0 - 1.0; d.y *= -Flip; return normalize(float3(d, 0.0) + float3(0.0, 1e-4, 0.0));', F3, ['F', 'Flip'], 'Strand direction')
    link(flow, 'RGB', along, 'F'); link(param('FlowFlip', 1.0), '', along, 'Flip')
    out(along, '', MP.MP_NORMAL)
    back = custom(mat, -600, 760, 'return saturate(B * Amount) * Band;', F1, ['B', 'Amount', 'Band'], 'Light through the hair')
    link(flow, 'B', back, 'B'); link(param('Backlit', 1.0), '', back, 'Amount'); link(band, '', back, 'Band')
    mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_HAIR)
    if not unreal.DinkCharacterArtLibrary.connect_material_custom_data(mat, back, '', 0):
        raise RuntimeError(f'{name}: cannot connect the Backlit pin of the Hair shading model')
    # coverage: the strand alpha itself, thinned towards the tips; dithered, so the anti-aliasing resolves it to soft hair
    mask = custom(mat, -600, -150, '''
float on = step(0.004, M.r + M.g + M.b);
float t = lerp(0.5, saturate(M.b), on);
// Coverage below Cut is no hair at all. A card of sparse strands averages to a few per cent of coverage in the
// smaller mips, and the dithered mask drew that haze as a ghost sheet over the head and a stipple halo round it.
float c = A * Gain * lerp(1.0, TipFade, smoothstep(0.7, 1.0, t)) + Bias;
// the bottom quarter of the atlas is the brow and lash band: single fine hairs seen from close, which the cut removed
// (lashes only at the inner corner of the eye, brows thinned to a line)
float cut = lerp(Cut, Cut * 0.2, step(0.75, UV.y));
return saturate((c - cut) / max(1.0 - cut, 0.01));''', F1, ['A', 'M', 'Gain', 'TipFade', 'Bias', 'Cut', 'UV'], 'Hair coverage')
    uv0 = expr(mat, unreal.MaterialExpressionTextureCoordinate, -1100, -150, coordinate_index=0)
    link(bc, 'A', mask, 'A'); link(msk, 'RGB', mask, 'M'); link(param('AlphaCut', 0.3), '', mask, 'Cut'); link(uv0, '', mask, 'UV')
    link(param('AlphaGain', 1.5), '', mask, 'Gain'); link(param('TipFade', 0.7), '', mask, 'TipFade'); link(param('AlphaBias', 0.0), '', mask, 'Bias')
    # Shadows: only the opaque cap casts one (FLOW.b is 0 on the cap, 1 on the cards). A card lifted a few millimetres
    # off the head shadowed its own visible side and the cap under it, and a short crop in full sun was dark dashes on
    # a pale cap (Milder, 14 Nov 2026). CardShadow 1 lets the cards cast again.
    shadow_mask = custom(mat, -350, -150, 'return A * lerp(1.0 - saturate(B), 1.0, saturate(K));', F1, ['A', 'B', 'K'], 'Hair coverage in the shadow pass')
    link(mask, '', shadow_mask, 'A'); link(flow, 'B', shadow_mask, 'B'); link(param('CardShadow', 0.0), '', shadow_mask, 'K')
    in_pass = expr(mat, unreal.MaterialExpressionShadowReplace, -150, -150)
    link(mask, '', in_pass, 'Default'); link(shadow_mask, '', in_pass, 'Shadow')
    out(in_pass, '', MP.MP_OPACITY_MASK)
    mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
    mat.set_editor_property('opacity_mask_clip_value', 0.5)
    mat.set_editor_property('dither_opacity_mask', True)
    mat.set_editor_property('two_sided', True)
    hair_motion(mat)
    EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH, True)
    if morph:
        EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_MORPH_TARGETS, True)
    EDIT.recompile_material(mat)
    save(mat)
    return mat


def import_static(fbx_lods, folder, name, import_normals, lods_in_file=False):
    target = folder + '/' + name
    key = '|'.join(stamp_of(f) for f in fbx_lods)
    existing = LIB.load_asset(target) if LIB.does_asset_exist(target) else None
    if existing is not None and (FROZEN or (LIB.get_metadata_tag(existing, 'DinkSource') == key and not FORCE)):
        return existing, False
    options = unreal.FbxImportUI()
    for k, v in {'automated_import_should_detect_type': False, 'mesh_type_to_import': unreal.FBXImportType.FBXIT_STATIC_MESH,
                 'import_mesh': True, 'import_materials': False, 'import_textures': False, 'import_animations': False}.items():
        options.set_editor_property(k, v)
    opts = options.static_mesh_import_data
    settings = {'combine_meshes': not lods_in_file, 'import_mesh_lods': lods_in_file, 'remove_degenerates': True,
                'auto_generate_collision': False, 'generate_lightmap_u_vs': False, 'convert_scene': True,
                'convert_scene_unit': True, 'import_uniform_scale': 1.0,
                'vertex_color_import_option': unreal.VertexColorImportOption.REPLACE,
                'normal_import_method': unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS if import_normals
                else unreal.FBXNormalImportMethod.FBXNIM_COMPUTE_NORMALS}
    for k, v in settings.items():
        opts.set_editor_property(k, v)
    if existing is not None:
        # A re-import of an existing mesh reads the asset's stored import data, not this task's options, and came
        # in at 1/100 scale. Family art and the scatter refer to meshes by path, so replace the asset instead.
        LIB.delete_asset(target)
        existing = None
    task = unreal.AssetImportTask()
    task.filename = str(Path(fbx_lods[0]).resolve())
    task.destination_path = folder
    task.destination_name = name
    task.automated = True
    task.replace_existing = True
    task.save = False
    task.options = options
    task.factory = unreal.FbxFactory()
    TOOLS.import_asset_tasks([task])
    mesh = LIB.load_asset(target)
    if mesh is None:
        raise RuntimeError('Mesh import failed: ' + str(fbx_lods[0]))
    for index, f in enumerate(fbx_lods[1:], 1):
        if MESHES.import_lod(mesh, index, str(Path(f).resolve())) != index:
            raise RuntimeError(f'{name}: LOD{index} import failed')
    for index in range(MESHES.get_lod_count(mesh)):
        build = MESHES.get_lod_build_settings(mesh, index)
        build.set_editor_property('recompute_normals', not import_normals)
        build.set_editor_property('recompute_tangents', True)
        build.set_editor_property('remove_degenerates', True)
        MESHES.set_lod_build_settings(mesh, index, build)
    LIB.set_metadata_tag(mesh, 'DinkSource', key)
    return mesh, True


def import_scatter(fbx, folder, name):
    """The scatter FBX holds two plain objects, <name>_LOD0 and <name>_LOD1 (no LOD group): import them as two
    temporary meshes, keep LOD0 under the asset's name and attach LOD1's geometry as its second LOD."""
    target = folder + '/' + name
    key = stamp_of(fbx) + ':vc2'  # vertex colours; 2 = LOD sections mapped by slot name
    existing = LIB.load_asset(target) if LIB.does_asset_exist(target) else None
    if existing is not None and LIB.get_metadata_tag(existing, 'DinkSource') == key:
        return existing, False
    temp = folder + '/_Import'
    options = unreal.FbxImportUI()
    for k, v in {'automated_import_should_detect_type': False, 'mesh_type_to_import': unreal.FBXImportType.FBXIT_STATIC_MESH,
                 'import_mesh': True, 'import_materials': False, 'import_textures': False, 'import_animations': False}.items():
        options.set_editor_property(k, v)
    opts = options.static_mesh_import_data
    for k, v in {'combine_meshes': False, 'import_mesh_lods': False, 'remove_degenerates': True, 'auto_generate_collision': False,
                 'generate_lightmap_u_vs': False, 'convert_scene': True, 'convert_scene_unit': True, 'import_uniform_scale': 1.0,
                 # the grime weights of the wall kits live in the vertex colours: without REPLACE every vertex is white
                 # (all weights 1: plaster fully broken, damp and sooted; found 12 Nov 2026)
                 'vertex_color_import_option': unreal.VertexColorImportOption.REPLACE,
                 'normal_import_method': unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS}.items():
        opts.set_editor_property(k, v)
    task = unreal.AssetImportTask()
    task.filename = str(Path(fbx).resolve())
    task.destination_path = temp
    task.destination_name = name
    task.automated = True
    task.replace_existing = True
    task.save = False
    task.options = options
    task.factory = unreal.FbxFactory()
    TOOLS.import_asset_tasks([task])
    parts = {}
    for path in task.get_editor_property('imported_object_paths'):
        asset = unreal.load_object(None, str(path)) if '.' in str(path) else LIB.load_asset(str(path))
        if asset is not None:
            label = asset.get_name()
            if 'UCX' in label:
                continue
            parts['LOD1' if label.endswith('LOD1') else 'LOD0'] = asset
    if 'LOD0' not in parts:
        raise RuntimeError(f'{name}: no LOD0 object in {fbx}')
    if existing is not None:
        LIB.delete_asset(target)
    mesh = LIB.duplicate_loaded_asset(parts['LOD0'], target)
    if mesh is None:
        raise RuntimeError(f'{name}: cannot create {target}')
    if 'LOD1' in parts:
        MESHES.set_lod_from_static_mesh(mesh, 1, parts['LOD1'], 0, True)
        # sections follow slot NAMES: the LOD object lists its materials in its own order (see import_town_exteriors.py)
        def slot_names(m):
            return [str(x.get_editor_property('material_slot_name')).split('.')[0] for x in m.get_editor_property('static_materials')]
        main_names, part_names = slot_names(mesh), slot_names(parts['LOD1'])
        for section in range(parts['LOD1'].get_num_sections(0)):
            source = MESHES.get_lod_material_slot(parts['LOD1'], 0, section)
            wanted = part_names[source] if 0 <= source < len(part_names) else None
            if wanted in main_names:
                MESHES.set_lod_material_slot(mesh, main_names.index(wanted), 1, section)
            else:
                warn(f'{name}: LOD1 section {section} uses {wanted}, which LOD0 has no slot for')
    LIB.set_metadata_tag(mesh, 'DinkSource', key)
    LIB.delete_directory(temp)
    return mesh, True


def decal_material(folder, name, texture, roughness=0.12, tint=None, opacity_gain=None, specular=None):
    """A deferred decal that lays the texture's colour on whatever is under it (ground and grass), alpha as opacity.
    tint (linear RGB) multiplies the colour, opacity_gain the alpha (clamped to 1): parameters of the same picture.
    specular: blood takes 0.05, at the engine's 0.5 a pool turned white against a low sun whatever its roughness."""
    mat = new_material(folder, name)
    mat.set_editor_property('material_domain', unreal.MaterialDomain.MD_DEFERRED_DECAL)
    mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_TRANSLUCENT)
    bc = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -500, 0, parameter_name='BC', texture=texture, sampler_type=ST.SAMPLERTYPE_COLOR)
    rough = expr(mat, unreal.MaterialExpressionConstant, -300, 220, r=roughness)
    if tint is None:
        out(bc, 'RGB', MP.MP_BASE_COLOR)
    else:
        tinted = expr(mat, unreal.MaterialExpressionMultiply, -250, 0)
        link(bc, 'RGB', tinted, 'A')
        link(expr(mat, unreal.MaterialExpressionConstant3Vector, -500, 120, constant=unreal.LinearColor(tint[0], tint[1], tint[2], 1.0)), '', tinted, 'B')
        out(tinted, '', MP.MP_BASE_COLOR)
    if opacity_gain is None:
        out(bc, 'A', MP.MP_OPACITY)
    else:
        gained = expr(mat, unreal.MaterialExpressionMultiply, -250, 300, const_b=float(opacity_gain))
        link(bc, 'A', gained, 'A')
        clamped = expr(mat, unreal.MaterialExpressionMin, -120, 300, const_b=1.0)
        link(gained, '', clamped, 'A')
        out(clamped, '', MP.MP_OPACITY)
    out(rough, '', MP.MP_ROUGHNESS)
    if specular is not None:
        out(expr(mat, unreal.MaterialExpressionConstant, -300, 420, r=specular), '', MP.MP_SPECULAR)
    EDIT.recompile_material(mat)
    save(mat)
    return mat


def assign_slots(mesh, materials, name):
    slots = list(mesh.get_editor_property('static_materials'))
    for slot in slots:
        key = str(slot.get_editor_property('material_slot_name')).split('.')[0]
        if key not in materials:
            key = str(slot.get_editor_property('imported_material_slot_name')).split('.')[0]
        if key not in materials:
            raise RuntimeError(f'{name}: unmapped material slot {key}')
        slot.set_editor_property('material_interface', materials[key])
    mesh.set_editor_property('static_materials', slots)


def check_size(mesh, dimensions_m, name):
    size = mesh.get_bounding_box().max - mesh.get_bounding_box().min
    got = [size.x / 100.0, size.y / 100.0, size.z / 100.0]
    worst = max(abs(a - b) for a, b in zip(sorted(got[:2]) + [got[2]], sorted(dimensions_m[:2]) + [dimensions_m[2]]))
    if worst > max(0.02, 0.03 * max(dimensions_m)):
        warn(f'{name}: imported size {[round(v, 3) for v in got]} m differs from the manifest {dimensions_m}')
    return [round(v, 3) for v in got]


# ------------------------------------------------------------------------------------------- vegetation
VEG = PASS / 'Vegetation'
# A thorn refit reuses the bark material and the original bounds. Keep
# the same LOD thresholds after a complete vegetation import.
VINES = {f'SM_Veg_HangingVines_{i:02}' for i in range(1,7)}
TUFTS = {f'SM_Veg_Grass_Meadow_{i:02}' for i in (1,2,3)}
FERNS = {'SM_Veg_Fern_01','SM_Veg_Fern_02'}
WILDFLOWERS = {'SM_Veg_Flowers_01', 'SM_Veg_Flowers_02'}
BEDS = {'SM_Veg_FlowerBed_Row_01'}
HERBS = {'SM_Veg_Weed_Small_01', 'SM_Veg_Weed_Small_02', 'SM_Veg_Weed_Sprig_01'}
FALLEN = {'SM_Veg_FallenLog_01', 'SM_Veg_FallenBranch_Forked_01', 'SM_Veg_TwigCluster_01'}
STUMPS = {'SM_Veg_Stump_01','SM_Veg_Stump_02'}
THORNS = {'SM_Veg_ThornBush_01','SM_Veg_ThornBush_02'}
SHRUBS = {'SM_Veg_Bush_' + kind + '_01' for kind in ('Round_Large', 'Round_Medium', 'Wide', 'Small')}
MEADOW_PATCHES = {f'SM_Veg_GrassPatch_{kind}_{number:02d}'
                  for kind, count in (('Tall', 3), ('Short', 2), ('Dry', 1))
                  for number in range(1, count + 1)}

# The distances in cm (90 degree view, 16:9) where LOD1 and LOD2 start. LOD1 of a dead tree has no branch under 3 cm and
# LOD2 none under 7 cm, but both keep twig cards that hung on them: nearer than this the twigs float in the air.
FAR_LODS = {**{f'SM_Veg_DeadTree_{kind}_01': (4500., 9000.) for kind in ('Dark', 'DarkTall', 'Frosted')},
            'SM_Veg_Willow_01': (4000., 8000.), 'SM_Veg_Willow_Large_01': (4000., 8000.),    # the same: their LOD1 has no branch under 4 cm
            'SM_Veg_Cabbage_01': (1000., 2500.), 'SM_Veg_Mushroom_01': (470., 950.), 'SM_Veg_Mushroom_02': (470., 950.),
            'SM_Veg_ThornBranch_01': (1000., 2000.)}


def far_lods(mesh, name):
    # A358: the auto sizes drew these meshes' coarse levels at 17 m (dead trees), 0.7 m (cabbage) and 0.3 m (mushrooms)
    diameter = (16.0 / 9.0) * mesh.get_bounds().sphere_radius
    sizes = [1.0] + [min(0.99, diameter / cm) for cm in FAR_LODS[name]]
    if MESHES.get_lod_count(mesh) != 3 or not MESHES.set_lod_screen_sizes(mesh, sizes):
        raise RuntimeError('Missing detail level on ' + name)
    report.setdefault('far_lods', {})[name] = [round(x, 4) for x in sizes]


def import_vegetation_mesh(asset, folder, materials):
    fbx = [VEG / lod['fbx'] for lod in sorted(asset['lods'], key=lambda l: l['lod'])]
    mesh, changed = import_static(fbx, folder, asset['name'], import_normals=True)
    assign_slots(mesh, materials, asset['name'])
    # visual only: no collision; cards must not build distance fields that black out Lumen under the crown
    nanite = mesh.get_editor_property('nanite_settings')
    nanite.set_editor_property('enabled', False)
    mesh.set_editor_property('nanite_settings', nanite)
    size = check_size(mesh, asset['dimensions_m'], asset['name'])
    if asset['name'] in THORNS | SHRUBS | STUMPS | FALLEN | BEDS:
        from add_kit_lods import screen_sizes
        if MESHES.get_lod_count(mesh)!=3 or not MESHES.set_lod_screen_sizes(mesh,screen_sizes(mesh)):
            raise RuntimeError('Missing vegetation detail level on '+asset['name'])
    if asset['name'] in MEADOW_PATCHES | VINES | TUFTS | FERNS | HERBS | WILDFLOWERS:
        # Match the horizontal 90 degree, 16:9 screen-size convention in add_kit_lods.
        # Auto sizing drew the four distant strips even at the player's feet.
        diameter = (16.0 / 9.0) * mesh.get_bounds().sphere_radius
        sizes = [1.0, diameter / 470., diameter / 950.]
        if MESHES.get_lod_count(mesh) != 3 or not MESHES.set_lod_screen_sizes(mesh, sizes):
            raise RuntimeError('Missing grass detail level on ' + asset['name'])
    if asset['name'] in FAR_LODS:
        far_lods(mesh, asset['name'])
    if asset['name'] in SHRUBS | THORNS | STUMPS | FALLEN | VINES | TUFTS | FERNS | HERBS | WILDFLOWERS | BEDS:
        counts = [mesh.get_num_triangles(i) for i in range(3)]
        if counts != [r['triangles'] for r in asset['lods']]:
            raise RuntimeError(f"Unexpected triangle counts on {asset['name']}: {counts}")
        if MESHES.get_simple_collision_count(mesh) or MESHES.get_convex_collision_count(mesh):
            raise RuntimeError('Unexpected vegetation collision on ' + asset['name'])
        expected_slots = [0] if asset['name'] in THORNS | TUFTS | FERNS | HERBS | WILDFLOWERS else [0, 1]
        if len(asset['materials']) != len(expected_slots):
            raise RuntimeError('Unexpected vegetation material count on ' + asset['name'])
        for lod in range(3):
            slots = [MESHES.get_lod_material_slot(mesh, lod, i) for i in range(mesh.get_num_sections(lod))]
            if sorted(slots) != expected_slots or any(mesh.get_material(i) != materials[key]
                                                       for i, key in enumerate(asset['materials'])):
                raise RuntimeError(f"Unexpected material sections on {asset['name']} LOD{lod}")
        key = 'thorn_triangles' if asset['name'] in THORNS else 'shrub_triangles'
        if asset['name'] in STUMPS:
            key = 'stump_triangles'
        elif asset['name'] in FALLEN:
            key = 'deadwood_triangles'
        elif asset['name'] in VINES:
            key = 'vine_triangles'
        elif asset['name'] in TUFTS:
            key = 'tuft_triangles'
        elif asset['name'] in FERNS:
            key = 'fern_triangles'
        elif asset['name'] in HERBS:
            key = 'herb_triangles'
        elif asset['name'] in WILDFLOWERS | BEDS:
            key = 'flower_triangles'
        report.setdefault(key, {})[asset['name']] = counts
    save(mesh)
    report['vegetation'].append({'mesh': folder + '/' + asset['name'], 'lods': MESHES.get_lod_count(mesh), 'size_m': size,
                                 'families': asset['families'], 'reimported': changed})

if 'far_lods' in ONLY:
    # only the switch distances of the installed meshes: no source is read, no geometry changes
    for name in FAR_LODS:
        mesh = LIB.load_asset(BASE + '/Vegetation/' + name)
        far_lods(mesh, name)
        save(mesh)
if ONLY.intersection({'vegetation','thorns','meadow','shrubs','stumps','deadwood','herbs','flowers','ferns','tufts','vines'}) and os.environ.get('DINK_PHOTOREAL_ALLOW_MIXED') != '1':
    # an export still being written has files newer than its manifest: do not import a mixed state
    manifest_time = (VEG / 'manifest.json').stat().st_mtime
    newer = [p.name for p in (VEG / 'Export').rglob('*') if p.is_file() and p.stat().st_mtime > manifest_time + 1.0]
    if os.environ.get('DINK_PHOTOREAL_FROZEN') == '1' and not newer:
        newer = ['(DINK_PHOTOREAL_FROZEN=1: only assets that are not imported yet)']
    if newer:
        # keep what is already imported exactly as it is (only assets that do not exist yet are imported, and
        # the materials are rebuilt from the imported textures)
        FROZEN = True
        warn(f'vegetation frozen: {len(newer)} export files are newer than manifest.json ({newer[0]} ...); existing assets were not re-imported, re-run when the export is finished')
if 'meadow' in ONLY and 'vegetation' not in ONLY:
    if FROZEN:
        raise RuntimeError('Finish the vegetation export before importing the meadow')
    folder = BASE + '/Vegetation'
    materials = {'MI_Veg_MeadowGrass': LIB.load_asset(folder + '/MI_Veg_MeadowGrass')}
    patches = [a for a in json.loads((VEG / 'manifest.json').read_text())['assets']
               if a['name'] in MEADOW_PATCHES]
    if (len(patches) != len(MEADOW_PATCHES) or {a['name'] for a in patches} != MEADOW_PATCHES
            or any(a['materials'] != ['MI_Veg_MeadowGrass'] for a in patches) or not all(materials.values())):
        raise RuntimeError('Meadow refit requires all six grass clumps and the installed atlas material')
    parent = LIB.load_asset(folder + '/M_Veg_Foliage')
    normal = EDIT.get_material_property_input_node(parent, MP.MP_NORMAL)
    if isinstance(normal, unreal.MaterialExpressionStaticSwitchParameter):
        if str(normal.get_editor_property('parameter_name')) != 'UprightBlades':
            raise RuntimeError('Unexpected foliage normal switch')
    else:
        if not normal:
            raise RuntimeError('Missing foliage normal')
        out(meadow_normals(parent, normal), '', MP.MP_NORMAL)
        EDIT.recompile_material(parent)
        save(parent)
    light_meadow(LIB.load_asset(folder + '/MI_Veg_MeadowGrass_Scatter'))
    for asset in patches:
        import_vegetation_mesh(asset, folder, materials)
if ONLY.intersection({'stumps', 'deadwood', 'herbs', 'flowers', 'ferns', 'tufts', 'vines'}):
    selected = {'stumps': STUMPS, 'deadwood': FALLEN, 'herbs': HERBS, 'ferns': FERNS, 'tufts': TUFTS, 'vines': VINES,
                'flowers': WILDFLOWERS | BEDS}[next(iter(ONLY))]
    if FROZEN:
        raise RuntimeError('Finish the vegetation export before import')
    folder = BASE + '/Vegetation'
    slots = ['MI_Veg_GroundCover'] if ONLY.intersection({'herbs','tufts'}) else ['MI_Veg_Deadwood','MI_Veg_DeadwoodEnd']
    if 'vines' in ONLY:
        slots = ['MI_Veg_DarkBark','MI_Veg_GroundCover']
    elif 'ferns' in ONLY:
        slots = ['MI_Veg_Understory']
    elif 'flowers' in ONLY:
        slots = ['MI_Veg_GroundCover', 'MI_Terrain_TransitionDirt_Tilled']
    materials = {slot: LIB.load_asset(folder+'/'+slot) for slot in slots}
    models = [a for a in json.loads((VEG/'manifest.json').read_text())['assets'] if a['name'] in selected]
    if len(models)!=len(selected) or {a['name'] for a in models}!=selected or not all(materials.values()):
        raise RuntimeError('Expected all requested meshes and installed vegetation materials')
    for model in models:
        expected = slots[:1] if model['name'] in WILDFLOWERS else slots
        if model['materials']!=expected or [s['lod'] for s in model['lods']]!=[0,1,2]:
            raise RuntimeError('Invalid vegetation export for '+model['name'])
    for model in models:
        import_vegetation_mesh(model,folder,materials)
if 'thorns' in ONLY and 'vegetation' not in ONLY:
    if FROZEN:
        raise RuntimeError('Finish the vegetation export before refitting thorns')
    folder = BASE + '/Vegetation'
    materials = {'MI_Veg_DarkBark': LIB.load_asset(folder+'/MI_Veg_DarkBark')}
    bushes = [a for a in json.loads((VEG/'manifest.json').read_text())['assets'] if a['name'] in THORNS]
    if len(bushes)!=2 or not materials['MI_Veg_DarkBark']:
        raise RuntimeError('Thorn refit requires both bushes and the installed bark')
    for asset in bushes:
        import_vegetation_mesh(asset,folder,materials)


# Living canopies only. The dry pine uses a different atlas and keeps its own grading.
# Keep the pine's CrownShade and CrownAO consistent with the woodland instance,
# which supplies its own tint, depth, specular and transmission at runtime.
CANOPY = {
    'MI_Veg_Shrub': ((0.43, 0.49, 0.29), dict(Specular=0.05, CrownShade=0.92, CrownAO=0.70,
                                             Translucency=0.19, BackShade=0.83, DepthShade=0.55)),
    'MI_Veg_PineNeedles': ((0.72, 0.74, 0.68), dict(Specular=0.16, CrownShade=0.80, CrownAO=0.70,
                                                    Translucency=0.49, BackShade=1.0, DepthShade=0.70)),
    # Thin hanging sprays show both sides against the sky. Keep the shaded side legible.
    'MI_Veg_WillowLeaves': ((0.51, 0.60, 0.44), dict(Specular=0.055, CrownShade=0.83, CrownAO=0.77,
                                                    Translucency=0.25, BackShade=0.95)),
    'MI_Veg_OakLeaves': ((0.48, 0.52, 0.25), dict(Specular=0.025, CrownShade=0.87, CrownAO=0.85,
                                                 Translucency=0.16, BackShade=0.93)),
}


def refresh_canopy(names):
    """Update only the installed canopy instances, without rebuilding their parent or meshes."""
    folder = BASE + '/Vegetation/'
    parent = LIB.load_asset(folder + 'M_Veg_Foliage')
    if not parent:
        raise RuntimeError('Missing M_Veg_Foliage')
    targets = {name: LIB.load_asset(folder + name) for name in names}
    for name, mi in targets.items():
        if not isinstance(mi, unreal.MaterialInstanceConstant) or mi.get_editor_property('parent') != parent:
            raise RuntimeError('Expected an installed foliage instance for ' + name)
        for role in ('BC', 'N', 'ORM', 'SSS'):
            texture = EDIT.get_material_instance_texture_parameter_value(mi, role)
            if not texture or texture.get_name() != f'T_{name[3:]}_{role}':
                raise RuntimeError(f'Unexpected {role} map on {name}')
    changed = []
    for name, mi in targets.items():
        tint, scalars = CANOPY[name]
        # UE 5.8.4 returns false from both setters even on success. Read the values back.
        def matches():
            c = EDIT.get_material_instance_vector_parameter_value(mi, 'Tint')
            return (all(abs(a - b) < 1e-6 for a, b in zip((c.r, c.g, c.b, c.a), (*tint, 1.0)))
                    and all(abs(EDIT.get_material_instance_scalar_parameter_value(mi, key) - value) < 1e-6
                            for key, value in scalars.items()))

        if matches():
            continue
        EDIT.set_material_instance_vector_parameter_value(mi, 'Tint', unreal.LinearColor(*tint, 1.0))
        for key, value in scalars.items():
            EDIT.set_material_instance_scalar_parameter_value(mi, key, value)
        EDIT.update_material_instance(mi)
        if not matches():
            raise RuntimeError('Cannot apply canopy settings to ' + name)
        save(mi)
        changed.append(name)
    report['canopy_updated'] = changed


if 'canopy' in ONLY:
    refresh_canopy([name for name in CANOPY if name != 'MI_Veg_Shrub'])

if 'shrubs' in ONLY:
    if FROZEN:
        raise RuntimeError('Finish exporting the shrubs before import')
    folder = BASE + '/Vegetation'
    names = ['MI_Veg_DarkBark', 'MI_Veg_Shrub']
    materials = {name: LIB.load_asset(folder + '/' + name) for name in names}
    bushes = [a for a in json.loads((VEG / 'manifest.json').read_text())['assets'] if a['name'] in SHRUBS]
    if len(bushes) != 4 or {a['name'] for a in bushes} != SHRUBS or not all(materials.values()):
        raise RuntimeError('Expected four shrub models and both installed materials')
    for asset in bushes:
        files = [f"Export/{asset['name']}_LOD{i}.fbx" for i in range(3)]
        if (asset['materials'] != names or [r['lod'] for r in asset['lods']] != [0, 1, 2]
                or [r['fbx'] for r in asset['lods']] != files or not all((VEG / f).is_file() for f in files)):
            raise RuntimeError('Invalid shrub export for ' + asset['name'])
    refresh_canopy(['MI_Veg_Shrub'])
    for asset in bushes:
        import_vegetation_mesh(asset, folder, materials)

if 'vegetation' in ONLY:
    manifest = json.loads((VEG / 'manifest.json').read_text())
    folder = BASE + '/Vegetation'
    tex_folder = folder + '/Textures'
    mpc_path = folder + '/MPC_Dink_Environment'
    mpc = LIB.load_asset(mpc_path) if LIB.does_asset_exist(mpc_path) else None
    if mpc is None:
        mpc = TOOLS.create_asset('MPC_Dink_Environment', folder, unreal.MaterialParameterCollection, unreal.MaterialParameterCollectionFactoryNew())
        wind_param = unreal.CollectionScalarParameter()
        wind_param.set_editor_property('parameter_name', 'Wind')
        wind_param.set_editor_property('default_value', 1.0)
        mpc.set_editor_property('scalar_parameters', [wind_param])
        save(mpc)
    sets = {}
    derived = {}
    for mat_name, row in manifest['materials'].items():
        masked = 'masked' in row['blend_mode']
        if not row.get('maps') or (row.get('texture_set') and mat_name != 'MI_Veg_' + row['texture_set'][len('T_Veg_'):]):
            derived[mat_name] = row  # a tinted instance of another set, built after the parents
            continue
        tex = {}
        for role in row['maps']:
            path = VEG / 'Export/Textures' / f"{row['texture_set']}_{role}.png"
            tex[role] = import_texture(path, tex_folder, 'BCA' if (role == 'BC' and masked) else role,
                                       max_size=next((cap for key, cap in IMPORT_CAPS.items() if key in path.name), 0))  # family-scatter cap
        sets[mat_name] = (masked, tex)
    # Texture sets on disk that the manifest does not list yet (an export newer than its manifest): import them
    # too, so a mesh slot naming them still resolves. A set with an _SSS map is foliage.
    for bc in sorted((VEG / 'Export/Textures').glob('T_Veg_*_BC.png')):
        set_name = bc.stem[:-3]
        mat_name = 'MI_Veg_' + set_name[len('T_Veg_'):]
        if mat_name in sets:
            continue
        masked = (bc.parent / f'{set_name}_SSS.png').exists()
        tex = {}
        for role in ('BC', 'N', 'ORM', 'SSS'):
            path = bc.parent / f'{set_name}_{role}.png'
            if path.exists():
                tex[role] = import_texture(path, tex_folder, 'BCA' if (role == 'BC' and masked) else role)
        if {'BC', 'N', 'ORM'} <= set(tex):
            sets[mat_name] = (masked, tex)
            warn(f'{mat_name}: texture set found on disk but not in the vegetation manifest; imported from the files')
    bark_default = next(t for m, t in sets.values() if not m)
    leaf_default = next(t for m, t in sets.values() if m)
    parents = {False: surface_material(folder, 'M_Veg_Bark', bark_default, wind=mpc, ground_blend=True),
               True: surface_material(folder, 'M_Veg_Foliage', leaf_default, foliage=True, wind=mpc, scatter=True)}
    materials = {}
    # Tint, specular, crown shade, crown AO and transmission for the remaining plants.
    FOLIAGE_LOOK = {'PineNeedlesDry': ((0.78, 0.80, 0.52), 0.25, 0.80, 0.70, 0.35),
                    'Understory': ((0.42, 0.48, 0.26), 0.10, 1.0, 0.5, 0.10),
                    'GroundCover': ((0.60, 0.62, 0.36), 0.10, 1.0, 1.0, 0.10)}
    foliage_tints = {}
    for mat_name, (masked, tex) in sets.items():
        scalars = {}
        if masked:
            scalars['AlphaClip'] = 0.25 if 'Needles' in mat_name else 0.33
            if mat_name in CANOPY:
                foliage_tints[mat_name], settings = CANOPY[mat_name]
                scalars.update(settings)
            else:
                look = next((v for k, v in FOLIAGE_LOOK.items() if k in mat_name), FOLIAGE_LOOK['Understory'])
                foliage_tints[mat_name] = look[0]
                scalars.update({'Specular': look[1], 'CrownShade': look[2], 'CrownAO': look[3], 'Translucency': look[4]})
                if 'Understory' in mat_name:
                    scalars['BackShade'] = 0.35
                    scalars['DepthShade'] = 0.3  # bushes and ferns: every card carries the same branch weight, so shade by depth in the bounds
                if 'Leaves' in mat_name or 'Needles' in mat_name:
                    scalars['BackShade'] = 1.0 if 'Needles' in mat_name else 0.6
        if 'Deadwood' in mat_name:
            scalars['WindScale'] = 0.0
        if not masked and 'Bark' in mat_name:
            scalars['GroundBlend'] = 1.0  # tree trunks carry the UVMask channel
        materials[mat_name] = instance(folder, mat_name, parents[masked], tex, scalars)
    def tinted(mi, colour):
        EDIT.set_material_instance_vector_parameter_value(mi, 'Tint', unreal.LinearColor(colour[0], colour[1], colour[2], 1.0))
        EDIT.update_material_instance(mi)
        save(mi)
        return mi
    for mat_name, colour in foliage_tints.items():
        tinted(materials[mat_name], colour)
    if 'MI_Veg_Understory_Frost' in derived and 'MI_Veg_Understory' in sets:
        # hoar frost on bare twigs: the understory set multiplied up, no light through the leaves
        materials['MI_Veg_Understory_Frost'] = tinted(instance(folder, 'MI_Veg_Understory_Frost', parents[True], sets['MI_Veg_Understory'][1],
                                                                 {'AlphaClip': 0.33, 'Translucency': 0.0}), (2.6, 2.8, 3.2))
    if 'MI_Terrain_TransitionDirt_Tilled' in derived:
        dirt = {role: import_texture(PASS / 'Terrain/TransitionDirt' / f'T_Terrain_TransitionDirt_{role}.png', tex_folder, role) for role in ('BC', 'N', 'ORM')}
        materials['MI_Terrain_TransitionDirt_Tilled'] = tinted(instance(folder, 'MI_Terrain_TransitionDirt_Tilled', parents[False], dirt, {'WindScale': 0.0}), (0.5, 0.44, 0.4))
    for name in derived:
        if name not in materials:
            warn(f'{name}: derived material of the vegetation manifest is not handled by the importer')
    # the grass carpet: a "_Scatter" twin of each ground-cover material, colour-matched to the ground under it and
    # thinned out with distance by the material (UDinkEnvironmentSubsystem picks the twin by name)
    # olive-yellow like the MeadowTurf scan under it (sRGB 85, 99, 58), so far grass and terrain run together
    for source, colour in (('MI_Veg_GroundCover', (0.60, 0.58, 0.34)), ('MI_Veg_Understory', (0.60, 0.50, 0.27)), ('MI_Veg_MeadowGrass', (0.58, 0.58, 0.385))):   # round 6: slightly less saturated field
        if source in sets and source == 'MI_Veg_MeadowGrass':
            # the Tall / Short / Dry field patches (round 5): the Dry mesh carries the straw, so no painted dry patches here
            tinted(instance(folder, source + '_Scatter', parents[True], sets[source][1],
                            {'AlphaClip': 0.33, 'ScatterFade': 1.0, 'FadeNearCm': 1200.0, 'FadeFarCm': 3700.0, 'GroundMatch': 1.0, 'Translucency': 0.10,
                             'Specular': 0.03, 'CrownShade': 1.0, 'CrownAO': 1.0, 'RootShade': 0.55, 'TipLight': 1.25, 'DryPatches': 0.25}), colour)
            light_meadow(LIB.load_asset(folder + '/MI_Veg_MeadowGrass_Scatter'))
        elif source in sets:
            tinted(instance(folder, source + '_Scatter', parents[True], sets[source][1],
                            {'AlphaClip': 0.33, 'ScatterFade': 1.0, 'FadeNearCm': 1200.0, 'FadeFarCm': 3700.0, 'GroundMatch': 1.0, 'Translucency': 0.10,
                             'Specular': 0.03, 'CrownShade': 1.0, 'CrownAO': 1.0, 'RootShade': 0.55, 'TipLight': 1.25, 'DryPatches': 0.7}), colour)
    for asset in manifest['assets']:
        import_vegetation_mesh(asset,folder,materials)

FROZEN = False

# ------------------------------------------------------------------------------------------- scatter
def import_scatter_pair(terrain, folder, row, materials, refresh=False):
    name = row['name']
    mesh, changed = import_scatter(terrain/row['fbx'], folder, name)
    diameter = (16.0 / 9.0) * mesh.get_bounds().sphere_radius
    if changed or refresh:
        assign_slots(mesh, materials, name)
        # Use the near mesh within 3.6 metres for small scatter families.
        if not MESHES.set_lod_screen_sizes(mesh, [1.0, diameter / 360.]):
            raise RuntimeError('Unexpected scatter detail levels on ' + name)
        save(mesh)
    if MESHES.get_lod_count(mesh) != 2 or MESHES.get_simple_collision_count(mesh) or MESHES.get_convex_collision_count(mesh):
        raise RuntimeError('Unexpected scatter LODs or collision on ' + name)
    sizes = list(MESHES.get_lod_screen_sizes(mesh))
    if len(sizes)!=2 or abs(sizes[1]-diameter/360.)>.001:
        raise RuntimeError(f'{name} unexpected LOD screen sizes {sizes}')
    counts = [mesh.get_num_triangles(i) for i in range(2)]
    if counts != [row['lod0_triangles'], row['lod1_triangles']]:
        raise RuntimeError(f'{name} triangles differ from export: {counts}')
    for i in range(2):
        if (mesh.get_num_sections(i) != 1 or MESHES.get_lod_material_slot(mesh, i, 0) != 0
                or mesh.get_material(0) != materials[row['material']]):
            raise RuntimeError(f'{name} LOD{i} needs one scatter material')
    size = check_size(mesh, row['dimensions_m'], name)
    report['scatter'].append({'mesh': folder + '/' + name, 'lods': 2, 'size_m': size,
                              'families': row['families'], 'triangles': counts, 'screen_sizes': sizes, 'reimported': changed})


def refit_scatter(names, atlas=None):
    terrain = PASS / 'Terrain'
    folder = BASE + '/Scatter'
    rows = [r for r in json.loads((terrain/'manifest.json').read_text())['scatter_meshes'] if r['name'] in names]
    if len(rows) != len(names) or {r['name'] for r in rows} != names:
        raise RuntimeError('Missing or duplicate scatter rows')
    materials = {key: LIB.load_asset(folder + '/' + key) for key in {r['material'] for r in rows}}
    if not all(materials.values()):
        raise RuntimeError('Missing scatter material')
    if atlas:
        # The two poses share the same three textures. Keep the parent and other families intact.
        material = materials['MI_Scatter_' + atlas]
        for role in ('BC', 'N', 'ORM'):
            source = f'Scatter/Textures/T_Scatter_{atlas}_{role}.png'
            if any(row['textures'][role] != source for row in rows):
                raise RuntimeError('Unexpected scatter atlas ' + source)
            texture = import_texture(terrain/source, folder+'/Textures', role)
            if EDIT.get_material_instance_texture_parameter_value(material, role) != texture:
                raise RuntimeError(f'{atlas} material has wrong {role} texture')
    for row in rows:
        import_scatter_pair(terrain, folder, row, materials)


if 'conch' in ONLY:
    # The two conchs share the original banded shell material and its 1K maps.
    source = PASS/'Unclaimed/seashell_conch/Strand'
    folder = BASE+'/Unclaimed'
    key = 'MI_Seashell_Conch_PR'
    rows = json.loads((source/'manifest.json').read_text())['assets']
    if [r['name'] for r in rows] != ['SM_Conch_Striped_A', 'SM_Conch_Striped_B']:
        raise RuntimeError('Expected both beach conchs')
    material = LIB.load_asset(folder+'/'+key)
    if not material:
        raise RuntimeError('Missing conch material')
    for row in rows:
        if row['materials'] != [key] or row['material'] != key or row['families'] != ['seashell_conch']:
            raise RuntimeError('Unexpected conch export')
        import_scatter_pair(source, folder, row, {key: material})


if 'starfish' in ONLY:
    refit_scatter(SEA_STARS, 'Starfish')
if 'clams' in ONLY:
    refit_scatter(CLAMS)
if 'pebbles' in ONLY and 'scatter' not in ONLY:
    refit_scatter(SCATTER_ALLOW)

if 'scatter' in ONLY:
    TER = PASS / 'Terrain'
    manifest = json.loads((TER / 'manifest.json').read_text())
    folder = BASE + '/Scatter'
    tex_folder = folder + '/Textures'
    rows = [r for r in manifest.get('scatter_meshes', []) if r['name'] in SCATTER_ALLOW]
    materials = {}
    parent = None
    for row in rows:
        if row['material'] in materials:
            continue
        tex = {role: import_texture(TER / path, tex_folder, role) for role, path in row['textures'].items() if role in ('BC', 'N', 'ORM')}
        if parent is None:
            parent = surface_material(folder, 'M_Scatter_Stone', tex)
        materials[row['material']] = instance(folder, row['material'], parent, tex)
    for row in rows:
        import_scatter_pair(TER, folder, row, materials, refresh=True)

# ------------------------------------------------------------------------------------------- wall kits
if 'walls' in ONLY:
    WALLS = PASS / 'WallKits'
    TER = PASS / 'Terrain'
    manifest = json.loads((WALLS / 'manifest.json').read_text())
    folder = BASE + '/WallKits'
    tex_folder = folder + '/Textures'
    sets = {}
    for set_name in ('DungeonMasonry', 'DungeonMasonryDamp'):
        sets[set_name] = {role: import_texture(TER / set_name / f'T_Terrain_{set_name}_{role}.png', tex_folder, role) for role in ('BC', 'N', 'ORM')}
    for set_name in ('PlasterWall', 'PlasterWallBroken', 'TimberBeam'):
        sets[set_name] = {role: import_texture(TER / set_name / f'T_Terrain_{set_name}_{role}.png', tex_folder, role) for role in ('BC', 'N', 'ORM')}
    for set_name in ('PlasterWall', 'DungeonMasonry'):  # height of the first set drives the hand-over to the second
        sets[set_name]['H'] = import_texture(TER / set_name / f'T_Terrain_{set_name}_H.png', tex_folder, 'ORM', max_size=1024)
    def second(name):
        return {'BC2': sets[name]['BC'], 'N2': sets[name]['N'], 'ORM2': sets[name]['ORM']}
    masonry = surface_material(folder, 'M_Wall_Masonry', sets['DungeonMasonry'], blend=dict(sets['DungeonMasonryDamp'], H=sets['DungeonMasonry']['H']))
    plaster = surface_material(folder, 'M_Wall_Plaster', sets['PlasterWall'], blend=dict(sets['PlasterWallBroken'], H=sets['PlasterWall']['H']), blend_channel='b')
    timber = surface_material(folder, 'M_Wall_Timber', sets['TimberBeam'], timber=True)
    # the indoor set's backdrop (UDinkEnvironmentSubsystem): unlit black, one-sided
    black = new_material(folder, 'M_Env_IndoorBlack')
    black.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_UNLIT)
    out(expr(black, unreal.MaterialExpressionConstant3Vector, -300, 0, constant=unreal.LinearColor(0.0, 0.0, 0.0, 1.0)), '', MP.MP_EMISSIVE_COLOR)
    EDIT.recompile_material(black)
    save(black)
    wall_materials = {
        'MI_Wall_DungeonMasonry': instance(folder, 'MI_Wall_DungeonMasonry', masonry, dict(sets['DungeonMasonry'], **second('DungeonMasonryDamp'))),
        'MI_Wall_Plaster': instance(folder, 'MI_Wall_Plaster', plaster, dict(sets['PlasterWall'], **second('PlasterWallBroken'))),
        'MI_Wall_Timber': instance(folder, 'MI_Wall_Timber', timber, sets['TimberBeam'])}
    for row in manifest['modules']:
        if row['name'] not in WALL_ALLOW:
            continue
        # same two-object layout as the scatter files; UCX collision hulls are dropped (family art is visual only)
        mesh, changed = import_scatter(WALLS / row['fbx'], folder, row['name'])
        assign_slots(mesh, wall_materials, row['name'])
        size = check_size(mesh, row['dimensions_m'], row['name'])
        save(mesh)
        report['walls'].append({'mesh': folder + '/' + row['name'], 'lods': MESHES.get_lod_count(mesh), 'size_m': size,
                                'families': row['families'], 'reimported': changed})

# ------------------------------------------------------------------------------------------- hero
# round 6: Mother and Milder go the same way (DINK_PHOTOREAL_ONLY=mother,milder), each into /Game/Dink/Photoreal/Characters/<Name>
def character_geometry(CHAR, HERO, folder, name, manifest, reference_mesh, tag='DinkSource'):
    target = folder + '/' + name
    skeleton = reference_mesh.get_editor_property('skeleton')
    fbx = [HERO / f for f in manifest['fbx']]
    key = '|'.join(stamp_of(f) for f in fbx)
    mesh = LIB.load_asset(target) if LIB.does_asset_exist(target) else None
    if mesh is None or LIB.get_metadata_tag(mesh, tag) != key:
        options = unreal.FbxImportUI()
        for k, v in {'automated_import_should_detect_type': False, 'mesh_type_to_import': unreal.FBXImportType.FBXIT_SKELETAL_MESH,
                     'import_as_skeletal': True, 'import_mesh': True, 'import_materials': False, 'import_textures': False,
                     'import_animations': False, 'create_physics_asset': True}.items():
            options.set_editor_property(k, v)
        # a first import gets its own skeleton and is then gated onto the shared one; a re-import keeps the shared one
        options.set_editor_property('skeleton', skeleton if mesh is not None else None)
        data = options.skeletal_mesh_import_data
        settings = {'convert_scene': True, 'convert_scene_unit': True, 'import_uniform_scale': 1.0,
                    'update_skeleton_reference_pose': False, 'use_t0_as_ref_pose': False, 'import_mesh_lods': False,
                    'import_meshes_in_bone_hierarchy': True,
                    # build shapes (Physique_*, see Characters/Tools/physique.py) arrive as FBX blend shapes
                    'import_morph_targets': True,
                    'normal_import_method': unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS}
        for k, v in settings.items():
            data.set_editor_property(k, v)
        if mesh is not None:
            # A re-import reads its options from the mesh's stored FBX import data, not from the task. import_lod goes
            # through Interchange and leaves Interchange import data on the mesh; the FBX re-import then falls back to
            # engine defaults, which drop morph targets. So the mesh gets FBX import data with these settings first.
            old = mesh.get_editor_property('asset_import_data')
            if not isinstance(old, unreal.FbxSkeletalMeshImportData):
                old = unreal.new_object(unreal.FbxSkeletalMeshImportData, outer=mesh)
                mesh.set_editor_property('asset_import_data', old)
            for k, v in settings.items():
                old.set_editor_property(k, v)
            old.scripted_add_filename(str(fbx[0].resolve()), 0, '')
        task = unreal.AssetImportTask()
        task.filename = str(fbx[0].resolve())
        task.destination_path = folder
        task.destination_name = name
        task.automated = True
        task.replace_existing = True
        task.save = False
        task.options = options
        task.factory = unreal.FbxFactory()
        TOOLS.import_asset_tasks([task])
        mesh = LIB.load_asset(target)
        if mesh is None:
            raise RuntimeError('hero import failed')
        rig = json.loads(unreal.DinkCharacterArtLibrary.inspect_rig(mesh))
        reference = json.loads(unreal.DinkCharacterArtLibrary.inspect_rig(reference_mesh))
        if {b['name'] for b in rig['bones']} != {b['name'] for b in reference['bones']}:
            raise RuntimeError('hero bones differ from the shared rig')
        if not unreal.DinkCharacterArtLibrary.assign_matching_skeleton(mesh, reference_mesh):
            raise RuntimeError('hero bind pose does not match the shared animation rig (native gate refused it)')
        for index, f in enumerate(fbx[1:], 1):
            if unreal.SkeletalMeshEditorSubsystem.import_lod(mesh, index, str(f.resolve())) != index:
                raise RuntimeError(f'hero LOD{index} import failed')
        # every shape key the source declares must have arrived, with data on every LOD
        wanted = sorted({k for lod in manifest.get('lods', []) for k in lod.get('shape_keys', [])})
        if wanted:
            got = {m['name']: m['lod_moved_vertices'] for m in json.loads(unreal.DinkCharacterArtLibrary.inspect_rig(mesh)).get('morph_targets', [])}
            for shape in wanted:
                if shape not in got or len(got[shape]) != len(fbx) or min(got[shape]) <= 0:
                    raise RuntimeError(f'hero shape key {shape} did not import on every LOD: {got.get(shape)}')
            report['hero']['shape_keys'] = {shape: got[shape] for shape in wanted}
        if CHAR != 'Knight' and not unreal.DinkCharacterArtLibrary.build_speech_shapes(mesh):
            raise RuntimeError(f'Failed to build speech poses for {CHAR}')
        LIB.set_metadata_tag(mesh, 'DinkSource', key)
        if tag != 'DinkSource':
            LIB.set_metadata_tag(mesh, tag, key)
        report['hero']['bounds_size_cm'] = rig['bounds_size_cm']
    return mesh


def import_character(CHAR, HERO, folder):
    """One character on the shared mannequin skeleton from <HERO>/manifest.json into <folder>; returns its mesh."""
    report['hero'] = {}
    report.setdefault('characters', {})[CHAR] = report['hero']
    manifest = json.loads((HERO / 'manifest.json').read_text())
    tex_folder = folder + '/Textures'
    name = manifest['asset']
    reference_mesh = LIB.load_asset('/Game/Dink/Hero/Refinements/SK_Dink_Hands')
    if reference_mesh is None:
        raise RuntimeError('reference hero mesh missing')
    profile_path = folder + '/SP_Dink_PR_Skin'
    profile = LIB.load_asset(profile_path) if LIB.does_asset_exist(profile_path) else None
    if profile is None:
        try:
            profile = TOOLS.create_asset('SP_Dink_PR_Skin', folder, unreal.SubsurfaceProfile, None)
            if profile is not None:
                save(profile)
        except Exception as error:  # fall back to plain subsurface shading
            warn(f'subsurface profile could not be created ({error}); skin uses the Subsurface shading model')
            profile = None
    if profile is not None:
        try:
            settings = profile.get_editor_property('settings')
            # fair skin: red travels furthest; a short mean free path keeps pores and creases readable
            for key, value in {'surface_albedo': unreal.LinearColor(0.80, 0.56, 0.45, 1.0), 'mean_free_path_color': unreal.LinearColor(1.0, 0.32, 0.18, 1.0),
                               'mean_free_path_distance': 0.5, 'world_unit_scale': 0.1, 'tint': unreal.LinearColor(1.0, 1.0, 1.0, 1.0),
                               'boundary_color_bleed': unreal.LinearColor(0.9, 0.45, 0.35, 1.0)}.items():
                settings.set_editor_property(key, value)
            profile.set_editor_property('settings', settings)
            save(profile)
        except Exception as error:
            warn(f'subsurface profile settings not applied ({error})')
    materials = {}
    has_shapes = any(lod.get('shape_keys') for lod in manifest.get('lods', []))
    for mat_name, row in manifest['materials'].items():
        masked = 'masked' in row['shading'].lower()
        tex = {}
        for role, rel in row['textures'].items():
            # a texture set another character already imported (manifest `shared_textures`: source folder -> its content
            # folder; Seth wears the hero's sets) is used where it is, not imported a second time
            shared = next((f + '/' + Path(rel).stem for prefix, f in manifest.get('shared_textures', {}).items() if rel.startswith(prefix + '/')), None)
            if shared and LIB.does_asset_exist(shared):
                tex[role] = LIB.load_asset(shared)
                continue
            tex[role] = import_texture(HERO / rel, tex_folder, 'BCA' if (role == 'BC' and masked) else role)
        kind = 'skin' if 'SSS' in tex else 'hair' if 'Hair' in mat_name else 'eye' if 'Eyes' in mat_name else 'lit'
        if kind == 'hair' and HAIR_MODEL == 'hair' and 'FLOW' in tex and 'MSK' in tex:
            parent = hair_material(folder, 'M_' + mat_name[3:], tex, morph=has_shapes)
        else:
            parent = surface_material(folder, 'M_' + mat_name[3:], tex, skeletal=True, shading=kind, masked=masked,
                                      two_sided=masked or mat_name.endswith('_Cloak'),      # a cloak is one layer of cloth: its inside shows beside the seated King (28 Dec 2026)
                                      profile=profile if kind == 'skin' else None, morph=has_shapes or kind == 'skin',
                                      skirt=CHAR in SKIRTS and mat_name.endswith('_Outfit'))
        # NormalStrength 0.6 on skin (14 Nov 2026): at full strength the pore and crease relief, right in the Blender
        # renders, read as orange peel and goose flesh under the game's sun and window light
        materials[mat_name] = instance(folder, mat_name, parent, tex, {'ScatterAmount': 0.35, 'NormalStrength': 0.6} if kind == 'skin' else None)
        # Calibrated 12 Nov 2026 against Characters/contact_sheet.png (face close-up in sun, dink.CalCam): at the full
        # scatter strength the face blew out pale and flat (freckles, lids and nose shading gone); the hair read brown.
        look = {'skin': SKIN_LOOK.get(CHAR, (0.86, 0.82, 0.80)), 'hair': (1.4, 1.2, 1.05)}.get(kind)
        if kind == 'hair' and HAIR_MODEL == 'hair':
            # The Hair model scatters light through the strands, so the atlas colour needs no brightening; the tint
            # only trims the hue per character (calibrated in the running game, see HAIR_LOOK). DINK_HAIR_TINT_<Name>
            # ("r,g,b") and DINK_HAIR_PARAMS ("Scatter=0.6,Backlit=0.8") override it for a calibration run.
            look = HAIR_LOOK.get(CHAR, {}).get('tint', (1.0, 1.0, 1.0))
            env = os.environ.get('DINK_HAIR_TINT_' + CHAR)
            if env:
                look = tuple(float(x) for x in env.split(','))
            scal = dict(HAIR_LOOK.get(CHAR, {}).get('scalars', {}))
            for item in filter(None, os.environ.get('DINK_HAIR_PARAMS', '').split(',')):
                scal[item.split('=')[0]] = float(item.split('=')[1])
            for k, v in scal.items():
                EDIT.set_material_instance_scalar_parameter_value(materials[mat_name], k, float(v))
            for k, v in HAIR_LOOK.get(CHAR, {}).get('vectors', {}).items():
                EDIT.set_material_instance_vector_parameter_value(materials[mat_name], k, unreal.LinearColor(v[0], v[1], v[2], 1.0))
        if look:
            EDIT.set_material_instance_vector_parameter_value(materials[mat_name], 'Tint', unreal.LinearColor(look[0], look[1], look[2], 1.0))
            EDIT.update_material_instance(materials[mat_name])
            save(materials[mat_name])
    mesh = character_geometry(CHAR, HERO, folder, name, manifest, reference_mesh)
    slots = list(mesh.get_editor_property('materials'))
    for slot in slots:
        slot_key = str(slot.get_editor_property('material_slot_name')).split('.')[0]
        if slot_key not in materials:
            raise RuntimeError(f'hero: unknown material slot {slot_key}')
        slot.set_editor_property('material_interface', materials[slot_key])
    mesh.set_editor_property('materials', slots)
    physics = mesh.get_editor_property('physics_asset')
    if physics is None:
        physics = unreal.SkeletalMeshEditorSubsystem.create_physics_asset(mesh, True, 0)
    if physics is not None:
        save(physics)
    save(mesh)
    report['hero'].update({'mesh': folder + '/' + name, 'lods': unreal.SkeletalMeshEditorSubsystem.get_lod_count(mesh),
                           'skeleton': mesh.get_editor_property('skeleton').get_path_name(),
                           'slots': [str(s.get_editor_property('material_slot_name')) for s in slots],
                           'skin_shading': 'subsurface profile' if profile is not None else 'subsurface'})
    return mesh


for CHAR in [c for c, k in (('Dink', 'hero'), ('Mother', 'mother'), ('Milder', 'milder')) if k in ONLY]:
    import_character(CHAR, PASS / 'Characters' / CHAR, BASE + '/Characters/' + CHAR)

def creature_skeletal_options(skeleton):
    options = unreal.FbxImportUI()
    for k, v in {'automated_import_should_detect_type': False, 'mesh_type_to_import': unreal.FBXImportType.FBXIT_SKELETAL_MESH,
                 'import_as_skeletal': True, 'import_mesh': True, 'import_materials': False, 'import_textures': False,
                 'import_animations': False, 'create_physics_asset': False}.items():
        options.set_editor_property(k, v)
    options.set_editor_property('skeleton', skeleton)
    data = options.skeletal_mesh_import_data
    for k, v in {'convert_scene': True, 'convert_scene_unit': True, 'import_uniform_scale': 1.0, 'update_skeleton_reference_pose': False,
                 'use_t0_as_ref_pose': False, 'import_mesh_lods': False, 'import_meshes_in_bone_hierarchy': True,
                 'vertex_color_import_option': unreal.VertexColorImportOption.REPLACE,
                 'normal_import_method': unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS}.items():
        data.set_editor_property(k, v)
    return options


CARD_SLOTS = {'MI_Pig_HornBristle', 'MI_Duck_FeatherCards', 'MI_Duck_FeatherCards_Bloody'}


def creature_mesh(source_dir, source, folder, name, skeleton, materials, sub='Export'):
    """A photoreal creature's skeletal mesh from Export/<source>_LOD0..2.fbx -> (mesh, rig, slot names).
    `skeleton` None: the mesh brings its own; else the import targets it."""
    target = folder + '/' + name
    fbx = [(source_dir / sub if sub else source_dir) / f'{source}_LOD{i}.fbx' for i in range(3)]
    key = '|'.join(stamp_of(f) for f in fbx)
    mesh = LIB.load_asset(target) if LIB.does_asset_exist(target) else None
    if mesh is None or LIB.get_metadata_tag(mesh, 'DinkSource') != key:
        if mesh is not None and skeleton is not None:
            LIB.delete_asset(target)
        task = unreal.AssetImportTask()
        task.filename = str(fbx[0].resolve())
        task.destination_path = folder
        task.destination_name = name
        task.automated = True
        task.replace_existing = True
        task.save = False
        task.options = creature_skeletal_options(skeleton if skeleton is not None else (mesh.get_editor_property('skeleton') if mesh is not None else None))
        task.factory = unreal.FbxFactory()
        TOOLS.import_asset_tasks([task])
        mesh = LIB.load_asset(target)
        if mesh is None:
            raise RuntimeError(f'{name}: import failed')
        for index, f in enumerate(fbx[1:], 1):
            if unreal.SkeletalMeshEditorSubsystem.import_lod(mesh, index, str(f.resolve())) != index:
                raise RuntimeError(f'{name}: LOD{index} import failed')
        LIB.set_metadata_tag(mesh, 'DinkSource', key)
    slots = list(mesh.get_editor_property('materials'))
    for slot in slots:
        slot_key = str(slot.get_editor_property('material_slot_name')).split('.')[0]
        if slot_key not in materials:
            raise RuntimeError(f'{name}: unknown material slot {slot_key}')
        slot.set_editor_property('material_interface', materials[slot_key])
    mesh.set_editor_property('materials', slots)
    # bristles and feather cards throw no shadow: each hair's shadow lay beside it on the hide as a black wedge (28 Dec 2026)
    sub = unreal.get_editor_subsystem(unreal.SkeletalMeshEditorSubsystem) or unreal.SkeletalMeshEditorSubsystem
    names = [str(s.get_editor_property('material_slot_name')).split('.')[0] for s in slots]
    for lod in range(sub.get_lod_count(mesh)):
        for section in range(sub.get_num_sections(mesh, lod)):
            if names[sub.get_lod_material_slot(mesh, lod, section)] in CARD_SLOTS:
                if not sub.set_section_cast_shadow(mesh, lod, section, False):
                    raise RuntimeError(f'{name}: LOD{lod} section {section}: the card shadow could not be turned off')
    rig = json.loads(unreal.DinkCharacterArtLibrary.inspect_rig(mesh))
    if any(math.dist(b['scale'], [1, 1, 1]) > 0.001 for b in rig['bones']):
        raise RuntimeError(f'{name}: non-unit reference bone scale')
    return mesh, rig, [str(s.get_editor_property('material_slot_name')) for s in slots]


def creature_clips(source_dir, source_prefix, folder, asset_prefix, skeleton, actions, sub='Export'):
    """In-place clips Export/<source_prefix>_<Action>.fbx -> <folder>/Animations/<asset_prefix>_<Action>. actions: (name, loops)."""
    clips = {}
    for action, loop in actions:
        fbx = (source_dir / sub if sub else source_dir) / f'{source_prefix}_{action}.fbx'
        if not fbx.exists():
            continue
        name = f'{asset_prefix}_{action}'
        target = folder + '/Animations/' + name
        anim = LIB.load_asset(target) if LIB.does_asset_exist(target) else None
        if anim is None or LIB.get_metadata_tag(anim, 'DinkSource') != stamp_of(fbx):
            if anim is not None:
                LIB.delete_asset(target)
            options = unreal.FbxImportUI()
            for k, v in {'automated_import_should_detect_type': False, 'mesh_type_to_import': unreal.FBXImportType.FBXIT_ANIMATION,
                         'import_as_skeletal': True, 'import_mesh': False, 'import_materials': False, 'import_textures': False,
                         'import_animations': True, 'create_physics_asset': False, 'skeleton': skeleton}.items():
                options.set_editor_property(k, v)
            for k, v in {'convert_scene': True, 'convert_scene_unit': True, 'import_uniform_scale': 1.0, 'import_bone_tracks': True,
                         'use_default_sample_rate': False, 'custom_sample_rate': 30,
                         'animation_length': unreal.FBXAnimationLengthImportType.FBXALIT_EXPORTED_TIME}.items():
                options.anim_sequence_import_data.set_editor_property(k, v)
            task = unreal.AssetImportTask()
            task.filename = str(fbx.resolve())
            task.destination_path = folder + '/Animations'
            task.destination_name = name
            task.automated = True
            task.replace_existing = True
            task.save = False
            task.options = options
            task.factory = unreal.FbxFactory()
            TOOLS.import_asset_tasks([task])
            anim = LIB.load_asset(target)
            if anim is None:
                raise RuntimeError(f'{name}: import failed')
            LIB.set_metadata_tag(anim, 'DinkSource', stamp_of(fbx))
        inspection = json.loads(unreal.DinkCharacterArtLibrary.inspect_creature_animation(anim))
        if inspection.get('skeleton') != skeleton.get_path_name() or inspection.get('duration_s', 0) <= 0 or not inspection.get('finite_poses'):
            raise RuntimeError(f'{name}: invalid imported animation')
        if inspection['root_motion_cm'] > 0.1 or inspection['max_scale_error'] > 0.001:
            raise RuntimeError(f'{name}: root motion or bone scaling in an in-place clip')
        if loop and (inspection['loop_seam_rotation_rad'] > 0.05 or inspection['loop_seam_translation_cm'] > 0.2):
            raise RuntimeError(f'{name}: loop seam does not close')
        save(anim)
        clips[action] = {'clip': target, 'duration_s': round(inspection['duration_s'], 4), 'loop': loop}
    return clips


# ------------------------------------------------------------------------------------------- people (14 Nov 2026)
# DINK_PHOTOREAL_ONLY=npcs: the townsfolk, guards and the wizard. Characters/NPC/<Name> (ported from Unclaimed onto the
# mannequin rig by Characters/Tools/npc_port.py) import like the three main characters into
# /Game/Dink/Photoreal/Characters/NPC/<Name>. Characters/NPC/variants.json then makes colour variants: a copy of an
# imported mesh (of this folder, or the Mother or Milder) whose named slots get an instance of the base's material
# with another base colour map and/or tint. Data/Art/creatures.json binds them as class rows (Scripts/bind_people_classes.py).
def refit_costumes(base):
    # Existing costume twins use their own colour instances, speech shapes
    # and shared mannequin. Refit the family in place without reparenting the
    # installed materials or importing unrelated townspeople.
    root = PASS / 'Characters/NPC'
    family = base if base in ('Dink', 'Milder', 'Mother') else 'NPC/' + base
    source = PASS / 'Characters' / family
    manifest = json.loads((source / 'manifest.json').read_text())
    variants = json.loads((root / 'variants.json').read_text())['variants']
    reference = LIB.load_asset('/Game/Dink/Hero/Refinements/SK_Dink_Hands')
    if reference is None:
        raise RuntimeError('Missing reference hero mesh')
    report.setdefault('npcs', {})
    report['hero'] = {}
    names = [base] + [key for key, row in variants.items() if row['base'] == family]
    for picture in sorted((source / 'Textures').glob('*_ORM.png')):      # an occlusion map mended with the mesh (skin_ao_fix.py)
        maps = BASE + '/Characters/' + family + '/Textures'
        if LIB.does_asset_exist(maps + '/' + picture.stem):
            save(import_texture(picture, maps, 'ORM'))
    for variant in names:
        folder = BASE + '/Characters/' + (family if variant == base else 'NPC/' + variant)
        name = 'SK_' + variant + '_Photoreal'
        installed = LIB.load_asset(folder + '/' + name)
        if installed is None:
            raise RuntimeError('Run the full character import first: missing ' + variant)
        materials = {str(slot.get_editor_property('material_slot_name')):slot.get_editor_property('material_interface')
                     for slot in installed.get_editor_property('materials')}
        physics = installed.get_editor_property('physics_asset')
        tag = 'DinkSource' if variant == base else 'DinkVariantOf'
        # A twin may carry a mesh of its own (variants.json row `geometry`: the FBX of each level under NPC/, same
        # slots, bones and counts as the base; Characters/Tools/maiden_looks.py). Its DinkVariantOf tag stays the
        # base's stamp, so the full `npcs` import still sees it as a copy of the current base.
        own = variants.get(variant, {}).get('geometry')
        if own:
            mesh = character_geometry(base, root, folder, name, dict(manifest, fbx=own['fbx']), reference)
            LIB.set_metadata_tag(mesh, 'DinkVariantOf', '|'.join(stamp_of(source / f) for f in manifest['fbx']))
        else:
            mesh = character_geometry(base, source, folder, name, manifest, reference, tag)
        if mesh.get_path_name() != folder + '/' + name + '.' + name:
            raise RuntimeError('Unexpected destination for ' + variant)
        slots = list(mesh.get_editor_property('materials'))
        if {str(slot.get_editor_property('material_slot_name')) for slot in slots} != set(materials):
            raise RuntimeError('Changed costume slots for ' + variant)
        for slot in slots:
            slot.set_editor_property('material_interface', materials[str(slot.get_editor_property('material_slot_name'))])
        mesh.set_editor_property('materials', slots)
        if physics is not None:
            mesh.set_editor_property('physics_asset', physics)
        count = unreal.SkeletalMeshEditorSubsystem.get_lod_count(mesh)
        if count != len(manifest['fbx']):
            raise RuntimeError('Missing detail levels on ' + variant)
        row = dict(mesh=mesh.get_path_name(), lods=count,
                   slots={key:m.get_path_name() for key,m in materials.items()},
                   skeleton=mesh.get_editor_property('skeleton').get_path_name())
        if variant == 'Dink':
            rig = json.loads(unreal.DinkCharacterArtLibrary.inspect_rig(mesh))
            moved = {m['name']: m['lod_moved_vertices'] for m in rig['morph_targets']}
            if len(rig['bones']) != manifest['bone_count']:
                raise RuntimeError('Dink bone count changed')
            for shape in ('Physique_Scrawny', 'Physique_Brawny', 'Face_Blink', 'Speech_Open', 'Speech_Round', 'Speech_Wide'):
                if len(moved.get(shape, ())) != count or min(moved[shape]) <= 0:
                    raise RuntimeError('Dink lost shape ' + shape)
            report['hero'].update(row, shape_keys=moved, bones=len(rig['bones']))
        else:
            report['npcs'][variant] = row
        save(mesh)


for costume in ('Maiden', 'Mother', 'Merchant', 'Peasant', 'Milder', 'Seth', 'Girl', 'King', 'Knight', 'OldMan'):
    if costume.lower() + '_fit' in ONLY:
        refit_costumes(costume)

# character_geometry writes the current mesh into report['hero']. Finish
# with the player when updating the player and costumes together.
if 'hero_fit' in ONLY:
    refit_costumes('Dink')


if 'npcs' in ONLY:
    NPC = PASS / 'Characters/NPC'
    report['npcs'] = {}
    # DINK_NPC_VARIANT=GnomeBlue[,..]: only these rows of variants.json are made, and the base characters are left as they are
    NPC_VARIANT_ONLY = {v.strip() for v in os.environ.get('DINK_NPC_VARIANT', '').split(',') if v.strip()}
    # DINK_NPC_BASE=Merchant[,..]: only these people and their twins (remove the twins' folders first, see below)
    NPC_BASE_ONLY = {v.strip() for v in os.environ.get('DINK_NPC_BASE', '').split(',') if v.strip()}
    for manifest_file in ([] if NPC_VARIANT_ONLY else sorted(NPC.glob('*/manifest.json'))):
        npc = manifest_file.parent.name
        if NPC_BASE_ONLY and npc not in NPC_BASE_ONLY:
            continue
        mesh = import_character(npc, manifest_file.parent, BASE + '/Characters/NPC/' + npc)
        report['npcs'][npc] = {'mesh': mesh.get_path_name(), 'bounds_cm': [round(v * 2, 1) for v in mesh.get_bounds().box_extent.to_tuple()]}
    for variant, row in json.loads((NPC / 'variants.json').read_text())['variants'].items():
        if NPC_VARIANT_ONLY and variant not in NPC_VARIANT_ONLY:
            continue
        if NPC_BASE_ONLY and row['base'].split('/')[-1] not in NPC_BASE_ONLY:
            continue
        source = BASE + '/Characters/' + row['base'] + '/' + row['base_asset']
        folder = BASE + '/Characters/NPC/' + variant
        target = folder + '/SK_' + variant + '_Photoreal'
        if not LIB.does_asset_exist(source):
            warn(f'npc variant {variant}: base {source} is not imported; skipped')
            continue
        base_stamp = LIB.get_metadata_tag(LIB.load_asset(source), 'DinkSource')
        mesh = LIB.load_asset(target) if LIB.does_asset_exist(target) else None
        if mesh is not None and LIB.get_metadata_tag(mesh, 'DinkVariantOf') != base_stamp:
            # the base was re-imported: the copy is stale. Deleting it here does not work (the deleted asset lingers in
            # memory and DuplicateAsset then refuses the path), so the folder has to go before the editor starts.
            raise RuntimeError(f'npc variant {variant} is a copy of an older {row["base"]}: remove Content/Dink/Photoreal/Characters/NPC/{variant} '
                               '(and every other variant folder of that base) and run the import again')
        if mesh is None:
            mesh = LIB.duplicate_asset(source, target)
            if mesh is None:
                raise RuntimeError(f'npc variant {variant}: could not copy {source} (remove Content/Dink/Photoreal/Characters/NPC/{variant} and run again)')
            LIB.set_metadata_tag(mesh, 'DinkVariantOf', base_stamp)
        slots = list(mesh.get_editor_property('materials'))
        for slot in slots:
            slot_key = str(slot.get_editor_property('material_slot_name')).split('.')[0]
            change = row['materials'].get(slot_key)
            if not change:
                continue
            masked = 'Hair' in slot_key or bool(change.get('masked'))      # 'masked': the twin's colour map carries alpha (the bare-headed merchant's Gear map hides the cap)
            tex = {role: import_texture(NPC / rel, folder + '/Textures', 'BCA' if (role == 'BC' and masked) else role)
                   for role, rel in change.get('textures', {}).items()}
            mi = instance(folder, 'MI_' + variant + '_PR_' + slot_key.split('_PR_')[-1], slot.get_editor_property('material_interface'), tex, change.get('scalars'))
            if change.get('tint'):
                EDIT.set_material_instance_vector_parameter_value(mi, 'Tint', unreal.LinearColor(change['tint'][0], change['tint'][1], change['tint'][2], 1.0))
                EDIT.update_material_instance(mi)
                save(mi)
            slot.set_editor_property('material_interface', mi)
        mesh.set_editor_property('materials', slots)
        save(mesh)
        report['npcs'][variant] = {'mesh': target, 'variant_of': source, 'bounds_cm': [round(v * 2, 1) for v in mesh.get_bounds().box_extent.to_tuple()]}

# DINK_PHOTOREAL_ONLY=npc_looks: only the trims of installed people, no geometry and no textures. For a twin the tint and
# the scalars of its variants.json rows go onto its own instances; for a base character of Characters/NPC the HAIR_LOOK
# row goes onto MI_<Name>_PR_Hair. DINK_NPC_LOOKS=MaidenBlue,Girl limits it (default: every twin, no base).
if 'npc_looks' in ONLY:
    NPC = PASS / 'Characters/NPC'
    pick = {s.strip() for s in os.environ.get('DINK_NPC_LOOKS', '').split(',') if s.strip()}
    rows = json.loads((NPC / 'variants.json').read_text())['variants']
    report['npc_looks'] = {}
    def trim(mi, tint, scalars):
        for k, v in (scalars or {}).items():
            EDIT.set_material_instance_scalar_parameter_value(mi, k, float(v))
        if tint:
            EDIT.set_material_instance_vector_parameter_value(mi, 'Tint', unreal.LinearColor(tint[0], tint[1], tint[2], 1.0))
        EDIT.update_material_instance(mi)
        save(mi)
    for name in sorted(pick or rows):
        if name in rows:
            for slot_key, change in rows[name]['materials'].items():
                path = BASE + '/Characters/NPC/' + name + '/MI_' + name + '_PR_' + slot_key.split('_PR_')[-1]
                if not LIB.does_asset_exist(path):
                    raise RuntimeError('npc_looks: missing ' + path)
                trim(LIB.load_asset(path), change.get('tint'), change.get('scalars'))
                report['npc_looks'][path] = {'tint': change.get('tint'), 'scalars': change.get('scalars')}
        elif name in HAIR_LOOK:
            path = BASE + '/Characters/NPC/' + name + '/MI_' + name + '_PR_Hair'
            if not LIB.does_asset_exist(path):
                raise RuntimeError('npc_looks: missing ' + path)
            trim(LIB.load_asset(path), HAIR_LOOK[name].get('tint'), HAIR_LOOK[name].get('scalars'))
            report['npc_looks'][path] = HAIR_LOOK[name]
        else:
            raise RuntimeError('npc_looks: no row for ' + name)

# DINK_PHOTOREAL_ONLY=hair_maps: only the hair atlases (Characters/Tools/brow_band.py paints their brow and lash strip)
# and eye pictures (eye_lid.py) that changed on disk go into the installed textures; meshes, materials and settings stay.
if 'hair_maps' in ONLY:
    report['hair_maps'] = []
    for picture in sorted([*(PASS / 'Characters').glob('**/Textures/T_*_PR_Hair_*.png'), *(PASS / 'Characters').glob('**/Textures/T_*_PR_Eyes_BC.png')]):
        family = picture.parent.parent.relative_to(PASS / 'Characters').as_posix()
        maps, role = BASE + '/Characters/' + family + '/Textures', picture.stem.split('_')[-1]
        if not LIB.does_asset_exist(maps + '/' + picture.stem):
            continue
        before = LIB.get_metadata_tag(LIB.load_asset(maps + '/' + picture.stem), 'DinkSource')
        if before != stamp_of(picture):
            save(import_texture(picture, maps, 'BCA' if role == 'BC' and '_Hair_' in picture.stem else role))
            report['hair_maps'].append(maps + '/' + picture.stem)

# ------------------------------------------------------------------------------------------- pillbug (round 6)
# DINK_PHOTOREAL_ONLY=pillbug: Creatures/Pillbug -> /Game/Dink/Photoreal/Creatures/Pillbug (SK_Pillbug_Photoreal on the
# existing 43-bone pillbug skeleton, behind dink.PhotorealPillbug; SM_Pillbug_Corpse_PR, the burst carcass). A rig that
# differs from /Game/Dink/Creatures/Pillbug/SK_Pillbug is reported, never forced.
if 'pillbug' in ONLY:
    PB = PASS / 'Creatures/Pillbug'
    folder = BASE + '/Creatures/Pillbug'
    tex_folder = folder + '/Textures'
    report['pillbug'] = {}
    try:
        reference_mesh = LIB.load_asset('/Game/Dink/Creatures/Pillbug/SK_Pillbug')
        if reference_mesh is None:
            raise RuntimeError('reference pillbug mesh missing')
        skeleton = reference_mesh.get_editor_property('skeleton')
        atlas = {role: import_texture(PB / f'Textures/T_Pillbug_Atlas_{role}.png', tex_folder, role) for role in ('BC', 'N', 'ORM')}
        gore = {role: import_texture(PB / f'Textures/T_Pillbug_Gore_{role}.png', tex_folder, role) for role in ('BC', 'N', 'ORM')}
        parent = surface_material(folder, 'M_Pillbug_PR', atlas, skeletal=True)
        materials = {n: instance(folder, n + '_PR', parent, atlas) for n in ('MI_Pillbug_Carapace', 'MI_Pillbug_Ochre', 'MI_Pillbug_Joints', 'MI_Pillbug_Eyes')}
        materials['MI_Pillbug_Gore'] = instance(folder, 'MI_Pillbug_Gore_PR', parent, gore)
        materials['MI_Pillbug_Gore_Procedural'] = materials['MI_Pillbug_Gore']   # the corpse FBX names its gore slot so; the manifest says MI_Pillbug_Gore
        # the carcass body: the same atlas with blood across the plates (sprites 141/143), and the pool as a ground decal
        bloody = dict(atlas, BC=import_texture(PB / 'Textures/T_Pillbug_Corpse_BC.png', tex_folder, 'BC'), ORM=import_texture(PB / 'Textures/T_Pillbug_Corpse_ORM.png', tex_folder, 'ORM'))
        for n in ('MI_Pillbug_Carapace', 'MI_Pillbug_Ochre', 'MI_Pillbug_Joints', 'MI_Pillbug_Eyes'):
            materials[n + '_Bloody'] = instance(folder, n + '_Bloody_PR', parent, bloody)
        pool = decal_material(folder, 'M_Pillbug_BloodPool_Decal', import_texture(PB / 'Textures/T_Pillbug_BloodPool_BC.png', tex_folder, 'BCA', wrap=False), roughness=0.45, specular=0.05)
        name = 'SK_Pillbug_Photoreal'
        target = folder + '/' + name
        fbx = [PB / f'Export/SK_Pillbug_LOD{i}.fbx' for i in range(3)]
        key = '|'.join(stamp_of(f) for f in fbx)
        mesh = LIB.load_asset(target) if LIB.does_asset_exist(target) else None
        if mesh is None or LIB.get_metadata_tag(mesh, 'DinkSource') != key:
            if mesh is not None:
                LIB.delete_asset(target)
                mesh = None
            options = unreal.FbxImportUI()
            for k, v in {'automated_import_should_detect_type': False, 'mesh_type_to_import': unreal.FBXImportType.FBXIT_SKELETAL_MESH,
                         'import_as_skeletal': True, 'import_mesh': True, 'import_materials': False, 'import_textures': False,
                         'import_animations': False, 'create_physics_asset': False}.items():
                options.set_editor_property(k, v)
            options.set_editor_property('skeleton', None)   # its own skeleton first; the native gate then decides
            data = options.skeletal_mesh_import_data
            for k, v in {'convert_scene': True, 'convert_scene_unit': True, 'import_uniform_scale': 1.0, 'update_skeleton_reference_pose': False,
                         'use_t0_as_ref_pose': False, 'import_mesh_lods': False, 'import_meshes_in_bone_hierarchy': True,
                         'normal_import_method': unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS}.items():
                data.set_editor_property(k, v)
            task = unreal.AssetImportTask()
            task.filename = str(fbx[0].resolve())
            task.destination_path = folder
            task.destination_name = name
            task.automated = True
            task.replace_existing = True
            task.save = False
            task.options = options
            task.factory = unreal.FbxFactory()
            TOOLS.import_asset_tasks([task])
            mesh = LIB.load_asset(target)
            if mesh is None:
                raise RuntimeError('pillbug import failed')
            rig = json.loads(unreal.DinkCharacterArtLibrary.inspect_rig(mesh))
            reference = json.loads(unreal.DinkCharacterArtLibrary.inspect_rig(reference_mesh))
            mine, theirs = {b['name'] for b in rig['bones']}, {b['name'] for b in reference['bones']}
            report['pillbug'].update({'bones': len(mine), 'reference_bones': len(theirs), 'bounds_size_cm': rig.get('bounds_size_cm'),
                                      'reference_bounds_size_cm': reference.get('bounds_size_cm')})
            if mine != theirs:
                report['pillbug']['bone_difference'] = {'only_new': sorted(mine - theirs), 'only_reference': sorted(theirs - mine)}
                raise RuntimeError('pillbug bones differ from the existing rig: ' + json.dumps(report['pillbug']['bone_difference']))
            if not unreal.DinkCharacterArtLibrary.assign_matching_skeleton(mesh, reference_mesh):
                raise RuntimeError('pillbug bind pose does not match the existing skeleton (native gate refused it)')
            for index, f in enumerate(fbx[1:], 1):
                if unreal.SkeletalMeshEditorSubsystem.import_lod(mesh, index, str(f.resolve())) != index:
                    raise RuntimeError(f'pillbug LOD{index} import failed')
            LIB.set_metadata_tag(mesh, 'DinkSource', key)
        slots = list(mesh.get_editor_property('materials'))
        for slot in slots:
            slot_key = str(slot.get_editor_property('material_slot_name')).split('.')[0]
            if slot_key not in materials:
                raise RuntimeError(f'pillbug: unknown material slot {slot_key}')
            slot.set_editor_property('material_interface', materials[slot_key])
        mesh.set_editor_property('materials', slots)
        save(mesh)
        report['pillbug'].update({'mesh': target, 'lods': unreal.SkeletalMeshEditorSubsystem.get_lod_count(mesh),
                                  'skeleton': mesh.get_editor_property('skeleton').get_path_name(),
                                  'slots': [str(s.get_editor_property('material_slot_name')) for s in slots]})
        corpse, changed = import_static([PB / f'Export/SM_Pillbug_Corpse_LOD{i}.fbx' for i in range(3)], folder, 'SM_Pillbug_Corpse_PR', True)
        assign_slots(corpse, materials, 'SM_Pillbug_Corpse_PR')
        save(corpse)
        box = corpse.get_bounding_box()
        report['pillbug']['corpse'] = {'mesh': folder + '/SM_Pillbug_Corpse_PR', 'lods': MESHES.get_lod_count(corpse), 'reimported': changed, 'pool_decal': pool.get_path_name(),
                                       'size_cm': [round(box.max.x - box.min.x, 1), round(box.max.y - box.min.y, 1), round(box.max.z - box.min.z, 1)]}
    except Exception as error:
        report['pillbug']['error'] = str(error)
        warn(f'pillbug not imported: {error}')

# ------------------------------------------------------------------------------------------- pig (gate 2 creatures)
# DINK_PHOTOREAL_ONLY=pig: Creatures/Pig -> /Game/Dink/Photoreal/Creatures/Pig/SK_Pig_Photoreal on the existing 26-bone pig
# skeleton (the clips of /Game/Dink/Creatures/Pig apply as they are). A rig that differs is reported, never forced.
if 'pig' in ONLY:
    PG = PASS / 'Creatures/Pig'
    folder = BASE + '/Creatures/Pig'
    tex_folder = folder + '/Textures'
    report['pig'] = {}
    try:
        reference_mesh = LIB.load_asset('/Game/Dink/Creatures/Pig/SK_Pig')
        if reference_mesh is None:
            raise RuntimeError('reference pig mesh missing')
        skeleton = reference_mesh.get_editor_property('skeleton')
        atlas = {r: import_texture(PG / f'Textures/T_Pig_Atlas_{r}.png', tex_folder, r) for r in ('BC', 'N', 'ORM')}
        cards = {r: import_texture(PG / f'Textures/T_Pig_BristleCards_{r}.png', tex_folder, 'BCA' if r == 'BC' else r) for r in ('BC', 'N', 'ORM')}
        parent = surface_material(folder, 'M_Pig_PR', atlas, skeletal=True)
        card_parent = surface_material(folder, 'M_Pig_BristleCards_PR', cards, skeletal=True, masked=True, two_sided=True, cards=True)
        materials = {n: instance(folder, n + '_PR', parent, atlas) for n in ('MI_Pig_Skin', 'MI_Pig_Muzzle', 'MI_Pig_Eye')}
        materials['MI_Pig_HornBristle'] = instance(folder, 'MI_Pig_HornBristle_PR', card_parent, cards)
        mesh, rig, slots = creature_mesh(PG, 'SK_Pig', folder, 'SK_Pig_Photoreal', skeleton, materials)
        reference = json.loads(unreal.DinkCharacterArtLibrary.inspect_rig(reference_mesh))
        mine, theirs = {b['name'] for b in rig['bones']}, {b['name'] for b in reference['bones']}
        if mine != theirs:
            raise RuntimeError('pig bones differ from the existing rig: ' + json.dumps({'only_new': sorted(mine - theirs), 'only_reference': sorted(theirs - mine)}))
        if mesh.get_editor_property('skeleton') != skeleton and not unreal.DinkCharacterArtLibrary.assign_matching_skeleton(mesh, reference_mesh):
            raise RuntimeError('pig bind pose does not match the existing skeleton (native gate refused it)')
        save(mesh)
        report['pig'].update({'mesh': folder + '/SK_Pig_Photoreal', 'skeleton': mesh.get_editor_property('skeleton').get_path_name(), 'bones': len(mine),
                              'bounds_size_cm': rig.get('bounds_size_cm'), 'reference_bounds_size_cm': reference.get('bounds_size_cm'),
                              'lods': unreal.SkeletalMeshEditorSubsystem.get_lod_count(mesh), 'slots': slots})
    except Exception as error:
        report['pig']['error'] = str(error)
        warn(f'pig not imported: {error}')

# ------------------------------------------------------------------------------------------- slime (gate 2 creatures)
# DINK_PHOTOREAL_ONLY=slime: Creatures/Slime -> /Game/Dink/Photoreal/Creatures/Slime. SK_Slime_PR (its own 10-bone rig), four
# clips, one material set per colour (blue, green, red) and, per colour, what a killed slime leaves: SM_Slime_Splat_<Colour>
# and its ground decal (sequences 661/663, 681/683, 701/703). The gel is opaque here: the see-through material of the
# source notes is not built, but light comes through it (subsurface shading; the colour is T_Slime_<Colour>_Glow of Tools/slime_opaque.py).
if 'slime' in ONLY:
    SL = PASS / 'Creatures/Slime'
    folder = BASE + '/Creatures/Slime'
    tex_folder = folder + '/Textures'
    report['slime'] = {}
    try:
        shared = {r: import_texture(SL / f'Textures/T_Slime_Blue_{r}.png', tex_folder, r) for r in ('N', 'ORM')}
        core_shared = {r: import_texture(SL / f'Textures/T_Slime_Core_Blue_{r}.png', tex_folder, r) for r in ('N', 'ORM')}
        wet = {r: import_texture(SL / f'Textures/T_Slime_Wet_{r}.png', tex_folder, 'BCA' if r == 'BC' else r) for r in ('BC', 'N', 'ORM')}
        sets = {}
        for colour in ('Blue', 'Green', 'Red'):
            # the opaque-gel colours (Tools/slime_opaque.py): the baked BC was made for a see-through gel and is pale when drawn opaque
            sets[colour] = (dict(shared, BC=import_texture(SL / f'Textures/T_Slime_{colour}_Opaque_BC.png', tex_folder, 'BC'), SSS=import_texture(SL / f'Textures/T_Slime_{colour}_Glow.png', tex_folder, 'SSS')),
                            dict(core_shared, BC=import_texture(SL / f'Textures/T_Slime_Core_{colour}_BC.png', tex_folder, 'BC')))
        parent = surface_material(folder, 'M_Slime_PR', sets['Blue'][0], skeletal=True)
        gel_parent = surface_material(folder, 'M_SlimeBody_PR', sets['Blue'][0], skeletal=True, shading='skin')
        film = surface_material(folder, 'M_SlimeFilm_PR', wet, skeletal=True, masked=True)      # the wet rim at the foot: its outer edge is cut by the picture's alpha
        materials = {'MI_Slime': instance(folder, 'MI_Slime_Blue_PR', gel_parent, sets['Blue'][0]),
                     'MI_Slime_Core': instance(folder, 'MI_Slime_Core_Blue_PR', parent, sets['Blue'][1]),
                     'MI_Slime_Wet': instance(folder, 'MI_Slime_Wet_PR', film, wet)}
        variants = {'Blue': {'MI_Slime': materials['MI_Slime'].get_path_name(), 'MI_Slime_Core': materials['MI_Slime_Core'].get_path_name()}}
        for colour in ('Green', 'Red'):
            shell = instance(folder, f'MI_Slime_{colour}_PR', gel_parent, sets[colour][0])
            core = instance(folder, f'MI_Slime_Core_{colour}_PR', parent, sets[colour][1])
            variants[colour] = {'MI_Slime': shell.get_path_name(), 'MI_Slime_Core': core.get_path_name()}
        slime, rig, slots = creature_mesh(SL, 'SK_Slime', folder, 'SK_Slime_PR', None, materials)
        skeleton = slime.get_editor_property('skeleton')
        save(skeleton); save(slime)
        report['slime'].update({'mesh': folder + '/SK_Slime_PR', 'skeleton': skeleton.get_path_name(), 'bones': len(rig['bones']),
                                'bounds_size_cm': rig.get('bounds_size_cm'), 'lods': unreal.SkeletalMeshEditorSubsystem.get_lod_count(slime),
                                'slots': slots, 'variants': variants})
        report['slime']['clips'] = creature_clips(SL, 'A_Slime', folder, 'AN_Slime', skeleton, (('Idle', True), ('Walk', True), ('Attack', False), ('Death', False)))
        splats = {}
        for colour in ('Blue', 'Green', 'Red'):
            mesh, changed = import_static([SL / 'Export/SM_Slime_Splat.fbx'], folder, f'SM_Slime_Splat_{colour}', True)
            # thrown gel: one wet colour (the atlas of the living slime does not map onto these blobs)
            gel = new_material(folder, f'M_SlimeGel_{colour}')
            tint = {'Blue': (0.02, 0.025, 0.12), 'Green': (0.12, 0.09, 0.008), 'Red': (0.06, 0.018, 0.010)}[colour]   # linear: the body colour of the sprite (red: the brown-red of 701/703)
            out(expr(gel, unreal.MaterialExpressionConstant3Vector, -400, 0, constant=unreal.LinearColor(tint[0], tint[1], tint[2], 1.0)), '', MP.MP_BASE_COLOR)
            out(expr(gel, unreal.MaterialExpressionConstant, -400, 200, r=0.12), '', MP.MP_ROUGHNESS)
            out(expr(gel, unreal.MaterialExpressionConstant, -400, 300, r=0.6), '', MP.MP_SPECULAR)
            EDIT.recompile_material(gel)
            save(gel)
            assign_slots(mesh, {'MI_Slime': gel}, f'SM_Slime_Splat_{colour}')
            save(mesh)
            # the splash pictures are lighter than the 1997 splatters (661, 681, 701/703) and their outer spatter thin: each colour is
            # pulled to its sprite's mean (linear ratio sprite / picture, darkened a third for the remaster's sunlight) and the spatter
            # made solid (15 Nov 2026 review; parameters of the same pictures, no new art). Blue, second pass: on grass the stain only
            # tinted the blade bases and read as a dark shadow, so it is lifted to the bright quarter of 661 (sRGB about 54,46,108) and
            # every spatter piece made opaque (gain 3)
            look = {'Red': dict(tint=(0.42, 0.62, 0.42), opacity_gain=1.8), 'Blue': dict(tint=(0.45, 0.4, 0.75), opacity_gain=3.0),
                    'Green': dict(tint=(0.43, 0.41, 0.06), opacity_gain=1.8)}[colour]
            decal = decal_material(folder, f'M_SlimeSplat_{colour}_Decal', import_texture(SL / f'Textures/T_SlimeSplat_{colour}_BC.png', tex_folder, 'BCA', wrap=False), roughness=0.5, **look)
            splats[colour] = {'mesh': folder + f'/SM_Slime_Splat_{colour}', 'decal': decal.get_path_name()}
        report['slime']['splats'] = splats
    except Exception as error:
        report['slime']['error'] = str(error)
        warn(f'slime not imported: {error}')

# ------------------------------------------------------------------------------------------- duck (gate 2 creatures)
# DINK_PHOTOREAL_ONLY=duck: Creatures/Duck -> /Game/Dink/Photoreal/Creatures/Duck. A first import: SK_Duck_PR brings its own
# 23-bone skeleton, SK_Duck_Headless_PR (the body that runs on after the first hit, dink.cpp duck_brain 12745-12775) is
# gated onto it, the nine clips are imported against it, SM_Duck_Head_PR is the severed head with its pool.
if 'duck' in ONLY:
    DK = PASS / 'Creatures/Duck'
    folder = BASE + '/Creatures/Duck'
    tex_folder = folder + '/Textures'
    report['duck'] = {}
    try:
        def dtex(stem, roles=('BC', 'N', 'ORM'), alpha=False):
            return {r: import_texture(DK / f'Textures/T_Duck_{stem}_{r}.png', tex_folder, 'BCA' if (alpha and r == 'BC') else r) for r in roles}
        atlas = dtex('Atlas')
        atlas_bloody = dict(atlas, **dtex('Atlas_Bloody', ('BC', 'ORM')))
        cards = dtex('FeatherCards', alpha=True)
        cards_bloody = dtex('FeatherCards_Bloody', alpha=True)
        gore = dtex('Gore')
        body_parent = surface_material(folder, 'M_Duck_PR', atlas, skeletal=True)
        # no vertex tint: the first colour layer of SK_Duck_LOD0 is not the feather tint (it drew the living duck's body near black at close range)
        card_parent = surface_material(folder, 'M_Duck_FeatherCards_PR', cards, skeletal=True, masked=True, two_sided=True, cards=True)
        gore_parent = surface_material(folder, 'M_Duck_Gore_PR', gore, skeletal=True, two_sided=True)
        materials = {n: instance(folder, n + '_PR', body_parent, atlas) for n in ('MI_Duck_Feather', 'MI_Duck_Bill', 'MI_Duck_Feet', 'MI_Duck_Eye')}
        materials['MI_Duck_Feather_Bloody'] = instance(folder, 'MI_Duck_Feather_Bloody_PR', body_parent, atlas_bloody)
        materials['MI_Duck_FeatherCards'] = instance(folder, 'MI_Duck_FeatherCards_PR', card_parent, cards)
        materials['MI_Duck_FeatherCards_Bloody'] = instance(folder, 'MI_Duck_FeatherCards_Bloody_PR', card_parent, cards_bloody)
        materials['MI_Duck_Gore'] = instance(folder, 'MI_Duck_Gore_PR', gore_parent, gore)
        # the painted white reflects like fresh snow and burned out in the sun: a white duck's feathers are nearer cream
        for feathers in ('MI_Duck_Feather', 'MI_Duck_FeatherCards', 'MI_Duck_Feather_Bloody'):
            EDIT.set_material_instance_vector_parameter_value(materials[feathers], 'Tint', unreal.LinearColor(0.66, 0.63, 0.56, 1))
            EDIT.update_material_instance(materials[feathers]); save(materials[feathers])

        duck, rig, slots = creature_mesh(DK, 'SK_Duck', folder, 'SK_Duck_PR', None, materials)
        skeleton = duck.get_editor_property('skeleton')
        bones = [b['name'] for b in rig['bones']]
        expected = ['root', 'pelvis', 'spine_01', 'spine_02', 'neck_01', 'neck_02', 'neck_03', 'head', 'jaw', 'wing_l', 'wingtip_l', 'wing_r', 'wingtip_r',
                    'tail_01', 'tail_02', 'thigh_l', 'calf_l', 'foot_l', 'toes_l', 'thigh_r', 'calf_r', 'foot_r', 'toes_r']
        if sorted(bones) != sorted(expected):
            raise RuntimeError('duck bones differ from the source rig: ' + json.dumps(sorted(set(bones) ^ set(expected))))
        size = rig.get('bounds_size_cm') or [0, 0, 0]
        save(skeleton); save(duck)
        report['duck'].update({'mesh': folder + '/SK_Duck_PR', 'skeleton': skeleton.get_path_name(), 'bones': len(bones), 'bounds_size_cm': size,
                               'lods': unreal.SkeletalMeshEditorSubsystem.get_lod_count(duck), 'slots': slots})
        headless, hrig, hslots = creature_mesh(DK, 'SK_Duck_Headless', folder, 'SK_Duck_Headless_PR', skeleton, materials)
        if headless.get_editor_property('skeleton') != skeleton:
            if not unreal.DinkCharacterArtLibrary.assign_matching_skeleton(headless, duck):
                raise RuntimeError('headless duck bind pose does not match the duck skeleton (native gate refused it)')
        save(headless)
        report['duck']['headless'] = {'mesh': folder + '/SK_Duck_Headless_PR', 'skeleton': headless.get_editor_property('skeleton').get_path_name(),
                                      'lods': unreal.SkeletalMeshEditorSubsystem.get_lod_count(headless), 'slots': hslots}
        clips = creature_clips(DK, 'A_Duck', folder, 'AN_Duck', skeleton, (('Idle', True), ('Walk', True), ('Run', True), ('Peck', False), ('Quack', False), ('Hit', False),
                               ('Death', False), ('HeadlessRun', True), ('HeadlessDeath', False), ('Scurry', True), ('HeadlessScurry', True)))
        report['duck']['clips'] = clips
        head, changed = import_static([DK / f'Export/SM_Duck_Head_LOD{i}.fbx' for i in range(3)], folder, 'SM_Duck_Head_PR', True)
        assign_slots(head, materials, 'SM_Duck_Head_PR')
        save(head)
        box = head.get_bounding_box()
        report['duck']['head'] = {'mesh': folder + '/SM_Duck_Head_PR', 'lods': MESHES.get_lod_count(head), 'reimported': changed,
                                  'size_cm': [round(box.max.x - box.min.x, 1), round(box.max.y - box.min.y, 1), round(box.max.z - box.min.z, 1)],
                                  'min_cm': [round(box.min.x, 1), round(box.min.y, 1), round(box.min.z, 1)]}
        # the head in flight: the same head without the pool it comes to lie in (sequences 121-129)
        flying, changed = import_static([DK / 'Export/SM_Duck_HeadFlying.fbx'], folder, 'SM_Duck_HeadFlying_PR', True)
        assign_slots(flying, materials, 'SM_Duck_HeadFlying_PR')
        save(flying)
        report['duck']['head_flying'] = {'mesh': folder + '/SM_Duck_HeadFlying_PR', 'reimported': changed}
        # shared gore: one drop of blood (instanced in flight) and two stains seen from above (deferred decals)
        GR = PASS / 'Creatures/Gore'
        gore_folder = BASE + '/Creatures/Gore'
        drop_mat = new_material(gore_folder, 'M_BloodDrop')
        drop_mat.set_editor_property('used_with_instanced_static_meshes', True)
        colour = expr(drop_mat, unreal.MaterialExpressionConstant3Vector, -400, 0, constant=unreal.LinearColor(0.045, 0.0008, 0.0012, 1.0))   # dark venous red: a brighter one reads pink in sunlight
        rough = expr(drop_mat, unreal.MaterialExpressionConstant, -400, 200, r=0.4)
        spec = expr(drop_mat, unreal.MaterialExpressionConstant, -400, 300, r=0.08)   # more, and the sky draws a pale rim round every drop
        out(colour, '', MP.MP_BASE_COLOR); out(rough, '', MP.MP_ROUGHNESS); out(spec, '', MP.MP_SPECULAR)
        EDIT.recompile_material(drop_mat)
        save(drop_mat)
        drop, changed = import_static([GR / 'Export/SM_BloodDrop.fbx'], gore_folder, 'SM_BloodDrop', True)
        assign_slots(drop, {'MI_BloodDrop': drop_mat}, 'SM_BloodDrop')
        save(drop)
        # roughness 0.5: a glossier stain mirrors the sky on grass blades and reads grey instead of red
        decals = {n: decal_material(gore_folder, f'M_{n}_Decal', import_texture(GR / f'Textures/T_{n}_BC.png', gore_folder + '/Textures', 'BCA', wrap=False), roughness=0.45, specular=0.05)
                  for n in ('BloodBurst', 'BloodPuddle')}
        # the burst's core gobbets (matt clotted red) and the feathers it throws (white, both sides)
        blob_mat = new_material(gore_folder, 'M_BloodBlob')
        blob_mat.set_editor_property('used_with_instanced_static_meshes', True)
        # matt and saturated: with roughness 0.38 / specular 0.3 the sunlit droplets read pink against sequence 164's dark red (15 Nov 2026 review)
        out(expr(blob_mat, unreal.MaterialExpressionConstant3Vector, -400, 0, constant=unreal.LinearColor(0.05, 0.0004, 0.0006, 1.0)), '', MP.MP_BASE_COLOR)
        out(expr(blob_mat, unreal.MaterialExpressionConstant, -400, 200, r=0.62), '', MP.MP_ROUGHNESS)
        out(expr(blob_mat, unreal.MaterialExpressionConstant, -400, 300, r=0.15), '', MP.MP_SPECULAR)
        EDIT.recompile_material(blob_mat)
        save(blob_mat)
        blob, changed = import_static([GR / 'Export/SM_BloodBlob.fbx'], gore_folder, 'SM_BloodBlob', True)
        assign_slots(blob, {'MI_BloodBlob': blob_mat}, 'SM_BloodBlob')
        save(blob)
        feather_mat = new_material(gore_folder, 'M_Feather')
        feather_mat.set_editor_property('used_with_instanced_static_meshes', True)
        feather_mat.set_editor_property('two_sided', True)
        out(expr(feather_mat, unreal.MaterialExpressionConstant3Vector, -400, 0, constant=unreal.LinearColor(0.80, 0.78, 0.72, 1.0)), '', MP.MP_BASE_COLOR)
        out(expr(feather_mat, unreal.MaterialExpressionConstant, -400, 200, r=0.7), '', MP.MP_ROUGHNESS)
        EDIT.recompile_material(feather_mat)
        save(feather_mat)
        feather, changed = import_static([GR / 'Export/SM_Feather.fbx'], gore_folder, 'SM_Feather', True)
        assign_slots(feather, {'MI_Feather': feather_mat}, 'SM_Feather')
        save(feather)
        report['duck']['gore'] = {'drop': gore_folder + '/SM_BloodDrop', 'blob': gore_folder + '/SM_BloodBlob', 'feather': gore_folder + '/SM_Feather',
                                  'decals': sorted(d.get_path_name() for d in decals.values())}
    except Exception as error:
        report['duck']['error'] = str(error)
        warn(f'duck not imported: {error}')

def corpse_lods(mesh):
    """Corpse meshes: three LODs at 100 / 50 / 25 % of the triangles, LOD1 from about 10 m and LOD2 from about 20 m (the play
    camera stays on LOD0), every material section kept. The convention of the perf pass (Scripts/add_kit_lods.py) for all corpses."""
    radius = max(1.0, float(mesh.get_bounds().sphere_radius))
    options = unreal.EditorScriptingMeshReductionOptions()
    options.set_editor_property('auto_compute_lod_screen_size', False)
    options.set_editor_property('reduction_settings', [unreal.EditorScriptingMeshReductionSettings(percent_triangles=percent, screen_size=size)
                                                       for percent, size in ((1.0, 1.0), (0.5, min(0.95, radius / 1000.0)), (0.25, min(0.9, radius / 2000.0)))])
    MESHES.set_lods_with_notification(mesh, options, True)
    return MESHES.get_lod_count(mesh)


# ------------------------------------------------------------------------------------------- monsters (gate 2 creatures)
# DINK_PHOTOREAL_ONLY=monsters (or any of bonca,slayer,dragon,giant,knight): the rigged monsters of PhotorealPass/Unclaimed
# -> /Game/Dink/Photoreal/Creatures/<Name>. Each brings its own skeleton, its clips (Unclaimed/tools/clips_bonca.py,
# clips_monsters.py; clips.json holds the measured stride speeds), its colour variants as material instances, and, for
# the bonca, the slayer and the stone giant, the body frozen in the last frame of the death clip (bonca and slayer with
# the blood-soaked textures of Unclaimed/tools/corpse_blood.py, each with its ground decal: the pool with thrown drops, or
# the giant's grit; its corpse is broken into blocks by clips_monsters.py). The dragon and the knight leave their corpse kit assets.
class AnySlot(dict):
    """One material for whatever slot name the FBX carries."""
    def __init__(self, material):
        super().__init__()
        self.material = material
    def __contains__(self, key):
        return True
    def __getitem__(self, key):
        return self.material


MONSTERS = (('bonca', 'bonca_gray', 'Bonca', ('Brown', 'Purple'), True, False),
            ('slayer', 'slayer', 'Slayer', (), True, False),
            ('dragon', 'dragon', 'Dragon', (), True, True),
            ('giant', 'stone_giant', 'Stone_Giant', (), True, False),
            ('knight', 'npc_knight_blue', 'Knight', ('Red', 'Silver'), False, False),
            ('goblin_hammer', 'goblin_hammer', 'Goblin_Hammer', (), True, False),
            ('goblin_horned', 'goblin_horned', 'Goblin_Horned', (), True, False),
            ('goblin_soldier', 'goblin_soldier', 'Goblin_Soldier', (), True, False))
for key, family, name, variants, corpse, two_sided in MONSTERS:
    if key not in ONLY and 'monsters' not in ONLY and not (key.startswith('goblin') and 'goblins' in ONLY):
        continue
    MD = PASS / 'Unclaimed' / family / name
    folder = BASE + '/Creatures/' + name.replace('_', '')
    tex_folder = folder + '/Textures'
    entry = report.setdefault('monsters', {}).setdefault(key, {})
    try:
        tex = {r: import_texture(MD / f'T_{name}_PR_{r}.png', tex_folder, r) for r in ('BC', 'N', 'ORM')}
        parent = surface_material(folder, f'M_{name}_PR', tex, skeletal=True, two_sided=two_sided, membrane=key == 'dragon')
        base = instance(folder, f'MI_{name}_PR', parent, tex)
        mesh, rig, slots = creature_mesh(MD, f'SK_{name}_PR', folder, f'SK_{name}_PR', None, AnySlot(base))
        skeleton = mesh.get_editor_property('skeleton')
        save(skeleton); save(mesh)
        entry.update({'mesh': folder + f'/SK_{name}_PR', 'skeleton': skeleton.get_path_name(), 'bones': len(rig['bones']), 'bounds_size_cm': rig.get('bounds_size_cm'),
                      'lods': unreal.SkeletalMeshEditorSubsystem.get_lod_count(mesh), 'slots': slots, 'material': base.get_path_name()})
        entry['variants'] = {v: instance(folder, f'MI_{name}_{v}_PR', parent, dict(tex, BC=import_texture(MD / f'T_{name}_PR_{v}_BC.png', tex_folder, 'BC'))).get_path_name()
                             for v in variants}
        meta = json.loads((MD / 'clips.json').read_text())
        clips = creature_clips(MD, f'A_{name}', folder, f'AN_{name}', skeleton, tuple((clip, bool(row.get('loop'))) for clip, row in meta.items()))
        for clip, row in meta.items():
            if clip in clips and 'speed_cm_s' in row:
                clips[clip]['speed_cm_s'] = row['speed_cm_s']
        if sorted(clips) != sorted(meta):
            raise RuntimeError(f'{name}: clips missing: ' + ', '.join(sorted(set(meta) - set(clips))))
        entry['clips'] = clips
        if corpse:
            soaked = (MD / f'T_{name}_PR_Corpse_BC.png').exists()
            ctex = dict(tex, BC=import_texture(MD / f'T_{name}_PR_Corpse_BC.png', tex_folder, 'BC'), ORM=import_texture(MD / f'T_{name}_PR_Corpse_ORM.png', tex_folder, 'ORM')) if soaked else tex
            # skeletal: the dying body wears it from the kill on (creatures.json material_from_corpse)
            cparent = surface_material(folder, f'M_{name}_Corpse_PR', ctex, skeletal=True, membrane=key == 'dragon')
            body, changed = import_static([MD / f'SM_{name}_Corpse_PR.fbx'], folder, f'SM_{name}_Corpse_PR', True)
            assign_slots(body, AnySlot(cparent), f'SM_{name}_Corpse_PR')
            corpse_lod_count = corpse_lods(body)
            save(body)
            box = body.get_bounding_box()
            entry['corpse'] = {'mesh': folder + f'/SM_{name}_Corpse_PR', 'reimported': changed, 'blood_soaked': soaked, 'lods': corpse_lod_count,
                               'size_cm': [round(box.max.x - box.min.x, 1), round(box.max.y - box.min.y, 1), round(box.max.z - box.min.z, 1)]}
            # what lies round the body, projected on the ground and the grass (the class row's corpse decal): the lobed
            # pool with its thrown drops (551-559, 645; Unclaimed/tools/corpse_blood.py), or the stone giant's dark grit (825)
            for kind, rough in (('BloodPool', 0.45), ('Grit', 0.9)):   # 0.12 read as wet paint in full sun
                picture = MD / f'T_{name}_PR_{kind}_BC.png'
                if picture.exists():
                    ground = decal_material(folder, f'M_{name}_{kind}_Decal', import_texture(picture, tex_folder, 'BCA', wrap=False), roughness=rough, specular=0.05 if kind == 'BloodPool' else None)
                    entry['corpse']['ground_decal'] = ground.get_path_name()
    except Exception as error:
        entry['error'] = str(error)
        warn(f'{key} not imported: {error}')

if 'fish' in ONLY:
    fish_source = PASS / 'Unclaimed/fish/Fish'
    fish_folder = BASE + '/Creatures/Fish'
    spec = json.loads((fish_source / 'Export/manifest.json').read_text())
    trout = report['fish'] = {}
    tex = {r: import_texture(fish_source / f'T_Fish_PR_{r}.png', fish_folder + '/Textures', r)
           for r in ('BC', 'N', 'ORM')}
    parent = surface_material(fish_folder, 'M_Fish_PR', tex, skeletal=True)
    silver = instance(fish_folder, 'MI_Fish_PR', parent, tex)
    EDIT.set_material_instance_vector_parameter_value(silver, 'Tint', unreal.LinearColor(.63, .74, .82, 1))
    EDIT.update_material_instance(silver)
    save(silver)
    gold = instance(fish_folder, 'MI_Fish_Gold_PR', parent, tex)
    EDIT.set_material_instance_vector_parameter_value(gold, 'Tint', unreal.LinearColor(1.22, .64, .218, 1))
    EDIT.update_material_instance(gold)
    save(gold)
    mesh, rig, slots = creature_mesh(fish_source, 'SK_Fish_PR', fish_folder, 'SK_Fish_PR', None, AnySlot(silver))
    skeleton = mesh.get_editor_property('skeleton')
    save(skeleton)
    save(mesh)
    clips = creature_clips(fish_source, 'A_Fish', fish_folder, 'AN_Fish', skeleton, [('Breach', False)])
    if abs(clips['Breach']['duration_s'] - spec['clip']['duration_s']) > .002:
        raise RuntimeError('Trout breach duration differs from fish1.c')
    trout.update(mesh=mesh.get_path_name(), skeleton=skeleton.get_path_name(), bones=len(rig['bones']),
                 lods=unreal.SkeletalMeshEditorSubsystem.get_lod_count(mesh), slots=slots, clips=clips, beach=[])
    if trout['lods'] != 3 or trout['bones'] != 7:
        raise RuntimeError(f'Unexpected fish rig or LOD count {trout}')
    for row in spec['props']:
        sources = [fish_source / 'Export' / f for f in row['lod_fbx']]
        body, changed = import_static(sources, fish_folder, row['name'], True)
        mat = {'MI_Fish_PR': silver, 'MI_Fish_Gold_PR': gold}[row['materials'][0]]
        assign_slots(body, AnySlot(mat), row['name'])
        save(body)
        box = body.get_bounding_box()
        dims = [getattr(box.max,k)-getattr(box.min,k) for k in ('x','y','z')]
        if MESHES.get_lod_count(body) != 3 or max(abs(a*100-b) for a,b in zip(row['dimensions_m'], dims)) > 1.5:
            raise RuntimeError(f'Wrong size or missing LOD on {body.get_name()}: {dims}')
        trout['beach'].append(dict(mesh=body.get_path_name(), size_cm=dims, lods=3, material=mat.get_path_name()))


    foam = new_material(fish_folder, 'M_TroutFoam_PR')
    bead = expr(foam, unreal.MaterialExpressionVertexColor, -550, 0)
    out(bead, '', MP.MP_BASE_COLOR)
    # Scattered skylight in the denser start of the spray. Keep the wet specular highlight.
    scatter = expr(foam, unreal.MaterialExpressionMultiply, -300, -210, const_b=.12)
    link(bead, '', scatter, 'A')
    out(scatter, '', MP.MP_EMISSIVE_COLOR)
    out(expr(foam, unreal.MaterialExpressionConstant, -400, 100, r=.115), '', MP.MP_ROUGHNESS)
    out(expr(foam, unreal.MaterialExpressionConstant, -400, 200, r=.79), '', MP.MP_SPECULAR)
    EDIT.set_base_material_usage(foam, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
    EDIT.recompile_material(foam)
    save(foam)
    trout['spray'] = []
    for row in spec['spray']:
        drops, _ = import_static([fish_source / 'Export' / row['fbx']], fish_folder, row['name'], True)
        assign_slots(drops, AnySlot(foam), row['name'])
        save(drops)
        trout['spray'].append(drops.get_path_name())

# DINK_PHOTOREAL_ONLY=ferryman: Unclaimed/ferryman/Ferryman -> /Game/Dink/Photoreal/Creatures/Ferryman. SK_Ferryman_PR (boat,
# gallows post, lantern, sweep and the hooded figure on one 15-bone rig of its own) and AN_Ferryman_Row, one stroke of 3.2 s
# (16 pictures x 200 ms, s7-hell.c). The lantern's holes and the embers come from the E map; the class row `ferryman` in
# creatures.json binds sequence 426.
if 'ferryman' in ONLY:
    fm_source = PASS / 'Unclaimed/ferryman/Ferryman'
    fm_folder = BASE + '/Creatures/Ferryman'
    fm_tex = {r: import_texture(fm_source / f'T_Ferryman_PR_{r}.png', fm_folder + '/Textures', 'BC' if r == 'E' else r) for r in ('BC', 'N', 'ORM', 'E')}
    fm_mat = new_material(fm_folder, 'M_Ferryman_PR')
    fm_bc = expr(fm_mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, -300, parameter_name='BC', texture=fm_tex['BC'], sampler_type=ST.SAMPLERTYPE_COLOR)
    fm_n = expr(fm_mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, 0, parameter_name='N', texture=fm_tex['N'], sampler_type=ST.SAMPLERTYPE_NORMAL)
    fm_orm = expr(fm_mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, 300, parameter_name='ORM', texture=fm_tex['ORM'], sampler_type=ST.SAMPLERTYPE_MASKS)
    fm_e = expr(fm_mat, unreal.MaterialExpressionTextureSampleParameter2D, -700, 600, parameter_name='E', texture=fm_tex['E'], sampler_type=ST.SAMPLERTYPE_COLOR)
    fm_gain = expr(fm_mat, unreal.MaterialExpressionScalarParameter, -700, 820, parameter_name='Glow', default_value=4.5)
    fm_time = expr(fm_mat, unreal.MaterialExpressionTime, -700, 900)
    # the candle behind the pierced iron: a slow breathing with a quick shiver on top, never below 70 %
    fm_glow = custom(fm_mat, -400, 600, 'float f = 0.86 + 0.09 * sin(T * 7.3) + 0.05 * sin(T * 23.1 + 1.7) * sin(T * 3.1); return E * G * f;', F3, ['E', 'G', 'T'], 'Candle flicker')
    link(fm_e, 'RGB', fm_glow, 'E'); link(fm_gain, '', fm_glow, 'G'); link(fm_time, '', fm_glow, 'T')
    out(fm_bc, 'RGB', MP.MP_BASE_COLOR); out(fm_n, 'RGB', MP.MP_NORMAL)
    out(fm_orm, 'R', MP.MP_AMBIENT_OCCLUSION); out(fm_orm, 'G', MP.MP_ROUGHNESS); out(fm_orm, 'B', MP.MP_METALLIC)
    out(fm_glow, '', MP.MP_EMISSIVE_COLOR)
    EDIT.set_base_material_usage(fm_mat, unreal.MaterialUsage.MATUSAGE_SKELETAL_MESH, True)
    EDIT.recompile_material(fm_mat)
    save(fm_mat)
    fm_mi = instance(fm_folder, 'MI_Ferryman_PR', fm_mat, fm_tex)
    mesh, rig, slots = creature_mesh(fm_source, 'SK_Ferryman_PR', fm_folder, 'SK_Ferryman_PR', None, AnySlot(fm_mi))
    skeleton = mesh.get_editor_property('skeleton')
    save(skeleton)
    save(mesh)
    clips = creature_clips(fm_source, 'A_Ferryman', fm_folder, 'AN_Ferryman', skeleton, [('Row', True)])
    if 'Row' not in clips or abs(clips['Row']['duration_s'] - 3.2) > .002:
        raise RuntimeError(f'Ferryman: the Row clip is missing or not 3.2 s ({clips})')
    report['ferryman'] = dict(mesh=mesh.get_path_name(), skeleton=skeleton.get_path_name(), bones=len(rig['bones']), slots=slots, clips=clips,
                              lods=unreal.SkeletalMeshEditorSubsystem.get_lod_count(mesh), bounds_cm=[round(v * 2, 1) for v in mesh.get_bounds().box_extent.to_tuple()])
    if report['ferryman']['lods'] != 3 or report['ferryman']['bones'] != 15:
        raise RuntimeError(f"Unexpected ferryman rig or LOD count {report['ferryman']}")

dest = ROOT / 'Saved/PhotorealPass/import_photoreal.json'
dest.parent.mkdir(parents=True, exist_ok=True)
dest.write_text(json.dumps(report, indent=2))
unreal.log(f"DINK PHOTOREAL IMPORT OK: {len(report['vegetation'])} vegetation meshes, {len(report['scatter'])} scatter meshes, {len(report['walls'])} wall modules, "
           f"hero {'yes' if report['hero'] else 'no'}, {len(report['warnings'])} warnings; report {dest}")
