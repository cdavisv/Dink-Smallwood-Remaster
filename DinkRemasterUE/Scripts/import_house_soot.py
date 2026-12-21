"""Soot deposited on the boards, limewash and exposed timbers of the Stonebrook cottage."""
import sys
import unreal

sys.path.insert(0, unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()) + '/Scripts')
from terrain_graph import expressions  # noqa: E402

lib = unreal.EditorAssetLibrary
edit = unreal.MaterialEditingLibrary
types = unreal.CustomMaterialOutputType
mp = unreal.MaterialProperty
folder = '/Game/Dink/Materials/Environment'
name = 'M_Env_HouseSoot'
path = folder + '/' + name
if lib.does_asset_exist(path):
    mat = lib.load_asset(path)
    edit.delete_all_material_expressions(mat)
else:
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
mat.set_editor_property('material_domain', unreal.MaterialDomain.MD_DEFERRED_DECAL)
mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_TRANSLUCENT)
node, connect, shader = expressions(mat)

origin = node(unreal.MaterialExpressionVectorParameter, -2100, 80, parameter_name='RoomCentre')
point = node(unreal.MaterialExpressionSubtract, -1860, -120)
connect(node(unreal.MaterialExpressionWorldPosition, -2100, -240), '', point, 'A')
connect(origin, '', point, 'B')
deposit = node(unreal.MaterialExpressionScalarParameter, -1150, 660, parameter_name='Deposit', default_value=1.)
# Project each wall along its length. The floor and roof use the plan view.
uv = shader(-1600, 80, 'Grain follows the plaster', '''
float2 q = P.xy;
if (P.z > 2. && P.z < 351.)
    q = float2(abs(P.x)-850. > abs(P.y)-750. ? P.y : P.x, -P.z);
return q / 215.;
''', types.CMOT_FLOAT2, P=(point,''))


def surface(y, asset):
    texture = lib.load_asset(asset)
    if not texture:
        raise RuntimeError('Missing ' + asset)
    sample = node(unreal.MaterialExpressionTextureSample, -1330, y, texture=texture,
                  sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    connect(uv, '', sample, 'UVs')
    return sample, 'RGB'


soot = surface(-290, '/Game/Dink/Refinements/FireplaceFiredClayV4/Textures/T_Shared_Soot2m_BC')
char = surface(140, '/Game/Dink/Photoreal/Vegetation/Textures/T_Veg_CharredBark_BC')
colour = shader(-665, -310, 'Char and ash', '''
return min(float3(.055,.046,.042), 1.9*Soot + .59*Coal);
''', types.CMOT_FLOAT3, Soot=soot, Coal=char)

# Centimetres from map (300,250). The five floor holes and the wall
# mark are S001_P44..49. Smoke rises over the original flame groups.
opacity = shader(-665, 60, 'Smoke along the beams and ash around the fire sites', '''
float2 q = P.xy;
float grain = clamp((Soot.r-.003)*310. + (Coal.g-.009)*23., -.72, .85);
float2 warp = 12.*sin(.033*q.yx+.016*P.z) + 5.*cos(.076*q+.025*P.z);
q += warp + 8.*grain;
float floorBand = 1.-smoothstep(1.,3.,abs(P.z));
float stain = length((q-float2(-445,-530))/float2(237,250));
stain = min(stain,length((q-float2(-785,49))/float2(174,192)));
stain = min(stain,length((q-float2(155,265))/float2(192,141)));
stain = min(stain,length((q-float2(659,-155))/float2(186,273)));
stain = min(stain,length((q-float2(-516,-50))/float2(207,153)));
stain = min(stain,length((q-float2(-105,-305))/float2(123,152)));
float boards = floorBand*(.07 + .86*(1.-smoothstep(.21,1.03,stain+.22*grain)));
float edge = max(abs(P.x)-850.,abs(P.y)-750.);
float wall = smoothstep(-48.,-21.,edge);
float hot = min(length(q-float2(-535,726)),length(q-float2(644,731)));
hot = min(hot,min(length(q-float2(540,-739)),length(q-float2(-451,-735))));
hot = min(hot,min(length(q-float2(811,90)),length(q-float2(-809,-612))));
float plume = 1.-smoothstep(20.,93.+.41*P.z,hot+22.*grain);
float upper = smoothstep(102.,368.,P.z+warp.x+31.*grain);
float plaster = wall*(.06+.49*upper+(.58+.18*upper)*plume);
float roof = smoothstep(335.,378.,P.z)*(.56+.3*smoothstep(-290.,530.,-P.y));
float density = max(boards,max(plaster,roof));
return (P.z < -3. || P.z > 728.) ? 0. : Deposit * clamp(density*(1.+.27*grain),0.,.96);
''', types.CMOT_FLOAT1, P=(point,''), Soot=soot, Coal=char, Deposit=(deposit,''))

for source, prop in ((colour,mp.MP_BASE_COLOR),(opacity,mp.MP_OPACITY),
                     (node(unreal.MaterialExpressionConstant, -530, 420, r=.94),mp.MP_ROUGHNESS)):
    if not edit.connect_material_property(source,'',prop):
        raise RuntimeError('Cannot connect ' + str(prop))
edit.recompile_material(mat)
if not lib.save_loaded_asset(mat, only_if_is_dirty=False):
    raise RuntimeError('Cannot save ' + path)
unreal.log('DINK HOUSE SOOT IMPORT OK: ' + path)
