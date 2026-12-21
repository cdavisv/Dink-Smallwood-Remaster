"""Stonebrook pen soil. One world-space margin spans the overlapping path meshes."""
import json
import math
from pathlib import Path
import sys
import unreal

sys.path.insert(0, unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()) + '/Scripts')
from terrain_graph import expressions  # noqa: E402

root = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
layout = json.loads((root / 'Content/Dink/Data/Art/pigpen.json').read_text())
edit = unreal.MaterialEditingLibrary
lib = unreal.EditorAssetLibrary
mp = unreal.MaterialProperty
types = unreal.CustomMaterialOutputType
st = unreal.MaterialSamplerType
folder = '/Game/Dink/Materials/Environment'
name = 'M_Env_Terrain_EarthPen'
path = folder + '/' + name
if lib.does_asset_exist(path):
    mat = lib.load_asset(path)
    edit.delete_all_material_expressions(mat)
else:
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_MASKED)
mat.set_editor_property('tangent_space_normal', False)


node, connect, shader = expressions(mat)


# Express the strip union as one large yard and the three access paths.
# The 8 x 2 metre kit piece starts at its south-west corner.
yard, paths = [], []
for part in layout['elements']:
    label = part['name']
    if not label.startswith(('TroddenEarth_', 'AccessDirt_')):
        continue
    assert part['mesh'].endswith('.SM_Path_Earth_8m_01') and not part['collision']
    yaw = math.radians(part['rotation_deg'][1])
    c, s = math.cos(yaw), math.sin(yaw)
    x, y = part['world_cm'][:2]
    w, h = part['scale'][:2]
    points = [(x + i*c + j*s, y + i*s - j*c) for i in (0, 800*w) for j in (0, 200*h)]
    if label.startswith('TroddenEarth_'):
        yard.extend(points)
    else:
        paths.append(points)
assert len(yard) == 112 and len(paths) == 3


def distance_code(box):
    x, y = zip(*box)
    # Round the corners inwards. Only the outer border erodes, even at a T junction.
    return (f'q = abs(P.xy - float2({(min(x)+max(x))*.5:.3f},{(min(y)+max(y))*.5:.3f}))'
            f' - float2({(max(x)-min(x))*.5-72:.3f},{(max(y)-min(y))*.5-72:.3f});\n'
            'edge = max(edge,72.-length(max(q,0.))-min(max(q.x,q.y),0.));\n')


pos = node(unreal.MaterialExpressionWorldPosition, -2100, 0), ''
edge = shader(-1400, -950, 'Pen and approaches in centimetres',
              'float2 q; float edge=-10000.;\n' + ''.join(map(distance_code, [yard] + paths)) + 'return edge;',
              types.CMOT_FLOAT1, P=pos), ''


def sample(layer, role, uv, x, y):
    texture = lib.load_asset(f'/Game/Dink/Textures/Environment/T_Env_{layer}_{role}')
    sampler = {'BC': st.SAMPLERTYPE_COLOR, 'N': st.SAMPLERTYPE_NORMAL}.get(role, st.SAMPLERTYPE_MASKS)
    n = node(unreal.MaterialExpressionTextureSample, x, y, texture=texture, sampler_type=sampler)
    connect(uv, '', n, 'UVs')
    return n, 'RGB'


uv = shader(-1850, -580, 'Wear across the yard', 'return P.xy / 1170.;', types.CMOT_FLOAT2, P=pos)
fine = sample('TransitionDirt', 'Macro', uv, -1530, -580)
broad = shader(-1910, -1040, 'Water collecting along the fence',
               'return float2(P.x+.37*P.y,P.y-.37*P.x) / float2(3810.,2740.);', types.CMOT_FLOAT2, P=pos)
moisture = sample('PondMud', 'Macro', broad, -1640, -1040)
grain = shader(-1160, -570, 'Ground variation at two scales',
               'return float3(.69*B.r+.31*F.r,.58*B.g+.42*F.g,F.b);',
               types.CMOT_FLOAT3, B=moisture, F=fine), ''
soil = {}
for i, (layer, letter, size) in enumerate([('EarthPath', 'A', 275), ('TransitionDirt', 'B', 187), ('PondMud', 'C', 342)]):
    uv = shader(-1840, i*530, layer,
                f'return P.xy / {size}. + .047 * M.rg + .012 * M.bb;', types.CMOT_FLOAT2, M=grain, P=pos)
    for j, role in enumerate(('BC', 'N', 'ORM')):
        soil[role + letter] = sample(layer, role, uv, -1380+j*235, i*530+j*120)
mask = shader(-710, -900, 'Grass creeping into the edge', '''
float inset = 51. + (M.r-.5)*66. + (M.g-.5)*57. + (M.b-.5)*58.;
float clods = 34.*(N.x+.5*N.y)+58.*(AO.r-.9);
return saturate(.33 + (Edge-inset+clods)*.07);
''', types.CMOT_FLOAT1, Edge=edge, M=fine, N=soil['NB'], AO=soil['ORMB'])
weights = shader(-680, -430, 'Worn centre and damp hollows', '''
float yard = smoothstep(60.,440.,Edge);
float loam = .18+.68*smoothstep(.28,.87,M.g*.58+M.b*.10+M.r*.32+.21*yard);
float mud = .45*yard*smoothstep(.40,.82,M.r*.64+M.g*.35+.17*(1.-O.r)+.045*M.b);
return float3((1.-loam)*(1.-mud),loam*(1.-mud),mud);
''', types.CMOT_FLOAT3, Edge=edge, M=grain, O=soil['ORMC']), ''


def combine(role, y, code):
    return shader(-310, y, role, 'float3 blend = A*W.r+B*W.g+C*W.b;\n' + code, types.CMOT_FLOAT3,
                  W=weights, M=grain, **{k: soil[role+k] for k in 'ABC'})


colour = combine('BC', -400, '''
float d = (.89+.10*M.r+.08*M.b) * (1.-.16*W.b);
return blend * float3(.90,.90,.91) * d;''')
normal = combine('N', 0, 'return normalize(float3(blend.x,-blend.y,max(blend.z,.42)));')
surface = combine('ORM', 400, 'return float3(blend.r,clamp(blend.g-.24*W.b,.49,.94),.21+.1*W.b);')
outputs = [(mask, mp.MP_OPACITY_MASK), (colour, mp.MP_BASE_COLOR), (normal, mp.MP_NORMAL)]
for i, prop in enumerate((mp.MP_AMBIENT_OCCLUSION, mp.MP_ROUGHNESS, mp.MP_SPECULAR)):
    channel = node(unreal.MaterialExpressionComponentMask, -100, 430+i*110, r=i==0, g=i==1, b=i==2, a=False)
    connect(surface, '', channel, '')
    outputs.append((channel, prop))
for output, prop in outputs:
    if not edit.connect_material_property(output, '', prop):
        raise RuntimeError('Cannot connect ' + str(prop))
edit.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_NANITE, True)
edit.recompile_material(mat)
if not lib.save_loaded_asset(mat, only_if_is_dirty=False):
    raise RuntimeError('Cannot save ' + path)
unreal.log('DINK PEN SOIL IMPORT OK: ' + path)
