"""Ground cover generators: grass tufts, broadleaf weeds, wildflower clumps, mushrooms. One shared atlas (T_Veg_GroundCover)."""
import numpy as np, math
import tufts
from bl_tree import *

def R(x0, y0, x1, y1, pad=2):
    return ((x0 + pad) / 1024, 1 - (y1 - pad) / 1024, (x1 - pad) / 1024, 1 - (y0 + pad) / 1024)
STRIP = [R(i * 64, 0, i * 64 + 64, 1024, 3) for i in range(4)]
SEED = R(256, 0, 512, 512); DOCK = R(512, 0, 768, 512); PLANT = R(768, 0, 1024, 512); NETTLE = R(256, 512, 512, 1024)
DAISY = R(512, 512, 768, 768); BUTTER = R(768, 512, 1024, 768)
CAPA = R(512, 768, 640, 1024); CAPB = R(640, 768, 768, 1024); STEM = R(768, 768, 896, 1024); GILL = R(896, 768, 1024, 1024)
UP = np.array([0, 0, 1.0])

def leaf(mb, base, yaw, elev0, curl, length, width, rect, segs=4, cols=2, fold=0.18, roll=0.0, phase=0.0, wave=0.0):
    out = np.array([math.cos(yaw), math.sin(yaw), 0]); side0 = np.array([-math.sin(yaw), math.cos(yaw), 0])
    u0, v0, u1, v1 = rect; p = np.array(base, float); V = []; Nn = []; UVs = []; W = []; F = []
    for j in range(segs + 1):
        t = j / segs; el = elev0 - curl * t ** 1.5
        d = out * math.cos(el) + UP * math.sin(el)
        if j > 0: p = p + d * length / segs
        nb = np.cross(side0, d); nb = nb if nb[2] > 0 else -nb
        side = side0 * math.cos(roll) + nb * math.sin(roll); nb2 = np.cross(d, side); nb2 = nb2 if nb2[2] > 0 else -nb2
        for c in range(cols + 1):
            x = c / cols - 0.5
            wv = wave * width * math.sin(t * 11 + c * 2.0) * abs(x) * 2
            V.append(p + side * x * width + nb2 * (fold * abs(x) * width + wv)); UVs.append((u0 + (u1 - u0) * (c / cols), v0 + (v1 - v0) * t))
            Nn.append(nrm(nb2 * 0.7 + UP * 0.5 + side * x * 0.6)); W.append((0, phase, t * (0.4 + abs(x)), 0))
    C = cols + 1
    for j in range(segs):
        for c in range(cols):
            a = j * C + c; F.append((a, a + 1, a + C + 1, a + C))
    mb.poly(V, Nn, UVs, 0, W, F)

def revolve(mb, c, axis, prof, rect, sides, wob=0.0, wph=0.0, squash=1.0):
    """prof: list of (radius, height along axis, v 0..1). u = angle."""
    axis = nrm(axis); a = np.array([1.0, 0, 0]) if abs(axis[0]) < 0.9 else np.array([0, 1.0, 0]); u = nrm(np.cross(axis, a)); w = np.cross(axis, u)
    u0, v0, u1, v1 = rect; V = []; Nn = []; UVs = []; F = []; S = sides + 1
    for i, (r, z, v) in enumerate(prof):
        j0 = max(i - 1, 0); j1 = min(i + 1, len(prof) - 1); dr = prof[j1][0] - prof[j0][0]; dz = prof[j1][1] - prof[j0][1]
        for k in range(S):
            ang = 2 * math.pi * k / sides; o = math.cos(ang) * u * squash + math.sin(ang) * w
            rr = r * (1 + wob * math.sin(3 * ang + wph) + 0.5 * wob * math.sin(5 * ang + 2 * wph))
            V.append(np.array(c) + o * rr + axis * z); Nn.append(nrm(o * dz - axis * dr + 1e-9 * o)); UVs.append((u0 + (u1 - u0) * k / sides, v1 - (v1 - v0) * v))
    for i in range(len(prof) - 1):
        for k in range(sides):
            a_ = i * S + k; F.append((a_, a_ + 1, a_ + S + 1, a_ + S))
    mb.poly(V, Nn, UVs, 0, (0, 0, 0, 0), F)

# ------------------------------------------------------------------ assets
GRASS = tuple(tufts.SIZE)


def build_grass(name, lod):
    return tufts.build(name,lod,gc_mat(),STRIP)


def _fix_ground(mb):
    V = np.asarray(mb.v); V[:, 2] = np.maximum(V[:, 2], 0.0); mb.v = list(V); recenter(mb)

def gc_mat(): return game_mat('MI_Veg_GroundCover', 'T_Veg_GroundCover', alpha=True, translucency=0.3)

def build_weed(name, lod):
    import herbs
    return herbs.build(name,lod,gc_mat(),PLANT,DOCK,NETTLE,STRIP)

def build_flowers(name, lod):
    import flowers
    return flowers.build(name, lod, [gc_mat()], PLANT, DOCK, STRIP, DAISY, BUTTER)

def build_mushroom(name, lod):
    agaric = name.endswith('02'); rng = np.random.default_rng(44 if agaric else 43); mb = MeshB()
    sides0 = (12, 8, 5)[lod]; spec = [(0, 0, 1.0), (0.085, 0.04, 0.72), (-0.05, 0.075, 0.5), (0.03, -0.075, 0.42), (-0.085, -0.03, 0.3)] if not agaric else [(0, 0, 1.0), (0.1, -0.05, 0.62), (-0.07, 0.06, 0.45), (0.03, 0.1, 0.28)]
    for (x, y, s) in spec:
        H = (0.145 if agaric else 0.13) * s * rng.uniform(0.9, 1.1); cr = (0.062 if agaric else 0.06) * s * rng.uniform(0.9, 1.1); sr = cr * (0.2 if agaric else 0.3)
        tilt = nrm(np.array([rng.normal(0, 0.13), rng.normal(0, 0.13), 1])); base = np.array([x, y, 0.0]); sides = sides0 if s > 0.6 else max(5, sides0 - 4)
        if lod == 2 and s < 0.45: continue
        young = s < 0.55
        # stem (bulbous base)
        prof = [(sr * 1.7, 0.0, 1.0), (sr * 1.5, H * 0.08, 0.85), (sr * 1.05, H * 0.25, 0.6), (sr * 0.9, H * 0.6, 0.3), (sr * 0.85, H * 0.86, 0.0)]
        if lod == 2: prof = [prof[0], prof[2], prof[4]]
        revolve(mb, base, tilt, prof, STEM, max(5, sides // 2))
        if agaric and lod < 2 and not young:   # ring (skirt)
            revolve(mb, base, tilt, [(sr * 0.95, H * 0.72, 0.0), (sr * 1.9, H * 0.63, 0.2)], STEM, max(5, sides // 2), 0.08)
        # cap: convex top, rim, gilled underside
        ch = cr * (0.95 if young else (0.55 if agaric else 0.7)); top = H + ch * 0.55
        capprof = [(0.004, top, 0.0)]
        for t in ((0.25, 0.5, 0.75, 0.93, 1.0) if lod == 0 else (0.5, 0.9, 1.0)):
            rr = cr * (math.sin(t * math.pi / 2) ** (0.8 if not young else 0.55)) * (0.7 if young else 1); zz = top - ch * (1 - math.cos(t * math.pi / 2) ** 0.9)
            capprof.append((rr, zz, t * 0.97))
        revolve(mb, base, tilt, capprof, CAPB if agaric else CAPA, sides, 0.05, rng.uniform(0, 6))
        rimr, rimz, _ = capprof[-1]
        revolve(mb, base, tilt, [(rimr, rimz, 0.0), (rimr * 0.93, rimz - ch * 0.06, 0.1), (sr * 0.9, H * 0.84, 1.0)], GILL, sides, 0.05)
    recenter(mb)
    return mb.build(f'{name}_LOD{lod}', [gc_mat()])

from veg_broadleaf import GRASS_T
PATCH = {'SM_Veg_GrassPatch_Dense_01': dict(seed=71, n=30, tiles=(0, 2), h=(0.5, 0.75), size=0.9),
         'SM_Veg_GrassPatch_Dense_02': dict(seed=72, n=28, tiles=(1, 3, 0), h=(0.45, 0.7), size=0.9),
         'SM_Veg_GrassPatch_Dense_03': dict(seed=73, n=24, tiles=(0, 1, 2, 3), h=(0.38, 0.58), size=0.8)}
def build_patch(name, lod):
    """dense meadow patch for instancing: grass-clump cards (understory atlas) standing in a jittered grid, bent back, normals up"""
    P = PATCH[name]; rng = np.random.default_rng(P['seed']); mb = MeshB(); keep = (1.0, 0.45, 0.17)[lod]; sc = (1.0, 1.35, 1.9)[lod]; g = int(math.ceil(math.sqrt(P['n'])))
    for k in range(P['n']):
        key = rng.random(); gx, gy = k % g, k // g
        x = ((gx + rng.uniform(0.15, 0.85)) / g - 0.5) * P['size']; y = ((gy + rng.uniform(0.15, 0.85)) / g - 0.5) * P['size']
        yaw = rng.uniform(0, 6.28); w = np.array([math.cos(yaw), math.sin(yaw), 0]); back = np.cross(UP, w)
        t = GRASS_T[P['tiles'][rng.integers(len(P['tiles']))]]; hs = rng.uniform(*P['h']); wd = 0.5 * rng.uniform(0.75, 1.0)
        d = nrm(UP + back * rng.uniform(-0.25, 0.25)); o = np.array([x, y, -0.01])
        if key < keep:
            mb.card(o, d, w, 0.4 * hs * sc ** 0.5, wd * sc, (t[0], t[3], t[2], t[1]), 2 if lod == 0 else 1, 1, 0.0, 0, o - UP * 4.0, 0.85, (0, rng.random(), 0, 0), 0, rng.random() < 0.5,
                    lift=rng.uniform(-0.5, 0.5), uvaxis='v')
    V = np.asarray(mb.v); V[:, 2] = np.maximum(V[:, 2], 0.0); mb.v = list(V); recenter(mb)
    return mb.build(f'{name}_LOD{lod}', [game_mat('MI_Veg_Understory', 'T_Veg_Understory', alpha=True, translucency=0.25)])

def build_cabbage(name, lod):
    rng = np.random.default_rng(88); mb = MeshB(); segs = (4, 3, 2)[lod]; cols = (2, 2, 1)[lod]
    for i in range(15):
        a = i * 2.4 + rng.normal(0, 0.2); inner = i >= 6; L = rng.uniform(0.2, 0.27) if not inner else rng.uniform(0.13, 0.19) * (1 - 0.02 * i)
        el = rng.uniform(0.25, 0.6) if not inner else rng.uniform(0.95, 1.3); curl = rng.uniform(-0.2, 0.5) if not inner else rng.uniform(-1.3, -0.7)
        tg = mb if (lod == 0 or i % (lod + 1) == 0 or i < 6) else MeshB()
        leaf(tg, (math.cos(a) * 0.02, math.sin(a) * 0.02, 0.005), a, el, curl, L, L * 0.85, DOCK, segs, cols, 0.35, rng.normal(0, 0.15), rng.random(), 0.1)
    _fix_ground(mb)
    return mb.build(f'{name}_LOD{lod}', [gc_mat()])

def build_bed(name, lod):
    import flowers
    import os
    soil = os.path.abspath(os.path.join(HERE, '..', '..', 'Terrain', 'TransitionDirt', 'T_Terrain_TransitionDirt'))
    earth = game_mat('MI_Terrain_TransitionDirt_Tilled', soil, tint=(0.5, 0.44, 0.4))
    return flowers.build(name, lod, [gc_mat(), earth], PLANT, DOCK, STRIP, DAISY, BUTTER)

GROUND = {**{k: build_grass for k in GRASS}, 'SM_Veg_Weed_Small_01': build_weed, 'SM_Veg_Weed_Small_02': build_weed, 'SM_Veg_Weed_Sprig_01': build_weed,
          'SM_Veg_Flowers_01': build_flowers, 'SM_Veg_Flowers_02': build_flowers, 'SM_Veg_Mushroom_01': build_mushroom, 'SM_Veg_Mushroom_02': build_mushroom,
          **{k: build_patch for k in PATCH}, 'SM_Veg_Cabbage_01': build_cabbage, 'SM_Veg_FlowerBed_Row_01': build_bed}
def build(name, lod): return GROUND[name](name, lod)
