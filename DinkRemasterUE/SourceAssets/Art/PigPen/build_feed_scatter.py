"""Build the three loose-wheat meshes in Blender, in metres, from the local farm atlas."""

import json
import math
import random
from pathlib import Path

import bpy
from mathutils import Vector

ART = Path(__file__).resolve().parent
NAME = 'SM_FeedScatter_Wheat_01'
MATERIAL = 'MI_PigPen_Wheat'
TEXTURES = {key: f'Textures/T_Farm_Wheat_{key}.png' for key in ('BC', 'N', 'ORM')}


def wheat_material():
    mat = bpy.data.materials.new(MATERIAL)
    mat.use_nodes = True
    graph = mat.node_tree
    bsdf = graph.nodes['Principled BSDF']
    bsdf.inputs['Specular IOR Level'].default_value = 0.24
    for i, (key, filename) in enumerate(TEXTURES.items()):
        node = graph.nodes.new('ShaderNodeTexImage')
        node.location = (-800, 280 - 340 * i)
        node.image = bpy.data.images.load(str(ART / filename))
        node.image.name = Path(filename).stem
        node.image.filepath = '//' + filename
        if key != 'BC':
            node.image.colorspace_settings.name = 'Non-Color'
        color = node.outputs['Color']
        if key == 'BC':
            graph.links.new(color, bsdf.inputs['Base Color'])
        elif key == 'N':
            bump = graph.nodes.new('ShaderNodeNormalMap')
            bump.location = (-360, -70)
            bump.inputs['Strength'].default_value = 0.82
            graph.links.new(color, bump.inputs['Color'])
            graph.links.new(bump.outputs['Normal'], bsdf.inputs['Normal'])
        else:
            split = graph.nodes.new('ShaderNodeSeparateColor')
            split.location = (-360, -340)
            graph.links.new(color, split.inputs['Color'])
            graph.links.new(split.outputs['Green'], bsdf.inputs['Roughness'])
    return mat


def kernels():
    rng = random.Random(407431)
    anchors = [(-0.121, 0, 0), (0.121, 0, math.pi), (0, -0.086, math.pi / 2), (0, 0.086, -math.pi / 2)]
    pieces = []
    for k in range(80):
        length = 0.008 if k < 4 else rng.uniform(0.007, 0.009)
        width = rng.uniform(0.0027, 0.0036)
        height = rng.uniform(0.0024, 0.0031)
        if k < 4:
            x, y, angle = anchors[k]
        else:
            # Pack denser groups near the middle. Bounding circles leave a gap
            # between hulls even when two grains point toward one another.
            for attempt in range(100):
                a = rng.random() * math.tau
                r = rng.random() ** 0.68 * 0.91
                x = 0.125 * r * math.cos(a)
                y = 0.09 * r * math.sin(a)
                if all(math.hypot(x - q[0], y - q[1]) > (length + q[3]) * 0.5 + 0.00015 for q in pieces):
                    break
            else:
                raise ValueError('Could not place the spill without intersections')
            angle = rng.uniform(0, math.tau)
        pieces.append((x, y, angle, length, width, height, rng.uniform(-0.15, 0.15)))
    return pieces


def outline(tilt):
    # Asymmetric hull. The germ end is rounder and fuller than the brush.
    # Use an eight-point outline to keep the seed silhouette at normal play scale.
    for j in range(8):
        angle = j * math.pi / 4
        u = math.cos(angle)
        v = math.sin(angle) * (1 - 0.18 * u)
        h = 0.46 + v * tilt + 0.085 * u
        yield (u, v, h, u * 0.48, v, 0.08 + v * tilt + 0.17 * u)
    yield (-0.1, 0, 1, 0, 0, 1)
    yield (-0.07, 0, 0, 0, 0, -1)


def make_mesh(collection, material, pieces, lod, stride):
    vertices, faces, normals, uvs = [], [], [], []
    for k, (x, y, yaw, length, width, height, tilt) in enumerate(pieces):
        if k >= 4 and k % stride:
            continue
        c, s = math.cos(yaw), math.sin(yaw)
        base = len(vertices)
        coords = []

        for u, v, h, nx, ny, nz in outline(tilt):
            a, b = length * 0.5 * u, width * 0.5 * v
            vertices.append((x + a * c - b * s, y + a * s + b * c, height * h))
            normals.append(Vector((nx * c - ny * s, nx * s + ny * c, nz)).normalized())
            coords.append((u, v))

        for j in range(8):
            nxt = (j + 1) % 8
            for side, face in enumerate(((j, nxt, 8), (nxt, j, 9))):
                faces.append(tuple(base + i for i in face))
                for i in face:
                    u, v = coords[i]
                    uvs.append(
                        ((k % 10 + 0.5 + 0.425 * u) / 10, 1 - (2 * (k // 10) + side + 0.5 - 0.345 * v) / 16)
                    )
    mesh = bpy.data.meshes.new(f'{NAME}_LOD{lod}')
    mesh.from_pydata(vertices, [], faces)
    mesh.materials.append(material)
    mesh.update()
    if mesh.validate() or len(faces) != (1280, 672, 208)[lod]:
        raise ValueError('Invalid kernel geometry')
    uv = mesh.uv_layers.new(name='UVMap')
    for loop, coords in zip(uv.data, uvs, strict=True):
        loop.uv = coords
    for face in mesh.polygons:
        face.use_smooth = True
    mesh.normals_split_custom_set_from_vertices(normals)
    obj = bpy.data.objects.new(mesh.name, mesh)
    collection.objects.link(obj)
    obj.hide_render = lod != 0
    return obj


def preview(scene):
    scene.render.engine = 'CYCLES'
    scene.cycles.samples = 24
    scene.cycles.device = 'CPU'
    scene.render.resolution_x = 1000
    scene.render.resolution_y = 740
    scene.render.resolution_percentage = 100
    lights = bpy.data.collections.new('Preview')
    scene.collection.children.link(lights)
    light = bpy.data.lights.new('Softbox', 'AREA')
    light.energy = 6
    light.shape = 'DISK'
    light.size = 0.35
    softbox = bpy.data.objects.new('Softbox', light)
    lights.objects.link(softbox)
    softbox.location = (0.1, -0.15, 0.4)
    cam = bpy.data.cameras.new('Camera')
    eye = bpy.data.objects.new('Camera', cam)
    lights.objects.link(eye)
    eye.location = (0.11, -0.19, 0.36)
    eye.rotation_euler = (-eye.location).to_track_quat('-Z', 'Y').to_euler()
    cam.type = 'ORTHO'
    cam.ortho_scale = 0.284
    scene.camera = eye
    scene.render.filepath = '//preview_feed_scatter.png'


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    scene.unit_settings.scale_length = 1
    col = bpy.data.collections.new(NAME)
    scene.collection.children.link(col)
    col['dink_class'] = 'prop_small'
    col['dink_path'] = 'PigPen'
    col['dink_nanite'] = 'no'
    col['dink_source'] = 'Project-authored wheat and hull textures, seed 407431.'
    mat = wheat_material()
    pieces = kernels()
    meshes = [make_mesh(col, mat, pieces, lod, stride) for lod, stride in enumerate((1, 2, 8))]
    bpy.context.view_layer.update()
    for mesh in meshes:
        if abs(mesh.dimensions.x - 0.25) > 1e-6 or abs(mesh.dimensions.y - 0.18) > 1e-6:
            raise ValueError(mesh.dimensions)
    bpy.context.view_layer.objects.active = meshes[0]
    meshes[0].select_set(True)
    folder = 'Export/Game/Dink/Props/PigPen/'
    asset = dict(
        **{'class': 'prop_small'},
        dimensions_m=list(meshes[0].dimensions),
        materials=[MATERIAL],
        fbx=folder + NAME + '.fbx',
        blend_collection=NAME,
        pivot='base_center; groundZ0; centred25x18cm footprint',
        triangles=len(meshes[0].data.polygons),
        import_normals=True,
        expected_lods=3,
        collision=False,
        nanite=False,
    )
    surface = {'textures': TEXTURES, 'normal_flip_green': True, 'normal_strength': 0.82, 'specular': 0.24}
    spec = {
        'schema': 'dink-stonebrook-art/1',
        'units': 'metres; FBX UnitScaleFactor100 imports centimetres',
        'source': 'KIT_PigPen.blend',
        'seed': 407431,
        'assets': {NAME: asset},
        'materials': {MATERIAL: surface},
        'notes': [
            'Original loose feed informed by sprite 431/04.',
            '80 separate 7–9 mm kernels without backing or collision.',
            'Shared 512 px farm wheat atlas with a crease, brush and germ. Each retained grain keeps both UV islands.',
        ],
    }
    preview(scene)
    bpy.ops.wm.save_as_mainfile(filepath=str(ART / 'KIT_PigPen.blend'), relative_remap=False)
    (ART / 'art_manifest.json').write_text(json.dumps(spec, indent=2) + '\n')
    bpy.ops.render.render(write_still=True)


if __name__ == '__main__':
    main()
