"""Build the sequence 448 tableware in Blender. All section measurements are mm."""

from pathlib import Path
from math import cos, sin, tau, hypot
from types import SimpleNamespace
import json
import sys

import bpy
import bmesh

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT.parent / 'Stonebrook440'), str(ROOT.parents[3] / 'tools/blender')]
from dinkasset import common, export_ue, validate
from lib440 import new_collection
from mat440 import image_material
import kiln


# Radius, height, and row on the unrolled surface. Trace from the recessed
# underside, over the rim, into the hollow and back to the axis. The lip
# always crosses row 467. The inner wall darkens toward the well.
def vessel(base, shoulder, throat, body, rim, height, thickness=10):
    b, r, h, t = base, rim, height, thickness
    return [
        (0, 5, 12),
        (b - 10, 5, 32),
        (b - 7, 0, 38),
        (b, 0, 43),
        (b + 3, 6, 53),
        (b, 13, 64),
        *body,
        (shoulder, h - 48, 383),
        (throat, h - 24, 414),
        (throat, h - 17, 430),
        (r - 2, h - 14, 442),
        (r, h - 9, 452),
        (r - 1, h - 3, 460),
        (r - 6, h, 467),
        (throat - t + 3, h - 1, 474),
        (throat - t, h - 6, 483),
        (throat - t, h - 23, 494),
        (shoulder - t, h - 50, 512),
        *((x - t, z, 526 + (381 - v) * 0.49) for x, z, v in reversed(body) if z > 35),
        (b - 6, 27, 715),
        (b - 23, 19, 732),
        (0, 19, 766),
    ]


def crock():
    return vessel(
        148,
        188,
        184,
        [
            (162, 23, 76),
            (185, 64, 110),
            (210, 137, 174),
            (222, 205, 235),
            (221, 246, 266),
            (214, 292, 311),
            (199, 325, 358),
        ],
        203,
        390,
        14,
    )


def bottle():
    return vessel(
        79,
        47,
        46,
        [(88, 30, 89), (97, 72, 119), (99, 218, 211), (95, 276, 275), (83, 315, 316), (58, 346, 351)],
        54,
        425,
        9,
    )


def urn():
    return vessel(
        78,
        57,
        73,
        [
            (87, 28, 84),
            (123, 96, 145),
            (143, 172, 218),
            (141, 219, 253),
            (121, 263, 302),
            (78, 306, 352),
            (56, 336, 368),
        ],
        86,
        424,
    )


def flask():
    return vessel(
        99,
        54,
        53,
        [
            (122, 26, 88),
            (156, 66, 139),
            (171, 114, 183),
            (165, 165, 224),
            (147, 198, 248),
            (106, 224, 300),
            (62, 249, 339),
            (55, 270, 362),
        ],
        65,
        342,
    )


def bowl(shallow=False):
    b = 85
    return (
        [
            (0, 6, 12),
            (b - 10, 6, 41),
            (b - 7, 0, 47),
            (b, 0, 54),
            (b + 3, 9, 64),
            (b, 16, 77),
            (113, 26, 125),
            (144, 47, 210),
            (168, 76, 264),
            (189, 112, 315),
            (197, 132, 386),
            (203, 136, 428),
            (204, 143, 447),
            (201, 149, 460),
            (195, 151, 467),
            (189, 148, 476),
            (187, 141, 486),
            (181, 122, 511),
            (164, 91, 535),
            (135, 60, 566),
            (112, 44, 598),
            (87, 35, 638),
            (65, 33, 664),
            (0, 33, 766),
        ]
        if not shallow
        else [
            (0, 6, 12),
            (86, 6, 41),
            (91, 0, 47),
            (100, 0, 53),
            (102, 9, 64),
            (108, 14, 80),
            (151, 19, 136),
            (178, 32, 202),
            (204, 56, 315),
            (213, 61, 400),
            (217, 68, 439),
            (215, 74, 458),
            (209, 77, 467),
            (201, 74, 481),
            (187, 61, 507),
            (163, 45, 544),
            (138, 36, 598),
            (102, 32, 642),
            (0, 32, 766),
        ]
    )


def footed():
    return [
        (0, 6, 12),
        (68, 6, 35),
        (74, 0, 41),
        (82, 0, 48),
        (83, 10, 59),
        (76, 14, 67),
        (47, 26, 98),
        (37, 49, 117),
        (40, 66, 137),
        (68, 77, 183),
        (99, 104, 224),
        (113, 136, 263),
        (120, 188, 310),
        (116, 242, 375),
        (121, 253, 435),
        (119, 260, 452),
        (113, 263, 467),
        (106, 260, 478),
        (103, 246, 498),
        (108, 190, 544),
        (100, 147, 580),
        (86, 117, 623),
        (58, 94, 668),
        (0, 88, 766),
    ]


def goblet():
    return [
        (0, 6, 12),
        (61, 6, 35),
        (65, 0, 43),
        (75, 0, 48),
        (76, 6, 54),
        (71, 11, 62),
        (43, 17, 94),
        (22, 28, 134),
        (14, 42, 159),
        (11, 92, 198),
        (15, 113, 222),
        (22, 122, 233),
        (20, 132, 242),
        (14, 139, 254),
        (12, 162, 271),
        (19, 181, 289),
        (48, 204, 311),
        (68, 235, 349),
        (74, 264, 372),
        (77, 305, 416),
        (81, 319, 449),
        (80, 324, 460),
        (76, 325, 467),
        (72, 321, 478),
        (69, 298, 502),
        (65, 254, 554),
        (48, 220, 614),
        (25, 202, 672),
        (0, 198, 766),
    ]


# Frames sharing a silhouette are distinguished by their firing colour.
DESIGNS = [
    ('Bowl', 'Cream', bowl),
    ('Dish', 'Cream', lambda: bowl(True)),
    ('Flask', 'Celadon', flask),
    ('Cup', 'Slate', footed),
    ('Urn', 'Honey', urn),
    ('Crock', 'Sage', crock),
    ('Goblet', 'Pewter', goblet),
    ('Crock', 'Slate', crock),
    ('Crock', 'Honey', crock),
    ('Bottle', 'Honey', bottle),
    ('Bottle', 'Sage', bottle),
    ('Crock', 'Oxblood', crock),
    ('Bottle', 'Plum', bottle),
    ('Cup', 'Cobalt', footed),
    ('Flask', 'Honey', flask),
    ('Crock', 'Cobalt', crock),
    ('Goblet', 'Brass', goblet),
    ('Urn', 'Celadon', urn),
]


def model(coll, profile, mat, metal, level):
    bm = bmesh.new()
    uv = bm.loops.layers.uv.new('UVMap')
    # 32 sectors keep the elliptical lip round. Shorten the inner wall
    # profile first to keep even the broad crocks below 1500 triangles.
    count = (32, 22, 14)[level]
    # Collapse the least significant profile points first, with a bias
    # toward keeping the foot, the rolled return and the inner floor.
    profile = list(profile)

    def error(i):
        x, y, _ = profile[i - 1]
        r, z, v = profile[i]
        a, b, _ = profile[i + 1]
        if v == 467 or (z == 0 and profile[i - 1][1] == 0):
            return 1.0e6
        weight = 0.55 if v > 530 else (1.45 if 417 <= v <= 490 else 1.0)
        return weight * abs((r - x) * (b - y) - (z - y) * (a - x)) / hypot(a - x, b - y)

    for _ in range(len(profile) - (25, 19, 13)[level]):
        profile.pop(min(range(1, len(profile) - 1), key=error))

    def ring(r, z):
        if not r:
            return [bm.verts.new((0, 0, z / 1000))] * count
        result = []
        for i in range(count):
            angle = tau * i / count
            # Subtle ovality and a hand-drawn lip. The supporting ring is planar.
            radius = r * (1 + 0.004 * cos(2 * angle + 0.003 * z) + 0.0017 * sin(5 * angle))
            rise = min(1, z / 50) * (0.48 * sin(3 * angle) + 0.32 * cos(2 * angle))
            result.append(
                bm.verts.new((radius * cos(angle) / 1000, radius * sin(angle) / 1000, (z + rise) / 1000))
            )
        return result

    rings = [ring(r, z) for r, z, _ in profile]

    def row(v):
        return (0.814 + 0.175 * v / 780) if metal else v / 1000

    for j, (lower, upper) in enumerate(zip(rings, rings[1:])):
        a, b = [row(st[2]) for st in profile[j : j + 2]]
        for i in range(count):
            k = (i + 1) % count
            u, v = [0.004 + 0.992 * t / count for t in (i, i + 1)]
            if j == 0:
                vs = [lower[i], upper[k], upper[i]]
                coords = [((u + v) / 2, a), (v, b), (u, b)]
            elif j == len(rings) - 2:
                vs = [lower[i], lower[k], upper[k]]
                coords = [(u, a), (v, a), ((u + v) / 2, b)]
            else:
                vs = [lower[i], lower[k], upper[k], upper[i]]
                coords = [(u, a), (v, a), (v, b), (u, b)]
            face = bm.faces.new(vs)
            face.smooth = True
            for loop, coord in zip(face.loops, coords):
                loop[uv].uv = coord
    for edge in bm.edges:
        if not edge.is_manifold:
            raise ValueError('Open edge in ' + coll.name)
        if edge.calc_face_angle() > 1.04:
            edge.smooth = False
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    name = f'{coll.name}_LOD{level}'
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.materials.append(mat)
    mesh.update()
    obj = bpy.data.objects.new(name, mesh)
    coll.objects.link(obj)
    return obj


def write(file, data):
    (ROOT / file).write_text(json.dumps(data, indent=2) + '\n')


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'
    bpy.context.preferences.filepaths.save_version = 0
    kiln.generate(ROOT)
    blend = 'Pottery.blend'
    spec = dict(source=blend, materials={}, assets={})
    mats = {}
    for tint, colour in kiln.TINTS.items():
        name = kiln.name(tint)
        data = dict(textures=kiln.MAPS, base_tint=colour, normal_strength=0.85)
        if mats:
            data['library_textures'] = '/Game/Dink/Textures/Pottery'
        spec['materials'][name] = data
        mat = image_material(name, {k: ROOT / v for k, v in kiln.MAPS.items()}, normal_strength=0.85)
        tree = mat.node_tree
        mix = tree.nodes.new('ShaderNodeVectorMath')
        mix.operation = 'MULTIPLY'
        mix.inputs[1].default_value = colour
        tree.links.new(tree.nodes['TEX_BC'].outputs['Color'], mix.inputs[0])
        tree.links.new(mix.outputs[0], tree.nodes['Principled BSDF'].inputs['Base Color'])
        mats[tint] = mat
    for image in bpy.data.images:
        if image.filepath:
            image.name = Path(image.filepath).stem
    (ROOT / 'Export').mkdir(exist_ok=True)
    for frame, (kind, tint, shape) in enumerate(DESIGNS, 1):
        name = f'SM_{kind}_{tint}_01'
        coll = new_collection(name, 'prop_small', 'Pottery', f'448 items/cup/cup- {frame}')
        coll['dink_tex_px'] = kiln.SIZE
        coll['dink_nanite'] = 'no'
        models = [model(coll, shape(), mats[tint], kind == 'Goblet', level) for level in range(3)]
        lods = [f'Export/{o.name}.fbx' for o in models]
        bpy.context.view_layer.update()
        spec['assets'][name] = {
            'class': 'prop_small',
            'families': ['448 items/cup/cup-'],
            'frame': frame,
            'content_path': '/Game/Dink/Kits/Pottery/' + name,
            'materials': [kiln.name(tint)],
            'lod_screen_sizes': [1.0, 0.096, 0.038],
            'tex_px': kiln.SIZE,
            'expected_lods': 3,
            'nanite': False,
            'textures': kiln.MAPS,
            'dimensions_m': [round(x, 7) for x in models[0].dimensions],
            'collision_mode': 'complex',
            'triangles_per_lod': {o.name: common.tri_count(o) for o in models},
            'fbx': lods[0],
            'lod_fbx': lods,
        }
    result = validate.validate_scene()
    result['file'] = blend
    write('validation.json', result)
    print(result['summary'])
    if not result['passed']:
        raise ValueError(result['summary'])
    for asset in common.find_assets():
        row = spec['assets'][asset.name]
        for level, obj in enumerate(asset.renders):
            assert obj.name == f'{asset.name}_LOD{level}'
            proxy = SimpleNamespace(renders=[obj], collision=[], armatures=[], sockets=[])
            export_ue.export_fbx(proxy, str(ROOT / row['lod_fbx'][level]), 'all', None)
            if level:
                obj.hide_set(True)
                obj.hide_render = True
    for image in bpy.data.images:
        if image.filepath:
            image.filepath = '//Textures/' + Path(image.filepath).name
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT / blend), compress=True, relative_remap=False)
    write('art_manifest.json', spec)


if __name__ == '__main__':
    build()
