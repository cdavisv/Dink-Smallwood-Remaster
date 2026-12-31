"""Run inside UnrealEditor's Python commandlet via import_town_exteriors.sh.

Imports the photoreal town-house kit (SourceAssets/Art/PhotorealPass/TownExteriors/manifest.json) into
/Game/Dink/Photoreal/TownExteriors: the MI_Town_* materials built from the manifest's `integration` contract
(one master material M_Town_Surface: macro variation, occlusion in the colour, dirt / bleaching / moss by the
'Grime' vertex colours, lead / iron / glass by vertex alpha, soot by vertex alpha) and one static mesh per module
with its three LODs. Collision hulls (UCX) are dropped: family art is visual only. Re-runnable; a module is
re-imported when its FBX changes. Refuses to run while the manifest has no `integration` block or an FBX is newer
than the manifest (an export in progress). DINK_KIT_MESH_ONLY=1 reuses the installed materials and skips decals and flipbooks.
DINK_KIT_SCREENS selects comma-separated screen numbers for a fitted cliff or rock mesh refresh.
DINK_KIT_TEXTURE_SET names one installed baked BC/N/ORM set for a texture-only refresh.
Report: Saved/PhotorealPass/import_town.json.
"""
import json
import os
from pathlib import Path
import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
REPO = ROOT.parent
# DINK_KIT=Structures/Stonebrook DINK_KIT_FOLDER=Structures imports another kit that follows the same contract
# (the Stonebrook cottage, fence, gate, well and boulders) into /Game/Dink/Photoreal/<DINK_KIT_FOLDER>.
KIT = ROOT / 'SourceAssets/Art/PhotorealPass' / os.environ.get('DINK_KIT', 'TownExteriors')
FOLDER = '/Game/Dink/Photoreal/' + os.environ.get('DINK_KIT_FOLDER', 'TownExteriors')
TEX = FOLDER + '/Textures'
LIB = unreal.EditorAssetLibrary
EDIT = unreal.MaterialEditingLibrary
TOOLS = unreal.AssetToolsHelpers.get_asset_tools()
MP = unreal.MaterialProperty
ST = unreal.MaterialSamplerType
F1 = unreal.CustomMaterialOutputType.CMOT_FLOAT1
F3 = unreal.CustomMaterialOutputType.CMOT_FLOAT3
import importlib.util as _ilu
_spec = _ilu.spec_from_file_location('add_kit_lods', str(ROOT / 'Scripts/add_kit_lods.py'))
kit_lods = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(kit_lods)
_spec = _ilu.spec_from_file_location('kit_stamp', str(ROOT / 'Scripts/kit_stamp.py'))
kit_stamp = _ilu.module_from_spec(_spec)
_spec.loader.exec_module(kit_stamp)
MESHES = (unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem) or unreal.get_default_object(unreal.StaticMeshEditorSubsystem))
report = {'materials': [], 'modules': [], 'warnings': [], 'lod_sections_remapped': []}
REMAPPED = report['lod_sections_remapped']


def warn(text):
    report['warnings'].append(text)
    unreal.log_warning('DINK TOWN: ' + text)


def save(asset):
    if not LIB.save_loaded_asset(asset, only_if_is_dirty=False):
        raise RuntimeError('Cannot save ' + asset.get_path_name())


def stamp_of(path, suffix=''):
    """Content stamp of a source file (A9, 25 Nov 2026: was size + mtime, which differs in every checkout)."""
    return kit_stamp.stamp(path, suffix)


def unchanged(asset, target, path, suffix=''):
    """The asset was imported from this file's content: its DinkSource is the content stamp, or an older size:mtime
    stamp whose import Unreal recorded with this file's MD5 (Scripts/kit_stamp.py)."""
    return kit_stamp.status(LIB.get_metadata_tag(asset, 'DinkSource'), path, kit_stamp.package_file(ROOT, target), suffix) is not None


def import_texture(path, kind):
    path = Path(path)
    target = TEX + '/' + path.stem
    existing = LIB.load_asset(target) if LIB.does_asset_exist(target) else None
    if existing is not None and unchanged(existing, target, path):
        return existing
    task = unreal.AssetImportTask()
    task.filename = str(path.resolve())
    task.destination_path = TEX
    task.destination_name = path.stem
    task.automated = True
    task.replace_existing = True
    task.save = False
    TOOLS.import_asset_tasks([task])
    tex = LIB.load_asset(target)
    if tex is None:
        raise RuntimeError('Texture import failed: ' + str(path))
    tex.set_editor_property('srgb', kind == 'BC')
    if kind == 'N':
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_NORMALMAP)
        tex.set_editor_property('flip_green_channel', True)  # sources are OpenGL (green up)
    elif kind != 'BC':
        tex.set_editor_property('compression_settings', unreal.TextureCompressionSettings.TC_MASKS)
    if kind == 'H':
        tex.set_editor_property('max_texture_size', 1024)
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


def custom(mat, x, y, code, output_type, inputs, description):
    node = expr(mat, unreal.MaterialExpressionCustom, x, y, code=code, output_type=output_type, description=description)
    pins = []
    for n in inputs:
        pin = unreal.CustomInput()
        pin.set_editor_property('input_name', n)
        pins.append(pin)
    node.set_editor_property('inputs', pins)
    return node


# The contract's weights, shared by the three custom nodes (colour, roughness, normal flattening).
WEIGHTS = '''
// World-space weathering (23 Dec 2026): W = three world-anchored noise fields (moss, streak, tone). With WMoss the moss, the
// bleaching and the dirt of a roof follow the world instead of the module's vertex paint, so no two slopes of a street match;
// with WGrime runoff streaks and damp blotches cross the joints of a wall. Both 0: the contract's graph, unchanged.
float gG = lerp(V.g, 0.47 + 2.3 * (W.x - 0.5), 0.8 * WMoss);
float fd = saturate(V.r * (1.15 - 0.5 * H));
fd = saturate(fd * lerp(1.0, 0.35 + 1.5 * W.y, WMoss) + WGrime * saturate(2.4 * (W.y - 0.52)) * (0.55 + 0.6 * H));
float fb = saturate(V.b * saturate(0.9 * H + 0.35)) * lerp(1.0, saturate(0.2 + 1.7 * W.z), WMoss);
float fm = saturate(4.0 * ((gG + 0.5 * Macro.b) - (0.55 * H + 0.62))) * (V.g > 0.02 ? 1.0 : 0.0);
float lead = (Switch > 0.5 && Lead > 0.5 && VA < 0.875) ? 1.0 : 0.0;
float iron = (Switch > 0.5 && VA < (Lead > 0.5 ? 0.625 : 0.75)) ? 1.0 : 0.0;
float glass = (Switch > 0.5 && VA < 0.25) ? 1.0 : 0.0;
float fs = Soot > 0.5 ? saturate((1.0 - VA) * (0.7 * Macro.g + 1.0)) : 0.0;
'''
WORLD_UV = '''
// roofs and floors read the fields in plan; walls read them along the wall and up it (streaks run down)
float3 n = normalize(Parameters.TangentToWorld[2]);
float2 plan = WP.xy;
float2 face = float2(0.8 * WP.x + 0.6 * WP.y, WP.z);
float2 q = lerp(face, plan, smoothstep(0.35, 0.6, abs(n.z)));
return q * Scale.xy + Scale.zw;'''


def town_master(defaults):
    path = FOLDER + '/M_Town_Surface'
    mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
    if mat is None:
        mat = TOOLS.create_asset('M_Town_Surface', FOLDER, unreal.Material, unreal.MaterialFactoryNew())
    for _ in range(64):
        if EDIT.get_num_material_expressions(mat) == 0:
            break
        EDIT.delete_all_material_expressions(mat)
    def tex(name, y, sampler):
        return expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1100, y, parameter_name=name, texture=defaults[name], sampler_type=sampler)
    bc, nm, orm, h = tex('BC', -600, ST.SAMPLERTYPE_COLOR), tex('N', -350, ST.SAMPLERTYPE_NORMAL), tex('ORM', -100, ST.SAMPLERTYPE_MASKS), tex('H', 150, ST.SAMPLERTYPE_MASKS)
    macro = tex('Macro', 400, ST.SAMPLERTYPE_MASKS)
    uv = expr(mat, unreal.MaterialExpressionTextureCoordinate, -1500, 400, coordinate_index=0, u_tiling=1.0 / 7.0, v_tiling=1.0 / 7.0)  # Macro at UV0 / 7
    link(uv, '', macro, 'UVs')
    vc = expr(mat, unreal.MaterialExpressionVertexColor, -1100, 650)
    def vec(name, y, default):
        return expr(mat, unreal.MaterialExpressionVectorParameter, -1100, y, parameter_name=name, default_value=unreal.LinearColor(default[0], default[1], default[2], 1.0))
    def sca(name, y, default):
        return expr(mat, unreal.MaterialExpressionScalarParameter, -1100, y, parameter_name=name, default_value=default)
    tint, dirt, moss, pale, glass = vec('Tint', 900, (1, 1, 1)), vec('Dirt', 1100, (0.3, 0.25, 0.2)), vec('Moss', 1300, (0.045, 0.058, 0.02)), vec('Pale', 1500, (0.5, 0.47, 0.4)), vec('GlassTint', 1700, (0.035, 0.05, 0.065))
    scalars = {n: sca(n, 1900 + i * 80, d) for i, (n, d) in enumerate((('DirtAmount', 0.85), ('DirtMix', 0.0), ('MossRoughness', 0.95), ('PaleAmount', 0.55),
                                                                        ('MacroAmount', 0.22), ('AlphaSwitch', 0.0), ('AlphaSoot', 0.0), ('AlphaLead', 1.0)))}
    wp = expr(mat, unreal.MaterialExpressionWorldPosition, -1900, 2900)
    def field(y, sx, sy, ox, oy, channel):
        # one world-anchored sample of the Macro map: 1 / sx and 1 / sy are the centimetres of one repeat along and across (or up) the surface
        scale = expr(mat, unreal.MaterialExpressionConstant4Vector, -1900, y, constant=unreal.LinearColor(sx, sy, ox, oy))
        coords = custom(mat, -1650, y, WORLD_UV, unreal.CustomMaterialOutputType.CMOT_FLOAT2, ['WP', 'Scale'], 'World weathering coordinates')
        link(wp, '', coords, 'WP'); link(scale, '', coords, 'Scale')
        sample = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -1350, y, parameter_name='Macro', texture=defaults['Macro'], sampler_type=ST.SAMPLERTYPE_MASKS)
        link(coords, '', sample, 'UVs')
        return sample, channel
    fields = [field(3000, 1 / 2300.0, 1 / 2300.0, 0.13, 0.71, 'R'), field(3250, 1 / 610.0, 1 / 610.0, 0.57, 0.29, 'G'), field(3500, 1 / 230.0, 1 / 230.0, 0.31, 0.83, 'B'),
              field(3750, 1 / 260.0, 1 / 3100.0, 0.41, 0.17, 'G'), field(4000, 1 / 1500.0, 1 / 1900.0, 0.77, 0.43, 'R'), field(4250, 1 / 4100.0, 1 / 4100.0, 0.23, 0.61, 'R')]
    world = custom(mat, -900, 3300, '''
float moss = 0.5 * A + 0.32 * B + 0.18 * C;      // blotches 23 m, 6 m and 2.3 m across
float streak = 0.55 * D + 0.45 * E;              // streaks 2.6 m wide and 31 m long, over 15 m damp patches
return float3(moss, streak, Ft);''', F3, ['A', 'B', 'C', 'D', 'E', 'Ft'], 'World weathering fields (moss, streak, tone)')
    for (sample, channel), pin in zip(fields, ('A', 'B', 'C', 'D', 'E', 'Ft')):
        link(sample, channel, world, pin)
    wmoss, wgrime, wtone = sca('WorldMoss', 2600, 0.0), sca('WorldGrime', 2680, 0.0), sca('WorldTone', 2760, 0.0)
    common = ['V', 'VA', 'H', 'Macro', 'Switch', 'Soot', 'Lead', 'W', 'WMoss', 'WGrime']
    def wire(node):
        link(vc, '', node, 'V'); link(vc, 'A', node, 'VA'); link(h, 'R', node, 'H'); link(macro, 'RGB', node, 'Macro')
        link(world, '', node, 'W'); link(wmoss, '', node, 'WMoss'); link(wgrime, '', node, 'WGrime')
        link(scalars['AlphaSwitch'], '', node, 'Switch'); link(scalars['AlphaSoot'], '', node, 'Soot'); link(scalars['AlphaLead'], '', node, 'Lead')
    colour = custom(mat, -400, -600, WEIGHTS + '''
float3 base = BC * Tint * (1.0 - MacroAmount + 2.0 * MacroAmount * Macro.r);
base *= 1.0 + WTone * (2.0 * W.z - 1.0);
base = lerp(base, base * AO, 0.5);
float lb = dot(base, float3(0.2126, 0.7152, 0.0722));
float3 c = DirtMix > 0.5 ? lerp(base, Dirt * (3.0 * lb + 0.35), fd * DirtAmount) : lerp(base, base * Dirt, fd * DirtAmount);
c = lerp(c, Pale * (2.2 * dot(c, float3(0.2126, 0.7152, 0.0722)) + 0.55), fb * PaleAmount);
c = lerp(c, Moss * (0.9 * Macro.g + 0.55), fm);
c = lerp(c, float3(0.15, 0.16, 0.17) * (0.7 * Macro.g + 0.65), lead);
c = lerp(c, float3(0.016, 0.015, 0.014), iron);
c = lerp(c, GlassTint, glass);
return lerp(c, float3(0.012, 0.011, 0.010), fs);''', F3, common + ['BC', 'AO', 'Tint', 'Dirt', 'Moss', 'Pale', 'GlassTint', 'DirtAmount', 'DirtMix', 'PaleAmount', 'MacroAmount', 'WTone'], 'Town surface colour (integration contract)')
    wire(colour)
    link(wtone, '', colour, 'WTone')
    link(bc, 'RGB', colour, 'BC'); link(orm, 'R', colour, 'AO'); link(tint, '', colour, 'Tint'); link(dirt, '', colour, 'Dirt'); link(moss, '', colour, 'Moss')
    link(pale, '', colour, 'Pale'); link(glass, '', colour, 'GlassTint')
    for n in ('DirtAmount', 'DirtMix', 'PaleAmount', 'MacroAmount'):
        link(scalars[n], '', colour, n)
    rough = custom(mat, -400, -100, WEIGHTS + '''
float r = lerp(R, MossRoughness, fm) - 0.10 * fd;
r = lerp(r, 0.42, lead);
r = lerp(r, 0.5 + 0.42 * V.r, iron);
r = lerp(r, 0.06, glass);
return saturate(lerp(r, 0.97, fs));''', F1, common + ['R', 'MossRoughness'], 'Town surface roughness')
    wire(rough)
    link(orm, 'G', rough, 'R'); link(scalars['MossRoughness'], '', rough, 'MossRoughness')
    normal = custom(mat, -400, -350, WEIGHTS + '''
float flat_n = max(lead * (1.0 - iron), glass);   // lead and glass are flat; iron and char keep the relief
// hand-blown quarries: each 7 cm diamond of a pane leans a degree or two its own way and bellies slightly
float2 q = (WP.xy + WP.yx * float2(0.37, -0.37) + WP.zz * float2(1.0, 0.61)) / 7.0;
float2 cell = floor(q); float2 in_cell = frac(q) - 0.5;
float2 tilt = (frac(sin(float2(dot(cell, float2(127.1, 311.7)), dot(cell, float2(269.5, 183.3)))) * 43758.5453) - 0.5) * 0.09 + in_cell * 0.05;
float3 pane = normalize(float3(tilt, 1.0));
return normalize(lerp(lerp(N, float3(0.0, 0.0, 1.0), flat_n), pane, glass));''', F3, common + ['N', 'WP'], 'Town surface normal')
    wire(normal)
    link(nm, 'RGB', normal, 'N')
    link(expr(mat, unreal.MaterialExpressionWorldPosition, -1100, 2700), '', normal, 'WP')
    spec = custom(mat, -400, 150, WEIGHTS + '''
return lerp(0.3, 1.0, glass);''', F1, common, 'Town surface specular (glass is a full dielectric; rough masonry, plaster and thatch show less sky sheen in shade)')
    wire(spec)
    EDIT.connect_material_property(spec, '', MP.MP_SPECULAR)
    for node, prop in ((colour, MP.MP_BASE_COLOR), (rough, MP.MP_ROUGHNESS), (normal, MP.MP_NORMAL)):
        if not EDIT.connect_material_property(node, '', prop):
            raise RuntimeError('cannot connect ' + str(prop))
    EDIT.connect_material_property(orm, 'R', MP.MP_AMBIENT_OCCLUSION)
    EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
    EDIT.recompile_material(mat)
    save(mat)
    return mat


PIT_CODE = '''
float3 Vt = mul(Parameters.TangentToWorld, Parameters.CameraVector);
float2 dir = -Vt.xy / max(abs(Vt.z), 0.22);
float4 c0 = Texture2DSample(BCt, BCtSampler, UV);
float3 m0 = Texture2DSample(ORMt, ORMtSampler, UV).rgb;
float3 col = c0.rgb;
float spec = 0.12 * m0.r;
if (m0.b > 0.5)
{
    float t = 1.0;
    float found = 0.0;
    for (int i = 1; i <= 12; i++)
    {
        float s = i / 12.0;
        float h = Texture2DSampleLevel(ORMt, ORMtSampler, UV + dir * (WallUV * s), 0).b;
        if (found < 0.5 && h < 0.5) { t = s; found = 1.0; }
    }
    if (found > 0.5)
    {
        float3 face = lerp(float3(0.075, 0.066, 0.058), float3(0.030, 0.019, 0.012), smoothstep(0.0, 0.3, t));
        col = face * pow(1.0 - 0.9 * t, 1.6);
    }
    else
    {
        float2 qb = UV + dir * FloorUV;
        col = Texture2DSampleLevel(BCt, BCtSampler, qb, 0).rgb * Texture2DSampleLevel(ORMt, ORMtSampler, qb, 0).b;
    }
    spec = 0.0;
}
return float4(col, spec);'''
PIT_DITHER = '''
float n = frac(52.9829189 * frac(dot(Parameters.SvPosition.xy + 5.588238 * float(View.StateFrameIndexMod8), float2(0.06711056, 0.00583715))));
return A - n + 0.5;'''


def baked_master(defaults, name='M_Struct_Baked', emissive=False, kind='opaque'):
    """A unique bake (the contract's `baked` materials): BC / N / ORM on UV0, no vertex colour. Round 2 of the props:
    ORM.B is real metallic; `emissive` adds the E map x EmissiveNits x EmissiveScale; kind 'subsurface' (wax) and
    'translucent' (horn panes) change the shading only; 'masked' cuts the surface out by the alpha of BC; 'soak' dithers that alpha (a pool's stained rim); 'pit' is a
    burnt-through hole (see below)."""
    path = FOLDER + '/' + name
    mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
    if mat is None:
        mat = TOOLS.create_asset(name, FOLDER, unreal.Material, unreal.MaterialFactoryNew())
    for _ in range(64):
        if EDIT.get_num_material_expressions(mat) == 0:
            break
        EDIT.delete_all_material_expressions(mat)
    bc = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, -300, parameter_name='BC', texture=defaults['BC'], sampler_type=ST.SAMPLERTYPE_COLOR)
    nm = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, 0, parameter_name='N', texture=defaults['N'], sampler_type=ST.SAMPLERTYPE_NORMAL)
    orm = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, 300, parameter_name='ORM', texture=defaults['ORM'], sampler_type=ST.SAMPLERTYPE_MASKS)
    for node, pin, prop in ((bc, 'RGB', MP.MP_BASE_COLOR), (nm, 'RGB', MP.MP_NORMAL), (orm, 'R', MP.MP_AMBIENT_OCCLUSION), (orm, 'G', MP.MP_ROUGHNESS), (orm, 'B', MP.MP_METALLIC)):
        EDIT.connect_material_property(node, pin, prop)
    if emissive:
        # the contract gives nits; the project's light scale is far below physical (sun 10), so EmissiveScale brings them into it
        em = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, 600, parameter_name='E', texture=defaults['E'], sampler_type=ST.SAMPLERTYPE_COLOR)
        nits = expr(mat, unreal.MaterialExpressionScalarParameter, -600, 800, parameter_name='EmissiveNits', default_value=0.0)
        scale = expr(mat, unreal.MaterialExpressionScalarParameter, -600, 880, parameter_name='EmissiveScale', default_value=0.1)
        glow = custom(mat, -300, 600, 'return E * Nits * Scale;', F3, ['E', 'Nits', 'Scale'], 'Emissive')
        link(em, 'RGB', glow, 'E'); link(nits, '', glow, 'Nits'); link(scale, '', glow, 'Scale')
        EDIT.connect_material_property(glow, '', MP.MP_EMISSIVE_COLOR)
    if kind == 'heart_pulse':
        # Dink.ini plays pictures 1 2 3 4 5 4 3 2 at 75 ms per picture.
        # Follow the coloured silhouette, excluding the checkered drop shadow.
        # Unreal provides the real shadow. Keep the movement within mesh bounds.
        clock = expr(mat, unreal.MaterialExpressionTime, -1150, 690)
        vertex = expr(mat, unreal.MaterialExpressionWorldPosition, -1150, 860)
        centre = expr(mat, unreal.MaterialExpressionObjectPositionWS, -1150, 1030)
        radius = expr(mat, unreal.MaterialExpressionObjectRadius, -1150, 1200)
        beat = custom(mat, -400, 760, """
float phase = 4.0 - abs(frac(Seconds / .60) * 8.0 - 4.0);
float width = 27.0 + phase + max(0.0, phase - 1.0);
float height = 20.0 - saturate(phase) - saturate(phase - 2.0);
float3 local = Vertex - Centre;
float3 scale = float3(width/34.0, width/34.0, height/29.0);
float lift = (.14 - .051*phase) * Radius;
return local * (scale-1.0) + float3(0,0,lift);
""", F3, ['Seconds','Vertex','Centre','Radius'], 'Heart silhouette')
        for node,pin in ((clock,'Seconds'),(vertex,'Vertex'),(centre,'Centre'),(radius,'Radius')):
            link(node,'',beat,pin)
        # A restrained internal reflection keeps red glass and gold distinct
        # even in unlit caves. Avoid moving lights on the eight-heart screen.
        surface = expr(mat, unreal.MaterialExpressionPixelNormalWS, -1130, -700)
        view = expr(mat, unreal.MaterialExpressionCameraVectorWS, -1130, -880)
        shine = custom(mat, -390, -750, """
float press = .5 - .5*cos(Seconds * 10.4719755);
float rim = 1.0 - saturate(dot(Surface,View));
float3 reflected = reflect(-View,Surface);
float sky = smoothstep(.12,.65,reflected.z);
float edge = rim*rim;
float foot = saturate(-Surface.z);
float glint = pow(saturate(dot(reflected,float3(-.455,-.546,.703))),32.0);
float ruby = .014 + .044*foot + .067*edge + .014*sky;
float gold = .004 + .021*sky + .012*edge;
float3 tint = lerp(float3(1,.06,.025),float3(1,.64,.21),Metal);
float3 glow = BC * tint * lerp(ruby,gold,Metal) * (.80 + .35*press);
return glow + glint*lerp(float3(.038,.019,.013),BC*.052,Metal);
""", F3, ['Seconds','BC','Metal','Surface','View'], 'Light through the heart')
        link(clock,'',shine,'Seconds')
        link(bc,'RGB',shine,'BC')
        link(orm,'B',shine,'Metal')
        link(surface,'',shine,'Surface')
        link(view,'',shine,'View')
        rough = custom(mat, -250, 500, 'return clamp(R,.19,.54);',F1,['R'],'Polished surface')
        link(orm,'G',rough,'R')
        for node,prop in ((beat,MP.MP_WORLD_POSITION_OFFSET),(shine,MP.MP_EMISSIVE_COLOR),
                          (rough,MP.MP_ROUGHNESS)):
            if not EDIT.connect_material_property(node,'',prop):
                raise RuntimeError('Missing heart material output '+str(prop))
    elif kind == 'chest_iron':
        # The old iron base is as dark as a dielectric. Recover a steel
        # reflection on bare metal, retaining rust, pits and worn highlights.
        steel = custom(mat, -240, -300, """
            float iron = smoothstep(0.12, 0.94, Packed.b);
            float high = saturate((0.64 - Packed.g) * 3.5);
            float3 finish = min(0.74, Base * 1.54 + float3(0.25,0.27,0.29) + high * 0.09);
            return lerp(Base, finish, iron);
        """, F3, ['Base','Packed'], 'Worn chest iron')
        link(bc,'RGB',steel,'Base')
        link(orm,'RGB',steel,'Packed')
        polish = custom(mat, -240, 280, """
            float iron = smoothstep(0.12, 0.94, Packed.b);
            return lerp(Packed.g, clamp(Packed.g - 0.065, 0.30, 0.75), iron);
        """, F1, ['Packed'], 'Polished straps')
        link(orm,'RGB',polish,'Packed')
        if not (EDIT.connect_material_property(steel,'',MP.MP_BASE_COLOR)
                and EDIT.connect_material_property(polish,'',MP.MP_ROUGHNESS)):
            raise RuntimeError('Missing chest material output')
    elif kind == 'coin_edges':
        # UV1 separates the stamped caps from the cylindrical edges. The
        # edge V coordinate counts coins, even on a single tall cylinder.
        band = expr(mat, unreal.MaterialExpressionTextureCoordinate, -980, 690, coordinate_index=1)
        profile = """
float r = frac(Band.y + .5) - .5;
float pixel = fwidth(Band.y);
float visibility = 1.0 - smoothstep(.28,.84,pixel);
"""
        colour = custom(mat, -350, -640, profile + """
float seam = 1.0 - smoothstep(.02,.107+min(.25,pixel)*.42,abs(r));
float tone = frac(6.19 * frac(floor(Band.y)*.618));
float shade = lerp(.88, (.90 + .18*tone)*(1.0-.76*seam), visibility);
return BC * (Band.x > 1.5 ? shade : 1.0);
""", F3, ['Band','BC'], 'Coin seams')
        normal = custom(mat, -350, 650, profile + """
float lip = sign(r) * (1.0 - smoothstep(.025,.22,abs(r)));
float cuts = 104.0 * Band.x;
float milling = sin(cuts*6.2831853) * (1.0-smoothstep(.14,.48,fwidth(cuts)));
float3 edge = normalize(float3(.18*milling, -.91*lip*visibility, 1.0));
return Band.x > 1.5 ? edge : N;
""", F3, ['Band','N'], 'Milled rims')
        for node,sample,pin,prop in ((colour,bc,'BC',MP.MP_BASE_COLOR),(normal,nm,'N',MP.MP_NORMAL)):
            link(band, '', node, 'Band')
            link(sample, 'RGB', node, pin)
            if not EDIT.connect_material_property(node,'',prop):
                raise RuntimeError('Missing coin material output '+str(prop))
    elif kind == 'ice_star':
        # The ice star Dink throws (script-made sprite 163): cold light held in the needles, brightest at the heart and
        # along the rims. No translucency: it must read against snow, grass and cave floors, and it casts a shadow.
        surface = expr(mat, unreal.MaterialExpressionPixelNormalWS, -1130, 640)
        view = expr(mat, unreal.MaterialExpressionCameraVectorWS, -1130, 780)
        where = expr(mat, unreal.MaterialExpressionWorldPosition, -1130, 920)
        centre = expr(mat, unreal.MaterialExpressionObjectPositionWS, -1130, 1060)
        radius = expr(mat, unreal.MaterialExpressionObjectRadius, -1130, 1200)
        glow = custom(mat, -480, 800, """
float rim = pow(1.0 - saturate(dot(Surface, View)), 2.4);
float core = pow(1.0 - saturate(length(Where - Centre) / max(Radius, 1.0)), 2.0);
float vein = saturate(dot(BC, .3333) * 1.7 - .55);
return float3(.03,.20,.85) * (.12 + 1.1*core + .6*rim) + float3(.22,.52,1.0) * vein * (.10 + .4*core);
""", F3, ['Surface','View','Where','Centre','Radius','BC'], 'Cold light in the ice')
        for node,sock,pin in ((surface,'','Surface'),(view,'','View'),(where,'','Where'),(centre,'','Centre'),(radius,'','Radius'),(bc,'RGB','BC')):
            link(node,sock,glow,pin)
        wet = custom(mat, -300, 520, 'return clamp(R*.55,.06,.32);', F1, ['R'], 'Wet ice')
        link(orm,'G',wet,'R')
        for node,prop in ((glow,MP.MP_EMISSIVE_COLOR),(wet,MP.MP_ROUGHNESS)):
            if not EDIT.connect_material_property(node,'',prop):
                raise RuntimeError('Missing ice star material output '+str(prop))
    elif kind == 'bomb_heat':
        # dam-bom.c swaps pictures 1, 2 and 3 of the bomb (black, dull red, red) faster and faster until it bursts. The
        # iron glows by the scalar Heat, which UDinkArtFamilySubsystem sets from families.json script_heat per picture.
        heat = expr(mat, unreal.MaterialExpressionScalarParameter, -1130, 640, parameter_name='Heat', default_value=0.0)
        glow = custom(mat, -480, 760, """
float iron = saturate(Packed.b * 1.6 + .25);
float grain = .55 + .9 * saturate(dot(BC,.3333) * 4.0);
return lerp(float3(.30,.006,.001), float3(.62,.045,.004), Heat) * Heat * grain * iron * Packed.r;
""", F3, ['Heat','Packed','BC'], 'Red hot iron')
        link(heat,'',glow,'Heat'); link(orm,'RGB',glow,'Packed'); link(bc,'RGB',glow,'BC')
        if not EDIT.connect_material_property(glow,'',MP.MP_EMISSIVE_COLOR):
            raise RuntimeError('Missing bomb material output')
    elif kind == 'save_pulse':
        # Sequence 449 runs 1 2 3 4 5 4 3 2 at 135 ms per frame. Use
        # world time so the glow survives LOD changes and pauses with play.
        mask = expr(mat, unreal.MaterialExpressionVertexColor, -1180, 740)
        clock = expr(mat, unreal.MaterialExpressionTime, -1180, 1030)
        glow = custom(mat, -490, 970, """
float frame = floor(frac(Seconds / 1.08) * 8.0);
float heat = 1.0 - abs(frame - 4.0) * .25;
float grain = clamp(.43 + 7.5 * Surface.g,.5,1.06);
return float3(.95,.002,.0006) * grain * heat * heat * Inlay.r * Inlay.r;
""", F3, ['Seconds','Inlay','Surface'], 'Save machine, red hot iron')
        link(clock, '', glow, 'Seconds')
        link(mask, '', glow, 'Inlay')
        link(bc, 'RGB', glow, 'Surface')
        colour = custom(mat, -320, -660, """
float3 metal = lerp(float3(.095,.085,.078), float3(.44,.218,.057), Paint.b);
return lerp(BC*1.32, metal*(.66+BC.g*5.0), Paint.g)*Tone;
""", F3, ['BC','Paint','Tone'], 'Stone, oak and burnished iron')
        link(bc, 'RGB', colour, 'BC')
        link(mask, '', colour, 'Paint')
        link(mask, 'A', colour, 'Tone')
        rough = custom(mat, -300, 520, 'return lerp(clamp(R,.45,.92),.32+.24*R,Paint.g);',
                       F1,['R','Paint'],'Worn edges')
        link(orm, 'G', rough, 'R')
        link(mask, '', rough, 'Paint')
        for node,pin,prop in ((glow,'',MP.MP_EMISSIVE_COLOR),(colour,'',MP.MP_BASE_COLOR),
                              (rough,'',MP.MP_ROUGHNESS),(mask,'G',MP.MP_METALLIC)):
            if not EDIT.connect_material_property(node,pin,prop):
                raise RuntimeError('Missing save machine material output '+str(prop))
    elif kind == 'subsurface':
        mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_SUBSURFACE)
        sss = custom(mat, -300, -500, 'return C * 0.9;', F3, ['C'], 'Subsurface colour')
        link(bc, 'RGB', sss, 'C')
        EDIT.connect_material_property(sss, '', MP.MP_SUBSURFACE_COLOR)
        EDIT.connect_material_property(expr(mat, unreal.MaterialExpressionScalarParameter, -300, -420, parameter_name='Scatter', default_value=0.6), '', MP.MP_OPACITY)
    elif kind == 'translucent':
        mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_TRANSLUCENT)
        mat.set_editor_property('two_sided', True)
        mat.set_editor_property('translucency_lighting_mode', unreal.TranslucencyLightingMode.TLM_SURFACE)
        EDIT.connect_material_property(expr(mat, unreal.MaterialExpressionScalarParameter, -300, -420, parameter_name='Opacity', default_value=0.75), '', MP.MP_OPACITY)
    elif kind == 'masked':
        # cut-out: the alpha of the BC map is the opacity mask (hair cards, the blood and scorch ground cards of the corpse kit)
        mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
        mat.set_editor_property('two_sided', True)
        mat.set_editor_property('opacity_mask_clip_value', 0.4)
        EDIT.connect_material_property(bc, 'A', MP.MP_OPACITY_MASK)
    elif kind == 'soak':
        # A pool of blood on the ground (corpse kit, 23 Nov 2026 review: the pool's edge was the cut of a card). The sheet's alpha runs from 1 in the
        # pool through a stain that thins out to 0 (Corpses/tools/gore_sheets.py blood_sheet soak_rim); the cover is dithered against a per-frame noise
        # as the pit's is, so the stain fades into whatever ground lies under the card instead of ending in a cut
        mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
        mat.set_editor_property('two_sided', True)
        mat.set_editor_property('opacity_mask_clip_value', 0.5)
        dith = custom(mat, -300, -560, PIT_DITHER, F1, ['A'], 'Cover dithered per frame (the blood soaks into the ground)')
        EDIT.connect_material_property(expr(mat, unreal.MaterialExpressionScalarParameter, -300, -640, parameter_name='Specular', default_value=0.1), '', MP.MP_SPECULAR)
        link(bc, 'A', dith, 'A')
        EDIT.connect_material_property(dith, '', MP.MP_OPACITY_MASK)
    elif kind == 'pit':
        # A hole burnt through planks or a wall (corpse kit, picture 158; Corpses/tools/gore_sheets.py pit_sheet). The sheet is flat;
        # ORM.b is not metallic here but the void mask. Inside the void the shader walks the view ray down through the thickness of
        # the planks (PitWallUV, in UV units): where it leaves the void it shows the charred cut face of the far side, else what
        # lies below (the BC of the void, read PitFloorUV deeper). The void has no specular at all: a lit black sheet is grey.
        # The cover (BC alpha) is dithered against a per-frame noise, so the scorch fades into the floor instead of ending in a cut.
        mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
        mat.set_editor_property('two_sided', True)
        mat.set_editor_property('opacity_mask_clip_value', 0.5)
        uv = expr(mat, unreal.MaterialExpressionTextureCoordinate, -1500, -900)
        bct = expr(mat, unreal.MaterialExpressionTextureObjectParameter, -1500, -800, parameter_name='PitBC', texture=defaults['BC'], sampler_type=ST.SAMPLERTYPE_COLOR)
        ormt = expr(mat, unreal.MaterialExpressionTextureObjectParameter, -1500, -700, parameter_name='PitORM', texture=defaults['ORM'], sampler_type=ST.SAMPLERTYPE_MASKS)
        wall = expr(mat, unreal.MaterialExpressionScalarParameter, -1500, -600, parameter_name='PitWallUV', default_value=0.03)
        floor_ = expr(mat, unreal.MaterialExpressionScalarParameter, -1500, -520, parameter_name='PitFloorUV', default_value=0.10)
        pit = custom(mat, -1100, -800, PIT_CODE, unreal.CustomMaterialOutputType.CMOT_FLOAT4, ['UV', 'BCt', 'ORMt', 'WallUV', 'FloorUV'], 'Burnt-through hole: far wall by parallax, void without specular')
        for node, pin in ((uv, 'UV'), (bct, 'BCt'), (ormt, 'ORMt'), (wall, 'WallUV'), (floor_, 'FloorUV')):
            link(node, '', pit, pin)
        rgb = expr(mat, unreal.MaterialExpressionComponentMask, -800, -850, r=True, g=True, b=True, a=False)
        spec = expr(mat, unreal.MaterialExpressionComponentMask, -800, -750, r=False, g=False, b=False, a=True)
        link(pit, '', rgb, ''); link(pit, '', spec, '')
        EDIT.connect_material_property(rgb, '', MP.MP_BASE_COLOR)
        EDIT.connect_material_property(spec, '', MP.MP_SPECULAR)
        EDIT.connect_material_property(expr(mat, unreal.MaterialExpressionConstant, -300, 420, r=0.0), '', MP.MP_METALLIC)
        dith = custom(mat, -300, -560, PIT_DITHER, F1, ['A'], 'Cover dithered per frame (the scorch fades out)')
        link(bc, 'A', dith, 'A')
        EDIT.connect_material_property(dith, '', MP.MP_OPACITY_MASK)
    EDIT.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
    EDIT.recompile_material(mat)
    save(mat)
    return mat


STAIRWELL_CODE = """
// The flight going down under a floor that cannot be cut, drawn on the quad that closes the opening (30 Nov 2026, third
// look). UV: 0..1 over the opening, U along the flight (down towards U = 1). Size = (length m, width m, rise m),
// Going = going m (its own pin: a vector parameter's plain output is RGB; `Size.w` never compiled and the game drew
// the default material). The view ray is carried into the opening's own metres from the screen derivatives of UV and
// world position, so it is right whatever way the quad's UVs run (the right-hand well is mirrored; the tangent-space
// camera vector read the mirrored one backwards and the picture stood up as a lid).
float3 D = -normalize(V);
float2 ax = ddx(UV), ay = ddy(UV);
float3 px = ddx(WP), py = ddy(WP);
float det = ax.x * ay.y - ay.x * ax.y;
det = abs(det) < 1e-12 ? 1e-12 : det;
float3 T = (px * ay.y - py * ax.y) / det;      // cm per unit of U
float3 B = (py * ax.x - px * ay.x) / det;      // cm per unit of V
float3 Nn = normalize(N);
float3 d = float3(dot(D, T) / max(dot(T, T), 1e-6) * 100.0 * Size.x, dot(D, B) / max(dot(B, B), 1e-6) * 100.0 * Size.y, min(dot(D, Nn), -0.06));
float3 p = float3(UV.x * Size.x, UV.y * Size.y, 0.0);
float3 q = p, prev = p;
float hit = 0.0;
for (int i = 0; i < 96; i++)
{
    prev = q; q = p + d * (0.035 * (i + 1));
    if (q.x < 0.0 || q.x > Size.x || q.y < 0.0 || q.y > Size.y) { hit = 2.0; break; }
    if (q.z < -(floor(q.x / Going) + 1.0) * Size.z) { hit = 1.0; break; }
}
if (hit < 0.5) return float3(0.0, 0.0, 0.0);
// the crossing itself, by halving the last step (crisp nosings instead of 3.5 cm bands)
float3 a = prev, b = q;
for (int j = 0; j < 7; j++)
{
    float3 m = (a + b) * 0.5;
    bool out_ = m.x < 0.0 || m.x > Size.x || m.y < 0.0 || m.y > Size.y;
    bool under = !out_ && m.z < -(floor(m.x / Going) + 1.0) * Size.z;
    if (out_ || under) b = m; else a = m;
}
q = a;
float depth = max(-q.z, 0.0);
// daylight falls in through the opening: it dies with depth, and the walls shade the flight's edges
float light = exp(-depth * 1.45);
float side = min(q.y, Size.y - q.y);
float k = floor(q.x / Going);
float tread = -(k + 1.0) * Size.z;
float f = frac(q.x / Going);
float3 col;
if (hit < 1.5)
{
    bool riser = (q.z - tread) > 0.012;
    float grain = 0.86 + 0.14 * sin(q.y * 41.0 + k * 5.0) * sin(q.y * 7.3 + k * 1.7);
    if (riser)
        col = Wood * 0.30 * grain * (0.55 + 0.45 * saturate((q.z - tread) / Size.z));     // a riser stands in its own tread's shade
    else
    {
        float nosing = smoothstep(0.80, 0.97, f);                 // the worn front edge catches the light
        float back = 0.45 + 0.55 * smoothstep(0.0, 0.35, f);      // the corner under the riser above is dark
        col = Wood * (0.95 + 0.55 * nosing) * back * grain;
    }
    col *= 0.6 + 0.4 * saturate(side / 0.18);
}
else
{
    // the well's walls: dark boards, and the stringer, a band that goes down with the treads
    float wk = floor(clamp(q.x, 0.0, Size.x - 0.001) / Going);
    float above = q.z + (wk + 1.0) * Size.z;                       // height over the tread beside this piece of wall
    float stringer = 1.0 - smoothstep(0.20, 0.24, above);
    float boards = 0.82 + 0.18 * step(0.06, frac(depth / 0.19));
    col = Wood * lerp(0.26 * boards, 0.48, stringer);
    if (q.x <= 0.0 || q.x >= Size.x) col = Wood * 0.22 * boards;
}
return col * light;
"""


def empty_opening_material(name):
    path = FOLDER + '/' + name
    mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
    if mat is None:
        mat = TOOLS.create_asset(name, FOLDER, unreal.Material, unreal.MaterialFactoryNew())
    for _ in range(64):
        if EDIT.get_num_material_expressions(mat) == 0:
            break
        EDIT.delete_all_material_expressions(mat)
    return mat


def finish_opening_material(mat, pit, glow):
    mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_UNLIT)
    lit = expr(mat, unreal.MaterialExpressionMultiply, -300, 0)
    link(pit, '', lit, 'A')
    link(expr(mat, unreal.MaterialExpressionScalarParameter, -500, 260, parameter_name='Glow', default_value=float(glow)), '', lit, 'B')
    held = expr(mat, unreal.MaterialExpressionEyeAdaptationInverse, -150, 0)
    for pin_name in ('LightValue', 'LightValueInput', ''):
        if EDIT.connect_material_expressions(lit, '', held, pin_name):
            break
    else:
        raise RuntimeError('cannot connect the picture to EyeAdaptationInverse')
    EDIT.connect_material_property(held, '', MP.MP_EMISSIVE_COLOR)
    # the wells are drawn as instances (families.json stairs_wood): without the flag they showed the grey default material
    mat.set_editor_property('used_with_instanced_static_meshes', True)
    EDIT.recompile_material(mat)
    save(mat)
    return mat


SINKHOLE_CODE = """
// Carry the camera ray into the two axes of the inset disc. Their signs
// come from the UVs, so a mirrored face or a turned placement still works.
float2 ax = ddx(UV), ay = ddy(UV);
float3 px = ddx(WP), py = ddy(WP);
float orientation = ax.x * ay.y < ay.x * ax.y ? -1.0 : 1.0;
float3 T = (px * ay.y - py * ax.y) * orientation;
float3 B = (py * ax.x - px * ay.x) * orientation;
float3 D = -normalize(V);
float2 dir = float2(dot(D, T) * rsqrt(max(dot(T, T), 1e-12)),
                    dot(D, B) * rsqrt(max(dot(B, B), 1e-12)));
float2 p = UV * 2.0 - 1.0;
// The far root of the ray against a cylinder in units of mouth radius.
// Looking straight down sees no wall. Fade before the texture can alias.
float a = max(dot(dir, dir), 1e-6);
float b = dot(p, dir);
float t = (sqrt(max(0.0, b*b + a * (1.0 - dot(p,p)))) - b) / a;
float depth = t * max(abs(dot(D, normalize(cross(T, B)))), 0.06);
float2 hit = p + t * dir;
float3 q = float3(hit, depth);
float grain = 0.0;
float weight = 0.5;
[unroll] for (int i = 0; i < 4; ++i)
{
    float3 v = q * 6.2;
    float3 h = frac(v);
    h = h*h*(3.0-2.0*h);
    float3 f = floor(v);
    float4 a0 = dot(f, float3(1,31,113)) + float4(0,1,31,32);
    float4 r = lerp(frac(sin(a0) * 17836.7), frac(sin(a0 + 113.0) * 17836.7), h.z);
    float2 s = lerp(r.xy, r.zw, h.y);
    grain += weight * lerp(s.x, s.y, h.x);
    q *= 2.21;
    weight *= 0.53;
}
float bed = frac(depth * 3.6 + hit.x * 0.39 + grain * 0.91);
float ridges = smoothstep(0.0,0.14,bed) * (1.0 - smoothstep(0.8,1.0,bed));
float shade = exp2(-4.7 * depth) * (0.12 + grain * grain * 2.8) * (0.38 + 0.62 * ridges);
return float3(0.049,0.035,0.024) * shade;
"""


FISSURE_CODE = """
// UV.y crosses the gap between two irregular edges. Recover the rate at
// which the ray crosses the gap in world units from the screen gradients.
float3 X = ddx(WP), Y = ddy(WP);
float3 N = normalize(cross(X, Y));
float3 d = (ddx(UV.y)*cross(Y, N) + ddy(UV.y)*cross(N, X)) / max(length(cross(X,Y)), 1e-6);
float3 R = -normalize(V);
float rate = dot(R, d);
float travel = (rate < 0 ? UV.y : 1.0-UV.y) / max(abs(rate), 0.00001);
float depth = travel * max(abs(dot(R,N)), .08);
float along = UV.x + min(travel, 175.) * dot(R, normalize(cross(N,d))) * .0016;
float2 p = float2(along * 27, min(depth, 132.) * .11);
float grain = 0;
[unroll] for (int i = 0; i < 3; ++i)
{
    float2 h = smoothstep(0.,1.,frac(p));
    float4 r = frac(sin(dot(floor(p),float2(7,53))+float4(0,7,53,60)) * 23957.7);
    grain += lerp(lerp(r.x,r.y,h.x),lerp(r.z,r.w,h.x),h.y)*.3333;
    p *= 2.2;
}
float ledge = smoothstep(.11,.9,frac(grain*1.3+depth*.063));
float light = exp2(-.074*depth)*(.4 + .6*ledge) * grain * grain;
return float3(.0021,.0016,.00135) + float3(.14,.106,.089)*light;
"""


def lava_material(name, row):
    """A stationary cooling skin over slow-moving seams in the raised lava bed."""
    mat = empty_opening_material(name)
    uv = expr(mat, unreal.MaterialExpressionTextureCoordinate, -2150, -230)
    clock = expr(mat, unreal.MaterialExpressionTime, -2150, 150)
    tint = expr(mat, unreal.MaterialExpressionVertexColor, -1140, 550)
    textures = {k: LIB.load_asset(v) for k, v in row['files'].items()}
    if not all(textures.values()):
        raise RuntimeError('The shared LavaCrust texture set must be installed first.')

    def sample(k, pos, x, y, sampler=ST.SAMPLERTYPE_MASKS):
        t = expr(mat, unreal.MaterialExpressionTextureSample, x, y, texture=textures[k], sampler_type=sampler)
        link(pos, '', t, 'UVs')
        return t

    def coords(code, y):
        t = custom(mat, -1920, y, code, unreal.CustomMaterialOutputType.CMOT_FLOAT2,
                   ['P', 'Seconds'], 'Flow coordinates')
        link(uv, '', t, 'P')
        link(clock, '', t, 'Seconds')
        return t

    macro = sample('Macro', coords('return P*.248;', -320), -1700, -320)
    flow = sample('Macro', coords('return float2(.83*P.x+.36*P.y,.48*P.y-.21*P.x)+Seconds*float2(.013,-.008);', 180), -1670, 180)
    warp = custom(mat, -1390, -250, 'return P+(.17*Rock.rg-.085);',
                  unreal.CustomMaterialOutputType.CMOT_FLOAT2, ['P', 'Rock'], 'Break up the repeating fissures')
    link(macro, 'RGB', warp, 'Rock')
    link(uv, '', warp, 'P')
    base = sample('BC', warp, -1070, -800, ST.SAMPLERTYPE_COLOR)
    surface = sample('N', warp, -1070, -570, ST.SAMPLERTYPE_NORMAL)
    orm = sample('ORM', warp, -1070, -310)
    fissure = sample('E', warp, -1070, -20)
    heat = custom(mat, -730, 40, """
// Crests cool first. Exposed liquid collects in the troughs, eroding
// the edges of the dark plates. Only the inner currents move.
float cooled = 1.-smoothstep(.11,.86, Bed.r);
float f = .50*Bed.r+.22*Rock.r+.31*Current.g+.21*Current.b+.19*(1.-AO);
float molten = smoothstep(.66,.98,f);
float split = pow(saturate(Clink),.47)*(.62+.35*Rock.b);
float seam = (1.-smoothstep(.0,.127,abs(f-.76)))*.22;
return saturate(max(molten+seam,split)*(1.-.81*cooled)*smoothstep(.53,.99,Bed.g));
""", F1, ['Bed','Rock','Current','Clink','AO'], 'Molten pockets beneath clinker')
    for node, channel, pin in ((tint,'','Bed'),(macro,'RGB','Rock'),(flow,'RGB','Current'),(fissure,'R','Clink'),(orm,'R','AO')):
        link(node, channel, heat, pin)
    emission = custom(mat, -360, 110, """
float3 glow = lerp(float3(.94,.016,.002),float3(1.,.109,.005),smoothstep(.26,.83,Heat));
glow += float3(.0,.153,.023)*smoothstep(.86,1.,Heat);
return glow*(.00045+Heat*Heat*(.056+.19*Heat))*(.61+.78*Vein.r);
""", F3, ['Heat','Vein'], 'Red seams and orange cores')
    link(heat, '', emission, 'Heat')
    link(flow, 'RGB', emission, 'Vein')
    albedo = custom(mat, -450, -720, 'return BC*(1.4-.88*Heat);', F3, ['BC','Heat'], 'Cooled basalt')
    link(base, 'RGB', albedo, 'BC')
    link(heat, '', albedo, 'Heat')
    rough = custom(mat, -430, -290, 'return lerp(max(.56,R),.32,Heat);', F1, ['R','Heat'], 'Molten surface')
    link(orm, 'G', rough, 'R')
    link(heat, '', rough, 'Heat')
    for node, channel, prop in ((emission,'',MP.MP_EMISSIVE_COLOR),(albedo,'',MP.MP_BASE_COLOR),
                                (surface,'RGB',MP.MP_NORMAL),(orm,'R',MP.MP_AMBIENT_OCCLUSION),
                                (rough,'',MP.MP_ROUGHNESS)):
        if not EDIT.connect_material_property(node, channel, prop):
            raise RuntimeError(f'Cannot connect {prop} on {name}')
    mat.set_editor_property('used_with_instanced_static_meshes', True)
    EDIT.recompile_material(mat)
    save(mat)
    return mat


def opening_material(name, kind):
    """Continue the throat below the solid floor. Preserve the original collision."""
    mat = empty_opening_material(name)
    code = FISSURE_CODE if kind == 'fissure' else SINKHOLE_CODE
    pit = custom(mat, -500, 0, code, F3, ['UV', 'V', 'WP'], 'Opening below the rim')
    link(expr(mat, unreal.MaterialExpressionTextureCoordinate, -900, -200), '', pit, 'UV')
    link(expr(mat, unreal.MaterialExpressionCameraVectorWS, -900, -100), '', pit, 'V')
    link(expr(mat, unreal.MaterialExpressionWorldPosition, -900, 0, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE), '', pit, 'WP')
    return finish_opening_material(mat, pit, 1.0)


def stairwell_material(name, row):
    """A stair opening in a floor that cannot be cut (materials row "procedural": "stairwell"; FableF/tools/build_stair_pit.py):
    the quad that closes the opening shows the flight going down under it: a stepped box marched along the view ray,
    treads lighter at their nosing, risers and the well's walls darker, everything sinking into the dark.
    UNLIT and held against the camera's exposure (EyeAdaptationInverse): as a lit surface the quad took the railing's
    shadow and the room's light and read as a dark floor (23 Nov); as plain emissive the dim room's exposure lifted it
    into a pale lid, and more glow made it worse (26 Nov). Scalar Glow (row "glow", default 1) scales the whole picture
    (`dink.MatParam Stair_Pit Glow 1.5` to try it in the game)."""
    mat = empty_opening_material(name)
    size = row.get('size_m', [2.9, 1.2])
    wood = row.get('wood', [0.165, 0.092, 0.04])
    pit = custom(mat, -500, 0, STAIRWELL_CODE, F3, ['UV', 'V', 'WP', 'N', 'Size', 'Going', 'Wood'], 'Stair flight under the floor')
    link(expr(mat, unreal.MaterialExpressionTextureCoordinate, -900, -200), '', pit, 'UV')
    link(expr(mat, unreal.MaterialExpressionCameraVectorWS, -900, -100), '', pit, 'V')
    link(expr(mat, unreal.MaterialExpressionWorldPosition, -900, 0, world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_CAMERA_RELATIVE), '', pit, 'WP')
    link(expr(mat, unreal.MaterialExpressionVertexNormalWS, -900, 100), '', pit, 'N')
    dims = expr(mat, unreal.MaterialExpressionVectorParameter, -900, 200, parameter_name='Size',
                default_value=unreal.LinearColor(float(size[0]), float(size[1]), float(row.get('rise_m', 0.1944)), float(row.get('going_m', 0.235))))
    link(dims, '', pit, 'Size')
    link(dims, 'A', pit, 'Going')
    link(expr(mat, unreal.MaterialExpressionVectorParameter, -900, 400, parameter_name='Wood', default_value=unreal.LinearColor(float(wood[0]), float(wood[1]), float(wood[2]), 1.0)), '', pit, 'Wood')
    return finish_opening_material(mat, pit, row.get('glow', 1.0))


def potion_master():
    """Shared opaque glass, liquid and stopper for sequences 55–57 and 75."""
    name = 'M_Potion_Flask'
    path = FOLDER + '/' + name
    mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
    if mat is None:
        mat = TOOLS.create_asset(name, FOLDER, unreal.Material, unreal.MaterialFactoryNew())
    EDIT.delete_all_material_expressions(mat)
    mat.set_editor_property('used_with_instanced_static_meshes', True)

    clock = expr(mat, unreal.MaterialExpressionTime, -1680, -840)
    vertex = expr(mat, unreal.MaterialExpressionWorldPosition, -1680, -630,
                  world_position_shader_offset=unreal.WorldPositionIncludedOffsets.WPT_EXCLUDE_ALL_SHADER_OFFSETS)
    centre = expr(mat, unreal.MaterialExpressionObjectPositionWS, -1680, -450)
    radius = expr(mat, unreal.MaterialExpressionObjectRadius, -1680, -300)
    local = expr(mat, unreal.MaterialExpressionTransformPosition, -1370, -300,
                 transform_source_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_WORLD,
                 transform_type=unreal.MaterialPositionTransformSource.TRANSFORMPOSSOURCE_INSTANCE)
    link(vertex, '', local, '')
    vc = expr(mat, unreal.MaterialExpressionVertexColor, -1370, 240)
    camera = expr(mat, unreal.MaterialExpressionCameraVectorWS, -1370, 400)
    normal = expr(mat, unreal.MaterialExpressionPixelNormalWS, -1370, 530)
    dye = expr(mat, unreal.MaterialExpressionVectorParameter, -1680, 50,
               parameter_name='Dye', default_value=unreal.LinearColor(1., .018, .035, 1.))
    mega = expr(mat, unreal.MaterialExpressionScalarParameter, -1680, 240, parameter_name='AllStats')
    # Fourteen pictures at 75 ms. Compress at the foot, rise, then settle.
    # All displacement scales with the actor, including a shrinking pickup.
    hop = custom(mat, -680, -820, """
float phase = frac(Seconds/1.05)*14.;
float t = saturate((phase-4.)/10.);
float arc = 4.*t*(1.-t);
float press = 1.-smoothstep(0.,3.5,abs(phase-3.5));
float3 q = Vertex-Centre;
float bottom = q.z + .846*Radius;
return float3(q.xy*(.078*press-.023*arc), .171*Radius*arc-.116*bottom*press);
""", F3, ['Vertex', 'Centre', 'Radius', 'Seconds'], 'Flask hop')
    for node, pin in ((vertex,'Vertex'), (centre,'Centre'), (radius,'Radius'), (clock,'Seconds')):
        link(node, '', hop, pin)

    colour = custom(mat, -1110, -30, """
// Cross-fade only the all-stat flask through the three original colours.
float phase = frac(Seconds/1.05)*3.;
float3 red = float3(1.,.018,.035);
float3 blue = float3(.022,.29,1.);
float3 violet = float3(.49,.037,1.);
float3 cycle = phase<1. ? lerp(blue,red,smoothstep(.3,1.,phase)) :
               phase<2. ? lerp(red,violet,smoothstep(1.3,2.,phase)) :
                          lerp(violet,blue,smoothstep(2.3,3.,phase));
return lerp(Dye,cycle,AllStats);
""", F3, ['Seconds','Dye','AllStats'], 'Potion colour')
    for node, pin in ((clock,'Seconds'), (dye,'Dye'), (mega,'AllStats')):
        link(node, '', colour, pin)
    # Use the original local centimetres even during the hop. The FBX has a
    # single material slot. Alpha separates the stopper and whipping from glass.
    body = custom(mat, -690, -360, """
if (Stopper > .5)
{
    float3 cell = floor(P*float3(9.,9.,17.));
    float3 h = frac(cell*.1031);
    h += dot(h,h.yzx+33.33);
    float pits = frac((h.x+h.y)*h.z);
    float grain = sin(P.z*32.+.6*sin(P.x*11.+P.y*8.));
    float cork = (.64+.3*pits+.08*grain)*(.4+.6*smoothstep(.07,.17,pits));
    float binding = 1.-smoothstep(30.,31.,P.z);
    return lerp(float3(.56,.29,.109)*cork, float3(.39,.18,.045)*(.72+.24*grain), binding);
}
float z = P.z;
float meniscus = 12.1 + .55*sin(Seconds*5.984+P.x*.24) + .017*dot(P.xy,P.xy);
float fill = 1.-smoothstep(meniscus-.12,meniscus+.08,z);
float lip = smoothstep(29.7,30.2,z)*(1.-smoothstep(31.,31.55,z));
float3 emptyGlass = float3(.017,.021,.024) + Tint*.038;
return lerp(emptyGlass,Tint*.137,fill) + lip*(.025+.1*Tint);
""", F3, ['P','Tint','Stopper','Seconds'], 'Cork, twine and tinted glass')
    light = custom(mat, -690, 90, """
if (Stopper > .5) return float3(0.,0.,0.);
float phase = Seconds*5.984;
float z = P.z;
float meniscus = 12.1 + .55*sin(phase+P.x*.24) + .017*dot(P.xy,P.xy);
float depth = meniscus-z;
float full = smoothstep(-.10,.16,depth);
float levelEdge = 1.-smoothstep(.03,.27,abs(depth));
float facing = saturate(dot(N,V));
float rim = pow(1.-facing,3.);
float side = dot(N.xy,float2(V.y,-V.x));
float pool = smoothstep(.4,3.4,z)*(1.-smoothstep(8.,13.,z));
float lens = (1.-rim)*(.30+.50*pool+.48*side*side);
float foot = 1.-smoothstep(.15,.85,abs(z-2.4));
float3 liquid = Tint*(.032+full*(.055+.63*lens+.30*foot)+.24*levelEdge);
float3 edge = lerp(Tint,float3(.77,.91,1.),.45)*(.145*rim+.21*levelEdge);
float shine = 1.-smoothstep(.009,.098,abs(side-.48));
float streak = shine*smoothstep(1.,6.,z)*(1.-smoothstep(14.,27.,z));
float spot = length(float2(side-.48,.14*(z-9.-1.4*sin(phase))));
float flash = (1.-smoothstep(.015,.12,spot))*(.6+1.1*pow(saturate(sin(phase)),6.));
return .024*liquid + .041*edge + (.003*streak+.059*flash)*float3(.86,.95,1.);
""", F3, ['P','Tint','Stopper','Seconds','V','N'], 'Liquid depth, meniscus and glint')
    for shader in (body, light):
        link(local, '', shader, 'P')
        link(colour, '', shader, 'Tint')
        link(vc, 'A', shader, 'Stopper')
        link(clock, '', shader, 'Seconds')
    link(camera, '', light, 'V')
    link(normal, '', light, 'N')
    rough = custom(mat, -380, 480, 'return lerp(.147,.82,Stopper);', F1, ['Stopper'], 'Glass polish')
    link(vc, 'A', rough, 'Stopper')
    for node, prop in ((body,MP.MP_BASE_COLOR), (rough,MP.MP_ROUGHNESS),
                       (hop,MP.MP_WORLD_POSITION_OFFSET), (light,MP.MP_EMISSIVE_COLOR)):
        if not EDIT.connect_material_property(node,'',prop):
            raise RuntimeError('Missing potion output ' + str(prop))
    EDIT.recompile_material(mat)
    save(mat)
    return mat


def instance(name, parent, textures, scalars, vectors):
    path = FOLDER + '/' + name
    mi = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
    if mi is None:
        mi = TOOLS.create_asset(name, FOLDER, unreal.MaterialInstanceConstant, unreal.MaterialInstanceConstantFactoryNew())
    EDIT.clear_all_material_instance_parameters(mi)
    EDIT.set_material_instance_parent(mi, parent)
    for k, v in textures.items():
        EDIT.set_material_instance_texture_parameter_value(mi, k, v)
    for k, v in scalars.items():
        EDIT.set_material_instance_scalar_parameter_value(mi, k, float(v))
    for k, v in vectors.items():
        EDIT.set_material_instance_vector_parameter_value(mi, k, unreal.LinearColor(v[0], v[1], v[2], 1.0))
    EDIT.update_material_instance(mi)
    save(mi)
    return mi


def import_module(fbx, name):
    """One FBX with objects <name>_LOD0.._LOD2 (or a single object <name>) and UCX hulls -> one static mesh
    with the LODs the file holds, no collision."""
    target = FOLDER + '/' + name
    key = stamp_of(fbx, 'town2')
    existing = LIB.load_asset(target) if LIB.does_asset_exist(target) else None
    if existing is not None and unchanged(existing, target, fbx, 'town2'):
        return existing, False
    temp = FOLDER + '/_Import'
    options = unreal.FbxImportUI()
    for k, v in {'automated_import_should_detect_type': False, 'mesh_type_to_import': unreal.FBXImportType.FBXIT_STATIC_MESH,
                 'import_mesh': True, 'import_materials': False, 'import_textures': False, 'import_animations': False}.items():
        options.set_editor_property(k, v)
    opts = options.static_mesh_import_data
    for k, v in {'combine_meshes': False, 'import_mesh_lods': False, 'remove_degenerates': True, 'auto_generate_collision': False,
                 'generate_lightmap_u_vs': False, 'convert_scene': True, 'convert_scene_unit': True, 'import_uniform_scale': 1.0,
                 'vertex_color_import_option': unreal.VertexColorImportOption.REPLACE,
                 'normal_import_method': unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS}.items():
        opts.set_editor_property(k, v)
    if KIT.name == 'Corpses' and name.startswith(('SM_Corpse_', 'SM_Dink_Dead_')) and name != 'SM_Corpse_Knight_PR':
        # The fitted bodies carry Blender's tangent space on every LOD.
        opts.set_editor_property('normal_import_method', unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS)
    if (KIT.name, name) in {('Stonebrook', 'SM_Cottage_Stonebrook_PR'),
                             ('Stonebrook', 'SM_Cottage_Stonebrook_PR_Burning'),
                             ('Stonebrook', 'SM_Cottage_Stonebrook_PR_Burnt'),
                             ('Stonebrook', 'SM_Cottage_Thatched_Small_PR'),
                             ('Stonebrook', 'SM_Cottage_Thatched_Large_PR'),
                             ('Misc', 'SM_Cottage_Thatched_LShape_PR')}:
        # Preserve the split tangents on the rolled thatch and timber ends.
        opts.set_editor_property('normal_import_method', unreal.FBXNormalImportMethod.FBXNIM_IMPORT_NORMALS_AND_TANGENTS)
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
        if asset is None or 'UCX' in asset.get_name():
            continue
        for lod in (0, 1, 2):
            if asset.get_name().endswith(f'LOD{lod}'):
                parts[lod] = asset
        # A kit whose FBX holds one object named after the asset, with no LOD suffix (Unclaimed): that object is LOD0.
        if asset.get_name() == name and 0 not in parts:
            parts[0] = asset
    if 0 not in parts:
        raise RuntimeError(f'{name}: no LOD0 object in {fbx}')
    if existing is not None:
        LIB.delete_asset(target)
    mesh = LIB.duplicate_loaded_asset(parts[0], target)
    if mesh is None:
        raise RuntimeError(f'{name}: cannot create {target}')
    def slot_names(m):
        return [str(s.get_editor_property('material_slot_name')).split('.')[0] for s in m.get_editor_property('static_materials')]
    main_names = slot_names(mesh)
    for lod in (1, 2):
        if lod in parts:
            MESHES.set_lod_from_static_mesh(mesh, lod, parts[lod], 0, True)
            # Each LOD object lists its materials in its own order (order of first use after decimation): a section
            # copied by slot index showed another material at a distance (plaster as oak, oak as rope). Map by name.
            part_names = slot_names(parts[lod])
            for section in range(parts[lod].get_num_sections(0)):
                source = MESHES.get_lod_material_slot(parts[lod], 0, section)
                wanted = part_names[source] if 0 <= source < len(part_names) else None
                if wanted not in main_names:
                    raise RuntimeError(f'{name}: LOD{lod} section {section} uses {wanted}, which LOD0 has no slot for')
                if main_names.index(wanted) != source:
                    REMAPPED.append(f'{name} LOD{lod} section {section}: {source} -> {main_names.index(wanted)} ({wanted})')
                MESHES.set_lod_material_slot(mesh, main_names.index(wanted), lod, section)
    MESHES.remove_collisions(mesh)
    LIB.set_metadata_tag(mesh, 'DinkSource', key)
    LIB.delete_directory(temp)
    return mesh, True


manifest = json.loads((KIT / 'manifest.json').read_text())
integration = manifest.get('integration')
if not integration:
    raise RuntimeError(f'{KIT.name}/manifest.json has no integration block: nothing imported')
manifest_time = (KIT / 'manifest.json').stat().st_mtime
newer = [p.name for p in KIT.glob('**/*.fbx') if '_build' not in p.parts and p.stat().st_mtime > manifest_time + 1.0]
if newer:
    raise RuntimeError(f'{len(newer)} FBX files are newer than the manifest ({newer[0]} ...): export in progress, nothing imported')

# Camera probes can enter the wall from either street. A single convex
# hull is safe for a solid bay. Never span an opening with this hull.
solid_bays = {'SM_Town_Wall_'+suffix for suffix in ('Plain','Window_L','Window_R','GableEnd')}
town_kit = KIT.name=='TownExteriors' and FOLDER=='/Game/Dink/Photoreal/TownExteriors'
wall_refit = os.environ.get('DINK_KIT_REFIT_WALLS')=='1'
if wall_refit:
    if not town_kit:
        raise ValueError('DINK_KIT_REFIT_WALLS requires the TownExteriors kit')
    manifest['modules'] = [m for m in manifest['modules'] if m['name'] in solid_bays]
    if {m['name'] for m in manifest['modules']} != solid_bays:
        raise ValueError('Incomplete set of exterior walls')
mesh_only = wall_refit or os.environ.get('DINK_KIT_MESH_ONLY') == '1'
# Rebuild a named Unclaimed group against the already installed maps.
# Check every requested name and slot before importing any assets.
groups = {
    'DINK_KIT_HEARTS': ('heart_pulse', {'SM_Heart_Red_PR','SM_Heart_Gold_PR'}),
    'DINK_KIT_COIN_HEAPS': ('coin_edges', {'SM_Gold_Pile_PR','SM_Gold_Coins_Few_PR'}),
    'DINK_KIT_SAVE_MACHINE': ('save_pulse', {'SM_Save_Machine_PR'}),
    'DINK_KIT_ICE_STAR': ('ice_star', {'SM_Ice_Star_PR'}),
    'DINK_KIT_BOMB': ('bomb_heat', {'SM_Bomb_PR'}),
}
selected = [key for key in groups if os.environ.get(key)=='1']
if selected:
    if len(selected)!=1 or KIT.name!='Unclaimed' or FOLDER!='/Game/Dink/Photoreal/Unclaimed' or mesh_only:
        raise ValueError('Select one Unclaimed group in its own folder with materials enabled')
    required_kind, names = groups[selected[0]]
    assets = [m for m in manifest['assets'] if m['name'] in names]
    if len(assets)!=len(names) or {m['name'] for m in assets}!=names:
        raise ValueError('Missing or duplicate Unclaimed meshes for '+selected[0])
    slots = {}
    for asset in assets:
        slot, = asset['materials']
        mat = integration['materials'][slot]
        if mat.get('kind')!=required_kind:
            raise ValueError('Rebuild the asset before importing '+slot)
        slots[slot] = dict(mat,files={k:TEX+'/'+Path(v).stem for k,v in mat['files'].items()})
    manifest = {'assets':assets}
    integration = {'materials':slots}
if os.environ.get('DINK_KIT_ASSETS'):
    # Add or renew named props of a kit without touching its other packages: only their maps, materials and meshes.
    names = set(os.environ['DINK_KIT_ASSETS'].split(','))
    if selected or mesh_only or not manifest.get('assets'):
        raise ValueError('DINK_KIT_ASSETS names assets of a prop kit, with their materials')
    assets = [m for m in manifest['assets'] if m['name'] in names]
    if {m['name'] for m in assets} != names:
        raise ValueError('Not in the kit manifest: ' + ', '.join(sorted(names - {m['name'] for m in assets})))
    wanted = {slot for asset in assets for slot in asset['materials']}
    manifest = {'assets': assets}
    integration = {'materials': {k: v for k, v in integration['materials'].items() if k in wanted}}
if os.environ.get('DINK_KIT_CHESTS') == '1':
    # Material-only pass. The five opening meshes keep their cavity colour
    # and use the very same parent as the closed chest, even on a full rebuild.
    slots = {'Props': 'MI_Chest_Small', 'FableF': 'MI_Chest_Small_Open'}
    if (KIT.name not in slots or FOLDER != '/Game/Dink/Photoreal/' + KIT.name
            or mesh_only or selected or os.environ.get('DINK_KIT_POTIONS') == '1'):
        raise ValueError('Select only the Props or FableF chest material in its own folder')
    slot = slots[KIT.name]
    row = integration['materials'][slot]
    if not row.get('baked') or row.get('kind') != 'chest_iron' or set(row['files']) != {'BC','N','ORM'}:
        raise ValueError('Expected a baked chest material for ' + slot)
    maps = {k: v if v.startswith('/Game/') else TEX + '/' + Path(v).stem for k,v in row['files'].items()}
    manifest = {'assets': []}
    integration = {'materials': {slot: dict(row, files=maps)}}
if os.environ.get('DINK_KIT_POTIONS') == '1':
    if selected or KIT.name != 'Props' or FOLDER != '/Game/Dink/Photoreal/Props' or mesh_only:
        raise ValueError('Select only the Props kit and folder with materials for potion flasks')
    names = {'SM_Potion_Flask'+suffix+'_PR' for suffix in ('', '_Blue', '_Purple', '_Mega')}
    assets = [m for m in manifest['assets'] if m['name'] in names]
    if len(assets) != 4 or {m['name'] for m in assets} != names:
        raise ValueError('Missing or duplicate potion flask')
    slots = {}
    for asset in assets:
        slot, = asset['materials']
        row = integration['materials'][slot]
        if row.get('procedural') != 'potion' or not slot.startswith('MI_Prop_PotionGlass_'):
            raise ValueError('Invalid potion material ' + slot)
        slots[slot] = row
    if len(slots) != 4:
        raise ValueError('Expected four distinct potion finishes')
    manifest = {'assets': assets}
    integration = {'materials': slots}
if os.environ.get('DINK_KIT_ONLY'):
    only = os.environ['DINK_KIT_ONLY']
    if not mesh_only or wall_refit or os.environ.get('DINK_KIT_SCREENS'):
        raise ValueError('DINK_KIT_ONLY requires a single mesh-only import')
    manifest['modules'] = [m for m in manifest['modules'] if m['name'] == only]
    if len(manifest['modules']) != 1:
        raise ValueError('Expected one module named ' + only)
if os.environ.get('DINK_KIT_SCREENS'):
    if not mesh_only or KIT.name not in ('Headlands', 'LowCliffs', 'Scarps', 'RockBeds'):
        raise ValueError('DINK_KIT_SCREENS requires a mesh-only terrain kit import')
    screens = {int(n) for n in os.environ['DINK_KIT_SCREENS'].split(',')}
    manifest['modules'] = [m for m in manifest['modules'] if m['screen'] in screens]
    if {m['screen'] for m in manifest['modules']} != screens:
        raise ValueError('Requested screens missing from ' + KIT.name)
# The posed bodies share the already installed corpse masters. Leave the
# dragon, knight, pits, decals and their material graphs alone on a refit.
refit = os.environ.get('DINK_KIT_REFIT_BODIES') == '1'
if refit:
    if KIT.name != 'Corpses' or not FOLDER.endswith('/Corpses'):
        raise ValueError('DINK_KIT_REFIT_BODIES requires the Corpses kit and folder')
    mesh_only = True
    manifest['assets'] = [r for r in manifest['assets']
                          if r['name'].startswith(('SM_Corpse_', 'SM_Dink_Dead_')) and r['name']!='SM_Corpse_Knight_PR']
    if len(manifest['assets']) != 9:
        raise ValueError('Expected nine posed bodies')
# Refresh a baked texture set while preserving the installed mesh, UVs,
# material instance, collision and all unrelated assets in a structure kit.
refresh = os.environ.get('DINK_KIT_TEXTURE_SET')
if refresh:
    row = integration['materials'].get(refresh)
    if mesh_only or not row or not row.get('baked') or set(row.get('files',{})) != {'BC','N','ORM'}:
        raise RuntimeError('DINK_KIT_TEXTURE_SET requires a baked BC/N/ORM set and a texture import')
    paths = {role: REPO / filename for role,filename in row['files'].items()}
    if not LIB.does_asset_exist(FOLDER+'/'+refresh) or not all(
            p.is_file() and LIB.does_asset_exist(TEX+'/'+p.stem) for p in paths.values()):
        raise RuntimeError('Install the full kit before refreshing ' + refresh)
    report['textures'] = []
    for role,path in paths.items():
        asset = import_texture(path, role)
        if not unchanged(asset, TEX+'/'+path.stem, path):
            raise RuntimeError('Source stamp mismatch on ' + path.name)
        report['textures'].append(asset.get_path_name())
    manifest = {'assets': []}
    integration = {'materials': {}}

# An incremental glade import can run against an earlier terrain master.
# Give it the same usage as the full environment import, without rebuilding
# the graph or any of the individual screen materials.
if KIT.name=='Glade':
    terrain = LIB.load_asset('/Game/Dink/Materials/Environment/M_Env_Terrain')
    if not terrain:
        raise RuntimeError('Install the terrain material before the forest bank')
    if not terrain.get_editor_property('used_with_instanced_static_meshes'):
        EDIT.set_base_material_usage(terrain, unreal.MaterialUsage.MATUSAGE_INSTANCED_STATIC_MESHES, True)
        EDIT.recompile_material(terrain)
        save(terrain)
materials = {}
parent = None
# An extension of an installed kit can use its existing tiling graph without
# regenerating the shared parent or changing other material instances.
shared_parent = integration.get('surface_parent')
if shared_parent:
    parent = LIB.load_asset(shared_parent)
    if parent is None:
        raise RuntimeError(f'Missing surface parent {shared_parent}. Import the base kit first.')
flask_parent = None
baked_parents = {}
for mat_name, row in integration['materials'].items():
    if refit and mat_name.startswith(('MI_Corpse_','MI_Dink_Dead_')) and mat_name!='MI_Corpse_Knight_PR':      # the nine bodies and every pool (28 Dec 2026)
        kind = row['kind']
        master = LIB.load_asset(FOLDER+'/M_Struct_Baked_'+{'masked':'Cut','soak':'Soak'}[kind])
        if not master:
            raise RuntimeError('Install the corpse masters before refitting')
        textures = {k: import_texture(REPO / path,k) for k,path in row['files'].items()}
        materials[mat_name] = instance(mat_name,master,textures,{}, {})
        report['materials'].append(mat_name)
        continue
    if mesh_only or row.get('existing'):
        # The edge of a clearing uses the same terrain instances as the land.
        installed = row.get('folder', FOLDER) if row.get('existing') else FOLDER
        materials[mat_name] = LIB.load_asset(installed + '/' + mat_name)
        if not materials[mat_name]:
            raise RuntimeError(f'Missing installed {mat_name}. Import the full kit first.')
        continue
    if row.get('procedural') == 'potion':
        if flask_parent is None:
            flask_parent = potion_master()
        materials[mat_name] = instance(mat_name, flask_parent, {}, {'AllStats': row['cycle']},
                                       {'Dye': row['glass_tint']})
        report['materials'].append(mat_name)
        continue
    if row.get('procedural') == 'lava':
        materials[mat_name] = lava_material(mat_name, row)
        report['materials'].append(mat_name)
        continue
    if row.get('procedural') in ('sinkhole', 'fissure'):
        materials[mat_name] = opening_material(mat_name, row['procedural'])
        report['materials'].append(mat_name)
        continue
    if row.get('procedural') == 'stairwell':
        try:
            materials[mat_name] = stairwell_material(mat_name, row)
            report['materials'].append(mat_name)
        except Exception as error:      # never lose the whole kit to one drawn hole: the slot takes a baked material and the report says so
            warn(f'{mat_name}: stairwell material not built ({error})')
            if materials:
                materials[mat_name] = next(iter(materials.values()))
        continue
    # a file is a source path, or the /Game/ path of a map another kit has imported (states of a prop that keep its normal and ORM maps)
    tex = {role: (LIB.load_asset(rel) if str(rel).startswith('/Game/') else import_texture(REPO / rel, role)) for role, rel in row['files'].items() if role in ('BC', 'N', 'ORM', 'H', 'Macro')}
    if any(t is None for t in tex.values()):
        raise RuntimeError(f"{mat_name}: a /Game/ texture of its contract does not exist (import its kit first)")
    if row.get('baked'):
        kind = row.get('kind') or 'opaque'
        if 'E' in row['files']:
            tex['E'] = import_texture(REPO / row['files']['E'], 'BC')
        key = (kind, 'E' in tex)
        if kind == 'chest_iron':
            name = 'M_Struct_Baked_ChestIron'
            if KIT.name == 'Props':
                baked_parents[key] = baked_master(tex, name, kind=kind)
            else:
                baked_parents[key] = LIB.load_asset('/Game/Dink/Photoreal/Props/' + name)
                if not baked_parents[key]:
                    raise RuntimeError('Import the Props chest iron before the opening poses')
        elif key not in baked_parents:
            baked_parents[key] = baked_master(tex, 'M_Struct_Baked' + {'opaque': '', 'subsurface': '_Wax', 'translucent': '_Pane', 'masked': '_Cut', 'pit': '_Pit', 'soak': '_Soak', 'save_pulse': '_SavePulse', 'coin_edges': '_CoinEdges', 'heart_pulse': '_HeartPulse', 'ice_star': '_IceStar', 'bomb_heat': '_BombHeat'}.get(kind, '') + ('_Glow' if 'E' in tex else ''), 'E' in tex, kind)
        textures = {k: tex[k] for k in ('BC', 'N', 'ORM', 'E') if k in tex}
        scalars = {'EmissiveNits': row.get('emissive_nits') or 0.0} if 'E' in tex else {}
        if kind == 'pit':                             # the pit shader reads the same two maps as texture objects, and the depths of this hole
            textures.update({'PitBC': tex['BC'], 'PitORM': tex['ORM']})
            scalars.update({'PitWallUV': (row.get('pit') or {}).get('wall_uv', 0.03), 'PitFloorUV': (row.get('pit') or {}).get('floor_uv', 0.10)})
        materials[mat_name] = instance(mat_name, baked_parents[key], textures, scalars, {})
        report['materials'].append(mat_name)
        continue
    missing = {'BC', 'N', 'ORM', 'H', 'Macro'} - set(tex)
    if missing:
        raise RuntimeError(f'{mat_name}: texture roles missing in the contract: {sorted(missing)}')
    if parent is None:
        parent = town_master(tex)
    scalars = {'DirtAmount': row.get('dirt_amount', 0.0), 'DirtMix': 1.0 if row.get('dirt_mode') == 'mix' else 0.0, 'MossRoughness': row.get('moss_roughness', 0.95),
               'PaleAmount': row.get('pale_amount', 0.0), 'MacroAmount': row.get('macro', 0.0), 'AlphaSwitch': 1.0 if row.get('alpha_switch') else 0.0,
               'AlphaSoot': 1.0 if row.get('alpha_soot') else 0.0, 'AlphaLead': 1.0 if row.get('alpha_lead', True) else 0.0,
               'WorldMoss': row.get('world_moss', 0.0), 'WorldGrime': row.get('world_grime', 0.0), 'WorldTone': row.get('world_tone', 0.0)}
    vectors = {'Tint': row.get('tint', [1, 1, 1]), 'Dirt': row.get('dirt', [1, 1, 1]), 'Moss': row.get('moss', [0.045, 0.058, 0.02]), 'Pale': row.get('pale', [1, 1, 1])}
    if row.get('glass_tint'):
        vectors['GlassTint'] = row['glass_tint']
    materials[mat_name] = instance(mat_name, parent, tex, scalars, vectors)
    report['materials'].append(mat_name)

# a kit lists its meshes as `modules` (fbx beside the manifest) or as `assets` (fbx path from the repository root: Props)
for row in (manifest.get('modules') or manifest['assets']):
    fbx_path = REPO / row['fbx'] if str(row['fbx']).startswith('DinkRemasterUE/') else KIT / row['fbx']
    mesh, changed = import_module(fbx_path, row['name'])
    slots = list(mesh.get_editor_property('static_materials'))
    # the contract: material slots in the order of the module's "materials" list; a slot named after a contract material wins
    for index, slot in enumerate(slots):
        slot_name = str(slot.get_editor_property('material_slot_name')).split('.')[0]
        listed = row.get('materials') or (integration.get('assets', {}).get(row['name'], {}).get('material_slots') or [])
        wanted = slot_name if slot_name in materials else (listed[index] if index < len(listed) else None)
        # a colour variant: the same FBX under another asset name, with some slot materials exchanged (the potion flask's three glass tints)
        wanted = (row.get('slot_override') or {}).get(wanted, wanted)
        if wanted not in materials:
            raise RuntimeError(f"{row['name']}: slot {index} ({slot_name}) has no contract material")
        slot.set_editor_property('material_interface', materials[wanted])
    mesh.set_editor_property('static_materials', slots)
    # A200: a re-imported single-LOD, non-Nanite mesh of more than 5,000 triangles gets engine-reduced LODs
    # (Scripts/add_kit_lods.py: LOD0 untouched, LOD1/LOD2 from 10/20 m, every section kept)
    if changed and MESHES.get_lod_count(mesh) == 1 and mesh.get_num_triangles(0) > kit_lods.MIN_TRIANGLES \
            and not mesh.get_editor_property('nanite_settings').get_editor_property('enabled'):
        kit_lods.ensure_lods(mesh)
    # UE defaults for three imported levels (0.75, 0.5625) show the most
    # reduced props even at the usual 4 m camera. Share the 10/20 m rule
    # with the generated levels, including when updating an installed kit.
    if (row['name']=='SM_Save_Machine_PR' or KIT.name in ('Props', 'ShopSigns', 'Standards', 'Drainage', 'SecretPassage', 'Windemere', 'Corpses', 'Basalt', 'Thresholds', 'RockBeds', 'LowCliffs', 'Headlands', 'Scarps')) and MESHES.get_lod_count(mesh) == 3:
        sizes = kit_lods.screen_sizes(mesh)
        if not MESHES.set_lod_screen_sizes(mesh, sizes):
            raise RuntimeError(f'Could not set LOD distances for {mesh.get_name()}')
    # The fitted shores and ledges span tens of metres. Their thin shells
    # otherwise fill the distance field atlas as if they were solid buildings.
    # Keep the authored LODs, normals and collision for all three kits.
    if KIT.name in ('Headlands', 'LowCliffs', 'Scarps') and FOLDER == '/Game/Dink/Photoreal/Structures':
        scale = .16 if KIT.name == 'Headlands' else .125
        settings = MESHES.get_lod_build_settings(mesh, 0)
        if abs(settings.get_editor_property('distance_field_resolution_scale') - scale) > 1.e-5:
            settings.set_editor_property('distance_field_resolution_scale', scale)
            MESHES.set_lod_build_settings(mesh, 0, settings)
        actual = MESHES.get_lod_build_settings(mesh, 0).get_editor_property('distance_field_resolution_scale')
        if abs(actual - scale) > 1.e-5:
            raise RuntimeError(f'Could not set distance field density for {mesh.get_name()}')
    if row.get('camera_hull'):
        if not row['name'].startswith(('SM_Outcrop_', 'SM_Basalt_Wall_', 'SM_Basalt_Stack')) or not FOLDER.endswith('/Structures'):
            raise RuntimeError('camera_hull is reserved for fitted rock formations')
    if row.get('camera_hull') or (town_kit and row['name'] in solid_bays):
        # The instanced component only blocks ECC_Camera.
        if MESHES.get_convex_collision_count(mesh) == 0:
            MESHES.add_simple_collisions(mesh, unreal.ScriptCollisionShapeType.NDOP26)
        if MESHES.get_convex_collision_count(mesh) != 1:
            raise RuntimeError('Missing camera hull on '+row['name'])
    size = mesh.get_bounding_box().max - mesh.get_bounding_box().min
    got = [round(size.x / 100.0, 3), round(size.y / 100.0, 3), round(size.z / 100.0, 3)]
    want = row.get('dimensions_m') or got
    if max(abs(a - b) for a, b in zip(got, want)) > max(0.03, 0.03 * max(want)):
        warn(f"{row['name']}: imported size {got} m differs from the manifest {want}")
    save(mesh)
    report['modules'].append({'mesh': FOLDER + '/' + row['name'], 'lods': MESHES.get_lod_count(mesh), 'size_m': got,
                              'slots': [str(s.get_editor_property('material_slot_name')) for s in slots], 'reimported': changed})

# Decal sheets of a kit (Props/Decals, manifest `decals`): 2 x 2 atlases as deferred decals, one instance per cell
# (MI_Decal_<Set>_0..3). UDinkEnvironmentSubsystem binds them to sprite classes through environment.json `decals`.
# A set's "specular" sets the scalar Specular of its instances (the burn marks: 0).
if not mesh_only and isinstance(manifest.get('decals'), dict) and manifest['decals'].get('sets'):
    decal_dir = REPO / manifest['decals']['folder']
    decal_parent = None
    report['decals'] = []
    for row in manifest['decals']['sets']:
        tex = {role: import_texture(decal_dir / rel, role) for role, rel in row['files'].items() if role in ('BC', 'N', 'ORM')}
        if decal_parent is None:
            path = FOLDER + '/M_Decal_Sheet'
            mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
            if mat is None:
                mat = TOOLS.create_asset('M_Decal_Sheet', FOLDER, unreal.Material, unreal.MaterialFactoryNew())
            for _ in range(64):
                if EDIT.get_num_material_expressions(mat) == 0:
                    break
                EDIT.delete_all_material_expressions(mat)
            mat.set_editor_property('material_domain', unreal.MaterialDomain.MD_DEFERRED_DECAL)
            mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_TRANSLUCENT)
            uv = custom(mat, -900, 0, 'return UV * 0.5 + Cell.xy;', unreal.CustomMaterialOutputType.CMOT_FLOAT2, ['UV', 'Cell'], 'Atlas cell')
            link(expr(mat, unreal.MaterialExpressionTextureCoordinate, -1100, 0), '', uv, 'UV')
            link(expr(mat, unreal.MaterialExpressionVectorParameter, -1100, 100, parameter_name='Cell', default_value=unreal.LinearColor(0, 0, 0, 0)), '', uv, 'Cell')
            bc = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, -300, parameter_name='BC', texture=tex['BC'], sampler_type=ST.SAMPLERTYPE_COLOR)
            nm = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, 0, parameter_name='N', texture=tex['N'], sampler_type=ST.SAMPLERTYPE_NORMAL)
            orm = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, 300, parameter_name='ORM', texture=tex['ORM'], sampler_type=ST.SAMPLERTYPE_MASKS)
            for node in (bc, nm, orm):
                link(uv, '', node, 'UVs')
            for node, pin, prop in ((bc, 'RGB', MP.MP_BASE_COLOR), (bc, 'A', MP.MP_OPACITY), (nm, 'RGB', MP.MP_NORMAL), (orm, 'G', MP.MP_ROUGHNESS)):
                EDIT.connect_material_property(node, pin, prop)
            # a set's "specular" (default 0.5, the engine's): 0 for a scorch, which the default made grey in the sun
            EDIT.connect_material_property(expr(mat, unreal.MaterialExpressionScalarParameter, -600, 520, parameter_name='Specular', default_value=0.5), '', MP.MP_SPECULAR)
            EDIT.recompile_material(mat)
            save(mat)
            decal_parent = mat
        for cell in range(4):
            mi = instance(f"MI_Decal_{row['name']}_{cell}", decal_parent, tex, {'Specular': float(row['specular'])} if 'specular' in row else {}, {})
            EDIT.set_material_instance_vector_parameter_value(mi, 'Cell', unreal.LinearColor(0.5 * (cell % 2), 0.5 * (cell // 2), 0.0, 0.0))
            EDIT.update_material_instance(mi)
            save(mi)
        report['decals'].append(row['name'])

# Effect flipbooks of a kit (manifest `flipbooks`): an atlas of frames played by the material itself, unlit; additive for
# pictures that are light rather than things (the twinkle on gold), translucent (row "blend": "translucent") for the ones
# with dark parts (fire with smoke, embers on charred wood, blood), lit translucent (row "blend": "lit") for water, which
# has no light of its own. Masters M_FX_Flipbook, M_FX_Flipbook_Blend and M_FX_Flipbook_Lit, one
# MI_FX_<name> per row; a row's "hot": [lo, hi, base] sets where the glow of a translucent flipbook starts.
# UDinkArtFamilySubsystem draws it on a camera-facing card for families.json rows with `effect`.
if not mesh_only and isinstance(manifest.get('flipbooks'), list) and manifest['flipbooks']:
    report['flipbooks'] = []
    fx_parents = {}

    def flipbook_master(blend, tex, near_fade):
        """M_FX_Flipbook (additive: light only, the twinkle) or M_FX_Flipbook_Blend (translucent: a flipbook with dark
        parts: fire with smoke, charred wood under its embers, blood, water; the frame's alpha is the opacity, pixels
        brighter than Hot.x glow by the Grid glow factor, the rest keep their colour times Hot.z).
        Scalars: StartTime (world seconds, set per card by UDinkArtFamilySubsystem), OneShot (1 = play once and hold the
        last frame, 0 = loop), CameraOffset (cm the card is drawn towards the camera, so the ground does not cut it),
        Roll (turns the picture inside its square card, in whole turns: 0.25 puts the picture's bottom on the right,
        0.5 on top, 0.75 on the left; a kit row's "roll": the fireball's four directions share one texture)."""
        name = {'translucent': 'M_FX_Flipbook_Blend', 'lit': 'M_FX_Flipbook_Lit', 'decal': 'M_FX_Flipbook_Decal'}.get(blend, 'M_FX_Flipbook')
        if near_fade:
            name += '_NearFade'
        path = FOLDER + '/' + name
        mat = LIB.load_asset(path) if LIB.does_asset_exist(path) else None
        if mat is None:
            mat = TOOLS.create_asset(name, FOLDER, unreal.Material, unreal.MaterialFactoryNew())
        for _ in range(64):
            if EDIT.get_num_material_expressions(mat) == 0:
                break
            EDIT.delete_all_material_expressions(mat)
        mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_DEFAULT_LIT if blend == 'lit' else unreal.MaterialShadingModel.MSM_UNLIT)
        mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_ADDITIVE if blend == 'additive' else unreal.BlendMode.BLEND_TRANSLUCENT)
        if blend == 'lit':
            # water spray: lit by the scene from every side (the translucency lighting volume: sun, sky and lamps), so it
            # is bright in daylight and dim in a dungeon; no normal, no highlight of its own
            mat.set_editor_property('translucency_lighting_mode', unreal.TranslucencyLightingMode.TLM_VOLUMETRIC_NON_DIRECTIONAL)
        mat.set_editor_property('two_sided', True)
        if blend == 'decal':
            # a burn on a wall or a roof (UDinkArtFamilySubsystem "effect_decal"): the frames are projected onto the surface
            mat.set_editor_property('material_domain', unreal.MaterialDomain.MD_DEFERRED_DECAL)
            mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_DEFAULT_LIT)
            mat.set_editor_property('two_sided', False)
        # Grid = (columns, rows, frames per second, glow); frames run row by row from the top left
        uv = custom(mat, -900, 0, 'float n = Grid.x * Grid.y; float t = max(T - Start, 0.0) * Grid.z; '
                    'float f = Once > 0.5 ? min(floor(t), n - 1.0) : floor(frac(t / n) * n); '
                    'float2 p = UV - 0.5; float sn, cs; sincos(Roll * 6.2831853, sn, cs); '
                    'float2 q = saturate(float2(cs * p.x - sn * p.y, sn * p.x + cs * p.y) + 0.5); '
                    'return (q + float2(fmod(f, Grid.x), floor(f / Grid.x))) / Grid.xy;',
                    unreal.CustomMaterialOutputType.CMOT_FLOAT2, ['UV', 'T', 'Grid', 'Start', 'Once', 'Roll'], 'Flipbook frame')
        link(expr(mat, unreal.MaterialExpressionTextureCoordinate, -1100, -100), '', uv, 'UV')
        link(expr(mat, unreal.MaterialExpressionTime, -1100, 0), '', uv, 'T')
        grid = expr(mat, unreal.MaterialExpressionVectorParameter, -1100, 100, parameter_name='Grid', default_value=unreal.LinearColor(8, 8, 24, 3))
        link(grid, '', uv, 'Grid')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -1100, 500, parameter_name='StartTime', default_value=0.0), '', uv, 'Start')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -1100, 600, parameter_name='OneShot', default_value=0.0), '', uv, 'Once')
        link(expr(mat, unreal.MaterialExpressionScalarParameter, -1100, 700, parameter_name='Roll', default_value=0.0), '', uv, 'Roll')
        frames = expr(mat, unreal.MaterialExpressionTextureSampleParameter2D, -600, 0, parameter_name='Flipbook', texture=tex, sampler_type=ST.SAMPLERTYPE_COLOR)
        link(uv, '', frames, 'UVs')
        if blend == 'lit':
            # Grid.w ("glow") scales the water's own colour (1 = as painted); roughness 1, no specular: a card has no shape to shine on
            tint = expr(mat, unreal.MaterialExpressionMultiply, -300, 0)
            link(frames, 'RGB', tint, 'A')
            link(grid, 'A', tint, 'B')
            EDIT.connect_material_property(tint, '', MP.MP_BASE_COLOR)
            EDIT.connect_material_property(frames, 'A', MP.MP_OPACITY)
            EDIT.connect_material_property(expr(mat, unreal.MaterialExpressionConstant, -300, 150, r=1.0), '', MP.MP_ROUGHNESS)
            EDIT.connect_material_property(expr(mat, unreal.MaterialExpressionConstant, -300, 220, r=0.0), '', MP.MP_SPECULAR)
        elif blend == 'decal':
            # char keeps its own colour and takes the scene's light; what is brighter than Hot.x is fire and glows
            hot = expr(mat, unreal.MaterialExpressionVectorParameter, -1100, 300, parameter_name='Hot', default_value=unreal.LinearColor(0.16, 0.5, 1.0, 0.0))
            glow = custom(mat, -300, 0, 'float m = max(C.r, max(C.g, C.b)); float h = smoothstep(Hot.x, Hot.y, m); return C * Glow * Scale * h;',
                          unreal.CustomMaterialOutputType.CMOT_FLOAT3, ['C', 'Hot', 'Glow', 'Scale'], 'Fire glow')
            link(frames, 'RGB', glow, 'C')
            link(hot, '', glow, 'Hot')
            link(grid, 'A', glow, 'Glow')
            link(expr(mat, unreal.MaterialExpressionScalarParameter, -600, 250, parameter_name='GlowScale', default_value=1.0), '', glow, 'Scale')
            EDIT.connect_material_property(frames, 'RGB', MP.MP_BASE_COLOR)
            EDIT.connect_material_property(glow, '', MP.MP_EMISSIVE_COLOR)
            EDIT.connect_material_property(frames, 'A', MP.MP_OPACITY)
            EDIT.connect_material_property(expr(mat, unreal.MaterialExpressionConstant, -300, 150, r=0.92), '', MP.MP_ROUGHNESS)
            # soot and charcoal have no sheen: at the default specular (0.5) a black decal is grey in the sun
            EDIT.connect_material_property(expr(mat, unreal.MaterialExpressionConstant, -300, 220, r=0.0), '', MP.MP_SPECULAR)
        elif blend == 'translucent':
            hot = expr(mat, unreal.MaterialExpressionVectorParameter, -1100, 300, parameter_name='Hot', default_value=unreal.LinearColor(0.25, 0.6, 1.0, 0.0))
            # GlowScale (review: `dink.MatParam MI_FX_<name> GlowScale 2`) multiplies the row's glow at run time
            glow = custom(mat, -300, 0, 'float m = max(C.r, max(C.g, C.b)); float h = smoothstep(Hot.x, Hot.y, m); return C * lerp(Hot.z, Glow * Scale, h);',
                          unreal.CustomMaterialOutputType.CMOT_FLOAT3, ['C', 'Hot', 'Glow', 'Scale'], 'Ember glow')
            link(frames, 'RGB', glow, 'C')
            link(hot, '', glow, 'Hot')
            link(grid, 'A', glow, 'Glow')
            link(expr(mat, unreal.MaterialExpressionScalarParameter, -600, 250, parameter_name='GlowScale', default_value=1.0), '', glow, 'Scale')
            EDIT.connect_material_property(glow, '', MP.MP_EMISSIVE_COLOR)
            if near_fade:
                # The scripted camera can pass through a flame plane. Fade the pixels near the lens,
                # retaining the far side of a slanted plane, the glow light and the rest of the room.
                opacity = custom(mat, -260, -340,
                                 'float d = max(FadeCm, 0.01); return A * smoothstep(0.25 * d, d, EyeDepth);',
                                 F1, ['A', 'EyeDepth', 'FadeCm'], 'Fade translucent pixels at the lens')
                link(frames, 'A', opacity, 'A')
                link(expr(mat, unreal.MaterialExpressionPixelDepth, -610, -370), '', opacity, 'EyeDepth')
                link(expr(mat, unreal.MaterialExpressionScalarParameter, -610, -520,
                          parameter_name='NearFadeCm', default_value=0.0), '', opacity, 'FadeCm')
                EDIT.connect_material_property(opacity, '', MP.MP_OPACITY)
            else:
                EDIT.connect_material_property(frames, 'A', MP.MP_OPACITY)
        else:
            lit = expr(mat, unreal.MaterialExpressionMultiply, -300, 0)
            link(frames, 'RGB', lit, 'A')
            link(frames, 'A', lit, 'B')
            glow = expr(mat, unreal.MaterialExpressionMultiply, -100, 0)
            link(lit, '', glow, 'A')
            link(grid, 'A', glow, 'B')
            EDIT.connect_material_property(glow, '', MP.MP_EMISSIVE_COLOR)
        if blend != 'decal':
            # towards the camera, worked out per vertex (the camera vector node exists only in the pixel shader)
            pull = custom(mat, -300, 500, 'return normalize(Cam - Pos) * Off;', unreal.CustomMaterialOutputType.CMOT_FLOAT3, ['Cam', 'Pos', 'Off'], 'Towards the camera')
            link(expr(mat, unreal.MaterialExpressionCameraPositionWS, -600, 420), '', pull, 'Cam')
            link(expr(mat, unreal.MaterialExpressionWorldPosition, -600, 520), '', pull, 'Pos')
            link(expr(mat, unreal.MaterialExpressionScalarParameter, -600, 620, parameter_name='CameraOffset', default_value=0.0), '', pull, 'Off')
            EDIT.connect_material_property(pull, '', MP.MP_WORLD_POSITION_OFFSET)
        EDIT.recompile_material(mat)
        save(mat)
        return mat

    for row in manifest['flipbooks']:
        tex = import_texture(REPO / row['file'], 'BC')
        blend = 'translucent' if row.get('blend') in ('translucent', 'alpha') else row['blend'] if row.get('blend') in ('lit', 'decal') else 'additive'
        if blend == 'decal' and not tex.get_editor_property('never_stream'):
            # texture streaming does not see a decal's size on screen: the sheet stayed at a coarse mip (blocks) on a far roof
            tex.set_editor_property('never_stream', True)
            save(tex)
        fade_cm = float(row.get('near_fade_cm', 0.0))
        if fade_cm < 0 or (fade_cm and blend != 'translucent'):
            raise ValueError(f"{row['name']}: near_fade_cm requires a positive distance and translucent blend")
        key = (blend, fade_cm > 0.0)
        if key not in fx_parents:
            fx_parents[key] = flipbook_master(blend, tex, fade_cm > 0.0)
        params = {'OneShot': 0.0 if row.get('loop', True) else 1.0, 'CameraOffset': float(row.get('camera_offset_cm', 0.0)),
                  'Roll': float(row.get('roll', 0.0))}
        if fade_cm:
            params['NearFadeCm'] = fade_cm
        mi = instance('MI_FX_' + row['name'], fx_parents[key], {'Flipbook': tex}, params, {})
        if blend in ('translucent', 'decal') and isinstance(row.get('hot'), list) and len(row['hot']) == 3:
            EDIT.set_material_instance_vector_parameter_value(mi, 'Hot', unreal.LinearColor(float(row['hot'][0]), float(row['hot'][1]), float(row['hot'][2]), 0.0))
        g = row.get('grid', [8, 8])
        EDIT.set_material_instance_vector_parameter_value(mi, 'Grid', unreal.LinearColor(float(g[0]), float(g[1]), float(row.get('fps', 24)), float(row.get('glow', 3))))
        EDIT.update_material_instance(mi)
        save(mi)
        report['flipbooks'].append(row['name'])

dest = ROOT / ('Saved/PhotorealPass/import_' + os.environ.get('DINK_KIT_FOLDER', 'town').lower().replace('townexteriors', 'town') + '.json')
dest.parent.mkdir(parents=True, exist_ok=True)
dest.write_text(json.dumps(report, indent=2))
unreal.log(f"DINK TOWN IMPORT OK: {len(report['materials'])} materials, {len(report['modules'])} modules, {len(REMAPPED)} LOD sections remapped by slot name, {len(report['warnings'])} warnings; report {dest}")
