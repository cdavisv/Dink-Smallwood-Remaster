"""Weathered thatch (23 Dec 2026): the colour graph of a baked straw set whose manifest row has a `weathering` block.

Used by Scripts/import_stonebrook_art.py (inside the kit import) and by Scripts/import_thatch_weathering.py (the material
alone, from the installed textures). The 1997 roofs of 440 and 618 are a dark golden-brown straw with deep shade; the bake
with one flat tint read as yellow foam beside the grey shingle town. The graph keeps the gold in the lee of each bundle and
greys the weathered crowns, with world-anchored patches so the two tiers and the two houses do not match:
  c = BC * tint; grey straw by a 9 m / 2.4 m value noise and by the height of the straw (ORM occlusion as its proxy);
  damp dark patches by a 5 m noise; occlusion multiplied in at `occlusion`.
"""
import unreal

EDIT = unreal.MaterialEditingLibrary
CODE = '''
struct Nz
{
    float h(float2 p) { return frac(sin(dot(p, float2(127.1, 311.7))) * 43758.5453); }
    float v(float2 p)
    {
        float2 i = floor(p); float2 f = frac(p); f = f * f * (3.0 - 2.0 * f);
        return lerp(lerp(h(i), h(i + float2(1, 0)), f.x), lerp(h(i + float2(0, 1)), h(i + float2(1, 1)), f.x), f.y);
    }
};
Nz nz;
float2 q = WP.xy + float2(0.37, 0.61) * WP.z;
float big = 0.6 * nz.v(q / 900.0 + 3.1) + 0.4 * nz.v(q / 240.0 + 7.7);
float damp = 0.65 * nz.v(q / 520.0 + 11.3) + 0.35 * nz.v(q / 130.0 + 5.9);
float fine = nz.v(q / 31.0);
float3 c = BC * Tint.rgb;
float l = dot(c, float3(0.2126, 0.7152, 0.0722));
float grey = saturate(Amount.x * (0.25 + 1.3 * big) * (0.55 + 0.6 * AO));
c = lerp(c, l * float3(1.02, 1.0, 0.93), grey);
c *= 0.86 + 0.28 * big + 0.08 * (fine - 0.5);
c = lerp(c, c * float3(0.36, 0.37, 0.30), Amount.y * smoothstep(0.55, 0.8, damp));
return c * lerp(1.0, AO, Amount.z);'''


def colour(mat, bc_node, orm_node, row, expression):
    """-> the node whose output is the weathered base colour. `expression(mat, cls, x, y, **props)` is the caller's helper."""
    node = expression(mat, unreal.MaterialExpressionCustom, -150, -200, code=CODE, output_type=unreal.CustomMaterialOutputType.CMOT_FLOAT3,
                      description='Weathered thatch (Scripts/thatch_weathering.py)')
    pins = []
    for n in ('BC', 'AO', 'WP', 'Tint', 'Amount'):
        pin = unreal.CustomInput(); pin.set_editor_property('input_name', n); pins.append(pin)
    node.set_editor_property('inputs', pins)
    tint = [float(v) for v in row.get('tint', [1, 1, 1])]
    amount = [float(row.get('grey', 0.6)), float(row.get('damp', 0.5)), float(row.get('occlusion', 0.6))]
    t = expression(mat, unreal.MaterialExpressionConstant3Vector, -450, -260, constant=unreal.LinearColor(tint[0], tint[1], tint[2], 1.0))
    a = expression(mat, unreal.MaterialExpressionConstant3Vector, -450, -120, constant=unreal.LinearColor(amount[0], amount[1], amount[2], 1.0))
    wp = expression(mat, unreal.MaterialExpressionWorldPosition, -450, -400)
    EDIT.connect_material_expressions(bc_node, 'RGB', node, 'BC')
    if orm_node is not None:
        EDIT.connect_material_expressions(orm_node, 'R', node, 'AO')
    else:
        EDIT.connect_material_expressions(expression(mat, unreal.MaterialExpressionConstant, -450, -330, r=1.0), '', node, 'AO')
    EDIT.connect_material_expressions(wp, '', node, 'WP')
    EDIT.connect_material_expressions(t, '', node, 'Tint')
    EDIT.connect_material_expressions(a, '', node, 'Amount')
    return node
