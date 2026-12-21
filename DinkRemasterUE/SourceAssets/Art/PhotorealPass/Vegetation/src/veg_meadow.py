"""Meadow grass carpet patches for the engine grass layer (instanced with random yaw / scale): SM_Veg_GrassPatch_Tall_01..03, _Short_01..02, _Dry_01.
Material MI_Veg_MeadowGrass (atlas T_Veg_MeadowGrass, see meadow_layout.py). Nested clumps keep their roots and blade groups across detail levels. Normals point up for even lighting. Wind: G phase, B 0 at the root to 1 at the tip."""

import math

import numpy as np
from bl_tree import MeshB, game_mat, nrm
from meadow_layout import uv as TUV

UP = np.array([0, 0, 1.0])


def mg_mat():
    return game_mat('MI_Veg_MeadowGrass', 'T_Veg_MeadowGrass', alpha=True, translucency=0.3)


def gcard(mb, o, yaw, lean, arch, width, height, tile, segs, phase, flip, tilt=0.0, flutter=1.0):
    """upright card: root line through o, growing up, leaning `lean` rad toward its normal and arching a further `arch` rad to the tip."""
    w = np.array([math.cos(yaw), math.sin(yaw), 0])
    nf = np.array([-math.sin(yaw), math.cos(yaw), 0])
    u0, v0, u1, v1 = TUV(tile)
    if flip:
        u0, u1 = u1, u0
    V = []
    Nn = []
    UVs = []
    W = []
    F = []
    p = np.array(o, float)
    wv = nrm(w + UP * tilt)
    for a in range(segs + 1):
        t = a / segs
        ang = lean + arch * t**1.5
        d = UP * math.cos(ang) + nf * math.sin(ang)
        if a > 0:
            p = p + d * height / segs
        for b in (0, 1):
            V.append(p + wv * (b - 0.5) * width)
            UVs.append((u0 + (u1 - u0) * b, v0 + (v1 - v0) * t))
            Nn.append(nrm(UP * 1.0 + nf * 0.22 * math.copysign(1, lean + arch + 1e-6) + w * (b - 0.5) * 0.35))
            W.append((0, phase, flutter * t**1.3, 0))
    for a in range(segs):
        F.append((a * 2, a * 2 + 1, a * 2 + 3, a * 2 + 2))
    mb.poly(V, Nn, UVs, 0, W, F)


def flat(mb, o, yaw, width, length, tile, phase, z=0.012):
    """thatch card lying on the ground, slightly domed"""
    w = np.array([math.cos(yaw), math.sin(yaw), 0])
    d = np.array([-math.sin(yaw), math.cos(yaw), 0])
    u0, v0, u1, v1 = TUV(tile)
    o = np.array(o, float)
    V = [
        o - w * width / 2 - d * length / 2,
        o + w * width / 2 - d * length / 2,
        o + w * width / 2 + d * length / 2,
        o - w * width / 2 + d * length / 2,
    ]
    V = [p + UP * z * (0.6 + 0.8 * ((i * 7) % 3) / 2) for i, p in enumerate(V)]
    mb.poly(V, [UP] * 4, [(u0, v0), (u1, v0), (u1, v1), (u0, v1)], 0, [(0, phase, 0, 0)] * 4, [(0, 1, 2, 3)])


PATCH = {
    'SM_Veg_GrassPatch_Tall_01': {
        'seed': 101,
        'keep': (1, 6, 7, 8, 0, 2, 10, 12),
        'size': 0.64,
        'tiles': ('T0', 'T1', 'T2', 'T3', 'T5', 'T0', 'T1'),
        'wisp': 'T4',
        'h': (0.82, 1.05),
        'lean': 0.2,
        'arch': 0.45,
    },
    'SM_Veg_GrassPatch_Tall_02': {
        'seed': 102,
        'keep': (0, 1, 5, 12, 6, 7, 8, 13),
        'size': 0.62,
        'tiles': ('T1', 'T3', 'T5', 'T0', 'T5', 'T2'),
        'wisp': 'T4',
        'h': (0.72, 1.0),
        'lean': 0.24,
        'arch': 0.55,
    },
    'SM_Veg_GrassPatch_Tall_03': {
        'seed': 103,
        'keep': (6, 7, 11, 13, 8, 9, 10, 14),
        'size': 0.60,
        'tiles': ('T0', 'T2', 'T3', 'T1', 'T5'),
        'wisp': 'T4',
        'h': (0.85, 1.08),
        'lean': 0.18,
        'arch': 0.4,
    },
    'SM_Veg_GrassPatch_Dry_01': {
        'seed': 104,
        'keep': (1, 3, 7, 8, 0, 6, 13, 15),
        'size': 0.62,
        'tiles': ('D0', 'D1', 'D0', 'D1', 'T5'),
        'wisp': 'D0',
        'h': (0.70, 1.0),
        'lean': 0.26,
        'arch': 0.6,
    },
    'SM_Veg_GrassPatch_Short_01': {
        'seed': 105,
        'keep': (6, 10, 11, 12, 2, 3, 4, 15),
        'size': 0.68,
        'tiles': ('S0', 'S1', 'S2', 'S3'),
        'wisp': None,
        'h': (0.75, 1.1),
        'lean': 0.5,
        'arch': 0.5,
        'short': True,
    },
    'SM_Veg_GrassPatch_Short_02': {
        'seed': 106,
        'keep': (6, 7, 11, 15, 2, 8, 9, 14),
        'size': 0.66,
        'tiles': ('S1', 'S3', 'S2', 'S0', 'SD0'),
        'wisp': None,
        'h': (0.6, 1.0),
        'lean': 0.55,
        'arch': 0.5,
        'short': True,
    },
}


def geometry(name, lod):
    """Keep the same tuft positions, phases, and atlas tiles as the camera retreats."""
    patch = PATCH[name]
    rng = np.random.default_rng(patch['seed'])
    mb = MeshB()
    short = patch.get('short', False)
    height = 0.20 if short else 0.60
    rotation = rng.uniform(0, math.tau)
    # The first four indices in each keep list carry the distant silhouette.
    # Eight preserve the midrange outline. Consume the same draws for all 16.
    keep = (range(16), patch['keep'], patch['keep'][:4])[lod]
    for i in range(16):
        angle = rotation + i * 2.399963 + rng.uniform(-0.26, 0.26)
        radius = patch['size'] * rng.uniform(0.24, 0.50)
        if i in (4, 9, 14):
            radius *= 0.32
        origin = np.array([math.cos(angle) * radius, math.sin(angle) * radius, -0.012])
        yaw = rotation + i * 1.12 + rng.uniform(-0.36, 0.36)
        tile = rng.choice(patch['tiles'])
        size = height * rng.uniform(*patch['h'])
        if i == 8 and patch['wisp']:
            tile = patch['wisp']
            size = height * 1.10
        width = (0.293, 0.348, 0.415)[lod] * rng.uniform(0.86, 1.12)
        lean = np.clip(rng.normal(0, patch['lean']), -0.40, 0.40)
        arch = math.copysign(rng.uniform(0.045, patch['arch'] * 0.78), lean)
        segments = 2 if lod == 0 and not short else 1
        # Keep the same tip projection after replacing the curve by its chord.
        if segments == 1 and not short:
            lean += arch * (0.5**1.5 - 1) * 0.5
        phase, flip, tilt = rng.random(), rng.random() < 0.5, rng.normal(0, 0.065)
        if i in keep:
            gcard(mb, origin, yaw, lean, arch, width, size, tile, segments, phase, flip, tilt)
    if not lod:
        for _ in range(2):
            x, y = rng.uniform(-0.16, 0.16, 2)
            flat(
                mb, (x, y, 0), rng.uniform(0, math.tau), 0.28, 0.15, rng.choice(('TH0', 'TH1')), rng.random()
            )
    return mb


def build(name, lod):
    mb = geometry(name, lod)
    # One shared base pivot. Centering each level separately shifts the roots.
    close = np.asarray(geometry(name, 0).v if lod else mb.v)
    vertices = np.asarray(mb.v)
    vertices[:, :2] -= (close.min(0)[:2] + close.max(0)[:2]) * 0.5
    vertices[:, 2] = np.maximum(vertices[:, 2], 0.0)
    mb.v = list(vertices)
    return mb.build(f'{name}_LOD{lod}', [mg_mat()])


MEADOW = list(PATCH)
