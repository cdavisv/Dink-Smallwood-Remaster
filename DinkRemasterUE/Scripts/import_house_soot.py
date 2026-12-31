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


# Stretch the cracks along the floorboards. Retain the wall and roof projection.
grain = shader(-1590, 365, 'Char along oak fibres', '''
// The bark photograph has dissimilar end values. Reflect the inner
// portion at each repeat to keep a continuous value across the floor.
float2 run = P.xy / float2(41., 172.);
float2 reflected = abs(2.*frac(.5*run + float2(.13,.31)) - 1.);
return abs(P.z) < 2. ? .02 + .96*reflected : UV;
''', types.CMOT_FLOAT2, P=(point,''), UV=(uv,''))


# The ruin texture contains large chunks of charcoal. Reduce it to fine
# flakes here and break up the repeat across adjacent runs of wood.
flakes = shader(-1590, 660, 'Fine ash on the floor', '''
float2 drift = 3.*sin(.061*P.yx) + 1.5*cos(.17*P.xy);
return abs(P.z) < 2. ? (P.xy + drift) / float2(33., 47.) : UV;
''', types.CMOT_FLOAT2, P=(point,''), UV=(uv,''))


def surface(y, asset, projection=uv):
    texture = lib.load_asset(asset)
    if not texture:
        raise RuntimeError('Missing ' + asset)
    sample = node(unreal.MaterialExpressionTextureSample, -1330, y, texture=texture,
                  sampler_type=unreal.MaterialSamplerType.SAMPLERTYPE_COLOR)
    connect(projection, '', sample, 'UVs')
    return sample, 'RGB'


soot = surface(-290, '/Game/Dink/Refinements/FireplaceFiredClayV4/Textures/T_Shared_Soot2m_BC')
char = surface(140, '/Game/Dink/Photoreal/Vegetation/Textures/T_Veg_CharredBark_BC', grain)
ash = surface(520, '/Game/Dink/Textures/StonebrookRuins/T_Ruin_AshEmber_BC', flakes)

# LaidOak/build.py dimensions in metres. Each of the 8 x 7 modules
# is two metres square before the room stretches it to fit the walls.
SIDES = (0., .26, .474, .76, 1.008, 1.237, 1.52, 1.774, 2.)
ENDS = (.32, 1.49, .88, 1.79, .55, 1.19, .21, 1.02)
courses = ''.join(
    f'if (x >= {left}) plank = float3({left}, {right}, {end});\n'
    for left, right, end in zip(SIDES, SIDES[1:], ENDS)
)

finish = shader(-665, -180, 'Cottage fire deposits', '''
float2 q = P.xy;
float weather = clamp((Soot.r - .0034)*580. + (Coal.g - .009)*17., -.8, .8);
float fleck = clamp((Ash.r - .054)*9., -.46, .65);
float2 warp = 13.*sin(.033*q.yx+.016*P.z) + 6.*cos(.076*q+.025*P.z);
q += warp + 10.*weather + 7.*fleck;
float floorBand = 1.-smoothstep(1.,3.,abs(P.z));
float edge = max(abs(P.x)-850.,abs(P.y)-750.);
float wall = smoothstep(-55.,-22.,edge);

// Plan coordinates in centimetres from (300,250). The boards run
// along -Y. Vary the char front at the actual seams and sawn ends.
float2 tile = (P.xy + float2(850., -750.)) * float2(8./1700., -7./1500.);
float x = 2.*frac(tile.x);
float3 plank = 0.;
''' + courses + '''
float cut = tile.y - .5*plank.z;
float gap = min(min(x-plank.x, plank.y-x)*106.25, abs(frac(cut+.5)-.5)*(1500./7.));
float seam = 1.-smoothstep(.25, 2.35, gap);
float timber = frac(52.982*frac(dot(float2(floor(tile.x)+.5*plank.x, floor(cut)),float2(.06711,.005837))))-.5;
float fibre = clamp((Coal.g-.009)*41., -.35, .68);
float2 spread = q + float2(5.*fleck, 34.*fibre + 42.*timber);
float stain = length((spread-float2(-445,-530))/float2(288,350));
stain = min(stain,length((spread-float2(-785,50))/float2(213,309)));
stain = min(stain,length((spread-float2(155,265))/float2(241,303)));
stain = min(stain,length((spread-float2(659,-155))/float2(290,364)));
stain = min(stain,length((spread-float2(-516,-50))/float2(274,322)));
stain = min(stain,length((spread-float2(-105,-305))/float2(172,237)));
stain += .11*weather + .07*fleck + .16*timber + .085*fibre - .065*seam;
float rim = 1.-smoothstep(.38,.69,stain);
float dust = 1.-smoothstep(.52,1.25,stain);
float margins = smoothstep(-172.,-22.,edge+warp.x+25.*weather);
float boards = floorBand*(.17 + .66*dust + .18*rim + .23*margins + .09*seam + .075*fleck - .13*timber);

// Heat under the beams and rising tongues above windows, open flame
// and the wall hole. The smoke line hangs lower in the damaged corners.
float hot = min(length(q-float2(-535,726)),length(q-float2(644,731)));
hot = min(hot,min(length(q-float2(368,-719)),length(q-float2(-451,-735))));
hot = min(hot,min(length(q-float2(811,-179)),length(q-float2(-809,-612))));
hot = min(hot,length(q-float2(-815,46)));
float plume = 1.-smoothstep(19.,104.+.41*P.z,hot+28.*weather);
float upper = smoothstep(115.,315.,P.z+warp.x+38.*weather+19.*fleck+86.*plume);
float plaster = wall*(.09 + .72*upper + .56*plume);
float roof = smoothstep(331.,375.,P.z)*(.69+.23*smoothstep(-290.,530.,-P.y));
float density = saturate(max(boards,max(plaster,roof)));
// The surface is still hot during the fire. Pale deposits appear as it cools.
float cold = smoothstep(.73,.98,Deposit);
float powder = floorBand*cold*saturate((dust-rim)*(.55+.52*weather+.54*fibre)+.30*margins+.08*fleck-.24*seam);
float3 carbon = min(float3(.034,.029,.027), Soot + .46*Coal);
// Preserve the dark grain under fine mineral dust. Only isolated
// flecks catch the light, so the cooled surface still reads as wood.
float3 mineral = .63*Ash + float3(.017,.018,.019);
float3 residue = lerp(carbon, mineral, powder);
float fade = 1.-smoothstep(710.,729.,P.z);
return float4(residue, Deposit*fade*clamp(density*(1.+lerp(.16,.09,floorBand)*weather+.13*fleck),0.,.98));
''', types.CMOT_FLOAT4, P=(point,''), Soot=soot, Coal=char, Ash=ash, Deposit=(deposit,''))
colour = node(unreal.MaterialExpressionComponentMask, -368, -176, r=True, g=True, b=True, a=False)
opacity = node(unreal.MaterialExpressionComponentMask, -368, 96, r=False, g=False, b=False, a=True)
connect(finish, '', colour, '')
connect(finish, '', opacity, '')

for source, prop in ((colour,mp.MP_BASE_COLOR),(opacity,mp.MP_OPACITY),
                     (node(unreal.MaterialExpressionConstant, -530, 420, r=.94),mp.MP_ROUGHNESS)):
    if not edit.connect_material_property(source,'',prop):
        raise RuntimeError('Cannot connect ' + str(prop))
edit.recompile_material(mat)
if not lib.save_loaded_asset(mat, only_if_is_dirty=False):
    raise RuntimeError('Cannot save ' + path)
unreal.log('DINK HOUSE SOOT IMPORT OK: ' + path)
