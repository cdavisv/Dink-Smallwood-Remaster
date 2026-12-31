"""Reusable pitches, masonry, casements and glazing for the two-storey fieldstone house."""
import importlib.util
from pathlib import Path

import unreal

spec = importlib.util.spec_from_file_location('dink_terrain_graph', Path(__file__).with_name('terrain_graph.py'))
graph = importlib.util.module_from_spec(spec)
spec.loader.exec_module(graph)

STRAW = '/Game/Dink/Photoreal/Structures/Textures/T_Terrain_Thatch_'

# house440.shell lays out a continuous 2 m tile along the eaves, with
# V = 1 at the top of the rolled lip in Unreal. Keep the fibres running
# down the slope. Break up repetitions without a random seam per tile.
FIBRES = """
float2 p = RoofUV * 2.;
float bend = .013*sin(4.1*p.y+2.4*p.x) + .009*sin(7.7*p.x-3.9*p.y);
return (p + float2(bend, .074*sin(p.x*3.8)+.16*sin(p.x*1.31))) / 1.08;
"""

COLOUR = """
// Use the measured envelope of the bundles for the broad value,
// with shorter reeds and broken tips from the Structures thatch set.
float2 q = WP.xy + float2(.37,.61)*WP.z;
float2 w = q*.01;
float bloom = .5+.25*sin(.96*w.x+.51*w.y)+.25*cos(2.63*w.y-1.25*w.x);
float rain = .5+.23*sin(w.x*2.35+.6*w.y)+.27*cos(w.y*4.21+.3*w.x);
float l = dot(Reeds, float3(.213,.715,.072));
float3 straw = lerp(Reeds * float3(1.02,.96,.85), l*float3(1.10,1.,.90), .24+.46*bloom);
float3 c = lerp(straw, Bundles * float3(.72,.60,.43), .29);
float aa = saturate(.68*MicroAO+.32*MacroAO);
float slope = 2.*(1.-RoofUV.y);
float lip = 1.-smoothstep(-.16,.12,slope+.075*(aa-.7));
float folds = smoothstep(.30,.88,rain+.14*(1.-aa));
c *= (.65+.39*bloom)*(1.-.42*folds)*(.29+.71*aa);
c *= lerp(float3(1.,1.,1.),float3(.53,.49,.43),lip);
// The home fire fronts use vertex alpha for surviving straw. Ordinary
// pitches carry white alpha, including meshes with no colour stream.
float charred = saturate((1.-Intact)*(1.15-.34*aa+.16*(rain-.5)));
float3 ash = (.008+.035*l)*float3(1.06,.93,.86)*(.56+.44*aa);
return lerp(c * (1.-.60*charred), ash, smoothstep(.44,.97,charred));
"""

NORMAL = """
// Whiteout blend in the shared tangent frame. The original bake's
// long vertical furrows should not overwhelm the cut straw tips.
float2 grad = .32*Course.xy + .90*Stalks.xy;
return normalize(float3(grad, max(.35,Stalks.z*lerp(1.,Course.z,.27))));
"""


# Keep the original 2.4 x 4.8 m courses fitted to the stone relief.
# V runs along the timber on both the door planks and horizontal lintels.
MASONRY = """
float2 p = .01*(WP.xy + float2(.63,.87)*WP.z);
float rain = .5+.24*sin(1.86*p.x+1.31*p.y)+.26*cos(2.14*p.y-1.54*p.x);
float stain = smoothstep(.21,.90,rain+.21*(1.-AO));
float speck = saturate(dot(Grit, float3(.24,.66,.10))*4.2);
float3 flint = lerp(float3(.60,.59,.54),float3(1.06,1.01,.95),speck);
float3 rind = lerp(float3(1.05,1.,.97),float3(.67,.69,.64),stain);
return Stone * flint * rind * (.72+.28*AO);
"""

TIMBER = """
float3 grain = lerp(Wood * float3(.79,.68,.57), Heart * float3(1.16,1.19,1.26), .68);
float dry = smoothstep(.05,.24,dot(Heart,float3(.27,.65,.08)));
return grain * (.71+.38*dry) * (.76+.24*AO);
"""

# make_textures_440.leaded_glass lays out four by three 12 x 16 cm
# diamonds. Tilt each pane in its own frame, leaving the lead came alone.
QUARRIES = """
float2 q = UV*float2(4.,3.);
float2 skew = float2(q.x-q.y, q.x+q.y);
float2 cell = floor(skew);
float2 seed = frac(sin(float2(dot(cell,float2(12.3,5.25)),dot(cell,float2(8.3,11.7))))*850.6);
float2 ripple = (seed-.5)*.088 + (frac(skew)-.5)*.036;
return normalize(float3(Surface.xy + (1.-saturate(Lead*1.6))*ripple, Surface.z));
"""

GLASS = """
float rim = pow(saturate(Facing), 2.);
float sky = smoothstep(-.25,.41,Reflection.z);
float3 bottle = Glass * lerp(float3(.69,.82,.80),float3(1.6,1.92,2.14),sky);
float3 reflection = float3(.026,.039,.054) * (.22+.78*sky)*(1.+1.6*rim);
return lerp(bottle + reflection, Glass*1.47, saturate(Lead*1.6));
"""


def samples(node, prefix, uv=None, link=None, normal='N'):
    """Sample a PBR set at UV0 or at a second, physical detail scale."""
    st = unreal.MaterialSamplerType
    textures = {}
    for i, (suffix, sampler) in enumerate((('BC',st.SAMPLERTYPE_COLOR), ('N',st.SAMPLERTYPE_NORMAL),
                                           ('ORM',st.SAMPLERTYPE_MASKS))):
        path = prefix + (normal if suffix == 'N' else suffix)
        texture = unreal.EditorAssetLibrary.load_asset(path)
        if not isinstance(texture, unreal.Texture2D):
            raise RuntimeError('Missing surface map ' + path)
        x, y = (-600, 0) if uv is None else (-1000, -1020)
        textures[suffix] = node(unreal.MaterialExpressionTextureSample, x, y+270*i,
                                texture=texture, sampler_type=sampler)
        if uv is not None:
            link(uv, '', textures[suffix], 'UVs')
    return textures


def finish(mat, channels, family):
    """Connect identical PBR outputs on full kit imports and material refreshes."""
    node, link, shader = graph.expressions(mat)
    out = unreal.CustomMaterialOutputType
    mp = unreal.MaterialProperty
    uv = node(unreal.MaterialExpressionTextureCoordinate, -1580, -710, coordinate_index=0)
    bc, surface, orm = channels['BC'], channels['N'], channels['ORM']
    f3 = out.CMOT_FLOAT3
    if family in ('Thatch', 'Rubble'):
        wp = node(unreal.MaterialExpressionWorldPosition, -620, -680)
    if family == 'Thatch':
        paint = node(unreal.MaterialExpressionVertexColor, -590, -830)
        uv2 = shader(-1310,-800, 'Straw along the pitch', FIBRES, out.CMOT_FLOAT2, RoofUV=(uv,''))
        grain = samples(node, STRAW, uv2, link)
        colour = shader(-270,-530, 'Weathered reed and cut eaves', COLOUR, f3,
                        RoofUV=(uv,''), WP=(wp,''), Bundles=(bc,'RGB'), Reeds=(grain['BC'],'RGB'),
                        MacroAO=(orm,'R'), MicroAO=(grain['ORM'],'R'), Intact=(paint,'A'))
        normal = shader(-260,150, 'Bundles and reed tips', NORMAL, f3,
                        Course=(surface,'RGB'), Stalks=(grain['N'],'RGB'))
        orm = grain['ORM']
    elif family in ('Rubble', 'WeatheredOak'):
        if family == 'Rubble':
            detail = samples(node, '/Game/Dink/Photoreal/Structures/Textures/T_Terrain_FieldBoulder_',
                             node(unreal.MaterialExpressionTextureCoordinate,-1310,-800,u_tiling=2.4,v_tiling=4.8), link)
            colour = shader(-270,-530, 'Broken flint and lime', MASONRY, f3, WP=(wp,''),
                            Stone=(bc,'RGB'), Grit=(detail['BC'],'RGB'), AO=(detail['ORM'],'R'))
        else:
            detail = samples(node, '/Game/Dink/Materials/Shared/Textures/T_Shared_OakLonggrain2m_',
                             node(unreal.MaterialExpressionTextureCoordinate,-1310,-800,u_tiling=.5,v_tiling=.5),
                             link, 'N_GL')
            colour = shader(-270,-530, 'Weathered heartwood', TIMBER, f3, Wood=(bc,'RGB'),
                            Heart=(detail['BC'],'RGB'), AO=(detail['ORM'],'R'))
            orm = detail['ORM']
        normal = shader(-260,150, 'Surface grain',
                        'return normalize(float3(Body.xy*.82 + Grain.xy*.52, max(.35,Body.z*Grain.z)));',
                        f3, Body=(surface,'RGB'), Grain=(detail['N'],'RGB'))
    elif family == 'LeadedGlass':
        normal = shader(-260,150, 'Crown glass', QUARRIES, f3,
                        UV=(uv,''), Surface=(surface,'RGB'), Lead=(orm,'B'))
        reflection = node(unreal.MaterialExpressionReflectionVectorWS, -900, -520)
        facing = node(unreal.MaterialExpressionFresnel, -900, -850, exponent=1., base_reflect_fraction=0.)
        colour = shader(-270,-530, 'Leaded light', GLASS, f3, Glass=(bc,'RGB'), Lead=(orm,'B'),
                        Reflection=(reflection,''), Facing=(facing,''))
    else:
        raise ValueError('Unknown house finish ' + family)
    for n, channel, prop in ((colour,'',mp.MP_BASE_COLOR), (normal,'',mp.MP_NORMAL),
                             (orm,'R',mp.MP_AMBIENT_OCCLUSION),
                             (orm,'G',mp.MP_ROUGHNESS), (orm,'B',mp.MP_METALLIC)):
        if not unreal.MaterialEditingLibrary.connect_material_property(n, channel, prop):
            raise RuntimeError('Cannot connect ' + str(prop))
