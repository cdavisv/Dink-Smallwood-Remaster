"""dragon (202-208 foes/dragon/f2-w): an upright, long-necked dragon with membrane wings, about 3.4 m at the head.

    tools/bl.sh build_dragon.py [review|final]
"""
import bpy, math, os, sys
import numpy as np
sys.path.insert(0, os.environ.get("DRAGON_TOOLS") or os.path.dirname(os.path.abspath(__file__)))
import pplib as L
import creature as C
import build_bonca as B
from pplib import NT, smoothstep, fbm

SCRIPT = 'build_dragon.py'
J = {'pelvis': (0, 0.28, 1.25), 'belly': (0, 0.06, 1.68), 'chest': (0, -0.16, 2.16), 'neck1': (0, -0.38, 2.62), 'neck2': (0, -0.66, 2.98), 'neck3': (0, -0.98, 3.18), 'head': (0, -1.28, 3.14), 'snout': (0, -1.58, 3.02),
     'snout_tip': (0, -1.76, 2.95), 'jaw': (0, -1.50, 2.86), 'jaw_tip': (0, -1.70, 2.79), 'tail1': (0, 0.74, 1.00), 'tail2': (0, 1.24, 0.72), 'tail3': (0, 1.84, 0.52), 'tail4': (0, 2.44, 0.46), 'tail5': (0, 3.02, 0.55), 'tail6': (0, 3.52, 0.76),
     'tail7': (0, 3.92, 1.02)}
R = {'pelvis': (0.36, 0.38, 0.36), 'belly': (0.42, 0.44, 0.42), 'chest': (0.40, 0.40, 0.42), 'neck1': 0.245, 'neck2': 0.185, 'neck3': 0.155, 'head': (0.16, 0.2, 0.165), 'snout': (0.11, 0.14, 0.10), 'snout_tip': (0.08, 0.08, 0.065),
     'jaw': (0.085, 0.13, 0.045), 'jaw_tip': 0.05, 'tail1': 0.29, 'tail2': 0.215, 'tail3': 0.155, 'tail4': 0.105, 'tail5': 0.068, 'tail6': 0.042, 'tail7': 0.024}
E = [('pelvis', 'belly'), ('belly', 'chest'), ('chest', 'neck1'), ('neck1', 'neck2'), ('neck2', 'neck3'), ('neck3', 'head'), ('head', 'snout'), ('snout', 'snout_tip'), ('head', 'jaw'), ('jaw', 'jaw_tip'),
     ('pelvis', 'tail1'), ('tail1', 'tail2'), ('tail2', 'tail3'), ('tail3', 'tail4'), ('tail4', 'tail5'), ('tail5', 'tail6'), ('tail6', 'tail7')]
for s, sx in (('l', 1), ('r', -1)):
    J.update({'hip_' + s: (0.36 * sx, 0.14, 1.16), 'knee_' + s: (0.50 * sx, -0.36, 0.76), 'hock_' + s: (0.48 * sx, 0.20, 0.44), 'ankle_' + s: (0.48 * sx, 0.02, 0.15), 'foot_' + s: (0.50 * sx, -0.28, 0.085),
              'toe1_' + s: (0.36 * sx, -0.52, 0.06), 'toe2_' + s: (0.51 * sx, -0.58, 0.06), 'toe3_' + s: (0.66 * sx, -0.50, 0.06),
              'shoulder_' + s: (0.40 * sx, -0.30, 2.16), 'elbow_' + s: (0.60 * sx, -0.58, 1.82), 'wrist_' + s: (0.52 * sx, -0.88, 1.92),
              'wroot_' + s: (0.26 * sx, 0.22, 2.40), 'welbow_' + s: (1.15 * sx, 0.52, 3.25), 'wwrist_' + s: (2.05 * sx, 0.34, 3.85), 'f1_' + s: (3.35 * sx, 0.62, 3.42), 'f2_' + s: (2.95 * sx, 1.02, 2.42), 'f3_' + s: (2.25 * sx, 1.22, 1.72)})
    R.update({'hip_' + s: (0.27, 0.32, 0.33), 'knee_' + s: 0.185, 'hock_' + s: 0.12, 'ankle_' + s: 0.10, 'foot_' + s: (0.12, 0.13, 0.085), 'toe1_' + s: 0.058, 'toe2_' + s: 0.064, 'toe3_' + s: 0.058,
              'shoulder_' + s: 0.165, 'elbow_' + s: 0.10, 'wrist_' + s: 0.078, 'wroot_' + s: 0.13, 'welbow_' + s: 0.085, 'wwrist_' + s: 0.062, 'f1_' + s: 0.02, 'f2_' + s: 0.02, 'f3_' + s: 0.02})
    E += [('pelvis', 'hip_' + s), ('hip_' + s, 'knee_' + s), ('knee_' + s, 'hock_' + s), ('hock_' + s, 'ankle_' + s), ('ankle_' + s, 'foot_' + s), ('foot_' + s, 'toe1_' + s), ('foot_' + s, 'toe2_' + s), ('foot_' + s, 'toe3_' + s),
          ('chest', 'shoulder_' + s), ('shoulder_' + s, 'elbow_' + s), ('elbow_' + s, 'wrist_' + s), ('chest', 'wroot_' + s), ('wroot_' + s, 'welbow_' + s), ('welbow_' + s, 'wwrist_' + s),
          ('wwrist_' + s, 'f1_' + s), ('wwrist_' + s, 'f2_' + s), ('wwrist_' + s, 'f3_' + s)]

BONES = [('root', (0, 0, 0), (0, 0.15, 0), None), ('pelvis', 'pelvis', 'belly', 'root'), ('spine_01', 'belly', 'chest', 'pelvis'), ('spine_02', 'chest', 'neck1', 'spine_01'), ('neck_01', 'neck1', 'neck2', 'spine_02'),
         ('neck_02', 'neck2', 'neck3', 'neck_01'), ('neck_03', 'neck3', 'head', 'neck_02'), ('head', 'head', 'snout_tip', 'neck_03'), ('jaw', 'head', 'jaw_tip', 'head')] + \
        [('tail_%02d' % (i + 1), a, b, 'pelvis' if i == 0 else 'tail_%02d' % i) for i, (a, b) in enumerate([('pelvis', 'tail1'), ('tail1', 'tail2'), ('tail2', 'tail3'), ('tail3', 'tail4'), ('tail4', 'tail5'), ('tail5', 'tail6'), ('tail6', 'tail7')])]
for s in 'lr':
    BONES += [('thigh_' + s, 'hip_' + s, 'knee_' + s, 'pelvis'), ('calf_' + s, 'knee_' + s, 'hock_' + s, 'thigh_' + s), ('foot_' + s, 'hock_' + s, 'ankle_' + s, 'calf_' + s), ('ball_' + s, 'ankle_' + s, 'toe2_' + s, 'foot_' + s),
              ('upperarm_' + s, 'shoulder_' + s, 'elbow_' + s, 'spine_02'), ('lowerarm_' + s, 'elbow_' + s, 'wrist_' + s, 'upperarm_' + s),
              ('wing_01_' + s, 'wroot_' + s, 'welbow_' + s, 'spine_02'), ('wing_02_' + s, 'welbow_' + s, 'wwrist_' + s, 'wing_01_' + s), ('wing_f1_' + s, 'wwrist_' + s, 'f1_' + s, 'wing_02_' + s),
              ('wing_f2_' + s, 'wwrist_' + s, 'f2_' + s, 'wing_02_' + s), ('wing_f3_' + s, 'wwrist_' + s, 'f3_' + s, 'wing_02_' + s)]


# ---------------------------------------------------------------------------------------------- materials
def hide_mat():
    """202-208: a tawny, rust-brown reptile, pale along neck and back, olive-grey at hands and feet, the end of the tail raw red.
    Every scale has its own tone (point attributes written by relief()); dark bands cross back and tail as on a crocodile."""
    t = NT('hide'); A = t.attr; mu = lambda a, b: t.math('MULTIPLY', a, b); n1 = t.noise(3.2, 5, 0.62); n2 = t.noise(26, 4, 0.6, distortion=0.6); n3 = t.noise(170, 3, 0.6)
    base = t.ramp(n1, [(0.28, (0.072, 0.030, 0.012)), (0.52, (0.150, 0.066, 0.024)), (0.76, (0.235, 0.120, 0.048))])
    base = t.mix(mu(A('pale'), 0.75), base, t.mix(n2, (0.25, 0.155, 0.075), (0.40, 0.285, 0.155)))                                   # the light crest line of neck and back
    base = t.mix(mu(A('band'), 0.80), base, t.mix(n2, (0.022, 0.011, 0.007), (0.060, 0.028, 0.013)))
    base = t.mix(mu(A('paw'), 0.85), base, t.mix(n2, (0.070, 0.056, 0.030), (0.165, 0.130, 0.070)))
    base = t.mix(mu(A('redtip'), 0.9), base, t.mix(n2, (0.150, 0.016, 0.010), (0.330, 0.050, 0.030)))
    base = t.hsv(base, v=t.maprange(A('cellr'), 0, 1, 0.62, 1.42), h=t.maprange(A('cellh'), 0, 1, 0.488, 0.512), sat=t.maprange(A('cellh'), 0, 1, 1.1, 0.82))
    belly = t.mix(t.noise(7, 4, 0.6), (0.235, 0.160, 0.080), (0.440, 0.335, 0.190)); belly = t.mix(mu(t.ramp(n2, [(0.5, 0.0), (0.72, 1.0)]), 0.45), belly, (0.155, 0.085, 0.040))
    base = t.mix(A('scute'), base, belly)
    ao = t.ao(0.10, 12); base = t.mix(mu(t.ramp(ao, [(0.30, 1.0), (0.85, 0.0)]), 0.62), base, (0.018, 0.011, 0.008))                  # dirt and shade in every fold
    base = t.mix(mu(A('gap'), 0.72), base, (0.022, 0.013, 0.009)); base = t.mix(mu(A('rubbed'), 0.30), base, (0.42, 0.32, 0.20))       # dark skin between the scales, worn tips
    base = t.hsv(base, v=t.maprange(n3, 0.3, 0.7, 0.86, 1.14))
    rough = t.math('ADD', t.mixf(n2, 0.44, 0.62), mu(A('gap'), 0.22)); rough = t.math('SUBTRACT', rough, mu(A('rubbed'), 0.08))
    mouth = A('mouth'); base = t.mix(mu(mouth, 0.95), base, t.mix(n2, (0.050, 0.006, 0.006), (0.150, 0.024, 0.020))); rough = t.mixf(mouth, rough, 0.24)
    fine = t.voronoi(260, feature='DISTANCE_TO_EDGE'); h = t.math('ADD', mu(t.ramp(fine, [(0.0, 0.0), (0.25, 1.0)]), 0.6), mu(n3, 0.5))
    t.set(base=base, rough=rough, normal=t.bump(h, 0.45, 0.0016), spec=0.5); return t.mat


def horn_mat():
    """grown horn: near black and scaly at the root, brown, then worn to pale bone at the tip, with fine lines along it"""
    t = NT('horn'); k = t.attr('along'); n = t.noise(38, 4, 0.6); s = t.math('ADD', k, t.math('MULTIPLY', t.math('SUBTRACT', n, 0.5), 0.35))
    base = t.ramp(s, [(0.02, (0.040, 0.026, 0.016)), (0.20, (0.135, 0.092, 0.052)), (0.45, (0.330, 0.255, 0.160)), (0.90, (0.560, 0.480, 0.350))]); base = t.hsv(base, v=t.maprange(t.noise(150, 3, 0.6), 0.3, 0.7, 0.78, 1.18))
    ao = t.ao(0.03, 8); base = t.mix(t.math('MULTIPLY', t.ramp(ao, [(0.35, 1.0), (0.9, 0.0)]), 0.6), base, (0.02, 0.012, 0.008))
    t.set(base=base, rough=t.mixf(n, 0.34, 0.56), normal=t.bump(t.noise(120, 4, 0.65), 0.35, 0.002)); return t.mat


def eye_mat():
    """a reptile's eye: blood-red iris as in the pictures, darker at its rim, with an upright slit (the balls look to the sides: the slit lies in the normal's y)"""
    t = NT('dragon_eye'); q = t.sep(t.gnormal); n = t.noise(160, 3, 0.7); ax = t.math('ABSOLUTE', q[0]); ay = t.math('ABSOLUTE', t.math('ADD', q[1], 0.12))
    iris = t.mix(n, (0.66, 0.10, 0.012), (0.36, 0.014, 0.006)); base = t.mix(t.ramp(ax, [(0.62, 0.0), (0.74, 1.0)]), (0.035, 0.008, 0.006), iris)
    slit = t.math('MULTIPLY', t.ramp(t.math('ADD', ay, t.math('MULTIPLY', t.math('ABSOLUTE', q[2]), 0.16)), [(0.10, 1.0), (0.15, 0.0)]), t.ramp(ax, [(0.70, 0.0), (0.76, 1.0)])); base = t.mix(slit, base, (0.002, 0.002, 0.002))
    t.set(base=base, rough=0.06, coat=1.0, coat_rough=0.02); return t.mat


def flesh_mat():
    t = NT('tongue'); n = t.noise(60, 4, 0.6); t.set(base=t.mix(n, (0.13, 0.018, 0.016), (0.30, 0.060, 0.050)), rough=0.26, normal=t.bump(n, 0.5, 0.003)); return t.mat


def membrane_mat():
    """204: thin green skin that goes pink and red towards the wing tip and the torn edge. mu runs from the leading finger to the trailing
    one, mv from the wrist to the free edge, out along the span (point attributes: the first build read a UV map the bake had lost and
    came out one flat green). A few thick vessels fan out from the wrist and fork, a net lies between them, creases run along the pull.
    Metallic carries how much light the skin lets through (the game's material reads it so; nothing here is metal)."""
    t = NT('membrane'); A = t.attr; M = t.math; mu = lambda a, b: M('MULTIPLY', a, b); u = A('mu'); v = A('mv'); out = A('out'); V = lambda a, b, z: t.comb(mu(u, a), mu(v, b), t.math('ADD', mu(A('panel'), 7.3), z))
    n = t.noise(1.0, 5, 0.65, vec=V(5.0, 8.0, 0.0)); n2 = t.noise(90, 3, 0.6); blot = t.noise(3.4, 5, 0.65, distortion=0.8)
    wob = mu(M('SUBTRACT', t.noise(1.0, 3, 0.5, vec=V(2.5, 5.0, 3.0)), 0.5), 0.16); uu = M('ADD', u, mu(wob, M('ADD', 0.3, v)))
    line = lambda k, off, w: t.ramp(M('ABSOLUTE', M('SUBTRACT', M('FRACT', M('ADD', mu(uu, k), off)), 0.5)), [(0.0, 1.0), (w * .4, 0.75), (w, 0.0)])
    ray1 = line(3.0, 0.0, 0.050); ray2 = mu(line(7.0, 0.25, 0.075), t.maprange(v, 0.30, 0.6, 0.0, 0.8))
    cellv = t.comb(mu(uu, 15.0), mu(v, 11.0), mu(A('panel'), 5.0)); wp = t.noise(1.0, 3, 0.6, vec=cellv, out='Color'); cellv = t.vmath('ADD', cellv, t.vmath('SCALE', wp, scale=1.1))
    net = t.ramp(t.voronoi(1.0, vec=cellv, feature='DISTANCE_TO_EDGE'), [(0.0, 1.0), (0.06, 0.0)]); fine = t.ramp(t.voronoi(3.1, vec=cellv, feature='DISTANCE_TO_EDGE'), [(0.0, 1.0), (0.07, 0.0)])
    vein = M('MAXIMUM', M('MAXIMUM', ray1, ray2), M('MAXIMUM', mu(net, 0.55), mu(fine, 0.24)))
    base = t.ramp(M('ADD', mu(n, 0.6), mu(blot, 0.4)), [(0.28, (0.026, 0.050, 0.020)), (0.52, (0.056, 0.098, 0.040)), (0.78, (0.120, 0.165, 0.074))])
    red = t.maprange(M('ADD', M('ADD', mu(v, 0.62), mu(out, 0.62)), mu(M('SUBTRACT', blot, 0.5), 0.55)), 0.50, 1.02, 0.0, 1.0, interp='SMOOTHSTEP')
    base = t.mix(t.ramp(red, [(0.0, 0.0), (0.45, 0.80), (1.0, 0.92)]), base, t.mix(n, (0.175, 0.078, 0.050), (0.320, 0.175, 0.115)))                 # flesh pink ...
    base = t.mix(t.ramp(red, [(0.45, 0.0), (1.0, 0.88)]), base, t.mix(n2, (0.120, 0.014, 0.011), (0.235, 0.040, 0.030)))                                # ... then raw red
    base = t.mix(mu(vein, 0.70), base, t.mix(red, (0.016, 0.024, 0.011), (0.070, 0.009, 0.008)))
    spar = t.ramp(M('MINIMUM', u, M('SUBTRACT', 1.0, u)), [(0.0, 1.0), (0.07, 0.0)]); base = t.mix(mu(spar, 0.65), base, (0.070, 0.038, 0.018)); base = t.mix(t.maprange(v, 0.965, 1.0, 0.0, 0.75), base, (0.105, 0.022, 0.016))   # dark dry rim
    base = t.hsv(base, v=t.maprange(t.noise(320, 2, 0.5), 0.3, 0.7, 0.88, 1.12))
    crease = t.noise(1.0, 3, 0.6, vec=t.comb(mu(uu, 46.0), mu(v, 3.0), mu(A('panel'), 3.0)))
    h = M('ADD', M('ADD', mu(M('MAXIMUM', ray1, ray2), 1.5), mu(net, 0.7)), M('ADD', mu(crease, 1.0), mu(fine, 0.25)))
    thin = mu(M('SUBTRACT', 1.0, mu(vein, 0.75)), M('SUBTRACT', 1.0, mu(spar, 0.9)))
    t.set(base=base, rough=t.mixf(mu(vein, 0.6), t.mixf(n, 0.46, 0.64), 0.38), metal=thin, normal=t.bump(h, 0.8, 0.005)); return t.mat


# ---------------------------------------------------------------------------------------------- wing skins
def membrane(name, a0, a1, b0, b1, c, hi, panel, sag=0.24, via=None, edge=None):
    """Skin stretched between two spars (a0 -> a1 and b0 -> b1): the free edge is drawn back in a scallop, nibbled and torn; the panel bellies like a
    sail and creases along the pull. One surface (the material is two-sided), the same function for the dense and the game mesh.
    via: a joint the upper edge bends round (the elbow, for the skin between arm, last finger and flank)."""
    a0, a1, b0, b1 = (np.array(p, float) for p in (a0, a1, b0, b1)); nu, nv = (241, 200) if hi else (31, 16); rng = np.random.default_rng(204 + panel % 3)
    nrm = np.cross(a1 - a0 + b1 - b0, (b0 + b1) - (a0 + a1)); nrm /= np.linalg.norm(nrm) + 1e-9
    if nrm[1] < 0: nrm = -nrm                                                       # bellies backwards (the dragon faces -Y: the wings cup the air in front)
    if edge is not None: b1 = edge[-1]
    if via is not None: via = np.array(via, float); ue = np.linalg.norm(via - a0) / (np.linalg.norm(via - a0) + np.linalg.norm(b0 - via)); bend = via - (a0 * (1 - ue) + b0 * ue)
    tears = [(rng.uniform(.12, .9), rng.uniform(.020, .038), rng.uniform(.04, .13)) for _ in range(3)] if via is None else [(p + rng.uniform(-.04, .04), rng.uniform(.030, .045), rng.uniform(.03, .07)) for p in (.22, .47, .70)]

    def fn(U, V):
        A = a0[None] * (1 - V[:, None]) + a1[None] * V[:, None]; Bp = b0[None] * (1 - V[:, None]) + b1[None] * V[:, None] if edge is None else np.stack([np.interp(V, np.linspace(0, 1, len(edge)), edge[:, i]) for i in range(3)], 1); P = A * (1 - U[:, None]) + Bp * U[:, None]
        if via is not None: P = P + bend[None] * (np.where(U < ue, U / ue, (1 - U) / (1 - ue)) * (1 - V) ** 2)[:, None]
        rag = np.sin(np.pi * U) ** .5 * (.018 * np.sin(U * 23 + panel) + .012 * np.sin(U * 43 + 2 * panel)) * (1 if via is None else .45) + sum(d * np.exp(-((U - p) / w) ** 2) for p, w, d in tears)
        pull = sag * np.sin(np.pi * U) ** 0.8 * V ** 1.6 + rag * np.clip((V - .55) / .45, 0, 1) ** 1.5
        d = (a0 + b0) / 2 - P; d /= np.linalg.norm(d, axis=1)[:, None] + 1e-9; span = np.linalg.norm(a1 - b1); wide = np.linalg.norm(A - Bp, axis=1)
        P = P + d * (pull * span)[:, None]
        belly = 0.20 * wide * np.sin(np.pi * U) ** 1.2 * (0.35 + 0.65 * np.sin(np.pi * np.clip(V, 0, 1) ** 0.8))
        if via is not None: belly = 0.55 * belly * np.clip(V / 0.2, 0, 1) ** 0.7
        fold = 0.013 * span * np.sin(np.pi * U) * V ** 2 * np.sin(U * 31.0 + 2.0 * np.sin(V * 5.0)) + .006 * span * np.sin(np.pi * U) * V * np.sin(U * 17 - 3 * V + panel)
        P = P + nrm[None] * (belly + fold)[:, None]; P[:, 2] -= 0.03 * span * np.sin(np.pi * U) * V
        return P
    ob = L.grid_surface(name, fn, nu, nv, c, closed_u=False); U, V = np.meshgrid(np.arange(nu) / (nu - 1), np.arange(nv) / (nv - 1)); U = U.ravel(); V = V.ravel(); L.fix_normals(ob); P = L.co(ob)
    if hi:
        for k, a in (('mu', U), ('mv', V), ('out', np.clip((np.abs(P[:, 0]) - .5) / 2.7, 0, 1)), ('panel', np.full(len(P), float(panel)))): C.set_attr(ob, k, a)
    ob['uvw'] = 1; return ob, U, V


def ridged(ob, base, tip, n):
    """horn growth: rings round the core, crowded and deep at the base, fading to a smooth tip, and long grooves down its length"""
    b = np.array(base, float); ax = np.array(tip, float) - b; ln = np.linalg.norm(ax); ax /= ln; P = L.co(ob); t = np.clip((P - b) @ ax / ln, 0, 1); rad = P - (b + np.outer(t * ln, ax)); r = np.linalg.norm(rad, axis=1) + 1e-9
    ang = np.arctan2(rad @ np.cross(ax, [0.3, 0.5, 0.8]), rad @ np.cross(ax, np.cross(ax, [0.3, 0.5, 0.8])))
    k = 1.0 + (1 - t) ** 1.5 * (0.075 * np.sin(n * 6.283 * t ** 0.7 + 0.6 * np.sin(ang * 2)) ** 3 + 0.03 * np.sin(ang * 9 + 4 * t)); assert np.isfinite(k).all(), 'ridged: not a number'; L.set_co(ob, b + np.outer(t * ln, ax) + rad * k[:, None])


# ---------------------------------------------------------------------------------------------- the body
def flesh_graph():
    """the skeleton's joints with muscle hung on them: haunches, calves, breast, shoulders, forearms, and long knuckled toes and fingers"""
    Jk = dict(J); Rk = dict(R); Ek = [e for e in E if not (e[0].startswith('foot_') or (e[0].startswith('wwrist_') and e[1][:2] in ('f1', 'f2', 'f3')))]
    def put(n, p, r): Jk[n] = tuple(p); Rk[n] = r
    def chain(*n): Ek.extend(zip(n[:-1], n[1:]))
    Rk.update({'pelvis': (.33, .37, .34), 'belly': (.36, .41, .40), 'chest': (.41, .44, .44), 'neck1': .262, 'neck2': .198, 'neck3': .165, 'tail1': .275, 'jaw_tip': .055}); fin = {}
    for s, sx in (('l', 1), ('r', -1)):
        P = lambda x, y, z: (x * sx, y, z)
        Rk.update({'hip_' + s: (.25, .33, .33), 'knee_' + s: .162, 'hock_' + s: .100, 'ankle_' + s: .092, 'foot_' + s: (.135, .13, .078), 'shoulder_' + s: .160, 'elbow_' + s: .082, 'wrist_' + s: .060, 'wroot_' + s: .135, 'welbow_' + s: .090, 'wwrist_' + s: .080})
        put('quad_' + s, P(.47, -.10, .99), (.185, .22, .25)); chain('hip_' + s, 'quad_' + s, 'knee_' + s)                 # thigh: the big mass in front ...
        put('ham_' + s, P(.43, .20, .96), (.155, .18, .24)); chain('hip_' + s, 'ham_' + s, 'knee_' + s)                    # ... the hamstrings behind
        put('calf_' + s, P(.505, -.045, .640), (.142, .168, .160)); chain('knee_' + s, 'calf_' + s, 'hock_' + s)
        put('heel_' + s, P(.48, .235, .450), .060); chain('hock_' + s, 'heel_' + s)
        for k, (kx, ky, tx, ty) in enumerate(((.385, -.44, .300, -.660), (.505, -.50, .520, -.790), (.630, -.44, .735, -.640))):      # long toes, arched at the knuckle
            a, b, d = ('toe%d%s_%s' % (k, q, s) for q in 'abc'); put(a, P(kx, ky, .112), .060); put(b, P((kx + tx) / 2, (ky + ty) / 2, .092), .043); put(d, P(tx, ty, .058), .050); chain('foot_' + s, a, b, d)
            fin[('toe', s, k)] = (np.array(P(tx, ty, .058)), np.array(P(tx - kx, ty - ky, 0)))
        put('spur_' + s, P(.455, .190, .075), .042); chain('ankle_' + s, 'spur_' + s); fin[('toe', s, 3)] = (np.array(P(.455, .190, .075)), np.array(P(-.03, .20, 0)))
        put('pec_' + s, P(.205, -.37, 2.13), (.175, .15, .20)); chain('chest', 'pec_' + s, 'shoulder_' + s)
        put('scap_' + s, P(.215, .10, 2.35), (.165, .20, .17)); chain('chest', 'scap_' + s, 'wroot_' + s)
        sh, el, wr = (np.array(J[k + s]) for k in ('shoulder_', 'elbow_', 'wrist_'))
        put('bic_' + s, sh * .5 + el * .5 + [0, -.02, .02], .118); chain('shoulder_' + s, 'bic_' + s, 'elbow_' + s); put('fore_' + s, el * .68 + wr * .32 + [0, 0, .008], .088); chain('elbow_' + s, 'fore_' + s, 'wrist_' + s)
        palm = wr + [-.01 * sx, -.085, -.018]; put('palm_' + s, palm, (.068, .062, .042)); chain('wrist_' + s, 'palm_' + s)
        for k, (dx, dy, dz) in enumerate(((.075, -.13, -.045), (.010, -.165, -.030), (-.058, -.135, -.045), (-.085, -.02, -.080))):
            a, b = ('fin%d%s_%s' % (k, q, s) for q in 'ab'); kn = palm + np.array([dx * sx * .55, dy * .55, dz * .25 + .022]); tp = palm + np.array([dx * sx, dy, dz]); put(a, kn, .032); put(b, tp, .027); chain('palm_' + s, a, b); fin[('fin', s, k)] = (tp, tp - kn)
        wr_, we, ww = (np.array(J[k + s]) for k in ('wroot_', 'welbow_', 'wwrist_'))
        put('wup_' + s, wr_ * .62 + we * .38, .118); chain('wroot_' + s, 'wup_' + s, 'welbow_' + s); put('wfo_' + s, we * .70 + ww * .30, .088); chain('welbow_' + s, 'wfo_' + s, 'wwrist_' + s)
        for f in ('f1', 'f2', 'f3'):
            pa, pb = ww, np.array(J[f + '_' + s]); prev = 'wwrist_' + s
            for k, (tt, r) in enumerate(((.18, .040), (.36, .052), (.54, .031), (.70, .038), (.86, .021))): nm = '%s_%s%d' % (f, s, k); put(nm, pa * (1 - tt) + pb * tt + [0, 0, .035 * (1 - tt)], r); chain(prev, nm); prev = nm
            Rk[f + '_' + s] = .016; chain(prev, f + '_' + s)
    for a in [e for e in Ek if e in (('hip_l', 'knee_l'), ('hip_r', 'knee_r'), ('chest', 'shoulder_l'), ('chest', 'shoulder_r'), ('elbow_l', 'wrist_l'), ('elbow_r', 'wrist_r'), ('shoulder_l', 'elbow_l'), ('shoulder_r', 'elbow_r'),
                                    ('knee_l', 'hock_l'), ('knee_r', 'hock_r'), ('wroot_l', 'welbow_l'), ('wroot_r', 'welbow_r'), ('welbow_l', 'wwrist_l'), ('welbow_r', 'wwrist_r'))]: Ek.remove(a)
    return Jk, Rk, Ek, fin


SEG = {b: (np.array(J[h] if isinstance(h, str) else h, float), np.array(J[t] if isinstance(t, str) else t, float)) for b, h, t, p in BONES if b != 'root'}
def _rad(j): r = R[j]; return float(np.mean(r))
BR = {b: (_rad(h) + _rad(t)) / 2 for b, h, t, p in BONES if b != 'root'}
for _s in 'lr': BR.update({'wing_f%d_%s' % (_k, _s): .05 for _k in (1, 2, 3)}); BR['thigh_' + _s] = .27; BR['ball_' + _s] = .12; BR['lowerarm_' + _s] = .10
BN = list(SEG)


def soft_bones(P, power):
    """how much every bone owns every point: distance to the bone in units of the limb's thickness, to a negative power"""
    D = np.stack([C._seg_dist(P, *SEG[b]) / BR[b] for b in BN], 1); W = 1.0 / np.maximum(D, .05) ** power; return W / W.sum(1, keepdims=True)


def cells(q, size, flow, seed):
    """scales: nearest and second nearest seed of a jittered lattice -> place along the flow inside the scale (-.5 .. .5), two random numbers, distance to its border (m)"""
    r = np.random.default_rng(seed); K = 32; JJ = r.random((K, K, K, 3)) * .62 + .19; H = r.random((K, K, K, 2)); x = q / size; i = np.floor(x).astype(int); n = len(q)
    d1 = np.full(n, 9.); d2 = np.full(n, 9.); c1 = np.zeros((n, 3)); c2 = np.zeros((n, 3)); h = np.zeros((n, 2))
    for a in range(-1, 2):
        for b in range(-1, 2):
            for c in range(-1, 2):
                j = i + (a, b, c); m = j % K; s = j + JJ[m[:, 0], m[:, 1], m[:, 2]]; d = np.linalg.norm(x - s, axis=1); f = d < d1; g = ~f & (d < d2)
                d2[f] = d1[f]; c2[f] = c1[f]; d1[f] = d[f]; c1[f] = s[f]; h[f] = H[m[f, 0], m[f, 1], m[f, 2]]; d2[g] = d[g]; c2[g] = s[g]
    w = c2 - c1; border = (((c1 + c2) / 2 - x) * w).sum(1) / np.maximum(np.linalg.norm(w, axis=1), 1e-6); return np.clip(((x - c1) * flow).sum(1), -.7, .7), h, border * size


def muscle(body):
    """soft anatomy on the smooth body: ribs, cords of the neck, the groove of the back, folds where joints bend, the face"""
    P = L.co(body); N = L.vnormals(body); x, y, z = P.T; ss = smoothstep; ax = np.abs(x); g = lambda d, w: np.exp(-(d / w) ** 2); h = np.zeros(len(P))
    flank = ss(.15, .30, ax) * ss(1.55, 1.75, z) * ss(2.42, 2.25, z) * ss(.40, .30, y) * ss(-.35, -.18, y) * ss(.62, .50, ax); h += .012 * flank * np.sin((z + .55 * y) * 6.283 / .115)
    h += .010 * ss(2.45, 2.65, z) * ss(-1.10, -.95, y) * ss(.05, .12, ax) * np.sin(np.arctan2(N[:, 0], -N[:, 1]) * 5 + 4 * z)              # cords of the neck
    back = ss(.35, .75, N[:, 1] * .6 + N[:, 2] * .8) * ss(.9, 1.2, z); h += back * (.016 * g(ax - .085, .05) - .010 * g(x, .035))              # the long muscles either side of the spine
    for s in ('l', 'r'):
        sx = 1 if s == 'l' else -1
        for j, r, w, k in (('knee_', .20, .034, .008), ('hock_', .13, .026, .006), ('elbow_', .13, .026, .006), ('ankle_', .12, .024, .005), ('welbow_', .15, .030, .006), ('wwrist_', .12, .026, .005)):
            c = np.array(J[j + s]); d = P - c; q = {'knee_': (0, .55, 1), 'hock_': (0, .6, 1), 'elbow_': (0, 1, .4), 'ankle_': (0, .3, 1), 'welbow_': (sx, 0, .7), 'wwrist_': (sx, 0, .4)}[j]; q = np.array(q, float) / np.linalg.norm(q); h += k * g(np.linalg.norm(d, axis=1), r) * np.sin(d @ q * 6.283 / w)
    h += .010 * fbm(P, 11, 5, 3) - .006 * (1 - np.abs(fbm(P, 13, 11, 3))) ** 3
    # the face: a heavy brow over the eye, lids round it, the bone under the eye, the jaw muscle, raised nostrils with holes
    side = ss(.02, .05, ax); face = np.zeros(len(P))
    def seg(p0, p1, r):
        q0, q1 = np.array(p0, float), np.array(p1, float); d = q1 - q0; q = P[:, 1:] - q0; t = np.clip(q @ d / (d @ d), 0, 1); return np.exp(-(((q - t[:, None] * d) ** 2).sum(1)) / (r * r)) * np.sin(np.pi * (.2 + .6 * t))
    face += .044 * seg((-1.22, 3.268), (-1.48, 3.205), .026) * side + .020 * seg((-1.28, 3.135), (-1.68, 3.02), .026) * side + .034 * seg((-1.15, 3.10), (-1.32, 3.00), .055) * side
    face -= .012 * seg((-1.46, 3.10), (-1.68, 3.06), .030) * side; face += .014 * g(ax, .020) * ss(-1.40, -1.50, y) * ss(3.03, 3.08, z) * (1 + .6 * np.sin(y * 6.283 / .055))      # hollow cheek, knobs down the nose
    de = np.hypot(y + 1.36, z - 3.19); face += side * (.014 * g(de - .050, .012) - .016 * ss(.044, .030, de))
    dn = np.hypot(np.hypot(y + 1.775, z - 2.990), .8 * (ax - .048)); face += .016 * g(dn - .028, .012) - .024 * ss(.018, .006, dn)
    # the mouth is cut back to the last tooth: a wedge that closes at the corner under the eye, a lip on either side, raw flesh inside
    mt = np.clip((-1.39 - y) / .25, 0, 1.2); mz = 2.968 - .33 * (-1.39 - y); half = .004 + .030 * mt; dz_ = np.abs(z - mz); on = ss(-1.385, -1.41, y) * ss(-1.73, -1.66, y) * ss(.03, .05, ax) * ss(3.10, 3.04, z)
    gape = on * ss(half + .005, half - .005, dz_); face += -.050 * gape * (.35 + .65 * mt) + .010 * on * g(dz_ - half - .013, .009)
    h = h * (1 - .5 * ss(-1.15, -1.30, y)) * (1 - gape) + face; L.set_co(body, P + N * h[:, None]); C.set_attr(body, 'mouth', gape); C.set_attr(body, 'headed', ss(-1.02, -1.22, y) * ss(2.6, 2.75, z))
    front = ss(.20, .62, -N[:, 1] * .85 - N[:, 2] * .45 + .10) * ss(.36, .22, ax - .10 * ss(2.4, 1.9, z)) * ss(.95, 1.2, z) * (1 - ss(-1.12, -1.28, y)); under = ss(.35, .75, -N[:, 2]) * ss(.55, .8, y) * ss(.26, .14, ax) * ss(3.5, 3.0, y)
    sc = np.clip(front + under, 0, 1); C.set_attr(body, 'scute', sc); C.set_attr(body, 'under', under / np.maximum(front + under, 1e-6))


def get(ob, k): a = np.zeros(len(ob.data.vertices), np.float32); ob.data.attributes[k].data.foreach_get('value', a); return a.astype(float)


def relief(body):
    """plates down throat and belly, overlapping scales everywhere else: hand-sized over back, haunch and tail root, small on limbs and neck, beads on face and paws"""
    P = L.co(body); N = L.vnormals(body); x, y, z = P.T; ss = smoothstep; ax = np.abs(x); W = soft_bones(P, 4.0); own = lambda *k: sum(W[:, i] for i, b in enumerate(BN) if b.startswith(k))
    way = np.stack([(lambda d: d / np.linalg.norm(d))(b - a) for a, b in (SEG[k] for k in BN)]); trunk = [k in ('pelvis', 'spine_01', 'spine_02', 'neck_01', 'neck_02', 'neck_03', 'head', 'jaw') for k in BN]; way[trunk] *= -1      # scales lie from the nose to the tail and out along the limbs
    flow = W @ way; flow -= N * (flow * N).sum(1)[:, None]; flow /= np.linalg.norm(flow, axis=1)[:, None] + 1e-6
    face = get(body, 'headed'); gape = get(body, 'mouth'); sc = get(body, 'scute') * (1 - face); un = get(body, 'under'); inner = ss(.35, .75, -N[:, 2])
    paw = np.clip(own('ball') + ss(.40, .22, z) * own('foot') + own('lowerarm') * ss(.12, .02, np.minimum(*[np.linalg.norm(P - np.array(J['wrist_' + s]) - [0, -.10, -.02], axis=1) for s in 'lr']) - .06), 0, 1)
    size = .062 - .030 * own('neck', 'upperarm', 'lowerarm', 'calf', 'foot') - .036 * own('wing') - .034 * own('tail_05', 'tail_06', 'tail_07') - .016 * own('tail_03', 'tail_04') - .020 * inner; size = np.where(face > .4, .019, size); size = np.where(paw > .5, .024, size)
    size = np.clip(size * (1 + .25 * fbm(P, 31, 4, 2)), .016, .072); lev = np.array([.017, .026, .038, .056]); q = P + .10 * size[:, None] * np.stack([fbm(P, s, 14, 2) for s in (3, 7, 9)], 1)
    pick = np.abs(np.log(size[:, None] / lev[None])).argmin(1); h = np.zeros(len(P)); gap = np.zeros(len(P)); cr = np.full(len(P), .5); ch = np.full(len(P), .5); rub = np.zeros(len(P))
    for k, sz in enumerate(lev):
        i = pick == k
        if not i.any(): continue
        t, r, b = cells(q[i] - .30 * sz * 0, sz, flow[i], 2020 + k); rise = ss(0, .16 * sz, b); h[i] = .105 * sz * rise * (.30 + .95 * (t + .5) + .30 * (r[:, 0] - .5)) + .035 * sz * ss(.10 * sz, .34 * sz, b); gap[i] = 1 - ss(.01 * sz, .11 * sz, b); cr[i] = r[:, 0]; ch[i] = r[:, 1]; rub[i] = ss(.15, .45, t) * rise
    h *= 1 - .55 * inner; h *= 1 - .35 * face
    # belly plates: broad, slightly bowed, each lapping over the next
    s_ = np.where(un > .5, y / .125, (z + .62 * y + .55 * x * x - .012 * fbm(P, 41, 6, 2)) / .118); saw = s_ % 1.0; idn = np.floor(s_); lap = ss(0, .10, saw) * (.35 + .65 * (1 - saw)); rnd = np.modf(np.abs(np.sin(idn * 12.9898) * 43758.5))[0]
    hs = .024 * lap + .0022 * np.abs(fbm(P, 17, 46, 3)); gs = 1 - ss(.015, .085, saw); h = h * (1 - sc) + hs * sc; gap = gap * (1 - sc) + gs * sc; cr = cr * (1 - sc) + (.35 + .4 * rnd) * sc; rub = rub * (1 - sc) + sc * .5 * ss(.35, .12, saw)
    h *= 1 - gape; gap *= 1 - gape; L.set_co(body, P + N * h[:, None])
    up = N[:, 1] * .45 + N[:, 2] * .9; spine = own('spine', 'pelvis', 'neck', 'tail', 'head'); n = fbm(P, 51, 3.2, 3); along = np.where(z > 2.2, -y * 1.1 + z, y * 1.25 - z * .5)
    band = ss(.05, .55, np.sin(along * 6.283 / .46 + 1.6 * n)) * ss(-.15, .55, up) * spine * (1 - face); pale = ss(.55, .95, up + .12 * n) * spine * ss(.20, .06, ax) * (1 - .55 * band)
    band = np.clip(band * (1 - .6 * pale) + .55 * ss(.3, .9, n) * ss(.0, .6, N[:, 2] * .6 + ax) * own('thigh', 'upperarm', 'wing_01'), 0, 1)
    red = np.clip(ss(3.25, 3.85, y + .08 * n) + ss(.72, 1.0, (ax - .3) / 3.05 + .05 * n), 0, 1)
    for k, a in (('gap', gap), ('cellr', cr), ('cellh', ch), ('rubbed', rub), ('band', band * (1 - sc)), ('pale', pale), ('paw', paw), ('redtip', red), ('scute', sc)): C.set_attr(body, k, np.clip(a, 0, 1))


def build(chi, clo=None, tris=22000):
    """dense parts for the bake (collection chi) and, with clo, the game parts: [(object, bone | weights | None)]"""
    Jk, Rk, Ek, fin = flesh_graph(); body = C.graph_body('body', Jk, Ek, Rk, chi, voxel=0.0155, smooth=9); L.subsurf(body, 1); muscle(body); lo = []; hm = horn_mat(); em = eye_mat(); tm = B.tooth_mat(); mm = membrane_mat(); hi = [body]
    if clo:
        b_ = L.dup(body, 'body_lo', clo); b_.data.materials.clear(); P = L.co(b_); N = L.vnormals(b_); L.set_co(b_, P + N * (.004 + .010 * get(b_, 'scute'))[:, None]); L.mod(b_, 'DECIMATE', ratio=tris / L.tri_count(b_)); L.apply_mods(b_); L.clean_mesh(b_); L.fix_normals(b_); lo.append((b_, 'body'))
    L.subsurf(body, 1); print('DENSE', len(body.data.vertices)); relief(body); body.data.materials.append(hide_mat())

    def part(bone, mat, make, dense, light, base=None, tip=None, rings=0, grown=False):
        o = make(chi, dense); P = L.co(o)
        if base is not None: b = np.array(base, float); d = np.array(tip, float) - b; C.set_attr(o, 'along', np.clip((P - b) @ d / (d @ d), 0, 1))
        if rings: ridged(o, base, tip, rings)
        o.data.materials.append(mat); hi.append(o)
        if clo: lo.append((make(clo, light), ('skin', tuple(base)) if grown else bone))
    def horn(name, base, tip, r, bend, bone, rings=0, sharp=1.4, dense=(24, 64), light=(8, 9)): part(bone, hm, lambda c, n: C.cone(name, tuple(base), tuple(tip), r, c, bend=bend, nu=n[0], nv=n[1], sharp=sharp), dense, light, base, tip, rings, True)
    for s, sx in (('l', 1), ('r', -1)):
        hit = C.surface_hit(body, (0.5 * sx, -1.36, 3.19), (-sx, 0, 0)); ex = (hit[0][0] if hit else 0.14 * sx) - 0.010 * sx
        part('head', em, lambda c, n: C.ball('eye', (ex, -1.36, 3.188), 0.041, c, seg=n, squash=(0.8, 1, 0.85)), 32, 10)
        horn('horn', (0.095 * sx, -1.12, 3.25), (0.235 * sx, -0.60, 3.60), 0.058, (0.04 * sx, 0.05, 0.11), 'head', 22, light=(9, 12))
        for k, (hy, hz, ln) in enumerate(((-1.16, 3.06, .15), (-1.22, 2.98, .11), (-1.05, 3.02, .12))):                                    # a fringe of small spikes behind the jaw
            hit = C.surface_hit(body, (0.6 * sx, hy, hz), (-sx, 0, 0)); bx = (hit[0][0] if hit else .13 * sx) - .012 * sx; horn('spike', (bx, hy, hz), (bx + ln * .55 * sx, hy + ln * .85, hz + .02), .021, (0, 0, .01), 'neck_03' if k == 2 else 'head', 6, dense=(16, 30), light=(6, 5))
        for k in range(4):
            p, d = fin[('toe', s, k)]; d = d / np.linalg.norm(d); ln = (.20, .23, .20, .12)[k]; horn('claw', p - d * .012 + [0, 0, .012], p + d * ln + [0, 0, -.052 if k < 3 else -.068], (.044, .048, .044, .030)[k], (0, 0, .045), 'ball_' + s if k < 3 else 'foot_' + s, 9, dense=(20, 40))
            p, d = fin[('fin', s, k)]; d = d / np.linalg.norm(d); ln = (.115, .13, .115, .085)[k]; horn('fclaw', p - d * .008, p + d * ln + [0, 0, -.035], .025, (0, -.008, .022), 'lowerarm_' + s, 7, dense=(16, 32), light=(7, 7))
        ww = np.array(J['wwrist_' + s]); f1, f2, f3 = (np.array(J['f%d_%s' % (i, s)]) for i in (1, 2, 3)); body_pt = np.array([0.30 * sx, 0.50, 1.55]); el_ = np.array(J['welbow_' + s]); rt = np.array(J['wroot_' + s])
        edge = []                                                     # the line down the back where the wing skin grows out of the body
        for v in np.linspace(0, 1, 25):
            p = rt * (1 - v) + np.array([.20 * sx, .50, 1.50]) * v; hit = C.surface_hit(body, (p[0], 1.7, p[2]), (0, -1, 0)); q = (hit[0] if hit else p) - np.array([0, .022, 0]); m_ = float(smoothstep(0, .22, np.array([v]))[0]); edge.append(p * (1 - m_) + q * m_)
        edge = np.array(edge)
        for _ in range(6): edge[1:-1] = (edge[:-2] + 2 * edge[1:-1] + edge[2:]) / 4
        for k, (nm, a0, a1, b0, b1) in enumerate((('m1', ww, f1, ww, f2), ('m2', ww, f2, ww, f3), ('m3', ww, f3, rt, body_pt))):
            args = (a0 + (a1 - a0) * (0.02 if k < 2 else 0), a1, b0 + (b1 - b0) * (0.02 if k < 2 else 0), b1); pn = k + (0 if s == 'l' else 3)
            o, U, V = membrane('%s_%s' % (nm, s), *args, chi, True, pn, via=el_ if k == 2 else None, edge=edge if k == 2 else None); o.data.materials.append(mm); hi.append(o)
            if clo:
                o, U, V = membrane('%s_%s_lo' % (nm, s), *args, clo, False, pn, via=el_ if k == 2 else None, edge=edge if k == 2 else None); t = smoothstep(0, .16, V)      # its weights follow the spars it is sewn to
                if k < 2: w = {'wing_f%d_%s' % (k + 1, s): (1 - U) * t, 'wing_f%d_%s' % (k + 2, s): U * t, 'wing_02_' + s: 1 - t}
                else:
                    cut = np.linalg.norm(el_ - ww) / (np.linalg.norm(el_ - ww) + np.linalg.norm(rt - el_)); q = smoothstep(cut - .18, cut + .18, U); at = smoothstep(.86, 1.0, U) * .5; low = smoothstep(.05, .9, V); f = U ** 1.2
                    w = {'wing_f3_' + s: (1 - f) * low, 'wing_02_' + s: (1 - low) * (1 - q), 'wing_01_' + s: (1 - low) * q * (1 - at), 'spine_02': (1 - low) * q * at + low * f * .35, 'spine_01': low * f * .65}
                    w['skin'] = smoothstep(.72, .97, U)
                lo.append((o, w))
        horn('wclaw', ww, ww + np.array([0.08 * sx, -0.22, 0.2]), 0.038, (0, -0.05, 0.05), 'wing_02_' + s, 9)
    pts = np.array([J[k] for k in ('head', 'neck3', 'neck2', 'neck1', 'chest', 'belly', 'pelvis', 'tail1', 'tail2', 'tail3', 'tail4')], float); cum = np.r_[0, np.cumsum(np.linalg.norm(np.diff(pts, axis=0), axis=1))]
    for k in range(30):                                            # the crest: flat blades from the crown down neck and back, dying out along the tail
        t_ = k / 29; at = cum[-1] * t_; p = np.array([np.interp(at, cum, pts[:, i]) for i in range(3)]); i = min(np.searchsorted(cum, at, 'right') - 1, len(pts) - 2); d = pts[i + 1] - pts[i]; d /= np.linalg.norm(d); up = np.array([0, -d[2], d[1]]); up = up if up[1] * .6 + up[2] > 0 else -up
        hit = C.surface_hit(body, p + up * 1.2 + [0, 0, 0], -up, 1.3)
        if not hit: continue
        b0 = hit[0] - up * .03; ln = .075 + .135 * math.sin(math.pi * min(1, t_ * 1.25 + .06)) if t_ < .75 else .13 - .28 * (t_ - .75); wob = .012 * math.sin(k * 2.4)
        w = soft_bones(b0[None], 4.0)[0]; horn('spine', b0, b0 + up * ln + d * ln * .75 + [wob, 0, 0], .034 + .012 * math.sin(math.pi * t_), tuple(up * ln * .22), {BN[j]: float(w[j]) for j in np.argsort(-w)[:3]}, 6, dense=(16, 32), light=(6, 6))
    e6, e7 = np.array(J['tail6']), np.array(J['tail7']); d = (e7 - e6) / np.linalg.norm(e7 - e6); rows = [(*(e7 + d * a), w_, .7 * w_ if a < 0 else .016 + .2 * w_ * (a < .1), 2.0) for a, w_ in ((-.10, .027), (.0, .034), (.07, .085), (.15, .078), (.26, .034), (.36, .004))]      # the raw red spearhead of the tail
    def barb(c, n): return L.sweep('barb', rows, nu=n[0], nv=n[1], c=c, up=(0, -.5, .85), cap=.2)
    part('tail_07', None, barb, (48, 90), (10, 12)); o = hi[-1]; P = L.co(o); N = L.vnormals(o); L.set_co(o, P + N * (.005 * fbm(P, 61, 26, 3))[:, None]); C.set_attr(o, 'redtip', np.ones(len(P))); C.set_attr(o, 'cellr', .5 + .3 * fbm(P, 63, 30, 2)); C.set_attr(o, 'cellh', np.full(len(P), .5)); o.data.materials.clear(); o.data.materials.append(body.data.materials[0])
    part('jaw', flesh_mat(), lambda c, n: L.sweep('tongue', [(0, -1.36, 2.915, .030, .014, 2), (0, -1.48, 2.905, .036, .014, 2), (0, -1.60, 2.880, .030, .011, 2), (0, -1.70, 2.862, .012, .006, 2)], nu=n[0], nv=n[1], c=c), (24, 40), (8, 8))
    for k in range(9):
        for sx in (1, -1):
            big = 1.35 if k in (5, 7) else 1.0
            ty = -1.49 - k * 0.030; tz = 3.0 - k * 0.0112 - 0.024 * float(smoothstep(-1.67, -1.58, np.array([ty]))[0]); hit = C.surface_hit(body, (0.4 * sx, ty, tz), (-sx, 0, 0)); tx = (hit[0][0] if hit else 0.08 * sx) - 0.011 * sx
            part('head', tm, lambda c, n: C.cone('tooth', (tx, ty, tz), (tx * 1.03, ty + .006, tz - 0.052 * big), 0.0115 * big, c, bend=(0, -.004, 0), nu=n[0], nv=n[1]), (12, 16), (5, 5))
    for k in range(7):                                             # the lower jaw hangs open: its own row of teeth
        for sx in (1, -1):
            ty = -1.51 - k * 0.030; tz = 2.875 - k * 0.0103 + 0.010 * float(smoothstep(-1.67, -1.58, np.array([ty]))[0]); hit = C.surface_hit(body, (0.4 * sx, ty, tz), (-sx, 0, 0)); tx = (hit[0][0] if hit else 0.07 * sx) - 0.011 * sx
            part('jaw', tm, lambda c, n: C.cone('tooth', (tx, ty, tz - 0.005), (tx * 1.03, ty + .004, tz + 0.043), 0.0105, c, nu=n[0], nv=n[1]), (12, 16), (5, 5))
    return hi, lo


# ---------------------------------------------------------------------------------------------- game mesh
def neighbours(o):
    n = len(o.data.vertices); e = np.zeros(len(o.data.edges) * 2, int); o.data.edges.foreach_get('vertices', e); return e.reshape(-1, 2), np.maximum(np.bincount(e, minlength=n), 1)[:, None]


def skin(o, w, B_=None):
    """weights: the body from the bones' distance, then spread over the mesh so hips and shoulders bend like flesh; a part goes with its bone, a wing skin with its spars"""
    n = len(o.data.vertices)
    if isinstance(w, str) and w == 'body':
        W = soft_bones(L.co(o), 5.0); e, deg = neighbours(o)
        for _ in range(34): S = np.zeros_like(W); np.add.at(S, e[:, 0], W[e[:, 1]]); np.add.at(S, e[:, 1], W[e[:, 0]]); W = .45 * W + .55 * S / deg
    else:
        W = np.zeros((n, len(BN))); near = lambda q, k: np.mean([B_[1][i] for _, i, _ in B_[0].find_n(q, k)], 0)
        if isinstance(w, tuple): W[:] = near(w[1], 10)
        else:
            for b, v in ({w: 1.0} if isinstance(w, str) else w).items():
                if b != 'skin': W[:, BN.index(b)] = v
            if not isinstance(w, str) and 'skin' in w: P = L.co(o); S = np.array([near(q, 5) for q in P]); at = np.asarray(w['skin'])[:, None]; W = W / np.maximum(W.sum(1, keepdims=True), 1e-9) * (1 - at) + S * at
    i = np.argsort(-W, 1)[:, :4]; q = np.take_along_axis(W, i, 1); q[q < .012] = 0; q /= q.sum(1, keepdims=True); G = [o.vertex_groups.new(name=b) for b in BN]
    for v in range(n):
        for k in range(4):
            if q[v, k] > 0: G[i[v, k]].add([v], float(q[v, k]), 'REPLACE')
    return BN, W


BLOCK = [('trunk', ('pelvis', 'spine_01', 'spine_02'), (0, -1, .2)), ('neck', ('neck_01', 'neck_02', 'neck_03'), (0, -.7, -.7)), ('head', ('head', 'jaw'), (1, 0, 0)), ('tailA', ('tail_01', 'tail_02', 'tail_03'), (0, 0, 1)), ('tailB', ('tail_04', 'tail_05', 'tail_06', 'tail_07'), (0, 0, 1))]
for _s in 'lr': BLOCK += [('th' + _s, ('thigh_' + _s,), (1 if _s == 'l' else -1, 0, 0)), ('ca' + _s, ('calf_' + _s,), (0, -1, 0)), ('fo' + _s, ('foot_' + _s, 'ball_' + _s), (0, 0, 1)), ('ua' + _s, ('upperarm_' + _s,), (0, -1, 0)), ('la' + _s, ('lowerarm_' + _s,), (0, 0, 1)),
                          ('w1' + _s, ('wing_01_' + _s,), (0, -1, 0)), ('w2' + _s, ('wing_02_' + _s,), (0, -1, 0))] + [('f%d%s' % (k, _s), ('wing_f%d_%s' % (k, _s),), (0, -1, 0)) for k in (1, 2, 3)]


def unwrap_body(o, W):
    """two pieces for every block of the body (the automatic unwrap made fifteen hundred crumbs and wasted most of the map)"""
    me = o.data; V = L.co(o); F = [list(p.vertices) for p in me.polygons]; FC = np.array([V[f].mean(0) for f in F]); BW = np.stack([W[:, [BN.index(b) for b in bs]].sum(1) for _, bs, _ in BLOCK], 1); Wf = np.array([BW[f].mean(0) for f in F]); ed = {}
    FN = np.zeros(len(F) * 3); me.polygons.foreach_get('normal', FN); FN = FN.reshape(-1, 3)
    for i, p in enumerate(me.polygons):
        for k in p.edge_keys: ed.setdefault(k, []).append(i)
    nb = [[] for _ in F]
    for k, f in ed.items():
        if len(f) == 2: nb[f[0]].append(f[1]); nb[f[1]].append(f[0])
    for _ in range(8): Wf = np.array([Wf[i] * .4 + .6 * Wf[nb[i]].mean(0) if nb[i] else Wf[i] for i in range(len(F))])
    blk = Wf.argmax(1); half = np.zeros(len(F))
    for k, (_, bs, d) in enumerate(BLOCK):
        a, b = SEG[bs[0]][0], SEG[bs[-1]][1]; u = (b - a) / np.linalg.norm(b - a); d = np.array(d, float); d /= np.linalg.norm(d); i = blk == k
        if BLOCK[k][0][:2] not in ('fo', 'la', 'he', 'tr'): d -= u * (d @ u); d /= np.linalg.norm(d)
        half[i] = FN[i] @ d
        if BLOCK[k][0] == 'head': half[i] = np.sign(FC[i, 0]) * .5
    for _ in range(10): half = np.array([half[i] * .5 + .5 * np.mean(half[nb[i]]) if nb[i] and BLOCK[blk[i]][0] != 'head' else half[i] for i in range(len(F))])
    lab = blk * 2 + (half > 0)
    for _ in range(25):
        seen = np.full(len(F), -1); comps = []
        for i in range(len(F)):
            if seen[i] >= 0: continue
            c = [i]; seen[i] = len(comps)
            for j in c:
                for t in nb[j]:
                    if seen[t] < 0 and lab[t] == lab[i]: seen[t] = len(comps); c.append(t)
            comps.append(c)
        small = [c for c in comps if len(c) < 60]
        if not small: break
        for c in small:
            q = [lab[t] for j in c for t in nb[j] if lab[t] != lab[c[0]]]
            if q: lab[c] = max(set(q), key=q.count)
    print('BODY pieces', len(comps), sorted(len(c) for c in comps))
    for l in list(me.uv_layers): me.uv_layers.remove(l)
    me.uv_layers.new(name='UVMap')
    for e in me.edges: f = ed.get(tuple(sorted(e.vertices)), []); e.use_seam = bool(len(f) != 2 or lab[f[0]] != lab[f[1]])
    L.activate(o); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=.002); bpy.ops.uv.select_all(action='SELECT'); bpy.ops.uv.minimize_stretch(iterations=60); bpy.ops.object.mode_set(mode='OBJECT')
    uv = np.zeros(len(me.loops) * 2); me.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)      # each piece its true size, then the face twice as dense as the rest
    for c in comps:
        li = np.concatenate([np.array(me.polygons[i].loop_indices) for i in c]); a3 = sum(me.polygons[i].area for i in c); a2 = 0
        for i in c: q = uv[list(me.polygons[i].loop_indices)]; a2 += abs(np.dot(q[:, 0], np.roll(q[:, 1], 1)) - np.dot(q[:, 1], np.roll(q[:, 0], 1))) / 2
        k = math.sqrt(a3 / max(a2, 1e-12)); nme = BLOCK[lab[c[0]] // 2][0]; uv[li] = (uv[li] - uv[li].mean(0)) * k * {'head': 2.0, 'neck': 1.15, 'trunk': 1.1}.get(nme, 1.0)
    me.uv_layers.active.data.foreach_set('uv', uv.ravel())


def unwrap_part(o):
    """a cone or a ball keeps its own round-and-along map in true proportions; a wing skin is laid flat"""
    me = o.data; s = 1.0
    if o.get('uvw'):
        L.activate(o); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT'); bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=.0); bpy.ops.object.mode_set(mode='OBJECT'); s = .92
    elif not me.uv_layers: L.smart_uv(o, 80, .01)
    uv = np.zeros(len(me.loops) * 2); me.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2); P = L.co(o)
    if o.name.startswith(('horn', 'spike', 'claw', 'fclaw', 'wclaw', 'spine', 'tooth', 'barb', 'tongue')):
        ln = np.linalg.norm(P.max(0) - P.min(0)); g = sum(p.area for p in me.polygons) / ln; uv *= [g, ln]; s = 1.25
    else:
        a3 = sum(p.area for p in me.polygons); a2 = 0
        for p in me.polygons: q = uv[list(p.loop_indices)]; a2 += abs(np.dot(q[:, 0], np.roll(q[:, 1], 1)) - np.dot(q[:, 1], np.roll(q[:, 0], 1))) / 2
        uv *= math.sqrt(a3 / max(a2, 1e-12)); s = 2.0 if o.name.startswith('eye') else s
    me.uv_layers.active.data.foreach_set('uv', (uv * s).ravel()); me.uv_layers.active.name = 'UVMap'


def game_mesh(lo, asset, c):
    from mathutils.kdtree import KDTree
    B_ = None
    for o, w in lo:                                                   # the body comes first: what grows out of it takes its weights
        bn, W = skin(o, w, B_)
        if B_ is None:
            P = L.co(o); t = KDTree(len(P)); [t.insert(q, i) for i, q in enumerate(P)]; t.balance(); B_ = (t, W)
        unwrap_body(o, W) if isinstance(w, str) and w == 'body' else unwrap_part(o)
        for a in list(o.data.attributes):
            if a.name in ('scute', 'mouth', 'headed', 'under'): o.data.attributes.remove(a)
    ob = L.join([o for o, _ in lo], asset); ob.name = ob.data.name = asset; import bmesh
    bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.triangulate(bm, faces=bm.faces); bm.to_mesh(ob.data); bm.free(); ob.data.polygons.foreach_set('use_smooth', [True] * len(ob.data.polygons)); L.pack_uv(ob, margin=.0022, average=False)
    me = ob.data; uv = np.zeros(len(me.loops) * 2); me.uv_layers.active.data.foreach_get('uv', uv); T = uv.reshape(-1, 3, 2); a = ((T[:, 1, 0] - T[:, 0, 0]) * (T[:, 2, 1] - T[:, 0, 1]) - (T[:, 1, 1] - T[:, 0, 1]) * (T[:, 2, 0] - T[:, 0, 0])) / 2
    print('GAME MESH', L.tri_count(ob), 'map used %.3f' % np.abs(a).sum(), 'texels per cm2 %.1f' % (np.abs(a).sum() * 4096 ** 2 / sum(p.area for p in me.polygons) / 1e4), 'uv', uv.min().round(3), uv.max().round(3), 'layers', len(me.uv_layers)); return ob


WEAK = 'Muscle, folds and scales are modelled by rule, not sculpted by hand; no Physics Asset. The scale of the body comes from the sprite: 3.4 m at the head, 6.7 m wingspan.'


def main(mode):
    L.reset(); asset = 'SK_Dragon_PR'; outdir = os.environ.get('DINK_DRAGON_OUT') or os.path.join(L.UNC, 'dragon', 'Dragon'); rev = os.environ.get('DINK_DRAGON_REVIEW') or L.REVIEW; hi, lo = build(L.coll('Source_Hi'), L.coll('Game_Parts') if mode != 'review' else None)
    R_ = L.review_setup(ground='forrest_ground_01', ground_scale=0.35, exposure=-5.0, ground_size=60); q = int(os.environ.get('DINK_DRAGON_SPP', '96'))

    def shots(obs, tag, d):
        L.shot(R_, os.path.join(d, '%s_beauty.png' % tag), obs, az=40, el=8, fill=1.35, lens=50, spp=q, dz=-0.2)
        L.shot(R_, os.path.join(d, '%s_close.png' % tag), center=(0, -1.2, 3.0), radius=0.9, az=48, el=2, fill=0.9, lens=85, res=(1000, 800), spp=q, fstop=8)
        L.shot(R_, os.path.join(d, '%s_back.png' % tag), obs, az=205, el=14, fill=1.35, lens=50, res=(1000, 750), spp=q, dz=-0.2)
        if tag != 'render': L.shot(R_, os.path.join(d, '%s_legs.png' % tag), center=(0, -0.1, 0.8), radius=0.95, az=52, el=8, fill=0.95, lens=70, res=(1000, 800), spp=q)
    if mode == 'review': shots(hi, 'Dragon_hi', rev); return
    ob = game_mesh(lo, asset, L.coll(asset)); arm = C.make_armature(asset + '_Armature', J, BONES, L.coll(asset))
    if mode == 'mesh': L.save_blend(os.path.join(rev, 'mesh.blend')); return
    PX = int(os.environ.get('DINK_DRAGON_PX', '4096')); ids = L.origin_ids(['dragon'])
    C.finish_creature(asset, 'creature', ob, hi, arm, outdir, PX, families=['dragon', '202-208 foes/dragon/f2-w'], origin=ids,
                      dresses='dragon standing upright on its hind legs, 3.4 m at the head with a 6.7 m wingspan: rust-brown overlapping scales with dark bands and a pale crest line, plated belly, muscled haunches, long clawed toes, horned head with red eyes, wing skins that go from green through pink to raw red at tip and edge (202-208)',
                      weaknesses=WEAK, script=SCRIPT + ' final', extrude=0.022, maxdist=0.055, rigid=True, extra={'contact_crop': 0.95})
    m = ob.data.materials[0]; nt = m.node_tree; bs = next(n for n in nt.nodes if n.type == 'BSDF_PRINCIPLED')      # the blue channel is the wing skin's translucency, not metal
    for l in list(bs.inputs['Metallic'].links): nt.links.remove(l)
    bs.inputs['Metallic'].default_value = 0.0
    import json; mf = os.path.join(outdir, 'manifest.json'); d = json.load(open(mf)); d['rig']['weights'].update(method='distance to the bones in units of limb thickness, spread over the mesh; wing skins follow the spars they are sewn to', max_influences=4); d['textures'][2]['channels'] = 'R occlusion, G roughness, B light let through by the wing skin (not metallic)'; json.dump(d, open(mf, 'w'), indent=1)
    shots([ob], 'render', outdir)
    C.pose(arm, {'tail_02': (0, 0, 16), 'tail_03': (0, 0, 20), 'tail_04': (0, 0, 20), 'neck_01': (0, 0, -14), 'neck_02': (0, 0, -12), 'head': (12, 0, -10), 'wing_01_l': (0, 22, 0), 'wing_01_r': (0, -22, 0), 'thigh_l': (-20, 0, 0), 'calf_l': (18, 0, 0), 'upperarm_l': (-30, 0, 0)})
    L.shot(R_, os.path.join(outdir, 'render_pose.png'), [ob], az=40, el=8, fill=1.35, lens=50, res=(1000, 750), spp=q, dz=-0.2); C.pose(arm, {})
    for o in list(L.coll('Source_Hi').objects): bpy.data.objects.remove(o)                    # two million points this script makes again: not worth keeping in the file
    for o in list(L.coll('Game_Parts').objects): bpy.data.objects.remove(o)
    bpy.data.orphans_purge(do_recursive=True); L.save_blend()


if __name__ == '__main__':
    a = L.args(); main(a[0] if a else 'review')
