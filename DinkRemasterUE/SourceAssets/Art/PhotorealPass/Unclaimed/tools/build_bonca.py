"""bonca_gray (601-609 walk, 592-598 attack), bonca_brown (531-544) and bonca_purple (613-628): one creature, three hides.

The bonca of the sprites is a hunched, neckless biped: a heavy humped trunk with the face set low in its front,
two stout clawed legs under the hump and a thick tail held out behind. Built from a joint graph (Skin modifier,
voxel remesh), folded and wrinkled by displacement, rigged on the same joints.

    tools/bl.sh build_bonca.py [review|final]
"""
import bpy, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pplib as L
import creature as C
from pplib import NT, smoothstep, fbm

SCRIPT = 'build_bonca.py'
J = {'pelvis': (0, 0.30, 0.80), 'spine1': (0, 0.04, 0.96), 'hump': (0, -0.22, 1.08), 'chest': (0, -0.46, 0.97), 'head': (0, -0.66, 0.80), 'snout': (0, -0.80, 0.71),
     'brow_l': (0.13, -0.785, 0.905), 'brow_r': (-0.13, -0.785, 0.905),
     'tail1': (0, 0.56, 0.82), 'tail2': (0, 0.84, 0.90), 'tail3': (0, 1.12, 1.01), 'tail4': (0, 1.38, 1.10), 'tail5': (0, 1.62, 1.14)}
R = {'pelvis': (0.25, 0.27), 'spine1': (0.33, 0.33), 'hump': (0.37, 0.36), 'chest': (0.32, 0.31), 'head': (0.245, 0.23), 'snout': (0.165, 0.135), 'brow_l': (0.08, 0.07, 0.04), 'brow_r': (0.08, 0.07, 0.04),
     'tail1': 0.19, 'tail2': 0.14, 'tail3': 0.10, 'tail4': 0.07, 'tail5': 0.04}
E = [('pelvis', 'spine1'), ('spine1', 'hump'), ('hump', 'chest'), ('chest', 'head'), ('head', 'snout'), ('head', 'brow_l'), ('head', 'brow_r'),
     ('pelvis', 'tail1'), ('tail1', 'tail2'), ('tail2', 'tail3'), ('tail3', 'tail4'), ('tail4', 'tail5')]
for s, sx in (('l', 1), ('r', -1)):
    J.update({'hip_' + s: (0.25 * sx, -0.10, 0.68), 'knee_' + s: (0.31 * sx, -0.30, 0.40), 'ankle_' + s: (0.29 * sx, -0.12, 0.13), 'foot_' + s: (0.30 * sx, -0.30, 0.055),
              'toe1_' + s: (0.21 * sx, -0.47, 0.04), 'toe2_' + s: (0.31 * sx, -0.50, 0.04), 'toe3_' + s: (0.41 * sx, -0.45, 0.04), 'heel_' + s: (0.29 * sx, -0.02, 0.045)})
    R.update({'hip_' + s: (0.18, 0.21, 0.2), 'knee_' + s: 0.105, 'ankle_' + s: 0.07, 'foot_' + s: (0.085, 0.06), 'toe1_' + s: 0.036, 'toe2_' + s: 0.04, 'toe3_' + s: 0.036, 'heel_' + s: 0.045})
    E += [('spine1', 'hip_' + s), ('hip_' + s, 'knee_' + s), ('knee_' + s, 'ankle_' + s), ('ankle_' + s, 'foot_' + s), ('foot_' + s, 'toe1_' + s), ('foot_' + s, 'toe2_' + s), ('foot_' + s, 'toe3_' + s),
          ('ankle_' + s, 'heel_' + s)]

BONES = [('root', (0, 0, 0), (0, 0.12, 0), None), ('pelvis', 'pelvis', 'spine1', 'root'), ('spine_01', 'spine1', 'hump', 'pelvis'), ('spine_02', 'hump', 'chest', 'spine_01'),
         ('spine_03', 'chest', 'head', 'spine_02'), ('head', 'head', 'snout', 'spine_03'),
         ('tail_01', 'pelvis', 'tail1', 'pelvis'), ('tail_02', 'tail1', 'tail2', 'tail_01'), ('tail_03', 'tail2', 'tail3', 'tail_02'), ('tail_04', 'tail3', 'tail4', 'tail_03'), ('tail_05', 'tail4', 'tail5', 'tail_04')]
for s in 'lr':
    BONES += [('thigh_' + s, 'hip_' + s, 'knee_' + s, 'pelvis'), ('calf_' + s, 'knee_' + s, 'ankle_' + s, 'thigh_' + s), ('foot_' + s, 'ankle_' + s, 'foot_' + s, 'calf_' + s),
              ('ball_' + s, 'foot_' + s, 'toe2_' + s, 'foot_' + s)]


def hide_mat():
    """The hide, baked as a CODE and painted per colour family afterwards (paint_hides): base colour R = surface detail
    (0.5 = neutral: scale cells, crease dirt, pale belly, worn fold crests), G = tiger stripe, B = leg; metallic 1 marks the
    hide and falls to 0.5 in the mouth. The three hides of 531 / 601 / 611 are one animal in three paints, not tints."""
    t = NT('hide'); fold = t.attr('fold'); mouth = t.attr('mouth'); stripe = t.attr('stripe'); legm = t.attr('legm')
    n1 = t.noise(7, 5, 0.65); n2 = t.noise(38, 4, 0.6, distortion=0.5); nz = t.sep(t.gnormal)[2]
    cell = t.voronoi(170, feature='DISTANCE_TO_EDGE'); scale_edge = t.ramp(cell, [(0.0, 1.0), (0.09, 0.0)]); cellv = t.voronoi(170, out='Color')
    plate = t.voronoi(46, feature='DISTANCE_TO_EDGE'); plate_edge = t.ramp(plate, [(0.0, 1.0), (0.05, 0.0)])          # larger hide plates between the folds
    d = t.maprange(n1, 0.25, 0.85, 0.40, 0.60); d = t.math('MULTIPLY', d, t.maprange(t.sep(cellv)[0], 0, 1, 0.78, 1.22))
    ridge = t.math('MULTIPLY', t.ramp(fold, [(0.45, 0.0), (0.9, 1.0)]), t.maprange(nz, -0.2, 0.6, 0.15, 1.0)); ridge = t.math('MULTIPLY', ridge, t.ramp(n2, [(0.2, 0.45), (0.7, 1.0)]))
    d = t.math('ADD', d, t.math('MULTIPLY', ridge, 0.10))                                                              # worn, paler fold crests
    belly = t.maprange(nz, -0.75, -0.15, 1.0, 0.0, interp='SMOOTHSTEP'); d = t.math('ADD', d, t.math('MULTIPLY', belly, 0.22))
    ao = t.ao(0.05, 12); crease = t.ramp(ao, [(0.35, 1.0), (0.8, 0.0)]); d = t.math('MULTIPLY', d, t.maprange(crease, 0, 1, 1.0, 0.30))
    d = t.math('MULTIPLY', d, t.maprange(scale_edge, 0, 1, 1.0, 0.55)); d = t.math('MULTIPLY', d, t.maprange(plate_edge, 0, 1, 1.0, 0.62))
    sbreak = t.ramp(n2, [(0.25, 0.55), (0.6, 1.0)]); g = t.math('MULTIPLY', stripe, sbreak)                             # stripes frayed at scale size
    base = t.comb(t.math('MINIMUM', d, 1.0), g, legm)
    rough = t.mixf(ridge, t.mixf(n2, 0.50, 0.68), 0.44); rough = t.math('ADD', rough, t.math('MULTIPLY', scale_edge, 0.22)); rough = t.mixf(mouth, rough, 0.22)
    h = t.math('ADD', t.math('MULTIPLY', t.ramp(cell, [(0.0, 0.0), (0.25, 1.0)]), 0.6), t.math('ADD', t.math('MULTIPLY', t.ramp(plate, [(0.0, 0.0), (0.12, 1.0)]), 0.8), t.math('MULTIPLY', t.noise(420, 3, 0.6), 0.3)))
    nrm = t.bump(t.noise(60, 4, 0.65, distortion=0.8), 0.3, 0.005, normal=t.bump(h, 0.9, 0.0026))
    t.set(base=base, rough=rough, normal=nrm, spec=0.6, metal=t.maprange(mouth, 0, 1, 1.0, 0.5))
    return t.mat


# linear colours: body, stripe, leg, mouth lining.  531 brown with orange tiger stripes and red-brown legs; 601 grey with
# near-white stripes; 611 plum with dusty lilac stripes (pure violet read as plastic under the lamps) (the 1997 pictures, doc/remaster/fable_packets/ref/VS-04).
HIDES = {'Gray': ((0.095, 0.100, 0.105), (0.52, 0.54, 0.54), (0.050, 0.052, 0.058), (0.09, 0.02, 0.02)),
         'Brown': ((0.040, 0.021, 0.011), (0.46, 0.150, 0.022), (0.085, 0.020, 0.011), (0.10, 0.018, 0.014)),
         'Purple': ((0.060, 0.028, 0.092), (0.35, 0.25, 0.47), (0.030, 0.014, 0.046), (0.10, 0.02, 0.05))}
PAINT = {}


def paint_hides(res):
    """bake_set post hook: decode the hide code into the three paints; the grey one becomes the baked base colour."""
    code = res['bc'][..., :3].copy(); metal = res['metal'][..., 0].copy(); hide = smoothstep(0.2, 0.4, metal)[..., None]; mouth = np.clip((1 - metal) * 2, 0, 1)[..., None] * hide
    det = np.clip(code[..., 0:1] * 2, 0, 2.0); stripe = smoothstep(0.30, 0.62, code[..., 1:2]); leg = np.clip(code[..., 2:3], 0, 1)
    for name, (body, st, lg, mo) in HIDES.items():
        col = np.array(body, np.float32) * (1 - leg) + np.array(lg, np.float32) * leg
        col = col * (1 - stripe * (1 - 0.75 * leg)) + np.array(st, np.float32) * stripe * (1 - 0.75 * leg)
        col = col * det; col = col * (1 - mouth) + np.array(mo, np.float32) * mouth * np.clip(det, 0.4, 1.4)
        PAINT[name] = np.clip(col * hide + code * (1 - hide), 0, 1).astype(np.float32)
    res['bc'][..., :3] = PAINT['Gray']; res['metal'][...] = 0.0


def horn_mat():
    t = NT('horn'); n = t.noise(40, 4, 0.6); fib = t.noise(3, 3, 0.6, vec=t.mapping(scale=(150, 150, 12)))
    base = t.mix(t.math('MULTIPLY', t.ramp(t.pointiness, [(0.5, 0.0), (0.62, 1.0)]), 0.8), t.mix(fib, (0.03, 0.025, 0.02), (0.11, 0.09, 0.065)), (0.42, 0.36, 0.26))
    t.set(base=base, rough=t.mixf(n, 0.3, 0.55), normal=t.bump(fib, 0.3, 0.0008)); return t.mat


def eye_mat():
    """the big white eye of the pictures: a wet, veined ball, a thin yellow-brown iris round a dark pupil, dark where it meets the lids. `gaze` = 1 where the eye looks"""
    t = NT('eye'); g = t.attr('gaze'); vein = t.noise(26.0, 5, 0.7, distortion=1.2); fine = t.ramp(vein, [(0.50, 0.0), (0.56, 1.0), (0.62, 0.0)]); far = t.ramp(g, [(0.35, 1.0), (0.80, 0.0)])
    white = t.mix(t.noise(9.0, 3, 0.6), (0.52, 0.49, 0.40), (0.70, 0.68, 0.58)); white = t.mix(t.math('MULTIPLY', fine, t.math('MULTIPLY', far, 0.8)), white, (0.36, 0.05, 0.03)); white = t.mix(t.ramp(g, [(0.10, 1.0), (0.42, 0.0)]), white, (0.08, 0.025, 0.018))
    fib = t.noise(60.0, 3, 0.6); iris = t.mix(fib, (0.16, 0.085, 0.012), (0.42, 0.26, 0.045)); iris = t.mix(t.ramp(g, [(0.868, 0.0), (0.880, 1.0), (0.892, 0.0)]), iris, (0.03, 0.015, 0.006))
    base = t.mix(t.ramp(g, [(0.868, 0.0), (0.876, 1.0)]), white, iris); base = t.mix(t.ramp(g, [(0.940, 0.0), (0.948, 1.0)]), base, (0.003, 0.003, 0.003)); t.set(base=base, rough=0.05, spec=0.8, coat=1.0, coat_rough=0.02); return t.mat


def tooth_mat():
    t = NT('tooth'); n = t.noise(90, 3, 0.6); t.set(base=t.mix(n, (0.42, 0.36, 0.24), (0.66, 0.62, 0.48)), rough=t.mixf(n, 0.25, 0.45), sss=0.1, sss_scale=0.003); return t.mat


def build_hi(c):
    body = C.graph_body('body', J, E, R, c, voxel=0.011, smooth=14); L.subsurf(body, 1)
    P = L.co(body); N = L.vnormals(body); x, y, z = P[:, 0], P[:, 1], P[:, 2]
    # mouth: a wide slit low in the face, corners pulled up and back
    zm = 0.672 - 0.55 * x * x + 0.030 * smoothstep(0.12, 0.20, np.abs(x)); mouth = np.exp(-((z - zm) / 0.017) ** 2) * smoothstep(-0.56, -0.68, y) * (1 - smoothstep(0.17, 0.21, np.abs(x)))
    # folds: thick bands of hide wrapping the trunk and tail across the spine, warped; rings on the legs
    w = fbm(P, 3, 1.6, 3); w2 = fbm(P, 5, 4.5, 2); s_trunk = y + 0.33 * z + 0.34 * w + 0.06 * w2; s_leg = z + 0.10 * w
    legm = smoothstep(0.62, 0.50, z) * smoothstep(0.12, 0.2, np.abs(x)) * smoothstep(0.28, 0.1, y)
    band = 0.5 + 0.5 * np.sin(2 * np.pi * (s_trunk / (0.12 + 0.03 * w2))); bandl = 0.5 + 0.5 * np.sin(2 * np.pi * (s_leg / 0.075))
    brk = smoothstep(-0.25, 0.25, fbm(P, 7, 3.0, 2)); band = band * (0.35 + 0.65 * brk) + 0.5 * (1 - (0.35 + 0.65 * brk)) * 0.6
    fold = (band ** 0.7) * (1 - legm) + (bandl ** 0.7) * legm
    amp = (0.004 + 0.011 * smoothstep(-0.3, 0.5, N[:, 2])) * (1 - 0.6 * legm) * (1 - smoothstep(-0.55, -0.7, y) * 0.8) * (1 - smoothstep(1.2, 1.6, y) * 0.7)
    lump = 0.007 * fbm(P, 11, 9, 3) + 0.004 * (1 - np.abs(fbm(P, 13, 26, 3))) ** 3 * -1 + 0.0015 * np.abs(fbm(P, 17, 90, 2))
    L.set_co(body, P + N * ((fold - 0.5) * 2 * amp + lump - 0.048 * mouth)[:, None])
    # the face (28 Dec 2026; before it had two white beads and a slit): sockets, lid folds, a heavy brow, crow's feet, nostrils, lips
    P = L.co(body); N = L.vnormals(body); face = np.zeros(len(P)); dark = np.zeros(len(P)); eyes = []
    for sx in (1, -1):
        d = np.array([-0.80 * sx, 0.60, -0.02]); d /= np.linalg.norm(d); a0 = np.array([0.155 * sx, -0.70, 0.850]) - d * 0.8; hit = C.surface_hit(body, tuple(a0), tuple(d)); E_ = np.array(hit[0]) + d * 0.024; eyes.append((sx, E_, -d))
        v = P - E_; up = np.array([0, 0, 1.0]); q = v - np.outer(v @ -d, -d); r = np.linalg.norm(q, axis=1); el = (q @ up) / np.maximum(r, 1e-6); near = (r < 0.22) & (v @ -d > -0.08)
        f = -0.022 * np.exp(-(r / 0.040) ** 2) + 0.020 * np.exp(-((r - 0.066) / 0.016) ** 2) * (0.55 + 0.75 * np.clip(el, 0, 1)) - 0.008 * np.exp(-((r - 0.091) / 0.008) ** 2) * (0.6 + 0.4 * np.abs(el))
        f += 0.022 * np.exp(-((r - 0.108) / 0.026) ** 2) * smoothstep(0.35, 0.95, el) + 0.0055 * np.sin(2 * np.pi * r / 0.021) * smoothstep(0.085, 0.11, r) * (1 - smoothstep(0.13, 0.19, r)) * (1 - smoothstep(0.1, 0.6, el)); face += f * near
        nx = np.array([0.050 * sx, 0, 0.765]); h2 = C.surface_hit(body, (nx[0], -1.6, nx[2]), (0, 1, 0)); n_ = np.array(h2[0]); w_ = P - n_; w_[:, 0] -= 0.5 * sx * (P[:, 2] - n_[2]); rn = np.sqrt((w_[:, 0] / 0.9) ** 2 + (w_[:, 2] / 1.3) ** 2 + (w_[:, 1] * 0.5) ** 2)
        face += -0.026 * np.exp(-(rn / 0.013) ** 2) + 0.009 * np.exp(-((rn - 0.026) / 0.010) ** 2); dark = np.maximum(dark, np.exp(-(rn / 0.013) ** 4))
    lip = np.exp(-((z - zm - 0.030) / 0.014) ** 2) + 0.9 * np.exp(-((z - zm + 0.032) / 0.015) ** 2); face += 0.011 * lip * smoothstep(-0.56, -0.66, y) * (1 - smoothstep(0.18, 0.23, np.abs(x))) * (1 + 0.35 * np.sin(x * 210 + 3 * fbm(P, 31, 8, 2)))
    L.set_co(body, P + N * face[:, None]); fold = np.clip(fold + face * 14, 0, 1); mouth = np.maximum(mouth, dark * 0.8)
    # tiger stripes: broad bands across the back and tail, forking and breaking, fading out on the belly, the face and the legs
    ws = fbm(P, 21, 1.1, 3); ws2 = fbm(P, 23, 3.2, 2); s_st = y + 0.42 * z + 0.46 * ws + 0.10 * ws2 + 0.16 * np.abs(x)
    sb = 0.5 + 0.5 * np.sin(2 * np.pi * s_st / 0.215); stripe = smoothstep(0.56 + 0.16 * ws2, 0.80 + 0.16 * ws2, sb) * smoothstep(-0.45, 0.10, N[:, 2]) * (0.35 + 0.65 * smoothstep(-0.35, 0.15, fbm(P, 29, 2.2, 2)))
    stripe *= (1 - smoothstep(-0.62, -0.78, y) * 0.85) * (1 - 0.55 * legm)
    C.set_attr(body, 'fold', fold); C.set_attr(body, 'mouth', np.clip(mouth * 1.3, 0, 1)); C.set_attr(body, 'stripe', np.clip(stripe, 0, 1)); C.set_attr(body, 'legm', legm)
    body.data.materials.append(hide_mat())
    obs = [body]; hm = horn_mat(); em = eye_mat(); tm = tooth_mat()
    for sx, E_, out in eyes:
        gz = out + np.array([-0.10 * sx, -0.32, -0.04]); gz /= np.linalg.norm(gz); e = C.ball('eye', tuple(E_), 0.050, c); L.subsurf(e, 1); n_ = L.co(e) - E_; n_ /= np.linalg.norm(n_, axis=1)[:, None]; C.set_attr(e, 'gaze', n_ @ gz); e.data.materials.append(em); obs.append(e)
        side = np.cross([0, 0, 1.0], out); side /= np.linalg.norm(side); upv = np.cross(out, side)
        for part in (1, -1):      # the lids: two folds of hide round the ball, the upper one heavy
            nu, nv = 25, 13; V = []
            for a in np.linspace(0, 1, nv):
                for t_ in np.radians(np.linspace(-84, 84, nu)):
                    s_ = math.sin(t_); lim = (0.36 - 0.62 * s_ ** 2) if part > 0 else (-0.50 + 0.40 * s_ ** 2); ang = lim + (part * 1.75 - lim) * a ** 1.3; edge = math.exp(-(a / 0.10) ** 2)
                    V.append(tuple(E_ + 0.0530 * (1 + 0.060 * edge + 0.022 * math.sin(abs(ang - lim) * 24) * (1 - edge) + 0.05 * a) * (math.cos(ang) * math.cos(t_) * out + s_ * side + math.sin(ang) * math.cos(t_) * upv)))
            o = L.new_obj('lid', V, [(q * nu + k, q * nu + k + 1, (q + 1) * nu + k + 1, (q + 1) * nu + k) for q in range(nv - 1) for k in range(nu - 1)], c); L.fix_normals(o); v_ = L.co(o) - E_
            if float((L.vnormals(o) * v_).sum()) < 0: o.data.flip_normals(); o.data.update()
            L.mod(o, 'SOLIDIFY', thickness=0.006, offset=-1.0); L.subsurf(o, 1); L.apply_mods(o)
            C.set_attr(o, 'fold', np.full(len(o.data.vertices), 0.45)); [C.set_attr(o, k_, np.zeros(len(o.data.vertices))) for k_ in ('mouth', 'stripe', 'legm')]; o.data.materials.append(body.data.materials[0]); obs.append(o)
    for sx in (1, -1):
        for k, (tx, ty) in enumerate(((0.21, -0.47), (0.31, -0.50), (0.41, -0.45))):
            d = np.array([tx - 0.30, ty + 0.30, 0]); d /= np.linalg.norm(d)
            cl = C.cone('claw', (tx * sx, ty - 0.01, 0.045), ((tx + d[0] * 0.10) * sx, ty + d[1] * 0.11, 0.006), 0.027, c, bend=(0, 0, 0.035)); cl.data.materials.append(hm); obs.append(cl)
        sp = C.cone('spur', (0.29 * sx, 0.01, 0.05), (0.29 * sx, 0.085, 0.008), 0.03, c, bend=(0, 0, 0.03)); sp.data.materials.append(hm); obs.append(sp)
    rng = np.random.default_rng(7)
    for row in (1, -1):                                           # two rows of worn peg teeth: the grin of the pictures. Upper ones hang behind the lip, lower ones stand between them
        for k in range(-5, 6):
            tx = (k + (0.0 if row > 0 else 0.5)) * 0.031 + rng.uniform(-0.004, 0.004)
            if abs(tx) > 0.142: continue
            zc = 0.672 - 0.55 * tx * tx + 0.030 * float(smoothstep(0.12, 0.20, abs(tx))); hit = C.surface_hit(body, (tx, -1.6, zc + row * 0.018), (0, 1, 0))
            if not hit: continue
            yt = hit[0][1] + 0.016; ln = (0.034 if k % 5 else 0.044) * rng.uniform(0.8, 1.1); th = C.cone('tooth', (tx, yt + 0.004, zc + row * 0.022), (tx + rng.uniform(-0.004, 0.004), yt - 0.004, zc + row * (0.022 - ln)), 0.0125, c, nu=10, nv=7); th.data.materials.append(tm); obs.append(th)
    return obs


def tint(bc, col, keep=0.3):
    lum = bc @ np.array([0.2126, 0.7152, 0.0722], np.float32); return bc * keep + (lum[..., None] ** 0.9) * np.array(col, np.float32) * 2.2 * (1 - keep)


WEAK = ('NOT photoreal at 1 m: it reads as a carefully lit maquette, smooth and rubbery, and passes only at gameplay distance. Anatomy is invented from 90-pixel sprites: a blob of a trunk on a joint graph, with no modelled musculature, knees or ankle tendons; folds are a sine band pattern, not sculpted. '
        'The mouth cannot open (no jaw bone); no tongue. '
        'The game mesh is a decimation of the remeshed source, so it has no edge loops at the joints: it will crease when the legs and tail bend far. '
        'Skin weights are inverse-distance to the bones (bone heat did not solve on the multi-shell mesh), checked in one test pose only (render_pose.png). No animation clips, no Physics Asset. Smart-projected UVs: many islands, so mip seams are possible. '
        'The three hides are painted from one baked code (detail, stripe, leg): same stripe layout on all three.')


def main(mode):
    L.reset(); asset = 'SK_Bonca_PR'; outdir = os.path.join(L.UNC, 'bonca_gray', 'Bonca'); hi = build_hi(L.coll('Source_Hi'))
    R_ = L.review_setup(ground='forrest_ground_01', ground_scale=0.5, exposure=-5.0)

    def shots(obs, tag, d, pose=False):
        L.shot(R_, os.path.join(d, '%s_beauty.png' % tag), obs, az=38, el=14, fill=1.45, lens=60, spp=192)
        if not pose:
            L.shot(R_, os.path.join(d, '%s_close.png' % tag), center=(0, -0.72, 0.8), radius=0.42, az=28, el=8, fill=0.9, lens=85, res=(1000, 800), spp=192, fstop=8)
            L.shot(R_, os.path.join(d, '%s_back.png' % tag), obs, az=205, el=22, fill=1.45, lens=60, res=(1000, 750), spp=128)
    if mode == 'review':
        print('BOUNDS', L.bounds(hi), [(o.name, [round(v, 2) for v in o.dimensions]) for o in hi if max(o.dimensions) > 3])
        shots(hi, 'Bonca_hi', L.REVIEW); return
    lo = L.make_lo(hi, 14000, asset, L.coll(asset), angle=72, margin=0.004)
    arm = C.make_armature(asset + '_Armature', J, BONES, L.coll(asset))
    fams = {'bonca_gray': 'Gray', 'bonca_brown': 'Brown', 'bonca_purple': 'Purple'}; ids = L.origin_ids(list(fams))
    man, lods, files, vfiles = C.finish_creature(
        asset, 'creature', lo, hi, arm, outdir, 4096, families=list(fams) + ['601-609 foes/bonca/gray/walk', '592-598 foes/bonca/gray/attack', '531-544 foes/bonca', '613-628 foes/bonca/purple'], origin=ids,
        dresses='bonca: a hunched, neckless biped about 1.45 m at the hump and 2.5 m nose to tail tip; dark hide with tiger stripes across the back and tail (grey with near-white stripes, brown with orange, violet with lilac), a white eye low in the front of the trunk, wide slit mouth with peg teeth, three-clawed feet with a rear spur, thick tail',
        weaknesses=WEAK, script=SCRIPT + ' final', extrude=0.012, maxdist=0.035, ss=1,
        post=paint_hides, variants={'Brown': lambda bc: L.lin2srgb(PAINT['Brown'][::-1]), 'Purple': lambda bc: L.lin2srgb(PAINT['Purple'][::-1])},
        extra={'colour_families': {'bonca_gray': 'T_Bonca_PR_BC.png', 'bonca_brown': 'T_Bonca_PR_Brown_BC.png', 'bonca_purple': 'T_Bonca_PR_Purple_BC.png'}, 'contact_crop': 0.9})
    shots([lo], 'render', outdir)
    C.pose(arm, {'tail_01': (0, 0, 14), 'tail_02': (0, 0, 20), 'tail_03': (0, 0, 24), 'tail_04': (0, 0, 24), 'thigh_l': (-28, 0, 0), 'calf_l': (30, 0, 0), 'thigh_r': (20, 0, 0), 'head': (0, 0, -14), 'spine_03': (0, 0, -8)})
    L.shot(R_, os.path.join(outdir, 'render_pose.png'), [lo], az=38, el=14, fill=1.45, lens=60, res=(1000, 750), spp=128); C.pose(arm, {})
    # the two colour variants, side by side with the grey one
    for i, (suf, p) in enumerate(vfiles.items()):
        o = L.dup(lo, 'variant_' + suf, L.coll('Review')); o.modifiers.clear(); o.parent = None; o.location = ((i + 1) * 1.5, 0.3 * (i + 1), 0)
        o.data.materials.clear(); o.data.materials.append(L.game_material('MI_Bonca_PR_' + suf, dict(files, BC=p)))
    L.shot(R_, os.path.join(outdir, 'render_variants.png'), [lo] + [o for o in bpy.data.objects if o.name.startswith('variant_')], az=20, el=14, fill=1.3, lens=60, res=(1400, 700), spp=128)
    for o in [o for o in bpy.data.objects if o.name.startswith('variant_')]:
        bpy.data.objects.remove(o)
    L.save_blend()


if __name__ == '__main__':
    a = L.args(); main(a[0] if a else 'review')
