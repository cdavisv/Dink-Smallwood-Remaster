"""dragon (202-208 foes/dragon/f2-w): an upright, long-necked dragon with membrane wings, about 3.4 m at the head.

    tools/bl.sh build_dragon.py [review|final]
"""
import bpy, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pplib as L
import creature as C
import build_bonca as B
import build_slayer as S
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


def hide_mat():
    """the brown scaled hide of 202 (the first build was orange-tan): dark saddle along the back, pale plated belly"""
    t = NT('hide'); scute = t.attr('scute'); n1 = t.noise(4, 5, 0.65); n2 = t.noise(26, 4, 0.6, distortion=0.6); nz = t.sep(t.gnormal)[2]
    cell = t.voronoi(95, feature='DISTANCE_TO_EDGE'); cv = t.sep(t.voronoi(95, out='Color')); edge = t.ramp(cell, [(0.0, 1.0), (0.1, 0.0)])
    base = t.ramp(n1, [(0.25, (0.045, 0.019, 0.008)), (0.55, (0.105, 0.046, 0.016)), (0.85, (0.20, 0.098, 0.034))]); base = t.hsv(base, v=t.maprange(cv[0], 0, 1, 0.7, 1.3), h=t.maprange(cv[1], 0, 1, 0.485, 0.515))
    back = t.maprange(nz, 0.2, 0.9, 0.0, 1.0, interp='SMOOTHSTEP'); base = t.mix(t.math('MULTIPLY', back, 0.6), base, t.mix(n2, (0.024, 0.010, 0.006), (0.06, 0.024, 0.010)))
    base = t.mix(t.math('MULTIPLY', scute, 0.9), base, t.mix(n2, (0.30, 0.20, 0.085), (0.52, 0.40, 0.19)))
    ao = t.ao(0.07, 12); base = t.mix(t.math('MULTIPLY', t.ramp(ao, [(0.35, 1.0), (0.8, 0.0)]), 0.7), base, (0.02, 0.012, 0.008)); base = t.mix(t.math('MULTIPLY', edge, 0.55), base, (0.018, 0.01, 0.006))
    rough = t.mixf(n2, 0.36, 0.56); rough = t.math('ADD', rough, t.math('MULTIPLY', edge, 0.3))
    h = t.math('ADD', t.math('MULTIPLY', t.ramp(cell, [(0.0, 0.0), (0.3, 1.0)]), 0.8), t.math('MULTIPLY', t.noise(300, 3, 0.6), 0.2))
    mouth = t.attr('mouth'); base = t.mix(t.math('MULTIPLY', mouth, 0.95), base, t.mix(n2, (0.050, 0.006, 0.006), (0.150, 0.024, 0.020))); rough = t.mixf(mouth, rough, 0.22)
    t.set(base=base, rough=rough, normal=t.bump(t.noise(40, 4, 0.65, distortion=0.8), 0.3, 0.008, normal=t.bump(h, 0.9, 0.004)), spec=0.6); return t.mat


def eye_mat():
    """a reptile's eye: ember iris, darker at its rim, with an upright slit (the balls look to the sides: the slit lies in the normal's y)"""
    t = NT('dragon_eye'); q = t.sep(t.gnormal); n = t.noise(160, 3, 0.7); ax = t.math('ABSOLUTE', q[0]); ay = t.math('ABSOLUTE', t.math('ADD', q[1], 0.12))
    iris = t.mix(n, (0.62, 0.17, 0.015), (0.42, 0.035, 0.008)); base = t.mix(t.ramp(ax, [(0.62, 0.0), (0.74, 1.0)]), (0.035, 0.008, 0.006), iris)
    slit = t.math('MULTIPLY', t.ramp(t.math('ADD', ay, t.math('MULTIPLY', t.math('ABSOLUTE', q[2]), 0.16)), [(0.10, 1.0), (0.15, 0.0)]), t.ramp(ax, [(0.70, 0.0), (0.76, 1.0)])); base = t.mix(slit, base, (0.002, 0.002, 0.002))
    t.set(base=base, rough=0.06, coat=1.0, coat_rough=0.02); return t.mat


def membrane_mat():
    """Wing skin from its own UV (u from the leading finger to the trailing one, v from the wrist to the free edge). 204: thin green skin
    that goes pink and red towards the trailing edge. Thin skin shows what runs in it: a few thick vessels fan out from the wrist and
    fork, a fine net lies between them, and the skin itself is stretched leather with creases along the pull."""
    t = NT('membrane'); uv = t.sep(t.uv); u = uv[0]; v = uv[1]; n = t.noise(1.0, 5, 0.65, vec=t.comb(t.math('MULTIPLY', u, 5.0), t.math('MULTIPLY', v, 8.0), 0.0)); n2 = t.noise(90, 3, 0.6)
    wob = t.math('MULTIPLY', t.math('SUBTRACT', t.noise(1.0, 3, 0.5, vec=t.comb(t.math('MULTIPLY', u, 2.5), t.math('MULTIPLY', v, 5.0), 3.0)), 0.5), 0.10)
    # main vessels: lines of constant u that wander and fork (a second family at twice the count starts half way out)
    uu = t.math('ADD', u, t.math('MULTIPLY', wob, t.math('ADD', 0.3, v)))
    ray1 = t.ramp(t.math('ABSOLUTE', t.math('SUBTRACT', t.math('FRACT', t.math('MULTIPLY', uu, 4.0)), 0.5)), [(0.0, 1.0), (0.035, 0.75), (0.085, 0.0)])
    ray2 = t.math('MULTIPLY', t.ramp(t.math('ABSOLUTE', t.math('SUBTRACT', t.math('FRACT', t.math('ADD', t.math('MULTIPLY', uu, 8.0), 0.25)), 0.5)), [(0.0, 1.0), (0.05, 0.6), (0.11, 0.0)]), t.maprange(v, 0.35, 0.6, 0.0, 0.8))
    net = t.ramp(t.voronoi(1.0, vec=t.comb(t.math('MULTIPLY', uu, 16.0), t.math('MULTIPLY', v, 11.0), 0.0), feature='DISTANCE_TO_EDGE'), [(0.0, 1.0), (0.045, 0.0)])
    fine = t.ramp(t.voronoi(1.0, vec=t.comb(t.math('MULTIPLY', uu, 46.0), t.math('MULTIPLY', v, 30.0), 1.0), feature='DISTANCE_TO_EDGE'), [(0.0, 1.0), (0.06, 0.0)])
    vein = t.math('MAXIMUM', t.math('MAXIMUM', ray1, ray2), t.math('MAXIMUM', t.math('MULTIPLY', net, 0.75), t.math('MULTIPLY', fine, 0.28)))
    base = t.ramp(n, [(0.25, (0.075, 0.125, 0.060)), (0.55, (0.150, 0.230, 0.110)), (0.85, (0.270, 0.340, 0.170))])
    red = t.maprange(t.math('ADD', v, t.math('MULTIPLY', t.math('SUBTRACT', n, 0.5), 0.35)), 0.52, 1.0, 0.0, 1.0, interp='SMOOTHSTEP')
    base = t.mix(t.math('MULTIPLY', red, 0.85), base, t.mix(n2, (0.300, 0.110, 0.085), (0.520, 0.200, 0.150)))                                        # pink, then raw red at the edge
    base = t.mix(t.maprange(v, 0.93, 1.0, 0.0, 0.7), base, (0.230, 0.040, 0.030))
    base = t.mix(t.math('MULTIPLY', vein, 0.72), base, t.mix(red, (0.030, 0.050, 0.022), (0.110, 0.022, 0.020)))                                      # vessels: dark green in the green, dark red in the pink
    spar = t.ramp(t.math('MINIMUM', u, t.math('SUBTRACT', 1.0, u)), [(0.0, 1.0), (0.05, 0.0)]); base = t.mix(t.math('MULTIPLY', spar, 0.7), base, (0.060, 0.034, 0.016))  # the skin thickens and browns onto the finger
    crease = t.noise(1.0, 3, 0.6, vec=t.comb(t.math('MULTIPLY', uu, 70.0), t.math('MULTIPLY', v, 3.0), 0.0)); pore = t.noise(700, 2, 0.5, vec=t.comb(t.math('MULTIPLY', u, 1.0), t.math('MULTIPLY', v, 1.6), 0.0))
    h = t.math('ADD', t.math('ADD', t.math('MULTIPLY', t.math('MAXIMUM', ray1, ray2), 1.6), t.math('MULTIPLY', net, 0.8)), t.math('ADD', t.math('MULTIPLY', crease, 0.7), t.math('MULTIPLY', pore, 0.2)))
    t.set(base=base, rough=t.mixf(t.math('MULTIPLY', vein, 0.6), t.mixf(n, 0.42, 0.60), 0.34), normal=t.bump(h, 0.7, 0.004), sss=0.15, sss_scale=0.03); return t.mat


MEMBRANE_THICK = 0.004


def membrane(name, a0, a1, b0, b1, c, hi, sag=0.24, thick=None, sign=1.0, via=None):
    """Skin stretched between two spars (a0 -> a1 and b0 -> b1). It is not a flat sheet: the free edge is drawn back in a scallop between
    the finger tips, the panel bellies like a sail (out of its own plane, most in the middle), and it creases along the pull near the edge.
    hi: a thin closed shell for the bake. Game mesh: ONE surface (the material is two-sided), so nothing can cut through itself.
    via: a joint the upper edge bends round (the elbow, for the skin between arm, last finger and flank: it hangs from the whole arm)."""
    a0, a1, b0, b1 = (np.array(p, float) for p in (a0, a1, b0, b1)); nu, nv = (72, 72) if hi else (14, 12)
    nrm = np.cross(a1 - a0 + b1 - b0, (b0 + b1) - (a0 + a1)); nrm /= np.linalg.norm(nrm) + 1e-9
    if nrm[1] < 0: nrm = -nrm                                                       # bellies backwards (the dragon faces -Y: the wings cup the air in front)

    if via is not None: via = np.array(via, float); ue = np.linalg.norm(via - a0) / (np.linalg.norm(via - a0) + np.linalg.norm(b0 - via)); bend = via - (a0 * (1 - ue) + b0 * ue)

    def fn(U, V):
        A = a0[None] * (1 - V[:, None]) + a1[None] * V[:, None]; Bp = b0[None] * (1 - V[:, None]) + b1[None] * V[:, None]; P = A * (1 - U[:, None]) + Bp * U[:, None]
        if via is not None: P = P + bend[None] * (np.where(U < ue, U / ue, (1 - U) / (1 - ue)) * (1 - V) ** 2)[:, None]
        pull = sag * np.sin(np.pi * U) ** 0.8 * V ** 1.6                              # the free edge sags back towards the wrist
        d = (a0 + b0) / 2 - P; d /= np.linalg.norm(d, axis=1)[:, None] + 1e-9; span = np.linalg.norm(a1 - b1); wide = np.linalg.norm(A - Bp, axis=1)
        P = P + d * (pull * span)[:, None]
        belly = 0.20 * wide * np.sin(np.pi * U) ** 1.2 * (0.35 + 0.65 * np.sin(np.pi * np.clip(V, 0, 1) ** 0.8))            # a sail between two spars
        if via is not None: belly = 0.55 * belly * np.clip(V / 0.2, 0, 1) ** 0.7                                                   # wide, and sewn to the arm along its upper edge
        fold = 0.012 * span * np.sin(np.pi * U) * V ** 2 * np.sin(U * 31.0 + 2.0 * np.sin(V * 5.0))                              # slack creases towards the edge
        P = P + nrm[None] * (belly + fold)[:, None]; P[:, 2] -= 0.03 * span * np.sin(np.pi * U) * V
        return P
    ob = L.grid_surface(name, fn, nu, nv, c, closed_u=False)
    if hi: L.mod(ob, 'SOLIDIFY', thickness=thick or MEMBRANE_THICK, offset=0.0); L.apply_mods(ob)
    L.fix_normals(ob); return ob


def ridged(ob, base, tip, n):
    """horn growth: rings round the core, crowded and deep at the base, fading to a smooth tip, and long grooves down its length"""
    b = np.array(base, float); ax = np.array(tip, float) - b; ln = np.linalg.norm(ax); ax /= ln; P = L.co(ob); t = np.clip((P - b) @ ax / ln, 0, 1); rad = P - (b + np.outer(t * ln, ax)); r = np.linalg.norm(rad, axis=1) + 1e-9
    ang = np.arctan2(rad @ np.cross(ax, [0.3, 0.5, 0.8]), rad @ np.cross(ax, np.cross(ax, [0.3, 0.5, 0.8])))
    k = 1.0 + (1 - t) ** 1.5 * (0.085 * np.sin(n * 6.283 * t ** 0.7 + 0.6 * np.sin(ang * 2)) ** 3 + 0.03 * np.sin(ang * 9 + 4 * t)); assert np.isfinite(k).all(), 'ridged: not a number'; L.set_co(ob, b + np.outer(t * ln, ax) + rad * k[:, None])


def build_hi(c, hi=True, sheets=None, lc=None):
    Jk = dict(J); Rk = dict(R); Ek = []
    for a_, b_ in E:                                              # wing fingers are bones under skin: a knuckle a third and two thirds along, a swollen wrist
        if a_.startswith('wwrist_') and b_[:2] in ('f1', 'f2', 'f3'):
            pa, pb = np.array(J[a_]), np.array(J[b_]); prev = a_
            for k, tt in enumerate((0.36, 0.70)):
                nm = '%s_k%d' % (b_, k); Jk[nm] = tuple(pa * (1 - tt) + pb * tt + np.array([0, 0, 0.035 * (1 - tt)])); Rk[nm] = (0.050, 0.036)[k]; Ek.append((prev, nm)); prev = nm
            Ek.append((prev, b_))
        else:
            Ek.append((a_, b_))
    for s in 'lr': Rk['wwrist_' + s] = 0.078; Rk['welbow_' + s] = 0.098
    body = C.graph_body('body', Jk, Ek, Rk, c, voxel=0.016, smooth=12); L.subsurf(body, 1)
    P = L.co(body); N = L.vnormals(body); x, y, z = P[:, 0], P[:, 1], P[:, 2]
    # belly scutes: broad overlapping plates down the front of neck, chest and belly, and under the tail
    front = smoothstep(0.25, 0.75, -N[:, 1] * 0.8 - N[:, 2] * 0.45 + 0.15) * smoothstep(0.34, 0.2, np.abs(x)) * smoothstep(0.9, 1.2, z) * (1 - smoothstep(-1.2, -1.35, y))
    under = smoothstep(0.3, 0.8, -N[:, 2]) * smoothstep(0.6, 0.9, y) * smoothstep(0.25, 0.12, np.abs(x)); s_ = z + 0.6 * y; saw = (s_ / 0.11) % 1.0; saw2 = (y / 0.12) % 1.0
    scute = np.clip(front + under, 0, 1); step = front * (saw ** 1.5) + under * (saw2 ** 1.5)
    lump = 0.010 * fbm(P, 11, 5, 3) - 0.007 * (1 - np.abs(fbm(P, 13, 12, 3))) ** 3 + 0.002 * np.abs(fbm(P, 17, 50, 2))
    # the face (28 Dec 2026): a heavy brow over the eye, lids round it, the bone under the eye, the jaw muscle, raised nostrils with holes
    side = smoothstep(0.02, 0.05, np.abs(x)); face = np.zeros(len(P))
    def seg(p0, p1, r):
        q0, q1 = np.array(p0, float), np.array(p1, float); d = q1 - q0; q = P[:, 1:] - q0; t = np.clip(q @ d / (d @ d), 0, 1); return np.exp(-(((q - t[:, None] * d) ** 2).sum(1)) / (r * r)) * np.sin(np.pi * (0.2 + 0.6 * t))
    face += 0.036 * seg((-1.24, 3.262), (-1.47, 3.205), 0.026) * side + 0.016 * seg((-1.30, 3.135), (-1.66, 3.02), 0.028) * side + 0.026 * seg((-1.17, 3.10), (-1.32, 3.00), 0.055) * side
    de = np.hypot(y + 1.36, z - 3.19); face += side * (0.013 * np.exp(-((de - 0.043) / 0.012) ** 2) - 0.010 * smoothstep(0.036, 0.024, de))
    dn = np.hypot(np.hypot(y + 1.775, z - 2.990), 0.8 * (np.abs(x) - 0.048)); face += 0.012 * np.exp(-((dn - 0.026) / 0.011) ** 2) - 0.022 * smoothstep(0.018, 0.006, dn)
    # the mouth is cut back to the last tooth: a wedge that closes at the corner under the eye, a lip on either side, raw flesh inside
    mt = np.clip((-1.39 - y) / 0.25, 0, 1.2); mz = 2.968 - 0.33 * (-1.39 - y); half = 0.004 + 0.030 * mt; dz_ = np.abs(z - mz); on = smoothstep(-1.385, -1.41, y) * smoothstep(-1.73, -1.66, y) * smoothstep(0.03, 0.05, np.abs(x)) * smoothstep(0.35, 0.65, np.abs(N[:, 0]) + 0.35 * mt)
    gape = on * smoothstep(half + 0.005, half - 0.005, dz_); face += -0.050 * gape * (0.35 + 0.65 * mt) + 0.009 * on * np.exp(-((dz_ - half - 0.013) / 0.009) ** 2)
    lump = lump * (1 - 0.5 * smoothstep(-1.15, -1.30, y)) * (1 - gape)
    L.set_co(body, P + N * (step * 0.022 + lump * (1 - 0.6 * scute) + face)[:, None]); C.set_attr(body, 'scute', scute); C.set_attr(body, 'mouth', gape); body.data.materials.append(hide_mat())
    obs = [body]; hm = S.horn_mat(); em = eye_mat(); tm = B.tooth_mat(); mm = membrane_mat()
    for s, sx in (('l', 1), ('r', -1)):
        hit = C.surface_hit(body, (0.5 * sx, -1.36, 3.19), (-sx, 0, 0)); ex = (hit[0][0] if hit else 0.14 * sx) - 0.02 * sx
        e = C.ball('eye', (ex, -1.36, 3.19), 0.036, c, squash=(0.8, 1, 0.85)); e.data.materials.append(em); obs.append(e)
        hn = C.cone('horn', (0.10 * sx, -1.10, 3.27), (0.22 * sx, -0.62, 3.62), 0.06, c, bend=(0.03 * sx, 0.05, 0.10), nu=24, nv=64); ridged(hn, (0.10 * sx, -1.10, 3.27), (0.22 * sx, -0.62, 3.62), 22); hn.data.materials.append(hm); obs.append(hn)
        for k, (tx, ty) in enumerate(((0.36, -0.52), (0.51, -0.58), (0.66, -0.50))):
            d = np.array([tx - 0.50, ty + 0.28, 0]); d /= np.linalg.norm(d)
            cl = C.cone('claw', (tx * sx, ty - 0.01, 0.07), ((tx + d[0] * 0.17) * sx, ty + d[1] * 0.2, 0.008), 0.046, c, bend=(0, 0, 0.06)); cl.data.materials.append(hm); obs.append(cl)
        w = np.array(J['wrist_' + s])
        for k, off in enumerate(((0.05, -0.12, -0.1), (0.0, -0.16, -0.06), (-0.06, -0.13, -0.1))):
            cl = C.cone('fclaw', tuple(w + np.array([off[0] * sx * 0.3, -0.03, -0.02])), tuple(w + np.array([off[0] * sx, off[1], off[2]])), 0.028, c, bend=(0, -0.03, 0.03)); cl.data.materials.append(hm); obs.append(cl)
        ww = np.array(J['wwrist_' + s]); f1, f2, f3 = (np.array(J['f%d_%s' % (i, s)]) for i in (1, 2, 3)); body_pt = np.array([0.30 * sx, 0.50, 1.55]); el_ = np.array(J['welbow_' + s]); rt = np.array(J['wroot_' + s])
        for nm, a0, a1, b0, b1 in (('m1', ww, f1, ww, f2), ('m2', ww, f2, ww, f3), ('m3', ww, f3, rt, body_pt)):
            # until 28 Dec 2026 m3 began half way down the forearm: a three-cornered hole stood open between it and the last finger
            via = el_ if nm == 'm3' else None
            args = (a0 + (a1 - a0) * (0.02 if nm != 'm3' else 0), a1, b0 + (b1 - b0) * (0.02 if nm != 'm3' else 0), b1)
            m_ = membrane('%s_%s' % (nm, s), *args, c, hi, via=via); m_.data.materials.append(mm); obs.append(m_)
            if sheets is not None: sheets.append(membrane('%s_%s_g' % (nm, s), *args, lc or c, False, via=via))
        tc = C.cone('wclaw', tuple(ww), tuple(ww + np.array([0.08 * sx, -0.22, 0.2])), 0.04, c, bend=(0, -0.05, 0.05)); tc.data.materials.append(hm); obs.append(tc)
    for k in range(16):                                            # ridge of spines from the crown down the neck and back
        t_ = k / 15; pts = [J['head'], J['neck3'], J['neck2'], J['neck1'], J['chest'], J['belly'], J['pelvis'], J['tail1']]; f = t_ * (len(pts) - 1); i = min(int(f), len(pts) - 2); p = np.array(pts[i]) * (1 - (f - i)) + np.array(pts[i + 1]) * (f - i)
        hit = C.surface_hit(body, (0.0, p[1] + 1.5, p[2] + 1.5), (0, -1, -1));
        if not hit:
            continue
        b0 = hit[0] - hit[1] * 0.03; ln = 0.10 + 0.10 * math.sin(math.pi * t_)
        s_ = C.cone('spine', tuple(b0), tuple(b0 + hit[1] * ln + np.array([0, 0.5 * ln, 0])), 0.04, c, nu=14, nv=24); ridged(s_, tuple(b0), tuple(b0 + hit[1] * ln + np.array([0, 0.5 * ln, 0])), 7); s_.data.materials.append(hm); obs.append(s_)
    for k in range(8):
        for sx in (1, -1):
            ty = -1.50 - k * 0.032; tz = 3.0 - k * 0.012 - 0.024 * float(smoothstep(-1.67, -1.58, np.array([ty]))[0]); hit = C.surface_hit(body, (0.4 * sx, ty, tz), (-sx, 0, 0)); tx = (hit[0][0] if hit else 0.08 * sx) - 0.01 * sx
            tt = C.cone('tooth', (tx, ty, tz), (tx * 1.03, ty - 0.004, tz - 0.05), 0.011, c, nu=6, nv=5); tt.data.materials.append(tm); obs.append(tt)
    for k in range(6):                                             # the lower jaw hangs open: its own row of teeth
        for sx in (1, -1):
            ty = -1.52 - k * 0.032; tz = 2.875 - k * 0.011 + 0.010 * float(smoothstep(-1.67, -1.58, np.array([ty]))[0]); hit = C.surface_hit(body, (0.4 * sx, ty, tz), (-sx, 0, 0)); tx = (hit[0][0] if hit else 0.07 * sx) - 0.01 * sx
            tt = C.cone('tooth', (tx, ty, tz - 0.005), (tx * 1.03, ty - 0.004, tz + 0.04), 0.010, c, nu=6, nv=5); tt.data.materials.append(tm); obs.append(tt)
    return obs


WEAK = ('NOT photoreal at 1 m: a lit maquette. Anatomy is a joint-graph blob with displaced belly plates; no modelled musculature, wing-finger joints, eyelids, nostrils, tongue or mouth lining (the jaw hangs open on its bone, with teeth). '
        'Wing membranes are 6 mm solid shells stretched between straight spars: opaque in the game material (no translucency map), with no folds when the wing bends. '
        'Game mesh is a decimation of the remeshed source (no edge loops at joints). Inverse-distance skin weights, checked in one pose; membranes follow the nearest finger bone and will stretch badly if the wings fold. '
        'No animation clips (the dragon of the game flies, breathes fire and dies: none of that is here), no Physics Asset. Scale is a guess from the sprite: 3.4 m at the head, 6.7 m wingspan.')


def main(mode):
    L.reset(); asset = 'SK_Dragon_PR'; outdir = os.path.join(L.UNC, 'dragon', 'Dragon'); sheets = []; hi = build_hi(L.coll('Source_Hi'), sheets=sheets, lc=L.coll('Game_Parts'))
    R_ = L.review_setup(ground='forrest_ground_01', ground_scale=0.35, exposure=-5.0, ground_size=60)

    def shots(obs, tag, d):
        L.shot(R_, os.path.join(d, '%s_beauty.png' % tag), obs, az=40, el=8, fill=1.1, lens=50, spp=192, dz=-0.2)
        L.shot(R_, os.path.join(d, '%s_close.png' % tag), center=(0, -1.2, 3.0), radius=0.9, az=48, el=2, fill=0.9, lens=85, res=(1000, 800), spp=192, fstop=8)
        L.shot(R_, os.path.join(d, '%s_back.png' % tag), obs, az=205, el=14, fill=1.1, lens=50, res=(1000, 750), spp=128, dz=-0.2)
    if mode == 'review':
        for o in sheets: o.hide_render = True
        shots(hi, 'Dragon_hi', L.REVIEW); return
    # the game mesh: everything but the wing skins thinned as before; the skins are their own single sheets (membrane), joined in whole
    solid = [o for o in hi if not o.name.startswith(('m1_', 'm2_', 'm3_'))]; lo = L.make_lo(solid, 24000 - sum(L.tri_count(o) for o in sheets), asset, L.coll(asset), angle=72, margin=0.003)
    for o in sheets:
        for l in list(o.data.uv_layers): o.data.uv_layers.remove(l)
    lo = L.join([lo] + sheets, asset); lo.name = asset; lo.data.name = asset
    for l in list(lo.data.uv_layers): lo.data.uv_layers.remove(l)
    import bmesh
    bm = bmesh.new(); bm.from_mesh(lo.data); bmesh.ops.triangulate(bm, faces=bm.faces); bm.to_mesh(lo.data); bm.free()
    lo.data.polygons.foreach_set('use_smooth', [True] * len(lo.data.polygons)); L.smart_uv(lo, angle=72, margin=0.003); L.pack_uv(lo, margin=0.003); print('GAME MESH', L.tri_count(lo))
    PX = int(os.environ.get('DINK_DRAGON_PX', '4096')); arm = C.make_armature(asset + '_Armature', J, BONES, L.coll(asset)); ids = L.origin_ids(['dragon'])
    C.finish_creature(asset, 'creature', lo, hi, arm, outdir, PX, families=['dragon', '202-208 foes/dragon/f2-w'], origin=ids,
                      dresses='dragon standing upright on its hind legs, 3.4 m at the head with a 6.7 m wingspan: orange-brown scaled hide with a dark back and pale belly plates, long neck, horned head, green veined wing membranes reddening to the trailing edge, long tail, dorsal spines',
                      weaknesses=WEAK, script=SCRIPT + ' final', extrude=0.02, maxdist=0.05, extra={'contact_crop': 0.95})
    shots([lo], 'render', outdir)
    C.pose(arm, {'tail_02': (0, 0, 16), 'tail_03': (0, 0, 20), 'tail_04': (0, 0, 20), 'neck_01': (0, 0, -14), 'neck_02': (0, 0, -12), 'head': (12, 0, -10), 'wing_01_l': (0, 22, 0), 'wing_01_r': (0, -22, 0),
                 'thigh_l': (-20, 0, 0), 'calf_l': (18, 0, 0), 'upperarm_l': (-30, 0, 0)})
    L.shot(R_, os.path.join(outdir, 'render_pose.png'), [lo], az=40, el=8, fill=1.1, lens=50, res=(1000, 750), spp=128, dz=-0.2); C.pose(arm, {}); L.save_blend()


if __name__ == '__main__':
    a = L.args(); main(a[0] if a else 'review')
