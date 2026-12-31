"""Run inside UnrealEditor's Python commandlet via import_environment_materials.sh.

Photoreal pass environment materials (11 Nov 2026):
  /Game/Dink/Materials/Environment/M_Env_Terrain        master ground: four height-blended, world-aligned layers (mask RGB + remainder)
  /Game/Dink/Materials/Environment/MI_Env_Terrain_<L>   single-layer instances (dressed screens' meadow and earth)
  /Game/Dink/Materials/Environment/M_Env_Water          single-layer water (fitted ponds; needs depth behind it)
  /Game/Dink/Materials/Environment/M_Env_WaterFlat      opaque deep water for the 3 cm greybox water slabs
  /Game/Dink/Textures/Environment/T_Env_<L>_{BC,N,ORM,H,Macro}, T_Env_WaterNormal, T_Env_MaskLayerA, T_Env_MacroDefault
Layer catalogue: SourceAssets/Art/PhotorealPass/Environment/terrain_layers.json. The greybox importer
(DinkGreyboxAssets.cpp) instances M_Env_Terrain per screen; run this before Scripts/import_greybox.sh.
"""
import json
import sys
from pathlib import Path
import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
ENV = ROOT / 'SourceAssets/Art/PhotorealPass/Environment'
TERRAIN = ROOT / 'SourceAssets/Art/PhotorealPass/Terrain'
SHARED = ROOT / 'SourceAssets/Art/SharedMaterials/Textures/1024'
MATS = '/Game/Dink/Materials/Environment'
LIB = unreal.EditorAssetLibrary
EDIT = unreal.MaterialEditingLibrary
TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
MP = unreal.MaterialProperty
ST = unreal.MaterialSamplerType
WRAP = unreal.SamplerSourceMode.SSM_WRAP_WORLD_GROUP_SETTINGS
CLAMP = unreal.SamplerSourceMode.SSM_CLAMP_WORLD_GROUP_SETTINGS

CATALOGUE = json.loads((ENV / 'terrain_layers.json').read_text())
terrain_manifest = json.loads((TERRAIN / 'manifest.json').read_text()) if (TERRAIN / 'manifest.json').exists() else {'sets': []}
TERRAIN_SETS = {s['name']: s for s in terrain_manifest['sets']}


sys.path.insert(0,str(ROOT/'Scripts'))
from import_terrain_layer import import_texture, save as save_asset  # noqa: E402


def save(asset):
    if asset.get_path_name().startswith('/Game/'):
        save_asset(asset)


def layer_sources(name, row):
    if row['source'] == 'terrain':
        s = TERRAIN_SETS.get(row['set'])
        if s is None:
            return None
        files = {k: TERRAIN / v for k, v in s['files'].items() if k in ('BC', 'N', 'ORM', 'H', 'Macro', 'E')}
        return files, float(s['tile_size_m']) * float(row.get('tile_scale', 1.0))
    files = {k: SHARED / f"T_Shared_{row['set']}_{k}.png" for k in ('BC', 'N', 'ORM', 'H')}
    return files, float(row['tile_m'])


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


def scalar_param(mat, name, value, x, y, group='Terrain'):
    return expr(mat, unreal.MaterialExpressionScalarParameter, x, y, parameter_name=name, default_value=float(value), group=group)


def vector_param(mat, name, rgb, x, y, group='Water'):
    return expr(mat, unreal.MaterialExpressionVectorParameter, x, y, parameter_name=name,
                default_value=unreal.LinearColor(rgb[0], rgb[1], rgb[2], 1.0), group=group)


def tex_param(mat, name, texture, sampler, coords, x, y, source=WRAP):
    node = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, x, y, parameter_name=name, texture=texture,
                sampler_type=sampler, sampler_source=source, group='Layers')
    if coords is not None:
        link(coords, '', node, 'UVs')
    return node


def new_material(name):
    if not want(name):
        # built in the transient package and thrown away: the graph code below runs unchanged, nothing is saved
        return unreal.new_object(unreal.Material)
    path = MATS + '/' + name
    mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
    if mat is None:
        mat = TOOLS.create_asset(name, MATS, unreal.Material, unreal.MaterialFactoryNew())
    # The library call skips nodes while it deletes (it mutates the list it iterates): repeat until empty,
    # otherwise stale nodes survive a rebuild (a second single-layer water output fails the compile).
    for _ in range(64):
        if EDIT.get_num_material_expressions(mat) == 0:
            break
        EDIT.delete_all_material_expressions(mat)
    return mat


F1 = unreal.CustomMaterialOutputType.CMOT_FLOAT1
F2 = unreal.CustomMaterialOutputType.CMOT_FLOAT2
F3 = unreal.CustomMaterialOutputType.CMOT_FLOAT3
F4 = unreal.CustomMaterialOutputType.CMOT_FLOAT4
LAYERS = 'ABCD'   # the mask's RGB weigh A, B, C; D takes what they leave
# DINK_ENV_ONLY=M_Env_Terrain,M_Env_WaterShore: rebuild only the named master materials (their instances keep their
# parameters and follow the parent); everything else in the folder is left byte for byte as it is.
import os
ONLY = {n for n in os.environ.get('DINK_ENV_ONLY', '').split(',') if n}


def want(name):
    return not ONLY or name in ONLY


def weather_input(mat, name, x, y):
    # Separate collection so rebuilding water never invalidates the foliage and cloth shaders.
    path = MATS + '/MPC_Dink_Weather'
    if LIB.does_asset_exist(path):
        collection = LIB.load_asset(path)
    else:
        collection = TOOLS.create_asset('MPC_Dink_Weather', MATS, unreal.MaterialParameterCollection,
                                        unreal.MaterialParameterCollectionFactoryNew())
        params = []
        for key in ('Weather', 'MirrorEye', 'MirrorForward'):
            item = unreal.CollectionVectorParameter()
            item.set_editor_property('parameter_name', key)
            item.set_editor_property('default_value', unreal.LinearColor(0, 0, 0, 0))
            params.append(item)
        collection.set_editor_property('vector_parameters', params)
        save(collection)
    return expr(mat, unreal.MaterialExpressionCollectionParameter, x, y, collection=collection, parameter_name=name)


# ---------------------------------------------------------------------------------------------- textures
support = {
    'WaterNormal': import_texture(ENV / 'Textures/T_Env_WaterNormal.png', 'T_Env_WaterNormal', 'N'),
    'MaskLayerA': import_texture(ENV / 'Textures/T_Env_MaskLayerA.png', 'T_Env_MaskLayerA', 'Mask'),
    'MacroDefault': import_texture(ENV / 'Textures/T_Env_MacroDefault.png', 'T_Env_MacroDefault', 'Macro'),
    'Black': import_texture(ENV / 'Textures/T_Env_Black.png', 'T_Env_Black', 'E'),
}
layers = {}
for name, row in CATALOGUE['layers'].items():
    src = layer_sources(name, row)
    if src is None or not all(p.exists() for p in src[0].values()):
        unreal.log_warning(f'DINK ENV: layer {name} skipped (source set missing)')
        continue
    files, tile_m = src
    textures = {k: import_texture(p, f'T_Env_{name}_{k}', k) for k, p in files.items()}
    textures.setdefault('Macro', support['MacroDefault'])
    layers[name] = {'textures': textures, 'tile_cm': tile_m * 100.0, 'normal_strength': float(row.get('normal_strength', 1.0)),
                    'backlight': float(row.get('backlight', 0.0)), 'emissive': float(row.get('emissive', 0.0)),
                    'structured': 1.0 if row.get('structured') else 0.0,
                    'drift': 0.0 if row.get('structured') or row.get('drift') is False else 1.0}
if 'MeadowTurf' not in layers:
    raise RuntimeError('MeadowTurf layer is required as the default of M_Env_Terrain')

# ---------------------------------------------------------------------------------------------- terrain
BLACK = support['Black']
mat = new_material('M_Env_Terrain')
# Terrain instances also dress the forest bank in the fitted glade kit.
EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
default = layers['MeadowTurf']
wp = expr(mat, unreal.MaterialExpressionWorldPosition, -2600, 0)
xy = expr(mat, unreal.MaterialExpressionComponentMask, -2450, 0, r=True, g=True, b=False, a=False)
link(wp, '', xy, '')
depth = expr(mat, unreal.MaterialExpressionPixelDepth, -2600, -300)
far_start = scalar_param(mat, 'FarStartCm', 900, -2600, -220)
far_range = scalar_param(mat, 'FarRangeCm', 2600, -2600, -140)
far_max = scalar_param(mat, 'FarBlendMax', 0.72, -2600, -60)
far = custom(mat, -2300, -220, 'return saturate((Depth - Start) / max(Range, 1.0)) * MaxBlend;', F1,
             ['Depth', 'Start', 'Range', 'MaxBlend'], 'Far blend')
for n, pin in ((depth, 'Depth'), (far_start, 'Start'), (far_range, 'Range'), (far_max, 'MaxBlend')):
    link(n, '', far, pin)
far_scale = scalar_param(mat, 'FarTileScale', 0.173, -2600, 120)
macro_scale = scalar_param(mat, 'MacroTileScale', 0.118, -2600, 200)
# Meso breakup: a slow world-space warp of the near UVs so tile rows never line up over a field.
warp_uv = expr(mat, unreal.MaterialExpressionMultiply, -2450, 320, const_b=1.0 / 2300.0)
link(xy, '', warp_uv, 'A')
# Keep the displacement smooth even with the camera right above the turf.
# At full resolution each 4.5 cm texel can amplify compression steps into
# long streaks. Mip 3 gives a 36 cm grid. Only the noise lookup is filtered,
# so blades, gravel and earth retain their original material resolution.
warp_tex = expr(mat, unreal.MaterialExpressionTextureSample, -2300, 320, texture=support['MacroDefault'],
                sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=WRAP,
                mip_value_mode=unreal.TextureMipValueMode.TMVM_MIP_LEVEL, const_mip_value=3)
link(warp_uv, '', warp_tex, 'UVs')
warp_amount = scalar_param(mat, 'UVWarpCm', 24, -2300, 520)
warp = custom(mat, -2100, 320, 'return XY + (Noise.rg - 0.5) * 2.0 * Amount;', F2, ['XY', 'Noise', 'Amount'], 'Warped world XY')
link(xy, '', warp, 'XY'); link(warp_tex, 'RGB', warp, 'Noise'); link(warp_amount, '', warp, 'Amount')

S = {}
for i, L in enumerate(LAYERS):
    y = 700 + i * 1100
    tile = scalar_param(mat, f'Tile{L}Cm', default['tile_cm'], -2100, y, group='Layers')
    # Structured layers (boards, flagstones, cobbles, masonry, plaster): a laid pattern must stay straight and at one
    # scale, so the meso warp, the quarter-turned variant lookup and the far (5.8 x larger) lookup are off for them.
    structured = scalar_param(mat, f'Structured{L}', 0.0, -2100, y - 320, group='Layers')
    # Drift 0: the field-scale value drift and the dry, yellowed patches leave this layer alone (floors, snow, ice).
    drift = scalar_param(mat, f'Drift{L}', 1.0, -2100, y - 400, group='Layers')
    uv_src = custom(mat, -2050, y - 80, 'return lerp(W, XY, saturate(S));', F2, ['W', 'XY', 'S'], 'Warped or straight XY')
    link(warp, '', uv_src, 'W'); link(xy, '', uv_src, 'XY'); link(structured, '', uv_src, 'S')
    uv = expr(mat, unreal.MaterialExpressionDivide, -1950, y)
    link(uv_src, '', uv, 'A'); link(tile, '', uv, 'B')
    uv_plain = expr(mat, unreal.MaterialExpressionDivide, -1950, y + 80)
    link(xy, '', uv_plain, 'A'); link(tile, '', uv_plain, 'B')
    uv_far = expr(mat, unreal.MaterialExpressionMultiply, -1800, y + 80)
    link(uv_plain, '', uv_far, 'A'); link(far_scale, '', uv_far, 'B')
    # second, quarter-turned and rescaled lookup of the same tile: blended in by noise so no row of tiles lines up
    uv_var = custom(mat, -1800, y + 240, 'return UV.yx * 0.87 + float2(0.37, 0.61);', F2, ['UV'], 'Variant UV')
    link(uv_plain, '', uv_var, 'UV')
    uv_macro = expr(mat, unreal.MaterialExpressionMultiply, -1800, y + 160)
    link(uv_plain, '', uv_macro, 'A'); link(macro_scale, '', uv_macro, 'B')
    t = default['textures']
    S[L] = {
        'BC': tex_param(mat, f'BC{L}', t['BC'], ST.SAMPLERTYPE_COLOR, uv, -1600, y),
        'Far': tex_param(mat, f'BC{L}', t['BC'], ST.SAMPLERTYPE_COLOR, uv_far, -1600, y + 180),
        'Var': tex_param(mat, f'BC{L}', t['BC'], ST.SAMPLERTYPE_COLOR, uv_var, -1600, y + 270),
        'UV': uv_plain,
        'E': tex_param(mat, f'E{L}', BLACK, ST.SAMPLERTYPE_MASKS, uv, -1600, y + 990),
        'ES': scalar_param(mat, f'EmissiveStrength{L}', 0.0, -1600, y - 240, group='Layers'),
        'BL': scalar_param(mat, f'Backlight{L}', default['backlight'] if L == 'A' else 0.0, -1600, y - 160, group='Layers'),
        'N': tex_param(mat, f'N{L}', t['N'], ST.SAMPLERTYPE_NORMAL, uv, -1600, y + 360),
        'ORM': tex_param(mat, f'ORM{L}', t['ORM'], ST.SAMPLERTYPE_MASKS, uv, -1600, y + 540),
        'H': tex_param(mat, f'H{L}', t['H'], ST.SAMPLERTYPE_LINEAR_GRAYSCALE, uv, -1600, y + 720),
        'Macro': tex_param(mat, f'Macro{L}', t['Macro'], ST.SAMPLERTYPE_MASKS, uv_macro, -1600, y + 900),
        'NS': scalar_param(mat, f'NormalStrength{L}', default['normal_strength'], -1600, y - 80, group='Layers'),
        'St': structured, 'Dr': drift,
        # per-layer colour multiplier (white = unchanged): the presentation layer multiplies the meadow layer under the
        # grass carpet toward the grass colour (environment.json grass.ground_tint, UDinkEnvironmentSubsystem)
        'Tint': expr(mat, unreal.MaterialExpressionVectorParameter, -1600, y - 480, parameter_name=f'Tint{L}',
                     default_value=unreal.LinearColor(1.0, 1.0, 1.0, 1.0), group='Layers'),
    }
structured4 = custom(mat, -1300, -1500, 'return saturate(float4(A, B, C, D));', F4, ['A', 'B', 'C', 'D'], 'Structured layers')
drift4 = custom(mat, -1300, -1600, 'return saturate(float4(A, B, C, D));', F4, ['A', 'B', 'C', 'D'], 'Drifting layers')
for L in LAYERS:
    link(S[L]['St'], '', structured4, L); link(S[L]['Dr'], '', drift4, L)
fine_uv = expr(mat, unreal.MaterialExpressionMultiply, -2450, -1000, const_b=1.0 / 700.0)
link(xy, '', fine_uv, 'A')
fine_tex = expr(mat, unreal.MaterialExpressionTextureSample, -2300, -1000, texture=support['MacroDefault'],
                sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=WRAP)
link(fine_uv, '', fine_tex, 'UVs')
wz = expr(mat, unreal.MaterialExpressionComponentMask, -2450, 80, r=False, g=False, b=True, a=False)
link(wp, '', wz, '')
tc = expr(mat, unreal.MaterialExpressionTextureCoordinate, -2100, -500)
# The mask's texels hold the layer weights at points spread from edge to edge of the screen (texel 0 on the west/north
# edge, the last texel on the east/south edge; the world export's natural outlines, Scripts/ground_layer_fields.py),
# so two screens hold the same weights along their shared border and a path or a field edge runs on across it. The
# outlines are bent and rounded in the export; the small warp here only breaks up the bilinear lookup and fades out
# toward the screen's rim (RimFade, in UV), where the two screens must agree.
mask_warp = scalar_param(mat, 'MaskWarp', 0.006, -2100, -420)
mask_uv = custom(mat, -1900, -500, '''
float2 t = saturate(UV);
float rim = saturate(min(min(t.x, 1.0 - t.x), min(t.y, 1.0 - t.y)) / max(RimFade, 1e-4));
float2 w = saturate(t + ((Noise.gb - 0.5) * 2.0 * Amount + (Fine.rg - 0.5) * 2.0 * FineAmount) * rim);
float2 size = max(float2(TexelsX, TexelsY), 2.0);
return (w * (size - 1.0) + 0.5) / size;''', F2,
                 ['UV', 'Noise', 'Amount', 'Fine', 'FineAmount', 'RimFade', 'TexelsX', 'TexelsY'], 'Warped edge-aligned mask UV')
link(fine_tex, 'RGB', mask_uv, 'Fine'); link(scalar_param(mat, 'MaskWarpFine', 0.004, -2100, -340), '', mask_uv, 'FineAmount')
link(tc, '', mask_uv, 'UV'); link(warp_tex, 'RGB', mask_uv, 'Noise'); link(mask_warp, '', mask_uv, 'Amount')
link(scalar_param(mat, 'MaskRimFade', 0.05, -2100, -260), '', mask_uv, 'RimFade')
link(scalar_param(mat, 'MaskTexelsX', 96.0, -2100, -180), '', mask_uv, 'TexelsX')
link(scalar_param(mat, 'MaskTexelsY', 64.0, -2100, -100), '', mask_uv, 'TexelsY')
mask = tex_param(mat, 'LayerMask', support['MaskLayerA'], ST.SAMPLERTYPE_MASKS, mask_uv, -1600, -500, source=CLAMP)
# Edge breakup (23 Dec): two more looks at the noise (2.6 m and 0.9 m repeats) push each loose layer's height up and down
# on its own pattern, so the outline between two layers frays over the whole width of the mask's feather instead of
# following the mask's smooth contour. Structured layers (floors, cobbles) keep their laid edge.
edge_uv = expr(mat, unreal.MaterialExpressionMultiply, -2450, -1200, const_b=1.0 / 263.0)
link(xy, '', edge_uv, 'A')
edge_tex = expr(mat, unreal.MaterialExpressionTextureSample, -2300, -1200, texture=support['MacroDefault'],
                sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=WRAP)
link(edge_uv, '', edge_tex, 'UVs')
edge_uv2 = custom(mat, -2450, -1400, 'return XY.yx / 91.0 + float2(0.31, 0.77);', F2, ['XY'], 'Fine edge UV')
link(xy, '', edge_uv2, 'XY')
edge_tex2 = expr(mat, unreal.MaterialExpressionTextureSample, -2300, -1400, texture=support['MacroDefault'],
                 sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=WRAP)
link(edge_uv2, '', edge_tex2, 'UVs')
edge_break = scalar_param(mat, 'EdgeBreak', 0.9, -1300, -660)
blend_k = scalar_param(mat, 'HeightBlend', 0.55, -1300, -420)
blend_depth = scalar_param(mat, 'HeightBlendDepth', 0.12, -1300, -340)
weights = custom(mat, -1100, -500, '''
float4 w = float4(max(Mask, 0.0), 0.0);
// the fourth layer takes what the three mask channels leave (0 on a mask of up to three layers; the small
// rounding remainder of an 8-bit mask falls under the height blend's depth and never shows)
w.w = saturate(1.0 - (w.x + w.y + w.z));
if (Patch > 0.0)
{
    // procedural worn-ground mask (authored earth meshes): layer B grows in patches on level ground
    float n = Fine.g * 0.6 + Fine.b * 0.4;
    float p = saturate((n - (1.0 - Patch)) * 5.0) * saturate((Z + 14.0) / 10.0);
    // layer C (pond mud) takes over below the rim, with a noisy upper edge
    float mud = saturate((-Z - 6.0 - n * 14.0) / 12.0);
    w = float4((1.0 - p) * (1.0 - mud), p * (1.0 - mud), mud, 0.0);
}
w /= max(w.x + w.y + w.z + w.w, 1e-3);
float4 h = float4(HA, HB, HC, HD);
// each loose layer rides its own noise, so a boundary frays into tongues and islets inside the mask's feather
float4 e = float4(Edge.r, Edge.g, Edge.b, 1.0 - Edge.r) * 0.62 + float4(Edge2.g, Edge2.b, Edge2.r, 1.0 - Edge2.g) * 0.38 - 0.5;
h += e * EdgeBreak * (1.0 - St);
float4 v = saturate(w * 3.0) * max(w + h * K, 0.0);
float m = max(max(v.x, v.y), max(v.z, v.w)) - Depth;
float4 r = max(v - m, 0.0);
return r / max(r.x + r.y + r.z + r.w, 1e-4);''', F4, ['Mask', 'HA', 'HB', 'HC', 'HD', 'K', 'Depth', 'Patch', 'Fine', 'Z', 'Edge', 'Edge2', 'EdgeBreak', 'St'], 'Height-blended layer weights')
link(edge_tex, 'RGB', weights, 'Edge'); link(edge_tex2, 'RGB', weights, 'Edge2'); link(edge_break, '', weights, 'EdgeBreak')
link(structured4, '', weights, 'St')
link(scalar_param(mat, 'ProcPatch', 0.0, -1300, -580), '', weights, 'Patch'); link(fine_tex, 'RGB', weights, 'Fine'); link(wz, '', weights, 'Z')
link(mask, 'RGB', weights, 'Mask')
for L in LAYERS:
    link(S[L]['H'], 'R', weights, 'H' + L)
link(blend_k, '', weights, 'K'); link(blend_depth, '', weights, 'Depth')

# Wetness: below a waterline height (authored pond banks) and near the shore of the mask's alpha.
wet = custom(mat, -1100, -760, '''
float wz = saturate((WetZ - Z) / max(Range, 1.0));
float ws = Shore * smoothstep(0.74, 0.5, A);
// A thin film forms first in the low parts of the existing world-space noise.
// Keep the authored waterline, frozen layers and vertical faces independent of rain.
float pooling = smoothstep(0.32, 0.67, Macro.g * 0.72 + Fine.r * 0.28);
float film = Climate.y * (0.46 + 0.54 * pooling) * smoothstep(0.55, 0.96, Up.z);
return saturate(max(max(wz, ws), film * (1.0 - saturate(Snow + Ice))));''', F1,
             ['Z', 'WetZ', 'Range', 'Shore', 'A', 'Macro', 'Fine', 'Climate', 'Up', 'Snow', 'Ice'], 'Wetness')
link(warp_tex, 'RGB', wet, 'Macro'); link(fine_tex, 'RGB', wet, 'Fine')
link(weather_input(mat, 'Weather', -1500, -1200), '', wet, 'Climate')
link(wz, '', wet, 'Z'); link(scalar_param(mat, 'WetZ', -1000000.0, -1300, -840), '', wet, 'WetZ')
link(scalar_param(mat, 'WetRangeCm', 25.0, -1300, -760), '', wet, 'Range')
link(scalar_param(mat, 'ShoreWet', 1.0, -1300, -680), '', wet, 'Shore'); link(mask, 'A', wet, 'A')
# Foliage transmission: looking towards the sun, grass lights up instead of turning into a dark matte sheet.
cam = expr(mat, unreal.MaterialExpressionCameraVectorWS, -1300, -1000)
sun = expr(mat, unreal.MaterialExpressionSkyAtmosphereLightDirection, -1300, -920)
backlight = custom(mat, -1100, -960, 'return pow(saturate(dot(-normalize(Cam), normalize(Sun))), 3.0) * dot(float4(BA, BB, BC, BD), W);', F1,
                   ['Cam', 'Sun', 'BA', 'BB', 'BC', 'BD', 'W'], 'Backlight')
link(cam, '', backlight, 'Cam'); link(sun, '', backlight, 'Sun'); link(weights, '', backlight, 'W')
for L in LAYERS:
    link(S[L]['BL'], '', backlight, 'B' + L)
# Snow (23 Dec): the layers that take no field drift, are not laid and not glossy are the snow layers (Snow,
# SnowTrampled). They get what a scan tile cannot carry: wind drift (long soft swells across the field, shaded through
# the normal and a cool tint in the hollows), a grey icy crust where the snow thins out against other ground, and
# sun glints close to the camera.
snow_w = custom(mat, -1100, -1820, 'return saturate(dot(W, (1.0 - Dr) * (1.0 - St)) * (1.0 - saturate(dot(W, Gl))));', F1,
                ['W', 'Dr', 'St', 'Gl'], 'Snow weight')
snow_uv = custom(mat, -2450, -1600, '''
// swells run across the wind (map north-west): 15 m along the crest, 4 m across
float2 r = float2(XY.x * 0.906 + XY.y * 0.423, -XY.x * 0.423 + XY.y * 0.906);
return r / float2(1500.0, 420.0);''', F2, ['XY'], 'Snow drift UV')
link(xy, '', snow_uv, 'XY')
snow_tex = expr(mat, unreal.MaterialExpressionTextureSample, -2300, -1600, texture=support['MacroDefault'],
                sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=WRAP,
                mip_value_mode=unreal.TextureMipValueMode.TMVM_MIP_LEVEL, const_mip_value=2)
link(snow_uv, '', snow_tex, 'UVs')
snow_drift = scalar_param(mat, 'SnowDrift', 1.0, -1300, -1900)
snow_sparkle = scalar_param(mat, 'SnowSparkle', 1.0, -1300, -1980)
macro_strength = scalar_param(mat, 'MacroStrength', 0.4, -1300, -200)
# Glossy sheets (lake ice): a set whose ORM blue channel is 1 (metallic is not an output here; every other set has 0).
# Such a layer keeps its own low roughness (no roughness floor, no macro or far roughening), gets full specular, and
# loses what belongs to loose ground: the far (5.8 x larger) lookup, the macro value drift and the close detail normal.
gloss4 = custom(mat, -1300, -1700, 'return saturate(float4(OA.b, OB.b, OC.b, OD.b));', F4, ['OA', 'OB', 'OC', 'OD'], 'Glossy layers')
for L in LAYERS:
    link(S[L]['ORM'], 'RGB', gloss4, 'O' + L)
gloss = custom(mat, -1100, -1700, 'return saturate(dot(W, G));', F1, ['W', 'G'], 'Gloss weight')
link(weights, '', gloss, 'W'); link(gloss4, '', gloss, 'G')
link(weights, '', snow_w, 'W'); link(drift4, '', snow_w, 'Dr'); link(structured4, '', snow_w, 'St'); link(gloss4, '', snow_w, 'Gl')
# Field-scale variation (one repeat per 110 m): value drift and patches of drier, yellower ground.
big_uv = expr(mat, unreal.MaterialExpressionMultiply, -2450, -700, const_b=1.0 / 11000.0)
link(xy, '', big_uv, 'A')
big_tex = expr(mat, unreal.MaterialExpressionTextureSample, -2300, -700, texture=support['MacroDefault'],
               sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=WRAP)
link(big_uv, '', big_tex, 'UVs')
big_strength = scalar_param(mat, 'FieldVariation', 0.3, -2300, -900)
dry_amount = scalar_param(mat, 'FieldDryness', 0.3, -2300, -820)
color = custom(mat, -900, 0, '''
float vmix = smoothstep(0.35, 0.65, Fine.r);
float4 fr = 1.0 - St;   // 0 for a structured layer: one lookup, straight and at one scale
float4 ff = fr * (1.0 - Gl);   // a glossy sheet keeps its fine cracks at their size: no far lookup
float3 ca = lerp(lerp(BCA, VA, vmix * fr.x), FA, Far * ff.x), cb = lerp(lerp(BCB, VB, vmix * fr.y), FB, Far * ff.y), cc = lerp(lerp(BCC, VC, vmix * fr.z), FC, Far * ff.z);
float3 cd = lerp(lerp(BCD, VD, vmix * fr.w), FD, Far * ff.w);
ca *= TA; cb *= TB; cc *= TC; cd *= TD;
float loose = dot(W, Dr);   // field-scale drift and dry patches belong to open ground, not to a floor or to snow
float3 k = float3(0.5, 0.32, 0.18);
float4 m = (float4(dot(MA, k), dot(MB, k), dot(MC, k), dot(MD, k)) * 2.0 - 1.0) * (1.0 - Gl);
// value drift plus a slight warm/cool drift, strongest in the largest octave
float3 warm = float3(1.0, 0.9, 0.72);
ca *= 1.0 + Strength * m.x * warm; cb *= 1.0 + Strength * m.y * warm; cc *= 1.0 + Strength * m.z * warm; cd *= 1.0 + Strength * m.w * warm;
float3 c = max(ca * W.x + cb * W.y + cc * W.z + cd * W.w, 0.0);
c *= 1.0 + BigStrength * loose * (Big.r * 2.0 - 1.0);
float lum = dot(c, float3(0.3, 0.59, 0.11));
float dry = Dry * loose * smoothstep(0.45, 0.8, Big.g * 0.7 + Big.b * 0.3);
c = lerp(c, lum * float3(1.16, 1.04, 0.74), dry);
c *= 1.0 + BL * float3(0.85, 1.0, 0.4);
c *= lerp(1.0, 0.58, Wet);   // 0.68 until 23 Dec: the damp band along a pond stayed a pale kerb
// snow: cool blue in the hollows between the wind swells, a touch of warmth on the crests; where it thins out against
// other ground (its weight between none and all) a grey, half-thawed crust
float swell = SnowN.g * 0.65 + SnowN.b * 0.35;
c = lerp(c, c * lerp(float3(0.74, 0.85, 1.0), float3(1.03, 1.015, 1.0), smoothstep(0.30, 0.70, swell)), SnowW * SnowDrift);
float crust = saturate(SnowW * (1.0 - SnowW) * 4.0);
c = lerp(c, c * float3(0.70, 0.76, 0.83), crust * 0.7);
c *= Tint;
if (HRange > 0.0) c = lerp(c, c * HTint, saturate(Z / HRange));
return c;''', F3,
               ['BCA', 'BCB', 'BCC', 'BCD', 'FA', 'FB', 'FC', 'FD', 'MA', 'MB', 'MC', 'MD', 'W', 'Far', 'Strength', 'Big', 'BigStrength', 'Dry',
                'VA', 'VB', 'VC', 'VD', 'Fine', 'BL', 'Wet', 'Tint', 'HTint', 'HRange', 'Z', 'St', 'Dr', 'TA', 'TB', 'TC', 'TD', 'Gl',
                'SnowW', 'SnowN', 'SnowDrift'], 'Layer colour')
link(snow_w, '', color, 'SnowW'); link(snow_tex, 'RGB', color, 'SnowN'); link(snow_drift, '', color, 'SnowDrift')
for L in LAYERS:
    link(S[L]['Tint'], '', color, 'T' + L)
link(structured4, '', color, 'St'); link(drift4, '', color, 'Dr'); link(gloss4, '', color, 'Gl')
link(fine_tex, 'RGB', color, 'Fine'); link(backlight, '', color, 'BL'); link(wet, '', color, 'Wet'); link(wz, '', color, 'Z')
link(vector_param(mat, 'Tint', (1.0, 1.0, 1.0), -1300, -1160, group='Terrain'), '', color, 'Tint')
link(vector_param(mat, 'HeightTint', (1.0, 1.0, 1.0), -1300, -1320, group='Terrain'), '', color, 'HTint')
link(scalar_param(mat, 'HeightTintRangeCm', 0.0, -1300, -1080), '', color, 'HRange')
for L in LAYERS:
    link(S[L]['Var'], 'RGB', color, 'V' + L)
link(big_tex, 'RGB', color, 'Big'); link(big_strength, '', color, 'BigStrength'); link(dry_amount, '', color, 'Dry')
for L in LAYERS:
    link(S[L]['BC'], 'RGB', color, 'BC' + L); link(S[L]['Far'], 'RGB', color, 'F' + L); link(S[L]['Macro'], 'RGB', color, 'M' + L)
link(weights, '', color, 'W'); link(far, '', color, 'Far'); link(macro_strength, '', color, 'Strength')
out(color, '', MP.MP_BASE_COLOR)

vnormal = expr(mat, unreal.MaterialExpressionVertexNormalWS, -1300, 400)
link(vnormal, '', wet, 'Up'); link(snow_w, '', wet, 'Snow'); link(gloss, '', wet, 'Ice')
wp_rel = expr(mat, unreal.MaterialExpressionWorldPosition, -1300, 480,
              world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE)
normal = custom(mat, -900, 400, '''
float3 n = NA * float3(SA, SA, 1.0) * W.x + NB * float3(SB, SB, 1.0) * W.y + NC * float3(SC, SC, 1.0) * W.z + N4 * float3(S4, S4, 1.0) * W.w;
n.xy += ND.xy * DS * (1.0 - saturate(Depth / 450.0)) * (1.0 - dot(W, St)) * (1.0 - Gl);
n.xy *= (1.0 - Far * 0.55) * (1.0 - 0.5 * Wet);
// wind swells in the snow: the two noise channels stand in for the slope along and across the crest
n.xy += (SnowN.rg - 0.5) * float2(0.85, 0.36) * SnowW * SnowDrift;
n = normalize(n);
// Geometric normal from the surface itself: the authored pond banks carry unusable shading
// normals (they rendered black under any sun that was not behind them). Ground always faces up.
float3 g = cross(ddx(WP), ddy(WP));
float3 nv = dot(g, g) > 1e-12 ? normalize(g) : float3(0.0, 0.0, 1.0);
nv = nv.z < 0.0 ? -nv : nv;
float3 vn = dot(VN, VN) > 1e-4 ? normalize(VN) : nv;
nv = vn.z > 0.35 && dot(vn, nv) > 0.8 ? vn : nv;  // keep smooth vertex normals where they agree
float3 t = float3(1.0, 0.0, 0.0) - nv * nv.x;
t = dot(t, t) > 1e-4 ? normalize(t) : float3(0.0, 1.0, 0.0);
float3 b = cross(nv, t);
// world-aligned UVs: U = +X, V = +Y; green of the (DirectX-convention) sample points towards -V
return normalize(t * n.x - b * n.y + nv * n.z);''', F3, ['NA', 'NB', 'NC', 'N4', 'SA', 'SB', 'SC', 'S4', 'W', 'Far', 'VN', 'WP', 'ND', 'DS', 'Depth', 'Wet', 'St', 'Gl',
                 'SnowW', 'SnowN', 'SnowDrift'], 'World normal')
link(snow_w, '', normal, 'SnowW'); link(snow_tex, 'RGB', normal, 'SnowN'); link(snow_drift, '', normal, 'SnowDrift')
link(structured4, '', normal, 'St'); link(gloss, '', normal, 'Gl')
# close-range detail normal: layer A's own normal map at 6.4x, faded out by 4.5 m
uv_detail = expr(mat, unreal.MaterialExpressionMultiply, -1800, 560, const_b=6.37)
link(S['A']['UV'], '', uv_detail, 'A')
detail = tex_param(mat, 'NA', default['textures']['N'], ST.SAMPLERTYPE_NORMAL, uv_detail, -1600, 560)
link(detail, 'RGB', normal, 'ND'); link(scalar_param(mat, 'DetailNormal', 0.55, -1300, 560), '', normal, 'DS')
link(depth, '', normal, 'Depth'); link(wet, '', normal, 'Wet')
link(wp_rel, '', normal, 'WP')
for L in LAYERS:
    pin = '4' if L == 'D' else L
    link(S[L]['N'], 'RGB', normal, 'N' + pin); link(S[L]['NS'], '', normal, 'S' + pin)
link(weights, '', normal, 'W'); link(far, '', normal, 'Far'); link(vnormal, '', normal, 'VN')
out(normal, '', MP.MP_NORMAL)

orm = custom(mat, -900, 800, '''
float3 o = OA * W.x + OB * W.y + OC * W.z + OD * W.w;
float m = dot(MA * W.x + MB * W.y + MC * W.z + MD * W.w, float3(0.2, 0.4, 0.4)) * 2.0 - 1.0;
// A flat plane has no blade-scale self shadowing: keep a floor on roughness so low-sun glare
// does not sheet across a field, and let it rise with distance (lost normal detail).
float gl = saturate(o.b);   // glossy sheet (ice): the set's own roughness, no floor, no macro or far roughening
o.g = saturate(max(o.g, RoughMin * (1.0 - gl)) + (m * RoughVar + Far * 0.08) * (1.0 - gl) - BL * 0.14);
o.g = lerp(o.g, 0.42, Wet * 0.85);
o.g = lerp(o.g, 0.34, saturate(SnowW * (1.0 - SnowW) * 4.0) * 0.6);   // the icy crust at the snow's edge
return o;''', F3, ['OA', 'OB', 'OC', 'OD', 'MA', 'MB', 'MC', 'MD', 'W', 'Far', 'RoughVar', 'RoughMin', 'BL', 'Wet', 'SnowW'], 'AO / roughness')
link(snow_w, '', orm, 'SnowW')
link(backlight, '', orm, 'BL'); link(wet, '', orm, 'Wet')
link(scalar_param(mat, 'RoughnessFloor', 0.7, -1300, 980), '', orm, 'RoughMin')
rough_var = scalar_param(mat, 'MacroRoughness', 0.12, -1300, 900)
for L in LAYERS:
    link(S[L]['ORM'], 'RGB', orm, 'O' + L); link(S[L]['Macro'], 'RGB', orm, 'M' + L)
link(weights, '', orm, 'W'); link(far, '', orm, 'Far'); link(rough_var, '', orm, 'RoughVar')
ao = expr(mat, unreal.MaterialExpressionComponentMask, -650, 760, r=True, g=False, b=False, a=False)
rough = expr(mat, unreal.MaterialExpressionComponentMask, -650, 860, r=False, g=True, b=False, a=False)
link(orm, '', ao, ''); link(orm, '', rough, '')
out(ao, '', MP.MP_AMBIENT_OCCLUSION)
out(rough, '', MP.MP_ROUGHNESS)
# Dry soil and turf shade themselves: a flat plane with an ordinary dielectric sheen turned the whole field chalk white
# towards the low sun. Snow keeps its sheen, wet ground and ice theirs.
spec = custom(mat, -650, 960, 'return lerp(lerp(lerp(Dry, 0.2, Snow) * lerp(0.5, 1.0, AO), 0.3, Wet), 0.5, Gl);', F1, ['AO', 'Wet', 'Gl', 'Dry', 'Snow'], 'Cavity specular')
link(scalar_param(mat, 'DrySpecular', 0.05, -900, 1040), '', spec, 'Dry'); link(snow_w, '', spec, 'Snow')
link(ao, '', spec, 'AO'); link(wet, '', spec, 'Wet'); link(gloss, '', spec, 'Gl')
out(spec, '', MP.MP_SPECULAR)
# Emissive layers (lava crust): the set's E mask glows in the catalogue's lava colour.
lava = CATALOGUE.get('lava_colour', [1.0, 0.33, 0.07])
emissive = custom(mat, -900, 1200, f'''
float3 glow = (EA.r * SA * W.x + EB.r * SB * W.y + EC.r * SC * W.z + ED.r * SD * W.w) * float3({lava[0]}, {lava[1]}, {lava[2]});
// snow glints: one crystal facet per 7 mm cell, lit when it mirrors the sun into the eye; they change as the camera moves
// and fade out by 7 m, where a pixel holds many cells and the sum is no glint any more
float2 cell = floor(XY / 0.7);
float h1 = frac(sin(dot(cell, float2(12.9898, 78.233))) * 43758.5453);
float h2 = frac(sin(dot(cell, float2(39.3468, 11.135))) * 24634.6345);
float3 facet = normalize(float3(h1 - 0.5, h2 - 0.5, 0.45));
float3 hv = normalize(normalize(Sun) + normalize(Cam));
float glint = pow(saturate(dot(facet, hv)), 90.0) * step(0.55, frac(h1 * 7.31 + h2 * 3.17));
glow += glint * SnowW * SnowW * Sparkle * 5.0 * saturate(1.0 - Depth / 700.0) * saturate(Sun.z * 4.0) * float3(1.0, 0.98, 0.94);
return glow;''', F3,
                  ['EA', 'EB', 'EC', 'ED', 'SA', 'SB', 'SC', 'SD', 'W', 'XY', 'Sun', 'Cam', 'SnowW', 'Sparkle', 'Depth'], 'Emissive')
link(xy, '', emissive, 'XY'); link(sun, '', emissive, 'Sun'); link(cam, '', emissive, 'Cam'); link(snow_w, '', emissive, 'SnowW')
link(snow_sparkle, '', emissive, 'Sparkle'); link(depth, '', emissive, 'Depth')
for L in LAYERS:
    link(S[L]['E'], 'RGB', emissive, 'E' + L); link(S[L]['ES'], '', emissive, 'S' + L)
link(weights, '', emissive, 'W')
out(emissive, '', MP.MP_EMISSIVE_COLOR)
mat.set_editor_property('tangent_space_normal', False)
mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_OPAQUE)
EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_NANITE, True)
EDIT.recompile_material(mat)
save(mat)
terrain = mat

report = {'layers': {}, 'materials': [MATS + '/M_Env_Terrain']}
for name, data in (layers.items() if not ONLY else ()):
    mi_name = 'MI_Env_Terrain_' + name
    path = MATS + '/' + mi_name
    mi = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
    if mi is None:
        mi = TOOLS.create_asset(mi_name, MATS, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    EDIT.clear_all_material_instance_parameters(mi)
    EDIT.set_material_instance_parent(mi, terrain)
    for k in ('BC', 'N', 'ORM', 'H', 'Macro'):
        EDIT.set_material_instance_texture_parameter_value(mi, k + 'A', data['textures'][k])
    EDIT.set_material_instance_scalar_parameter_value(mi, 'TileACm', data['tile_cm'])
    EDIT.set_material_instance_scalar_parameter_value(mi, 'NormalStrengthA', data['normal_strength'])
    EDIT.set_material_instance_scalar_parameter_value(mi, 'BacklightA', data['backlight'])
    EDIT.set_material_instance_scalar_parameter_value(mi, 'StructuredA', data['structured'])
    EDIT.set_material_instance_scalar_parameter_value(mi, 'DriftA', data['drift'])
    if 'E' in data['textures']:
        EDIT.set_material_instance_texture_parameter_value(mi, 'EA', data['textures']['E'])
        EDIT.set_material_instance_scalar_parameter_value(mi, 'EmissiveStrengthA', data['emissive'])
    EDIT.update_material_instance(mi)
    save(mi)
    report['layers'][name] = {'tile_cm': data['tile_cm'], 'normal_strength': data['normal_strength'],
                              'macro': data['textures']['Macro'].get_name(), 'instance': path}

def terrain_instance(mi_name, layer_names, scalars=None, vectors=None):
    if ONLY:
        return
    path = MATS + '/' + mi_name
    mi = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
    if mi is None:
        mi = TOOLS.create_asset(mi_name, MATS, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    EDIT.clear_all_material_instance_parameters(mi)
    EDIT.set_material_instance_parent(mi, terrain)
    for L, name in zip(LAYERS, layer_names):
        data = layers[name]
        for k in ('BC', 'N', 'ORM', 'H', 'Macro'):
            EDIT.set_material_instance_texture_parameter_value(mi, k + L, data['textures'][k])
        EDIT.set_material_instance_scalar_parameter_value(mi, f'Tile{L}Cm', data['tile_cm'])
        EDIT.set_material_instance_scalar_parameter_value(mi, 'NormalStrength' + L, data['normal_strength'])
        EDIT.set_material_instance_scalar_parameter_value(mi, 'Backlight' + L, data['backlight'])
        EDIT.set_material_instance_scalar_parameter_value(mi, 'Structured' + L, data['structured'])
        EDIT.set_material_instance_scalar_parameter_value(mi, 'Drift' + L, data['drift'])
    for k, v in (scalars or {}).items():
        EDIT.set_material_instance_scalar_parameter_value(mi, k, float(v))
    for k, v in (vectors or {}).items():
        EDIT.set_material_instance_vector_parameter_value(mi, k, unreal.LinearColor(v[0], v[1], v[2], 1.0))
    EDIT.update_material_instance(mi)
    save(mi)
    report['materials'].append(path)

# Authored earth meshes (yard paths, pond rims and banks): worn earth with grass creeping in on level
# ground, so their polygon outlines break up, and a wet band towards the pond waterline (about z -62 cm).
if 'EarthPath' in layers:
    terrain_instance('MI_Env_Terrain_EarthWorn', ['EarthPath', 'MeadowTurf'] + (['PondMud'] if 'PondMud' in layers else []),
                     {'ProcPatch': 0.5, 'WetZ': -56.0, 'WetRangeCm': 12.0, 'HeightBlend': 0.7})
# Far skirt and hill ring: meadow that darkens to a wooded tone with height.
terrain_instance('MI_Env_Terrain_Backdrop', ['MeadowTurf'],
                 {'HeightTintRangeCm': 4500.0, 'FarBlendMax': 1.0, 'FieldVariation': 0.4, 'DetailNormal': 0.0},
                 {'HeightTint': (0.42, 0.56, 0.40)})

# Firelight flicker (light function): three incommensurate sines, never below 62 percent.
mat = new_material('M_Env_FireFlicker')
flicker = custom(mat, -400, 0, 'return 0.82 + 0.10 * sin(T * 11.3) + 0.05 * sin(T * 23.7 + 1.3) + 0.03 * sin(T * 5.1 + 0.4);', F1, ['T'], 'Flicker')
link(expr(mat, unreal.MaterialExpressionTime, -600, 0), '', flicker, 'T')
mat.set_editor_property('material_domain', unreal.MaterialDomain.MD_LIGHT_FUNCTION)
out(flicker, '', MP.MP_EMISSIVE_COLOR)
EDIT.recompile_material(mat)
save(mat)
report['materials'].append(MATS + '/M_Env_FireFlicker')

# Grass scatter placeholder: the scatter draws instanced meshes, which needs the instancing usage flag on the
# material. The authored tuft material is left untouched; a copy with the flag lives beside the environment set.
env_config = json.loads((ROOT / 'Content/Dink/Data/Environment/environment.json').read_text())
grass_mesh = LIB.load_asset(env_config['grass']['mesh'].split('.')[0]) if env_config.get('grass', {}).get('mesh') else None
if grass_mesh is not None and grass_mesh.static_materials and not ONLY:
    source = grass_mesh.static_materials[0].material_interface.get_base_material()
    copy_path = MATS + '/M_Env_GrassScatter'
    if LIB.does_asset_exist(copy_path):
        LIB.delete_asset(copy_path)
    copy = LIB.duplicate_asset(source.get_path_name().split('.')[0], copy_path)
    EDIT.set_base_material_usage(copy, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
    EDIT.recompile_material(copy)
    save(copy)
    report['materials'].append(copy_path)

# ---------------------------------------------------------------------------------------------- water
def water_normal(mat):
    wp = expr(mat, unreal.MaterialExpressionWorldPosition, -1800, 0)
    xy = expr(mat, unreal.MaterialExpressionComponentMask, -1650, 0, r=True, g=True, b=False, a=False)
    link(wp, '', xy, '')
    speed = scalar_param(mat, 'WaveSpeed', 1.0, -1800, 200, group='Water')
    time = expr(mat, unreal.MaterialExpressionTime, -1800, 280)
    samples = []
    # (wavelength of one texture repeat in cm, drift cm/s x, y)
    for i, (scale, sx, sy) in enumerate(((430.0, 9.0, 4.0), (190.0, -5.0, 7.5), (1010.0, 3.5, -2.5))):
        uv = custom(mat, -1450, i * 220, f'return (XY + float2({sx}, {sy}) * T * Speed) / {scale};', F2, ['XY', 'T', 'Speed'], f'Ripple UV {i}')
        link(xy, '', uv, 'XY'); link(time, '', uv, 'T'); link(speed, '', uv, 'Speed')
        s = expr(mat, unreal.MaterialExpressionTextureSample, -1200, i * 220, texture=support['WaterNormal'],
                 sampler_type=ST.SAMPLERTYPE_NORMAL, sampler_source=WRAP)
        link(uv, '', s, 'UVs')
        samples.append(s)
    strength = scalar_param(mat, 'WaveStrength', 0.09, -1200, 700, group='Water')
    n = custom(mat, -900, 200, '''
float2 d = (N0.xy + N1.xy * 0.75 + N2.xy * 0.6) * Strength * (1.0 + Climate.z);
// One randomly phased expanding wavelet per 36 cm cell. Fade before the cell
// boundary and at distance, where the ring would be narrower than a pixel.
float rain = Climate.x * (1.0 - smoothstep(650.0, 1800.0, Depth));
if (rain > 0.001)
{
    float2 q = XY / 36.0;
    float3 h = frac(floor(q).xyx * float3(0.1031, 0.1030, 0.0973));
    h += dot(h, h.yzx + 33.33);
    h = frac((h.xxy + h.yzz) * h.zyx);
    float2 p = frac(q) - 0.5 - (h.xy - 0.5) * 0.38;
    float r = length(p);
    float t = frac(T * 1.65 + h.z);
    float wave = (r - t * 0.29) * 33.0;
    d += p / max(r, 0.001) * wave * exp(-wave * wave) * (1.0 - t) * smoothstep(0.0, 0.08, t) * rain * 0.38;
}
return normalize(float3(d.x, -d.y, 1.0));''', F3, ['N0', 'N1', 'N2', 'Strength', 'Climate', 'XY', 'T', 'Depth'], 'World ripple normal')
    link(weather_input(mat, 'Weather', -1200, 800), '', n, 'Climate')
    link(xy, '', n, 'XY'); link(time, '', n, 'T')
    link(expr(mat, unreal.MaterialExpressionPixelDepth, -1200, 900), '', n, 'Depth')
    for i, s in enumerate(samples):
        link(s, 'RGB', n, f'N{i}')
    link(strength, '', n, 'Strength')
    return n

mat = new_material('M_Env_Water')
n = water_normal(mat)
out(n, '', MP.MP_NORMAL)
# Shore line: where the water column behind the surface is a few centimetres, a broken band of foam/scum.
behind = expr(mat, unreal.MaterialExpressionSceneDepthWithoutWater, -900, -500)
pixel = expr(mat, unreal.MaterialExpressionPixelDepth, -900, -420)
wxy = expr(mat, unreal.MaterialExpressionComponentMask, -900, -340, r=True, g=True, b=False, a=False)
link(expr(mat, unreal.MaterialExpressionWorldPosition, -1050, -340), '', wxy, '')
foam_uv = expr(mat, unreal.MaterialExpressionMultiply, -750, -340, const_b=1.0 / 260.0)
link(wxy, '', foam_uv, 'A')
foam_noise = expr(mat, unreal.MaterialExpressionTextureSample, -600, -340, texture=support['MacroDefault'],
                  sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=WRAP)
link(foam_uv, '', foam_noise, 'UVs')
foam = custom(mat, -400, -460, '''
float thick = max(Behind - Pixel, 0.0);
float band = 1.0 - saturate(thick / max(Width, 0.1));
float foam = saturate(band * band * smoothstep(0.3, 0.75, Noise.b * 0.6 + Noise.g * 0.4) * Amount);
// floating leaves and scum: drifting patches where the water is shallow, i.e. along the banks
float scum = (1.0 - saturate(thick / 55.0)) * smoothstep(0.52, 0.7, Scum.g * 0.65 + Scum.r * 0.35) * smoothstep(0.25, 0.6, Noise.b) * ScumAmount;
return min(saturate(max(foam, scum)), 0.99) + 2.0 * step(foam + 1e-4, scum);''', F1,
              ['Behind', 'Pixel', 'Width', 'Noise', 'Amount', 'Scum', 'ScumAmount'], 'Shore foam and scum (+2 = scum dominant)')
scum_uv = expr(mat, unreal.MaterialExpressionMultiply, -750, -240, const_b=1.0 / 1300.0)
link(wxy, '', scum_uv, 'A')
scum_noise = expr(mat, unreal.MaterialExpressionTextureSample, -600, -240, texture=support['MacroDefault'],
                  sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=WRAP)
link(scum_uv, '', scum_noise, 'UVs')
link(scum_noise, 'RGB', foam, 'Scum'); link(scalar_param(mat, 'ScumAmount', 0.8, -600, -720, group='Water'), '', foam, 'ScumAmount')
foam_packed = foam
foam = custom(mat, -300, -560, 'return frac(P);', F1, ['P'], 'Top layer coverage')
link(foam_packed, '', foam, 'P')
link(behind, '', foam_packed, 'Behind'); link(pixel, '', foam_packed, 'Pixel'); link(foam_noise, 'RGB', foam_packed, 'Noise')
link(scalar_param(mat, 'FoamWidthCm', 14.0, -600, -560, group='Water'), '', foam_packed, 'Width')
link(scalar_param(mat, 'FoamAmount', 0.3, -600, -640, group='Water'), '', foam_packed, 'Amount')
top_color = custom(mat, -200, -300, 'return P >= 2.0 ? float3(0.085, 0.11, 0.04) : float3(0.55, 0.57, 0.50);', F3, ['P'], 'Foam or scum colour')
link(foam_packed, '', top_color, 'P')
out(top_color, '', MP.MP_BASE_COLOR)
out(expr(mat, unreal.MaterialExpressionConstant, -400, -200, r=0.0), '', MP.MP_METALLIC)
out(expr(mat, unreal.MaterialExpressionConstant, -400, -120, r=0.255), '', MP.MP_SPECULAR)  # F0 0.02
water_rough = custom(mat, -200, -40, 'return lerp(Base, 0.6, Foam);', F1, ['Base', 'Foam'], 'Roughness')
link(scalar_param(mat, 'Roughness', 0.045, -400, -40, group='Water'), '', water_rough, 'Base'); link(foam, '', water_rough, 'Foam')
out(water_rough, '', MP.MP_ROUGHNESS)
# Opacity of single-layer water is the coverage of the top surface layer (here: foam) over the water
# volume; 1 would paint the whole pond with the base colour and hide the water body.
out(foam, '', MP.MP_OPACITY)
out(expr(mat, unreal.MaterialExpressionConstant, -400, 120, r=1.33), '', MP.MP_REFRACTION)
slw = expr(mat, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, -100, 400)
# Coefficients are per centimetre of water path. A silty field pond: red dies first, green-brown scatter.
link(vector_param(mat, 'Scattering', (0.0100, 0.0110, 0.0050), -500, 400), '', slw, 'ScatteringCoefficients')
link(vector_param(mat, 'Absorption', (0.0450, 0.0300, 0.0500), -500, 560), '', slw, 'AbsorptionCoefficients')
link(expr(mat, unreal.MaterialExpressionConstant, -500, 720, r=0.2), '', slw, 'PhaseG')
link(expr(mat, unreal.MaterialExpressionConstant, -500, 800, r=1.0), '', slw, 'ColorScaleBehindWater')
mat.set_editor_property('tangent_space_normal', False)
mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_OPAQUE)
mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
mat.set_editor_property('two_sided', False)
EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_NANITE, True)
EDIT.recompile_material(mat)
save(mat)
report['materials'].append(MATS + '/M_Env_Water')

# Greybox water with a terrain mask: single-layer water over the 3 cm slab. The mask's alpha (signed
# distance to the waterline) scales the extinction, so the slab is clear at the shore and deep-coloured
# two metres in; a ragged foam line sits on the waterline.
mat = new_material('M_Env_WaterShore')
n = water_normal(mat)
out(n, '', MP.MP_NORMAL)
wxy = expr(mat, unreal.MaterialExpressionComponentMask, -900, -340, r=True, g=True, b=False, a=False)
link(expr(mat, unreal.MaterialExpressionWorldPosition, -1050, -340), '', wxy, '')
shore_uv_noise = expr(mat, unreal.MaterialExpressionMultiply, -750, -340, const_b=1.0 / 330.0)
link(wxy, '', shore_uv_noise, 'A')
shore_noise = expr(mat, unreal.MaterialExpressionTextureSample, -600, -340, texture=support['MacroDefault'],
                   sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=WRAP)
link(shore_uv_noise, '', shore_noise, 'UVs')
shore_mask = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, -700, parameter_name='ShoreMask',
                  texture=support['MaskLayerA'], sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=CLAMP, group='Water')
shore = custom(mat, -350, -600, '''
// x: depth proxy 0 (waterline) .. 1 (2 m or more from land), y: foam, z: specular
float a = A + (Noise.g - 0.5) * 0.05;
float d = saturate((0.5 - a) * 2.0);
float k = d * d * (3.0 - 2.0 * d);
// a pond (Sea 0) stays clear over its bed for the first half metre, then goes dark quickly: by 1.5 m the bed is gone
float kp = smoothstep(0.16, 0.72, d);
k = lerp(kp * kp, k, Sea);
// Foam (23 Dec): the line used to be one noise at one scale, a chain of the same squiggle. Now a slow noise (Run, 9.7 m)
// opens and closes stretches of it and widens or narrows the band, and a fine one (Lace, 0.8 m) tears holes in it,
// so no two lengths of shore carry the same shape. Still water has next to none.
float run = smoothstep(0.38, 0.62, Run.r * 0.6 + Run.b * 0.4);
float width = lerp(0.012, 0.046, Run.g);
float lace = smoothstep(0.30, 0.72, Noise.g * 0.55 + Lace.b * 0.45) * smoothstep(0.25, 0.55, Lace.r);
float foam = saturate((a - (0.502 - width)) / (width * 0.8)) * step(a, 0.502) * lace * run * 0.24 * lerp(0.2, 1.0, Sea);
float scum = step(a, 0.5) * (1.0 - saturate(d / 0.4)) * smoothstep(0.55, 0.72, Noise.r * 0.5 + Noise.g * 0.5) * smoothstep(0.3, 0.6, Noise.b) * ScumAmount;
foam = max(foam, scum);
return float3(k, foam, lerp(0.04, 0.255, saturate((0.53 - a) * 20.0)));''', F3, ['A', 'Noise', 'ScumAmount', 'Sea', 'Run', 'Lace'], 'Shore terms')
run_uv = custom(mat, -750, -180, 'return XY.yx / 970.0 + float2(0.13, 0.58);', F2, ['XY'], 'Foam run UV')
link(wxy, '', run_uv, 'XY')
run_noise = expr(mat, unreal.MaterialExpressionTextureSample, -600, -180, texture=support['MacroDefault'],
                 sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=WRAP)
link(run_uv, '', run_noise, 'UVs')
lace_uv = custom(mat, -750, -100, 'return float2(XY.x * 0.8 + XY.y * 0.6, -XY.x * 0.6 + XY.y * 0.8) / 83.0;', F2, ['XY'], 'Foam lace UV')
link(wxy, '', lace_uv, 'XY')
lace_noise = expr(mat, unreal.MaterialExpressionTextureSample, -600, -100, texture=support['MacroDefault'],
                  sampler_type=ST.SAMPLERTYPE_MASKS, sampler_source=WRAP)
link(lace_uv, '', lace_noise, 'UVs')
link(run_noise, 'RGB', shore, 'Run'); link(lace_noise, 'RGB', shore, 'Lace')
# How much of the sea's body the water takes (0 silty pond .. 1 sea): nine weights over the screen (SeaNW .. SeaSE:
# corners, edge middles, centre; the world export's water_sea_patch), blended smoothly by the screen UV. Two joined
# screens hold the same weights along their shared edge, so the colour runs on across a border instead of stepping.
sea_names = ('SeaNW', 'SeaN', 'SeaNE', 'SeaW', 'SeaC', 'SeaE', 'SeaSW', 'SeaS', 'SeaSE')
sea = custom(mat, -900, 900, '''
float2 t = saturate(UV);
float2 q = t * 2.0;
float2 hi = step(1.0, q);
float2 f = q - hi;
f = f * f * (3.0 - 2.0 * f);
float3 cx = hi.x > 0.5 ? float3(0.0, 1.0 - f.x, f.x) : float3(1.0 - f.x, f.x, 0.0);
float3 cy = hi.y > 0.5 ? float3(0.0, 1.0 - f.y, f.y) : float3(1.0 - f.y, f.y, 0.0);
float3 north = float3(NW, N, NE), middle = float3(W, C, E), south = float3(SW, S, SE);
return saturate(cy.x * dot(cx, north) + cy.y * dot(cx, middle) + cy.z * dot(cx, south));''', F1,
             ['UV', 'NW', 'N', 'NE', 'W', 'C', 'E', 'SW', 'S', 'SE'], 'Sea weight over the screen')
link(expr(mat, unreal.MaterialExpressionTextureCoordinate, -1100, 900), '', sea, 'UV')
for i, name in enumerate(sea_names):
    link(scalar_param(mat, name, 0.0, -1100, 980 + 60 * i, group='Water'), '', sea, name[3:])
scum = custom(mat, -600, -860, 'return ScumAmount * (1.0 - Sea);', F1, ['ScumAmount', 'Sea'], 'Scum toward the sea')
link(scalar_param(mat, 'ScumAmount', 0.8, -800, -860, group='Water'), '', scum, 'ScumAmount'); link(sea, '', scum, 'Sea')
link(scum, '', shore, 'ScumAmount'); link(sea, '', shore, 'Sea')
link(shore_mask, 'A', shore, 'A'); link(shore_noise, 'RGB', shore, 'Noise')
shore_top = custom(mat, -100, -700, 'return lerp(float3(0.55, 0.57, 0.50), float3(0.085, 0.11, 0.04), saturate(ScumAmount));', F3, ['ScumAmount'], 'Top colour')
link(scum, '', shore_top, 'ScumAmount')
out(shore_top, '', MP.MP_BASE_COLOR)
out(expr(mat, unreal.MaterialExpressionConstant, -400, -200, r=0.0), '', MP.MP_METALLIC)
shore_spec = expr(mat, unreal.MaterialExpressionComponentMask, -100, -520, r=False, g=False, b=True, a=False)
link(shore, '', shore_spec, '')
# The reflected view uses a 16:9 perspective, fixed roll and a padded horizontal FOV.
# Project in world space so the reflection stays put between capture updates.
project = custom(mat, -400, 1550, '''
float3 v = World.xyz - Eye.xyz;
float3 right = normalize(float3(-Fwd.y, Fwd.x, 0.0) + float3(1e-7, 0, 0));
float3 up = cross(Fwd.xyz, right);
float z = dot(v, Fwd.xyz);
float2 uv = 0.5 + (float2(dot(v, right), -dot(v, up)) / max(1.0, z)
                    + N.xy * 0.44) * float2(1.0, 1.777778) * Fwd.w;
float2 border = min(uv, 1.0 - uv);
float weight = Eye.w * Enabled * smoothstep(0.0, 0.09, min(border.x, border.y))
             * smoothstep(2.0, 50.0, z) * (1.0 - smoothstep(2800.0, 4800.0, z));
return float3(saturate(uv), weight);''', F3, ['World', 'Eye', 'Fwd', 'N', 'Enabled'], 'Shore mirror projection')
link(expr(mat, unreal.MaterialExpressionWorldPosition, -750, 1500), '', project, 'World')
link(weather_input(mat, 'MirrorEye', -750, 1600), '', project, 'Eye')
link(weather_input(mat, 'MirrorForward', -750, 1700), '', project, 'Fwd')
link(scalar_param(mat, 'MirrorBound', 0.0, -750, 1800, group='Water'), '', project, 'Enabled')
link(n, '', project, 'N')
mirror_uv = expr(mat, unreal.MaterialExpressionComponentMask, -150, 1550, r=True, g=True, b=False, a=False)
link(project, '', mirror_uv, '')
mirror = tex_param(mat, 'ShoreMirror', BLACK, ST.SAMPLERTYPE_MASKS, mirror_uv, 50, 1550, CLAMP)
# Preserve the native water response outside the capture and in the foam.
reflected = custom(mat, 300, 1550, '''
float f = 0.0204 + 0.9796 * pow(1.0 - saturate(dot(N, V)), 5.0);
float k = UVW.z * saturate(S.z / 0.255) * (1.0 - S.y);
float peak = max(RGB.r, max(RGB.g, RGB.b));
// Keep the hue of bright pixels, and never show a pixel the capture failed to light.
return (peak < 8.0 ? RGB * min(1.0, 1.0 / max(peak, 0.001)) : 0.2) * f * k;''', F3, ['N', 'V', 'UVW', 'S', 'RGB'], 'Reflected shore radiance')
link(n, '', reflected, 'N'); link(project, '', reflected, 'UVW'); link(shore, '', reflected, 'S')
link(expr(mat, unreal.MaterialExpressionCameraVectorWS, 40, 1730), '', reflected, 'V')
link(mirror, 'RGB', reflected, 'RGB')
out(reflected, '', MP.MP_EMISSIVE_COLOR)
native_spec = custom(mat, 160, -520, 'return Spec * (1.0 - UVW.z);', F1, ['Spec', 'UVW'], 'Native reflection fallback')
link(shore_spec, '', native_spec, 'Spec'); link(project, '', native_spec, 'UVW')
out(native_spec, '', MP.MP_SPECULAR)
shore_rough = custom(mat, -100, -420, 'return lerp(Base, 0.6, S.y);', F1, ['Base', 'S'], 'Roughness')
link(scalar_param(mat, 'Roughness', 0.05, -400, -40, group='Water'), '', shore_rough, 'Base'); link(shore, '', shore_rough, 'S')
out(shore_rough, '', MP.MP_ROUGHNESS)
shore_foam = expr(mat, unreal.MaterialExpressionComponentMask, -100, -340, r=False, g=True, b=False, a=False)
link(shore, '', shore_foam, '')
out(shore_foam, '', MP.MP_OPACITY)
slw = expr(mat, unreal.MaterialExpressionSingleLayerWaterMaterialOutput, -100, 400)
# per centimetre through a 3 cm slab: the full value is opaque deep water, scaled down to nothing at the shore
# Pond (Scattering, Absorption) to sea (SeaScattering, SeaAbsorption) by the sea weight, blended geometrically: the
# pond's scattering is up to seven times the sea's, so a linear blend at half still reads pond-olive.
geo = 'return pow(max(C.rgb, 1e-5), 1.0 - Sea) * pow(max(K.rgb, 1e-5), Sea) * S.x;'
shore_scatter = custom(mat, -300, 400, geo, F3, ['C', 'K', 'Sea', 'S'], 'Scattering')
shore_absorb = custom(mat, -300, 560, geo, F3, ['C', 'K', 'Sea', 'S'], 'Absorption')
# Pond body (23 Dec): was (0.110, 0.120, 0.055) over (0.50, 0.33, 0.55), an albedo of about a fifth: opaque pea-green
# paint. Still inland water is dark and clear: little scattering (a tea-green tinge), the same extinction, so the body
# goes near black-green and the picture is the bed at the bank and the sky on the rest.
link(vector_param(mat, 'Scattering', (0.012, 0.019, 0.008), -500, 400), '', shore_scatter, 'C'); link(shore, '', shore_scatter, 'S')
link(vector_param(mat, 'SeaScattering', (0.016, 0.034, 0.034), -500, 480), '', shore_scatter, 'K'); link(sea, '', shore_scatter, 'Sea')
link(vector_param(mat, 'Absorption', (0.46, 0.30, 0.52), -500, 560), '', shore_absorb, 'C'); link(shore, '', shore_absorb, 'S')
link(vector_param(mat, 'SeaAbsorption', (0.42, 0.17, 0.15), -500, 640), '', shore_absorb, 'K'); link(sea, '', shore_absorb, 'Sea')
link(shore_scatter, '', slw, 'ScatteringCoefficients')
link(shore_absorb, '', slw, 'AbsorptionCoefficients')
link(expr(mat, unreal.MaterialExpressionConstant, -500, 720, r=0.2), '', slw, 'PhaseG')
link(expr(mat, unreal.MaterialExpressionConstant, -500, 800, r=1.0), '', slw, 'ColorScaleBehindWater')
mat.set_editor_property('tangent_space_normal', False)
mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_OPAQUE)
mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_SINGLE_LAYER_WATER)
EDIT.recompile_material(mat)
save(mat)
report['materials'].append(MATS + '/M_Env_WaterShore')

mat = new_material('M_Env_WaterFlat')
n = water_normal(mat)
out(n, '', MP.MP_NORMAL)
# No geometry lies under the greybox slabs, so depth cannot be measured: shade as deep water
# (dark body colour; the picture is the Fresnel sky reflection from Lumen).
out(vector_param(mat, 'DeepColor', (0.010, 0.030, 0.036), -400, -300), '', MP.MP_BASE_COLOR)
out(expr(mat, unreal.MaterialExpressionConstant, -400, -200, r=0.0), '', MP.MP_METALLIC)
out(expr(mat, unreal.MaterialExpressionConstant, -400, -120, r=0.255), '', MP.MP_SPECULAR)
out(scalar_param(mat, 'Roughness', 0.05, -400, -40, group='Water'), '', MP.MP_ROUGHNESS)
mat.set_editor_property('tangent_space_normal', False)
mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_OPAQUE)
EDIT.recompile_material(mat)
save(mat)
report['materials'].append(MATS + '/M_Env_WaterFlat')

dest = ROOT / 'Saved/PhotorealPass/lighting/environment_materials.json'
dest.parent.mkdir(parents=True, exist_ok=True)
if not ONLY:
    dest.write_text(json.dumps(report, indent=2))
unreal.log(f"DINK ENV IMPORT OK: {len(layers)} terrain layers, {len(report['materials'])} materials; report {dest}")
