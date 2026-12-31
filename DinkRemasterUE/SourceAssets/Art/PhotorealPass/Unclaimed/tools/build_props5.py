"""What scripts drop or throw, still drawn as 1997 pictures until 31 December 2026: the tied scrolls (422 items/paper, frames 5
and 7: the letter in Dink's house and the hellfire scroll), the roast duck (421 items/food, frames 5 and 6: what is left of a
duck that met fire) and the ice star of the frost spell (163 effects/stars/star2-).

    tools/bl.sh build_props5.py <name,name|all> [review|final]
"""
import bpy, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pplib as L
import creature as C
import build_props as P
from pplib import NT, smoothstep, fbm
from mathutils import Matrix, Vector

SCRIPT = 'build_props5.py'


# ---------------------------------------------------------------------------------------------- scrolls
def scroll(hi, c, ribbon):
    """a sheet of vellum rolled up, 34 cm long and 6 cm thick, tied with a silk ribbon in a bow"""
    q = 4 if hi else 1; Ln, r0, turns = 0.34, 0.030, 2.6

    def roll(U, V):
        a = V * turns * 2 * np.pi; r = r0 * (0.52 + 0.48 * V) * (1 + 0.05 * (np.abs(U - 0.5) * 2) ** 3 + 0.012 * np.sin(U * 11 + V * 3)); waist = 1 - 0.10 * np.exp(-((U - 0.5) / 0.05) ** 2)
        x = (U - 0.5) * Ln + 0.006 * np.sin(V * 5) * np.sign(U - 0.5) * (np.abs(U - 0.5) * 2) ** 6; r = r * waist
        return np.stack([x, r * np.cos(a + 0.6), r0 * 1.03 + r * np.sin(a + 0.6)], -1)
    paper = L.grid_surface('roll', roll, 12 * q, 34 * q, c, closed_u=False); L.mod(paper, 'SOLIDIFY', thickness=0.0011, offset=0.0); L.apply_mods(paper); L.fix_normals(paper)
    parts = [paper]; zc = r0 * 1.03; rr = r0 * 0.935

    def band(name, pts, width, up=(1, 0, 0), thick=0.0008, n=14):
        rows = [(p[0], p[1], p[2], thick, width * (p[3] if len(p) > 3 else 1.0), 3.0) for p in pts]
        return L.sweep(name, rows, nu=8 if hi else 4, nv=n * q, c=c, up=up, cap=0.9)
    ring = [(0.0, rr * math.cos(a), zc + rr * math.sin(a)) for a in np.linspace(math.pi / 2, math.pi / 2 + 2 * math.pi, 17)]
    parts.append(band('band', ring, 0.0075, n=20)); top = zc + rr
    for s in (-1, 1):                                          # two loops lying on the roll, two tails falling over its side
        loop = [(0, 0, top + 0.002, 0.7), (s * 0.018, -0.004, top + 0.014, 0.9), (s * 0.044, -0.010, top + 0.018, 1.05), (s * 0.058, -0.016, top + 0.009, 1.1), (s * 0.046, -0.014, top + 0.002, 1.05), (s * 0.02, -0.006, top + 0.003, 0.9), (0, 0, top + 0.004, 0.7)]
        parts.append(band('loop%d' % s, loop, 0.0062, up=(0, 1, 0)))
        tail = [(0, -0.001, top + 0.003, 0.7), (s * 0.014, -0.014, top + 0.001, 0.9), (s * 0.026, -0.029, top - 0.014, 1.0), (s * 0.034, -0.036, top - 0.034, 1.05), (s * 0.041, -0.043, 0.006, 1.1), (s * 0.052, -0.062, 0.0016, 1.1)]
        parts.append(band('tail%d' % s, tail, 0.0060, up=(1, 0, 0)))
    knot = C.ball('knot', (0, -0.001, top + 0.004), 0.0072, c, seg=20 if hi else 8, squash=(1.15, 1, 0.75)); parts.append(knot)
    if hi:
        t = NT('vellum'); sp = t.sep(t.obj); n = t.noise(14, 5, 0.65); n2 = t.noise(90, 4, 0.6); fib = t.noise(1.0, 3, 0.6, vec=t.mapping(scale=(40, 420, 420)))
        ends = t.maprange(t.math('ADD', t.math('ABSOLUTE', sp[0]), t.math('MULTIPLY', t.math('SUBTRACT', n, 0.5), 0.05)), 0.105, 0.172, 0.0, 1.0, interp='SMOOTHSTEP'); ao = t.ao(0.012, 12)
        base = t.mix(n, (0.54, 0.41, 0.23), (0.76, 0.63, 0.41)); base = t.mix(t.math('MULTIPLY', ends, 0.8), base, (0.27, 0.155, 0.065)); base = t.mix(t.math('MULTIPLY', t.ramp(t.noise(26, 4, 0.7), [(0.6, 0.0), (0.72, 1.0)]), 0.3), base, (0.36, 0.23, 0.10))
        base = t.mix(t.ramp(ao, [(0.25, 0.75), (0.8, 0.0)]), base, (0.09, 0.05, 0.02)); t.set(base=base, rough=t.mixf(n2, 0.58, 0.78), normal=t.bump(t.math('ADD', fib, t.math('MULTIPLY', n2, 1.2)), 0.3, 0.0007), sss=0.05, sss_scale=0.004); L.assign(paper, t.mat)
        s = NT('silk'); w = s.noise(1.0, 2, 0.5, vec=s.mapping(scale=(900, 900, 900))); n = s.noise(40, 4, 0.6); ao = s.ao(0.01, 10); col = s.mix(n, tuple(v * 0.6 for v in ribbon), ribbon); col = s.mix(s.ramp(ao, [(0.3, 0.7), (0.85, 0.0)]), col, tuple(v * 0.18 for v in ribbon))
        s.set(base=col, rough=s.mixf(n, 0.50, 0.68), normal=s.bump(w, 0.35, 0.0005))
        for o in parts[1:]:
            L.assign(o, s.mat)
    return parts


# ---------------------------------------------------------------------------------------------- roast duck
def roast(hi, c):
    """a duck roasted whole, 34 cm: breast up, legs in the air with the bone ends bare, wings folded, crisp glazed skin"""
    J = {'rump': (0.115, 0, 0.066), 'belly': (0.045, 0, 0.082), 'breast': (-0.05, 0, 0.088), 'neck': (-0.125, 0, 0.074), 'stub': (-0.152, 0, 0.070), 'tail': (0.158, 0, 0.076),
         'hipl': (0.072, 0.060, 0.082), 'hipr': (0.072, -0.060, 0.082), 'kneel': (0.050, 0.086, 0.128), 'kneer': (0.050, -0.086, 0.128), 'shinl': (0.098, 0.070, 0.176), 'shinr': (0.098, -0.070, 0.176), 'anklel': (0.126, 0.060, 0.205), 'ankler': (0.126, -0.060, 0.205),
         'shl': (-0.070, 0.066, 0.088), 'shr': (-0.070, -0.066, 0.088), 'ell': (-0.012, 0.094, 0.062), 'elr': (-0.012, -0.094, 0.062), 'tipl': (-0.078, 0.092, 0.045), 'tipr': (-0.078, -0.092, 0.045)}
    R = {'rump': (0.056, 0.058, 0.052), 'belly': (0.074, 0.074, 0.070), 'breast': (0.074, 0.076, 0.078), 'neck': (0.040, 0.046, 0.038), 'stub': (0.020, 0.034, 0.026), 'tail': (0.022, 0.026, 0.016),
         'hipl': (0.042, 0.032, 0.040), 'hipr': (0.042, 0.032, 0.040), 'kneel': 0.029, 'kneer': 0.029, 'shinl': 0.0155, 'shinr': 0.0155, 'anklel': 0.0092, 'ankler': 0.0092,
         'shl': 0.024, 'shr': 0.024, 'ell': 0.0165, 'elr': 0.0165, 'tipl': 0.0095, 'tipr': 0.0095}
    E = [('rump', 'belly'), ('belly', 'breast'), ('breast', 'neck'), ('neck', 'stub'), ('rump', 'tail'), ('belly', 'hipl'), ('belly', 'hipr'), ('hipl', 'kneel'), ('hipr', 'kneer'), ('kneel', 'shinl'), ('kneer', 'shinr'), ('shinl', 'anklel'), ('shinr', 'ankler'),
         ('breast', 'shl'), ('breast', 'shr'), ('shl', 'ell'), ('shr', 'elr'), ('ell', 'tipl'), ('elr', 'tipr')]
    body = C.graph_body('duck', J, E, R, c, voxel=0.0028 if hi else 0.008, smooth=7 if hi else 3); Q = L.co(body); L.set_co(body, Q - np.array([0, 0, Q[:, 2].min()])); lift = -Q[:, 2].min(); parts = [body]
    for s in (-1, 1):
        a, b = np.array([0.120, s * 0.062, 0.199 + lift]), np.array([0.146, s * 0.054, 0.226 + lift])
        parts.append(L.sweep('bone%d' % s, [(*a, 0.0062, 0.0062, 2), (*(a * 0.55 + b * 0.45), 0.0050, 0.0050, 2), (*b, 0.0084, 0.0072, 2.2), (*(b + (b - a) * 0.12), 0.0080, 0.0066, 2.2)], nu=20 if hi else 7, nv=24 if hi else 6, c=c, up=(0, 1, 0), cap=0.5))
    if hi:
        L.displace_np(body, lambda Q: 0.0016 * fbm(Q, 3, 22, 3) + 0.0007 * fbm(Q, 5, 85, 3) - 0.0011 * (1 - np.abs(fbm(Q, 8, 34, 3))) ** 6)
        t = NT('skin'); n = t.noise(11, 5, 0.65); n2 = t.noise(70, 4, 0.6); pores = t.voronoi(260); ao = t.ao(0.03, 12); z = t.sep(t.obj)[2]; up = t.maprange(t.sep(t.gnormal)[2], -0.4, 0.9, 0.0, 1.0)
        col = t.ramp(t.math('ADD', t.math('MULTIPLY', n, 0.72), t.math('MULTIPLY', n2, 0.28)), [(0.30, (0.026, 0.008, 0.003)), (0.46, (0.085, 0.024, 0.007)), (0.58, (0.19, 0.062, 0.015)), (0.74, (0.34, 0.140, 0.038))]); col = t.mix(t.math('MULTIPLY', up, 0.25), col, (0.16, 0.045, 0.010))
        char = t.math('MULTIPLY', t.ramp(t.noise(17, 5, 0.7), [(0.50, 0.0), (0.66, 1.0)]), t.maprange(z, 0.05, 0.20, 0.35, 1.0)); col = t.mix(t.math('MULTIPLY', char, 0.85), col, (0.014, 0.008, 0.005)); col = t.mix(t.ramp(ao, [(0.3, 0.7), (0.85, 0.0)]), col, (0.05, 0.015, 0.005))
        dots = t.ramp(pores, [(0.0, 1.0), (0.22, 0.0)]); col = t.mix(t.math('MULTIPLY', dots, 0.25), col, (0.07, 0.022, 0.006))
        t.set(base=col, rough=t.mixf(char, t.mixf(n2, 0.20, 0.42), 0.82), normal=t.bump(t.math('SUBTRACT', t.math('MULTIPLY', n2, 0.6), t.math('MULTIPLY', dots, 0.6)), 0.45, 0.0014), sss=0.08, sss_scale=0.006); body.data.materials.clear(); L.assign(body, t.mat)
        b = NT('bone'); bn = b.noise(70, 4, 0.6); b.set(base=b.mix(bn, (0.42, 0.33, 0.21), (0.72, 0.64, 0.49)), rough=b.mixf(bn, 0.45, 0.65), normal=b.bump(bn, 0.2, 0.0006))
        for o in parts[1:]:
            L.assign(o, b.mat)
    return parts


# ---------------------------------------------------------------------------------------------- ice star
def crystal(name, tip, r, c, hi, seed=0, root=0.35):
    """a six-sided ice needle from the middle outwards: thickest at `root` of its length, a cut point at the end, no two sides alike"""
    rng = np.random.default_rng(seed); d = Vector(tip); ln = d.length; d.normalize(); side = d.orthogonal().normalized(); across = d.cross(side); V, F = [], []
    ang = np.linspace(0, 2 * np.pi, 7)[:6] + rng.uniform(-0.16, 0.16, 6); rad = r * rng.uniform(0.82, 1.15, 6); levels = [(0.0, 0.72), (root, 1.0), (0.72, 0.52)]
    for h, k in levels:
        for a, rr in zip(ang, rad):
            V.append(tuple(d * (ln * (h + rng.uniform(-0.02, 0.02))) + (side * math.cos(a) + across * math.sin(a)) * (rr * k)))
    V.append(tuple(d * ln)); V.append((0, 0, 0)); n = len(levels)
    for j in range(n - 1):
        for i in range(6):
            F.append((j * 6 + i, j * 6 + (i + 1) % 6, (j + 1) * 6 + (i + 1) % 6, (j + 1) * 6 + i))
    for i in range(6):
        F.append(((n - 1) * 6 + i, (n - 1) * 6 + (i + 1) % 6, n * 6)); F.append(((i + 1) % 6, i, n * 6 + 1))
    o = L.new_obj(name, np.array(V, float), F, c, smooth=False); L.fix_normals(o)
    if hi:
        L.mod(o, 'BEVEL', width=r * 0.09, segments=3, limit_method='ANGLE', angle_limit=math.radians(12)); L.apply_mods(o)
    return o


def ice(hi, c):
    """a burst of ice needles, 52 cm from point to point: six long ones on the axes, eight short between them"""
    parts = []; k = 0
    for v in ((1, 0, 0), (-1, 0, 0), (0, 1, 0), (0, -1, 0), (0, 0, 1), (0, 0, -1)):
        parts.append(crystal('long%d' % k, [x * 0.26 for x in v], 0.027, c, hi, seed=k)); k += 1
    for v in [(a, b, d) for a in (1, -1) for b in (1, -1) for d in (1, -1)]:
        parts.append(crystal('short%d' % k, [x * (0.066 + 0.02 * ((k * 7) % 3) / 2) for x in v], 0.018, c, hi, seed=k)); k += 1
    for o in parts:
        L.xform(o, Matrix.Translation((0, 0, 0.26)))
    if hi:
        t = NT('ice'); n = t.noise(9, 5, 0.65); vein = t.ramp(t.voronoi(26, feature='DISTANCE_TO_EDGE'), [(0.0, 1.0), (0.05, 0.0)]); frost = t.ramp(t.noise(34, 5, 0.7), [(0.48, 0.0), (0.66, 1.0)]); p = t.obj; rr = t.vmath('LENGTH', t.vmath('SUBTRACT', p, (0.0, 0.0, 0.26)))
        deep = t.mix(n, (0.025, 0.11, 0.36), (0.10, 0.31, 0.66)); base = t.mix(t.maprange(rr, 0.02, 0.22, 0.0, 1.0), (0.42, 0.72, 0.95), deep); base = t.mix(t.math('MULTIPLY', vein, 0.35), base, (0.62, 0.84, 1.0)); base = t.mix(t.math('MULTIPLY', frost, 0.32), base, (0.72, 0.87, 0.98)); base = t.mix(t.math('MULTIPLY', t.ramp(t.pointiness, [(0.52, 0.0), (0.6, 1.0)]), 0.8), base, (0.94, 0.98, 1.0))
        t.set(base=base, rough=t.mixf(frost, 0.08, 0.42), normal=t.bump(t.math('ADD', t.math('MULTIPLY', frost, 0.5), t.math('MULTIPLY', vein, 0.4)), 0.35, 0.0012))
        for o in parts:
            L.assign(o, t.mat)
    return parts


PAPER = 'The roll is one spiral sheet without writing on its inside. The ribbon is a swept band, not cloth, and does not press into the vellum.'
SPECS = {
    'Scroll_Red': dict(fn=lambda hi, c: scroll(hi, c, (0.50, 0.012, 0.014)), fam='scroll_note', seq='422 items/paper/paper- frame 5', cls='prop_small', px=1024, tris=2600, ground='weathered_brown_planks', third=[], extrude=0.0012, maxdist=0.004, uv_angle=50,
                       weak=PAPER, dresses='a rolled letter, 34 cm, vellum with browned ends, tied with a red silk ribbon in a bow'),
    'Scroll_Purple': dict(fn=lambda hi, c: scroll(hi, c, (0.13, 0.020, 0.36)), fam='scroll_note', seq='422 items/paper/paper- frame 7', cls='prop_small', px=1024, tris=2600, ground='weathered_brown_planks', third=[], extrude=0.0012, maxdist=0.004, uv_angle=50,
                          weak=PAPER, dresses='the hellfire scroll, 34 cm, vellum with browned ends, tied with a purple silk ribbon in a bow'),
    'Duck_Roast': dict(fn=roast, fam='food_duck', seq='421 items/food/food- frames 5, 6', cls='prop_small', px=1024, tris=2400, ground='weathered_brown_planks', third=[], extrude=0.002, maxdist=0.007,
                       weak='No subsurface in the game material. The skin has no feather stubs and the breast is not trussed.', dresses='a duck roasted whole, 34 cm: breast up, legs in the air with bare bone ends, dark glazed skin, charred in places'),
    'Ice_Star': dict(fn=ice, fam='ice_star', seq='163 effects/stars/star2-', cls='prop_small', px=1024, tris=0, lo='param', ground='weathered_brown_planks', third=[], extrude=0.002, maxdist=0.006, extra={'material_kind': 'ice_star'},
                     weak='Opaque ice: depth is painted and lit from within by the material, not refracted.', dresses='the missile of the ice spell: a burst of six long and eight short ice needles, 52 cm from point to point'),
}
for k_, v_ in SPECS.items():
    v_['script'] = SCRIPT
P.SPECS.update(SPECS)

if __name__ == '__main__':
    a = L.args(); names = list(SPECS) if a[0] == 'all' else a[0].split(','); mode = a[1] if len(a) > 1 else 'review'
    for n in names:
        P.build(n, mode)
