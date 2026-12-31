"""Understory pieces: thorn brambles (hazard dressing), fern clumps, hanging vines. Materials: MI_Veg_DarkBark, MI_Veg_Understory."""
import numpy as np, math
import bramble
from bl_tree import *
import vines
UP = np.array([0, 0, 1.0])
def und(): return game_mat('MI_Veg_Understory', 'T_Veg_Understory', alpha=True, translucency=0.25)
def dark(): return game_mat('MI_Veg_DarkBark', 'T_Veg_DarkBark')

def _cane(mb, rng, start, yaw, L, h, r0, lod, loop=False, dense=False, depth=1.0):
    """one arching bramble cane with thorns; generated at full resolution so every LOD is the same cane"""
    n = max(8, int(L / 0.09)); d = np.array([math.cos(yaw), math.sin(yaw), 0]); side = np.array([-d[1], d[0], 0])
    ph = rng.uniform(0, 6.28, 3); wig = rng.uniform(0.08, 0.22) * L; pts = []
    for i in range(n + 1):
        t = i / n
        z = h * math.sin(math.pi * min(1.0, t * (1.0 if not loop else 0.85))) ** 0.8 + 0.015
        p = np.array(start) + d * L * t + side * wig * math.sin(t * rng.uniform(4.9, 5.1) + ph[0]) + UP * z
        if loop: a = t * 2 * math.pi; p = np.array(start) + d * (L * 0.35 * math.sin(a)) + side * wig * math.sin(2 * a + ph[1]) + UP * (h * 0.5 * (1 - math.cos(a)) + 0.02)
        pts.append(p + rng.normal(0, 0.012, 3))
    pts = np.array(pts); pts[1:-1] = 0.25 * pts[:-2] + 0.5 * pts[1:-1] + 0.25 * pts[2:]; pts[:, 2] = np.maximum(pts[:, 2], 0.012)
    rad = np.linspace(r0, r0 * 0.45, n + 1)
    pts[:, 1] *= depth                              # the cane's path, not the cane, is drawn in toward the hedge line: round canes in a bush twice as wide as deep
    if depth < 1.0:
        phase = rng.random()
        # Advance by the original paired thorn draws. Preserve the exact
        # arching paths and their order at all three detail levels.
        rng.random(6*len(range(1,n,3)))
        bramble.cane(mb,pts,r0,lod,loop,dense,phase)
        return
    # every 9 cm point and six sides at LOD0 (13 Nov 2026: at every other point and four sides the canes were bent sticks of square section)
    sel = np.unique(np.round(np.linspace(0, n, max(3, int(n / (1, 2, 5)[lod]) + 1))).astype(int))
    mb.tube(pts[sel], rad[sel], (6, 4, 3)[lod], 'limb', 1, 0.3, wind=(0, rng.random(), 0, 0), cap=True)
    for i in range(1, n, 3):          # thorns: stout, hooked back along the cane
        for q in range(2):
            a = rng.uniform(0, 6.28); dd = nrm(pts[i + 1] - pts[i - 1]); u = nrm(np.cross(dd, UP) + 1e-6); w = np.cross(dd, u)
            o = math.cos(a) * u + math.sin(a) * w; ln = rng.uniform(0.035, 0.07); p = pts[i] + dd * rng.uniform(-0.05, 0.05)
            (mb if lod==0 else MeshB()).tube(np.array([p + o * rad[i] * 0.6, p + o * (rad[i] + ln * 0.6) - dd * ln * 0.15, p + o * (rad[i] + ln) - dd * ln * 0.5]),
                                         [rad[i] * 0.6, rad[i] * 0.28, 0.001], 3, 'limb', 1, 0.2, cap=False)

# depth: the bushes are hedges, half as deep (Y) as wide: the sprite is a wall of coils on a 7 x 2 m hardbox (13 Nov 2026: were round, 16 and 8 canes)
# 01 is the dense tangle of sprite frames 7 and 8 (a dark mass of coils as high as it is deep), 02 the open coil of frames 9 and 10.
# 13 Nov 2026, second pass: 01 had 20 canes up to 1.15 m; bound to the sprite it was a few thin hoops where the 1997 picture is a thicket.
THORN = {'SM_Veg_ThornBush_01': dict(seed=5, canes=46, R=1.05, L=(1.3, 2.6), h=(0.5, 1.6), r=(0.024, 0.042), loops=22, depth=0.5),
         'SM_Veg_ThornBush_02': dict(seed=9, canes=14, R=0.8, L=(1.2, 2.2), h=(0.4, 1.05), r=(0.022, 0.036), loops=9, depth=0.5),
         'SM_Veg_ThornBranch_01': dict(seed=14, canes=2, R=0.1, L=(0.5, 0.75), h=(0.05, 0.14), r=(0.012, 0.016), loops=0)}
def _thorn_mesh(name, lod):
    P = THORN[name]; rng = np.random.default_rng(P['seed']); mb = MeshB()
    for k in range(P['canes']):
        a = rng.uniform(0, 6.28); rr = P['R'] * math.sqrt(rng.random()); st = np.array([math.cos(a) * rr, math.sin(a) * rr, 0])
        yaw = a + math.pi + rng.normal(0, 0.9); L = rng.uniform(*P['L']); h = rng.uniform(*P['h']); r0 = rng.uniform(*P['r'])
        _cane(mb, rng, st, yaw, L, h, r0, lod, loop=k < P['loops'], dense=P["canes"]>14, depth=P.get('depth', 1.0))
    V = np.asarray(mb.v); V[:, 2] = np.maximum(V[:, 2], 0.0); mb.v = list(V)
    return mb

def build_thorn(name, lod):
    mb = _thorn_mesh(name,lod)
    if name in bramble.ENVELOPE:
        bramble.fit(mb,name)
    else:
        recenter(mb)
    return mb.build(f'{name}_LOD{lod}', [dark()])

def build_fern(name, lod):
    import ferns
    return ferns.build(name,lod,und())

def build_vines(name, lod): return vines.build(name, lod)

UNDER = {**{k: build_thorn for k in THORN}, 'SM_Veg_Fern_01': build_fern, 'SM_Veg_Fern_02': build_fern, **{k: build_vines for k in vines.NAMES}}
def build(name, lod): return UNDER[name](name, lod)
