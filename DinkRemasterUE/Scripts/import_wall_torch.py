"""Build only the dungeon torch flame in UE 5.8. Run via import_wall_torch.sh."""
import unreal

FOLDER = '/Game/Dink/Photoreal/WallKits'
NAME = 'M_Env_WallTorch'
LIB = unreal.EditorAssetLibrary
EDIT = unreal.MaterialEditingLibrary
MP = unreal.MaterialProperty
PATH = FOLDER+'/'+NAME

# The engine plane stands on local X with Y across. Turn it about its own
# upright axis, preserving the base, height and exact world position of the wick.
TURN = """
float2 eye = Cam.xy - Centre.xy;
float2 side = float2(-eye.y, eye.x) * rsqrt(max(dot(eye,eye), .0001));
float2 delta = Vertex.xy - Centre.xy;
return float3(side * delta.y - delta, 0.0);
"""

# The cloth bundle is much wider than a candle wick. Two short tongues peel
# away from its sides. Noise travels upwards and dies off at the attachment.
# Alpha carries the silhouette so the hot masonry cannot bleach out the rim.
BURN = """
float h = saturate(UV.x);
float x = UV.y * 2.0 - 1.0;
float seed = frac(dot(Centre.xy, float2(.0131, .0173))) * 6.283185;
float t = Seconds * 5.5 + seed;
float rise = 13.0*h - 1.35*t;
float ripple = sin(rise*2.4 + x*5.0 + sin(3.7*rise - x*13.0));
float roll = sin(rise - .27*t + 1.7*x + .36*ripple);
float drift = (.18*roll + .09*sin(2.05*rise + .22*t)) * smoothstep(.0,.8,h);
float pulse = .80 + .073*sin(.83*t) + .064*sin(1.91*t);
float y = saturate(h / pulse);
float spread = smoothstep(.0,.17,h+.022);
float width = .115*(1.0-spread) + (.46 + .065*ripple)*spread*(1.0-y);
float mainD = width - abs(x-drift) - max(0.0,h-pulse);
float2 height = float2(.47,.39) + .166*sin(float2(1.48,2.14)*t + float2(.6,2.5));
float2 f = saturate(h/height);
float2 sideW = (.21+.036*roll)*(1.0-f)*smoothstep(.02,.24,f);
float2 split = float2(-.51,.51) * (1.0 - .32*f) * smoothstep(.0,.20,f);
float2 sideD = sideW - max(h-height,0.0) - abs(x - split - .48*drift - .065*ripple);
float d = max(mainD, max(sideD.x,sideD.y));
float aa = clamp(fwidth(d)*.62, .014, .17);
float edge = smoothstep(-aa, aa+.024, d);
float root = smoothstep(.0,.10,h);
float heat = smoothstep(.035,.32,d + .038*roll + .036*ripple) * (1.0 - smoothstep(.29,.76,h));
float3 orange = float3(.52,.043,.001);
float3 gold = float3(1.22,.225,.012);
float3 core = float3(2.35,.98,.19);
float3 colour = lerp(lerp(orange,gold,smoothstep(.0,.145,d)),core,heat);
colour = lerp(float3(.38,.079,.026),colour,.31+.69*root);
float alpha = edge * smoothstep(.0,.14,pulse-h);
alpha *= smoothstep(.0,.025,h) * (1.0 - smoothstep(.86,.99,abs(x)));
return float4(colour,alpha);
"""


def node(kind, x, y, **options):
    obj = EDIT.create_material_expression(mat, kind, x, y)
    for key, value in options.items():
        obj.set_editor_property(key, value)
    return obj


def connect(source, target, pin):
    if not EDIT.connect_material_expressions(source, '', target, pin):
        raise RuntimeError('Could not wire '+pin)


def output(source, prop):
    if not EDIT.connect_material_property(source, '', prop):
        raise RuntimeError('Could not wire '+str(prop))


def custom(label, code, y, result, **values):
    pins = []
    for name in values:
        pin = unreal.CustomInput()
        pin.set_editor_property('input_name', name)
        pins.append(pin)
    obj = node(unreal.MaterialExpressionCustom, -640, y, description=label, code=code,
               output_type=result, inputs=pins)
    for name, value in values.items():
        connect(value, obj, name)
    return obj


if LIB.does_asset_exist(PATH):
    mat = LIB.load_asset(PATH)
    if not isinstance(mat, unreal.Material):
        raise RuntimeError('Expected a material at '+PATH)
    for _ in range(32):
        if not EDIT.get_num_material_expressions(mat):
            break
        EDIT.delete_all_material_expressions(mat)
    if EDIT.get_num_material_expressions(mat):
        raise RuntimeError('Could not clear old graph')
else:
    mat = unreal.AssetToolsHelpers.get_asset_tools().create_asset(NAME, FOLDER, unreal.Material, unreal.MaterialFactoryNew())
mat.set_editor_property('blend_mode', unreal.BlendMode.BLEND_TRANSLUCENT)
mat.set_editor_property('shading_model', unreal.MaterialShadingModel.MSM_UNLIT)
mat.set_editor_property('two_sided', True)
centre = node(unreal.MaterialExpressionObjectPositionWS, -1110, 315)
turn = custom('Keep the flame upright', TURN, 590, unreal.CustomMaterialOutputType.CMOT_FLOAT3,
              Cam=node(unreal.MaterialExpressionCameraPositionWS, -1110, 520),
              Vertex=node(unreal.MaterialExpressionWorldPosition, -1110, 715), Centre=centre)
output(turn, MP.MP_WORLD_POSITION_OFFSET)
burn = custom('Tarred cloth', BURN, 0, unreal.CustomMaterialOutputType.CMOT_FLOAT4,
              UV=node(unreal.MaterialExpressionTextureCoordinate, -1110, -110),
              Seconds=node(unreal.MaterialExpressionTime, -1110, 120), Centre=centre)
for alpha, prop in [(False, MP.MP_EMISSIVE_COLOR), (True, MP.MP_OPACITY)]:
    mask = node(unreal.MaterialExpressionComponentMask, -255, 220 if alpha else 30,
                r=not alpha, g=not alpha, b=not alpha, a=alpha)
    connect(burn, mask, '')
    output(mask, prop)
EDIT.recompile_material(mat)
if not LIB.save_loaded_asset(mat, only_if_is_dirty=False):
    raise RuntimeError('Could not save '+PATH)
unreal.log('DINK WALL TORCH OK '+PATH)
