"""Rebuild the Darklands rock face and distant crags from the installed cliff scans."""
import sys
import unreal

sys.path.insert(0, unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()) + '/Scripts')
from terrain_graph import expressions  # noqa: E402

edit = unreal.MaterialEditingLibrary
lib = unreal.EditorAssetLibrary
mp = unreal.MaterialProperty
types = unreal.CustomMaterialOutputType
st = unreal.MaterialSamplerType
folder = '/Game/Dink/Materials/Environment'
name = 'M_Env_Chasm'
path = folder + '/' + name
if lib.does_asset_exist(path):
    mat = lib.load_asset(path)
    edit.delete_all_material_expressions(mat)
else:
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
mat.set_editor_property('tangent_space_normal', False)


node, connect, shader = expressions(mat)


position = node(unreal.MaterialExpressionWorldPosition, -1800, -400), ''
weather = node(unreal.MaterialExpressionVertexColor, -1000, 1040), ''
weights = shader(-1000, -1100, 'Blend the three projection planes', '''
float3 w = abs(Parameters.TangentToWorld[2]);
w *= w;
w *= w;
return w / max(.001, w.x+w.y+w.z);
''', types.CMOT_FLOAT3, P=position)
scan = {'W': (weights, ''), 'V': weather, 'Pos': position}
detail = {'W': (weights, '')}
for i, axis in enumerate('xyz'):
    uv = shader(-1500, -800+i*600, 'Cliff projection ' + axis,
                '''float2 q = P.''' + ('yz', 'xz', 'xy')[i] + ''' / lerp(1930.,315.,Nearness);
float2 fold = sin(q.yx*1.07+q*.27) + .47*sin(q*2.28-q.yx*.75);
return q + lerp(.18,.035,Nearness)*fold;''',
                types.CMOT_FLOAT2, P=position, Nearness=(weather[0], 'A'))
    for j, (suffix, sampler, inputs) in enumerate([('BC', st.SAMPLERTYPE_COLOR, scan),
                                                   ('N', st.SAMPLERTYPE_NORMAL, detail),
                                                   ('ORM', st.SAMPLERTYPE_MASKS, scan)]):
        tex = lib.load_asset('/Game/Dink/Textures/Environment/T_Env_CliffRock_' + suffix)
        sample = node(unreal.MaterialExpressionTextureSample, -1220+j*205, -800+i*600+j*80,
                      texture=tex, sampler_type=sampler)
        connect(uv, '', sample, 'UVs')
        inputs[suffix + axis] = sample, 'RGB'

colour = shader(-440, -700, 'Ochre beds, iron stains and deep shade', '''
float3 rock = BCx*W.x + BCy*W.y + BCz*W.z;
float cavity = dot(W,float3(ORMx.r,ORMy.r,ORMz.r));
float dip = Pos.z + .13*Pos.x - .07*Pos.y + 15.*sin(Pos.y*.006 + Pos.x*.011);
float bands = .5 + .18*sin(dip*.021) + .19*sin(dip*.0043) + .13*sin(dip*.013+rock.g*11.);
float mottling = .51*sin(.00077*Pos.x+.00048*Pos.y+.00087*Pos.z)
               + .35*sin(.00138*Pos.y-.00243*Pos.x+.00133*Pos.z);
bands += .32*mottling;
float3 tint = lerp(float3(.29,.31,.32),float3(.56,.43,.34),saturate(bands*.76 + V.g*.6 - .2));
float3 stone = rock * tint * (.45+.55*cavity) * (.57+.58*V.b+.19*mottling);
return stone * (V.r*V.r);
''', types.CMOT_FLOAT3, **scan)
normal = shader(-440, -270, 'World-space rock grain', '''
float3 g = Parameters.TangentToWorld[2];
float3 d = float3(0,Nx.xy)*W.x + float3(Ny.x,0,Ny.y)*W.y + float3(Nz.xy,0)*W.z;
return normalize(g + .84*(d - dot(d,g)*g));
''', types.CMOT_FLOAT3, **detail)
rough = shader(-440, 60, 'Rough cleavage planes',
               'return .55+.4*dot(W,float3(ORMx.g,ORMy.g,ORMz.g));', types.CMOT_FLOAT1,
               **{k: scan[k] for k in ('W', 'ORMx', 'ORMy', 'ORMz')})
spec = shader(-440, 320, 'Light falls off in the cleft', 'return .24*V.r*V.r;', types.CMOT_FLOAT1, V=weather)
for output, prop in ((colour, mp.MP_BASE_COLOR), (normal, mp.MP_NORMAL), (rough, mp.MP_ROUGHNESS),
                     (spec, mp.MP_SPECULAR)):
    if not edit.connect_material_property(output, '', prop):
        raise RuntimeError('Cannot connect ' + str(prop))
edit.recompile_material(mat)
if not lib.save_loaded_asset(mat, only_if_is_dirty=False):
    raise RuntimeError('Cannot save ' + path)
unreal.log('DINK CHASM IMPORT OK: ' + path)
