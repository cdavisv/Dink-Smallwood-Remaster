"""Build the two continuous room floor finishes from the installed terrain scans."""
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


def build(stone):
    name = 'M_Env_RoomStone' if stone else 'M_Env_RoomOak'
    path = folder + '/' + name
    if lib.does_asset_exist(path):
        mat = lib.load_asset(path)
        edit.delete_all_material_expressions(mat)
    else:
        mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(name, folder, unreal.Material, unreal.MaterialFactoryNew())
    mat.set_editor_property('tangent_space_normal', False)
    node, connect, shader = expressions(mat)
    position = node(unreal.MaterialExpressionWorldPosition, -2430, -660), ''

    def vector(key, y, values):
        return node(unreal.MaterialExpressionVectorParameter, -2200, y, parameter_name=key,
                    default_value=unreal.LinearColor(*values))

    origin = vector('MapOrigin', -1250, (0., 0., 5., 1.))
    boxes = {}
    for i, key in enumerate(('Room', 'Wing', 'Door')):
        box = vector(key, -980+i*200, (0., 0., 600., 400.) if i == 0 else (-900.,)*4)
        boxes[key] = box, ''
        boxes[key+'MaxY'] = box, 'A'
    # Boxes in map pixels. Output in centimetres. Let wings and door landings
    # meet the main room with no double border. The last channel gives foot wear.
    edge = shader(-1730, -760, 'Room perimeter and landing', '''
float2 p = (World.xy - Origin.xy) / Origin.z;
float2 r = min(p-Room.xy, float2(Room.z,RoomMaxY)-p);
float2 w = min(p-Wing.xy, float2(Wing.z,WingMaxY)-p);
float2 j = min(p-Door.xy, float2(Door.z,DoorMaxY)-p);
float2 e = min(r.x,r.y) >= min(w.x,w.y) ? r : w;
float m = min(e.x,e.y);
float landing = min(j.x,j.y);
e = m >= landing ? e : j;
return float3(e*Origin.z,saturate((landing+30.)/44.)*(1.-smoothstep(0.,36.,m)));
''', types.CMOT_FLOAT3, World=position, Origin=(origin, ''), **boxes), ''
    size = 200 if stone else 450
    layer = 'DungeonFlagstone' if stone else 'PlankFloor'
    uv = shader(-1810, 0, 'Laid floor, aligned in world space', f'return P.xy / {size}.;',
                types.CMOT_FLOAT2, P=position)
    # Turn the edge stock across the ends of the floorboards. Both edges use
    # the same distance field so the mitres meet precisely in the corners.
    binding = shader(-1790, 880, 'Edge stock along the nearest wall', '''
float axis = E.x < E.y ? P.y : P.x;
return float2(axis/450.+.37, .346 + min(E.x,E.y)/980.);
''', types.CMOT_FLOAT2, P=position, E=edge) if not stone else None

    def samples(role, index):
        sampler = {'BC': st.SAMPLERTYPE_COLOR, 'N': st.SAMPLERTYPE_NORMAL, 'ORM': st.SAMPLERTYPE_MASKS}[role]
        output = {}
        texture = lib.load_asset(f'/Game/Dink/Textures/Environment/T_Env_{layer}_{role}')
        for i, src in enumerate((uv, binding)):
            if src is None:
                continue
            sample = node(unreal.MaterialExpressionTextureSample, -1350, index*255+i*820,
                          texture=texture, sampler_type=sampler)
            connect(src, '', sample, 'UVs')
            output['Trim' if i else 'Field'] = sample, 'RGB'
        return output

    # Reduce highlights and ambient response along with colour at a wall.
    common = '''
float d = min(E.x,E.y);
float border = 1.-smoothstep(25.2,25.7,d);
float contact = smoothstep(0.,9.,d)*(.44+.56*smoothstep(0.,64.,d));
float seam = 1.-smoothstep(.45,1.55,abs(d-25.5));
float wear = E.z;
// 23 Dec 2026: use over the years, in world space so it never repeats with the boards. blot = low-frequency value noise
// (old spills, damp), tread = the walked middle of the room, scuffed paler and duller, strongest away from the walls.
#define DINK_H(v) frac(sin(dot(v,float2(127.1,311.7)))*43758.5453)
float2 q0 = P.xy/173.; float2 i0 = floor(q0); float2 f0 = frac(q0); f0 = f0*f0*(3.-2.*f0);
float n0 = lerp(lerp(DINK_H(i0),DINK_H(i0+float2(1,0)),f0.x),lerp(DINK_H(i0+float2(0,1)),DINK_H(i0+float2(1,1)),f0.x),f0.y);
float2 q1 = P.xy/61.+17.3; float2 i1 = floor(q1); float2 f1 = frac(q1); f1 = f1*f1*(3.-2.*f1);
float n1 = lerp(lerp(DINK_H(i1),DINK_H(i1+float2(1,0)),f1.x),lerp(DINK_H(i1+float2(0,1)),DINK_H(i1+float2(1,1)),f1.x),f1.y);
float blot = smoothstep(.56,.78,n0*.7+n1*.3);
float tread = smoothstep(70.,260.,d) * smoothstep(.3,.62,n1*.45+(1.-n0)*.55);
'''
    colour = shader(-680, -530, 'Scribed joints, shadow and foot wear', common + ('''
float3 flag = Field * (.86+.19*wear) * contact;
flag = lerp(flag, flag*float3(.60,.66,.62), .7*blot);
return lerp(flag, flag*1.13+.012, .5*tread);
''' if stone else '''
float3 wood = lerp(Field,Trim*float3(.79,.74,.68),border);
float axis = E.x<E.y ? P.y : P.x;
float2 peg = float2((frac((axis+39.)/97.)-.5)*97.,d-20.);
float pin = (1.-smoothstep(.58,.99,length(peg))) * (1.-smoothstep(3.,28.,fwidth(axis)));
float mark = 1.-smoothstep(.20,.6,abs(length(peg)-.93));
float3 aged = lerp(wood * (1.-.72*seam) * (1.-.32*mark), float3(.021,.016,.013),pin);
float3 used = aged * contact * lerp(float3(.82,.77,.71),float3(1.06,1.09,1.12),wear);
used = lerp(used, used*float3(.56,.52,.50), .62*blot*(1.-border));
float grey = dot(used,float3(.3,.5,.2));
return lerp(used, lerp(used,float3(grey,grey,grey),.34)*1.16+.008, .6*tread*(1.-border));
'''), types.CMOT_FLOAT3, E=edge, P=position, **samples('BC', 0))
    normal = shader(-670, 0, 'World-space grain and board shoulder', common + ('''
return normalize(float3(Field.x,-Field.y,Field.z));
''' if stone else '''
float2 xy = lerp(float2(Field.x,-Field.y), E.x<E.y ? float2(-Trim.y,Trim.x) : float2(Trim.x,-Trim.y), border);
float2 slope = float2(ddx(d),ddy(d));
float3 direction = slope.x*ddx(P) + slope.y*ddy(P);
float2 bevel = direction.xy / max(length(direction.xy),.0001);
xy += bevel * .45 * seam * sign(25.5-d);
return normalize(float3(xy,.93));
'''), types.CMOT_FLOAT3, E=edge, P=position, **samples('N', 1))
    surface = shader(-670, 430, 'No sheen outside the room', common +
                     ('float3 o=Field;\n' if stone else 'float3 o=lerp(Field,Trim,border);\n') + '''
return float3(o.r*contact,clamp(o.g-.092*wear+.05*border+.07*tread-.10*blot,.50,.96),contact*(.17+.07*wear));
''', types.CMOT_FLOAT3, E=edge, P=position, **samples('ORM', 2))
    outputs = [(colour, mp.MP_BASE_COLOR), (normal, mp.MP_NORMAL)]
    for i, prop in enumerate((mp.MP_AMBIENT_OCCLUSION, mp.MP_ROUGHNESS, mp.MP_SPECULAR)):
        ch = node(unreal.MaterialExpressionComponentMask, -320, 470+i*130, r=i == 0, g=i == 1, b=i == 2, a=False)
        connect(surface, '', ch, '')
        outputs.append((ch, prop))
    for output, prop in outputs:
        if not edit.connect_material_property(output, '', prop):
            raise RuntimeError('Cannot connect ' + str(prop))
    edit.set_base_material_usage(mat, unreal.MaterialUsage.MATUSAGE_NANITE, True)
    edit.recompile_material(mat)
    if not lib.save_loaded_asset(mat, only_if_is_dirty=False):
        raise RuntimeError('Cannot save ' + path)


build(False)
build(True)
unreal.log('DINK ROOM FLOOR IMPORT OK: oak and stone')
