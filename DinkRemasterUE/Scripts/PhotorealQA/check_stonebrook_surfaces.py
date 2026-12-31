"""Inspect the saved Stonebrook yard materials and their mesh slots in a fresh editor process."""
from pathlib import Path
import json
import math
import unreal as u

edit = u.MaterialEditingLibrary
sub = u.get_editor_subsystem(u.StaticMeshEditorSubsystem) or u.get_default_object(u.StaticMeshEditorSubsystem)
folder = '/Game/Dink/Materials/Stonebrook440/'
root = Path(u.Paths.convert_relative_path_to_full(u.Paths.project_dir()))
spec = json.loads((root/'SourceAssets/Art/Stonebrook440/art_manifest.json').read_text())


def inputs(mat, node):
    return edit.get_inputs_for_material_expression(mat, node)


def upstream(mat, prop):
    nodes = {}
    todo = [edit.get_material_property_input_node(mat, prop)]
    while todo:
        n = todo.pop()
        if n and n.get_path_name() not in nodes:
            nodes[n.get_path_name()] = n
            todo.extend(inputs(mat, n))
    return list(nodes.values())


def require(ok, detail):
    if not ok:
        raise RuntimeError(detail)


def check_basin(mat, params):
    model = mat.get_editor_property('shading_model')
    require(mat.get_editor_property("refraction_method") == u.RefractionMode.RM_PIXEL_NORMAL_OFFSET,
            "Surface ripples must refract the submerged boards")
    require(model == u.MaterialShadingModel.MSM_SINGLE_LAYER_WATER, 'Expected single-layer water')
    layers = [n for n in edit.get_material_expressions(mat)
              if isinstance(n, u.MaterialExpressionSingleLayerWaterMaterialOutput)]
    require(len(layers) == 1, 'Missing water volume or duplicate output')
    scatter, absorb, phase, behind = inputs(mat, layers[0])
    for node, key in ((scatter, 'scatter'), (absorb, 'absorb')):
        color = node.get_editor_property('constant')
        for actual, intended in zip((color.r, color.g, color.b), params[key]):
            require(math.isclose(actual, intended, rel_tol=1e-5), 'Unexpected ' + key)
    require(math.isclose(phase.get_editor_property('r'), .18, rel_tol=1e-5)
            and behind.get_editor_property('r') == 1., 'Check light transport through the water')
    prop = u.MaterialProperty
    for output, expected in ((prop.MP_OPACITY, .04), (prop.MP_REFRACTION, 1.333)):
        value = edit.get_material_property_input_node(mat, output).get_editor_property('r')
        require(math.isclose(value, expected, rel_tol=1e-5), str(output))
    normal = edit.get_material_property_input_node(mat, prop.MP_NORMAL)
    require(isinstance(normal, u.MaterialExpressionCustom), 'Missing ripple blend')
    stream, wind, returning, chart = inputs(mat, normal)
    require(isinstance(chart, u.MaterialExpressionTextureCoordinate)
            and chart.get_editor_property('coordinate_index') == 0, 'Basin edge coordinates')
    for sample, (scale, sx, sy) in zip((wind, returning), params['waves'], strict=True):
        texture = sample.get_editor_property('texture').get_path_name().split('.')[0]
        require(texture == params['normal_map'], 'Wrong shared wind normal')
        pan = inputs(mat, sample)[0]
        require(isinstance(pan, u.MaterialExpressionPanner), 'Missing ripple motion')
        coords = inputs(mat, pan)[0]
        for key, value in (('speed_x', sx), ('speed_y', sy)):
            require(math.isclose(pan.get_editor_property(key), value, rel_tol=1e-5), key)
        for key in ('u_tiling', 'v_tiling'):
            require(math.isclose(coords.get_editor_property(key), scale, rel_tol=1e-5), key)
    return stream


def check_material(name):
    data = spec['materials'][name]
    mat = u.load_asset(folder + name)
    require(isinstance(mat, u.Material), name)
    prop = u.MaterialProperty
    basin = check_basin(mat, data['basin']) if 'basin' in data else None
    checks = ((prop.MP_BASE_COLOR, 'BC'), (prop.MP_NORMAL, 'N'), (prop.MP_AMBIENT_OCCLUSION, 'ORM'),
              (prop.MP_ROUGHNESS, 'ORM'), (prop.MP_METALLIC, 'ORM'))
    for output, role in checks:
        source = upstream(mat, output)
        expected = data['library_textures'] + '/' + Path(data['textures'][role]).stem
        label = f'{name} {output} expected {expected}'
        samples = [n for n in source if isinstance(n, u.MaterialExpressionTextureSample)]
        if basin and role == 'N':
            require(len(samples) == 3 and basin in samples, label)
            sample = basin
        else:
            require(len(samples) == 1, label)
            sample = samples[0]
        actual = sample.get_editor_property('texture').get_path_name().split('.')[0]
        require(actual == expected, label + ' got ' + actual)
        coord = inputs(mat, sample)[0]
        if 'uv_pan_speed' in data:
            require(isinstance(coord, u.MaterialExpressionPanner), label + ' missing panner')
            for axis, speed in zip('xy', data['uv_pan_speed']):
                require(math.isclose(coord.get_editor_property('speed_'+axis), speed, rel_tol=1e-5), label)
            coord = inputs(mat, coord)[0]
        require(isinstance(coord, u.MaterialExpressionTextureCoordinate), label + ' missing UVs')
        require(coord.get_editor_property('coordinate_index') == 0, label + ' UV0')
        for axis in 'uv':
            require(math.isclose(coord.get_editor_property(axis+'_tiling'), data['uv_scale'], rel_tol=1e-5),
                    label + ' wrong texture scale')
        if role == 'BC' and data.get('wear_uv1'):
            masks = [n for n in source if isinstance(n, u.MaterialExpressionComponentMask)]
            require(len(masks) == 1 and masks[0].get_editor_property('r'), label + ' missing wear mask')
            uv1 = inputs(mat, masks[0])[0]
            require(isinstance(uv1, u.MaterialExpressionTextureCoordinate)
                    and uv1.get_editor_property('coordinate_index') == 1, label + ' UV1')
    u.log(f'FARM MATERIAL {name} verified scale={data["uv_scale"]} pan={data.get("uv_pan_speed")}')


def check_mesh(name):
    record = spec['assets'][name]
    mesh = u.load_asset(record['ue_path'])
    if name == 'SM_WaterTrough_Oak_01':
        require(not mesh.get_editor_property('nanite_settings').get_editor_property('enabled'),
                'Single-layer water needs conventional mesh rendering')
    count = sub.get_lod_count(mesh)
    require(count == 3, name + ' LOD count')
    mats = record['materials']
    for level in range(count):
        fallback = mesh.get_num_triangles(level)
        tris = mesh.get_num_nanite_triangles() if record.get('nanite', True) and level == 0 else fallback
        slots = [sub.get_lod_material_slot(mesh, level, i) for i in range(mesh.get_num_sections(level))]
        paths = [mesh.get_material(i).get_path_name().split('.')[0] for i in slots]
        u.log(f'FARM MESH {name} LOD{level} {tris} fallback={fallback} {paths}')
        require(sorted(paths) == sorted(folder+m for m in mats), name + ' section map')
        if tris != record['triangles_per_lod'][f'{name}_LOD{level}']:
            differences.append((name, level, tris, record['triangles_per_lod'][f'{name}_LOD{level}']))


names = ['SM_'+key+'_01' for key in ('Woodpile_Split', 'HayBale', 'WaterTrough_Oak', 'Wheelbarrow_Oak')]
for material in sorted({m for key in names for m in spec['assets'][key]['materials']}):
    check_material(material)
differences = []
for mesh_name in names:
    check_mesh(mesh_name)
require(not differences, str(differences))
u.log('FARM READBACK OK')
