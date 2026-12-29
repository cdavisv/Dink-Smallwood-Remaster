"""npc_knight_blue (281-289 people/knight/blue), npc_knight_red (271-279), npc_knight_silver (291-299): a guard in full
plate with the 1997 pole axe (two bits, a top spike, a shod butt). One mesh, three base-colour sets.
Since 30 Nov 2026 the plates have rolled lips, rivets, a brow band and visor pivots, and leather straps with buckles
(shoulders, the backs of the arms and legs, the tassets).

Every armour piece is its own swept solid and belongs to exactly one bone of the project humanoid skeleton
(CONVENTIONS.md section 11), so the skinning is rigid, as plate is.

    tools/bl.sh build_knight.py [review|final]
"""
import bpy, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pplib as L
import creature as C
import build_tools as T
from pplib import NT, fbm

SCRIPT = 'build_knight.py'
UP = (0, 1, 0)
J = {'pelvis': (0, 0, 1.00), 'spine_01': (0, 0, 1.08), 'spine_02': (0, 0, 1.17), 'spine_03': (0, 0, 1.27), 'spine_04': (0, 0, 1.37), 'spine_05': (0, 0, 1.45), 'neck_01': (0, 0, 1.53), 'neck_02': (0, 0, 1.58),
     'head': (0, 0, 1.63), 'head_top': (0, 0, 1.84)}
for s, sx in (('l', 1), ('r', -1)):
    J.update({'clav_' + s: (0.03 * sx, 0, 1.48), 'shoulder_' + s: (0.205 * sx, 0, 1.47), 'elbow_' + s: (0.275 * sx, 0.015, 1.18), 'wrist_' + s: (0.315 * sx, -0.05, 0.93), 'hand_end_' + s: (0.325 * sx, -0.075, 0.82),
              'hip_' + s: (0.105 * sx, 0, 0.97), 'knee_' + s: (0.125 * sx, -0.015, 0.53), 'ankle_' + s: (0.125 * sx, 0.02, 0.095), 'ball_' + s: (0.13 * sx, -0.12, 0.03), 'toe_' + s: (0.135 * sx, -0.235, 0.025)})
BONES = [('root', (0, 0, 0), (0, 0.1, 0), None), ('pelvis', 'pelvis', 'spine_01', 'root')] + [('spine_%02d' % i, 'spine_%02d' % i, 'spine_%02d' % (i + 1) if i < 5 else 'neck_01', 'pelvis' if i == 1 else 'spine_%02d' % (i - 1)) for i in range(1, 6)] + \
        [('neck_01', 'neck_01', 'neck_02', 'spine_05'), ('neck_02', 'neck_02', 'head', 'neck_01'), ('head', 'head', 'head_top', 'neck_02')]
for s in 'lr':
    BONES += [('clavicle_' + s, 'clav_' + s, 'shoulder_' + s, 'spine_05'), ('upperarm_' + s, 'shoulder_' + s, 'elbow_' + s, 'clavicle_' + s), ('lowerarm_' + s, 'elbow_' + s, 'wrist_' + s, 'upperarm_' + s),
              ('hand_' + s, 'wrist_' + s, 'hand_end_' + s, 'lowerarm_' + s), ('thigh_' + s, 'hip_' + s, 'knee_' + s, 'pelvis'), ('calf_' + s, 'knee_' + s, 'ankle_' + s, 'thigh_' + s),
              ('foot_' + s, 'ankle_' + s, 'ball_' + s, 'calf_' + s), ('ball_' + s, 'ball_' + s, 'toe_' + s, 'foot_' + s)]


def steel_mat(name, slit=False, seed=0.0):
    """blued and painted plate: deep blue coat worn to bare steel on edges and high spots, scratches, grime and rust in the laps"""
    t = NT(name); n1 = t.noise(9, 5, 0.65, vec=t.mapping(loc=(seed, 0, 0))); n2 = t.noise(70, 4, 0.6); n3 = t.noise(260, 3, 0.6)
    coat = t.ramp(n1, [(0.25, (0.012, 0.030, 0.105)), (0.55, (0.022, 0.055, 0.175)), (0.85, (0.040, 0.085, 0.235))])
    scr = t.noise(3.0, 3, 0.6, vec=t.mapping(scale=(8, 8, 190), rot=(0.4, 0.2, seed))); scr2 = t.noise(3.0, 3, 0.6, vec=t.mapping(scale=(170, 9, 9), rot=(0.1, 0.5, 0.3)))
    wear = t.math('MULTIPLY', t.ramp(t.pointiness, [(0.505, 0.0), (0.56, 1.0)]), t.ramp(n2, [(0.25, 0.3), (0.7, 1.0)]))
    wear = t.math('MAXIMUM', wear, t.math('MULTIPLY', t.ramp(t.math('MAXIMUM', scr, scr2), [(0.70, 0.0), (0.76, 1.0)]), 0.8))
    wear = t.math('MAXIMUM', wear, t.ramp(t.noise(5, 4, 0.7, vec=t.mapping(loc=(0, seed, 4))), [(0.62, 0.0), (0.74, 0.7)]))        # patches rubbed through
    steel = t.mix(n3, (0.30, 0.31, 0.33), (0.56, 0.57, 0.58)); base = t.mix(wear, coat, steel)
    ao = t.ao(0.03, 12); grime = t.math('MULTIPLY', t.ramp(ao, [(0.4, 1.0), (0.85, 0.0)]), t.ramp(n2, [(0.2, 0.5), (0.8, 1.0)])); base = t.mix(t.math('MULTIPLY', grime, 0.85), base, (0.020, 0.016, 0.012))
    rust = t.math('MULTIPLY', t.ramp(t.noise(26, 5, 0.7, vec=t.mapping(loc=(3, 1, seed))), [(0.66, 0.0), (0.74, 1.0)]), t.ramp(ao, [(0.5, 1.0), (0.98, 0.25)])); base = t.mix(t.math('MULTIPLY', rust, 0.8), base, t.mix(n3, (0.09, 0.035, 0.012), (0.22, 0.09, 0.03)))
    metal = t.mixf(rust, t.mixf(grime, t.mixf(wear, 0.75, 1.0), 0.2), 0.0); rough = t.mixf(wear, t.mixf(n2, 0.30, 0.46), t.mixf(n3, 0.22, 0.36)); rough = t.mixf(grime, rough, 0.8); rough = t.mixf(rust, rough, 0.85)
    h = t.math('ADD', t.math('MULTIPLY', t.noise(28, 3, 0.5), 0.5), t.math('MULTIPLY', t.math('MAXIMUM', scr, scr2), -0.25))
    if slit:
        sp = t.sep(t.obj); m = t.math('MULTIPLY', t.ramp(t.math('ABSOLUTE', t.math('SUBTRACT', sp[2], 1.713)), [(0.0065, 1.0), (0.0085, 0.0)]), t.maprange(sp[1], -0.075, -0.085, 0.0, 1.0))
        m = t.math('MULTIPLY', m, t.ramp(t.math('ABSOLUTE', sp[0]), [(0.012, 0.0), (0.018, 1.0)])); base = t.mix(m, base, (0.004, 0.004, 0.004)); metal = t.mixf(m, metal, 0.0); rough = t.mixf(m, rough, 1.0)
        h = t.math('ADD', h, t.math('MULTIPLY', m, -6.0))
        br = t.math('MULTIPLY', t.ramp(t.voronoi(95, feature='F1', vec=t.comb(sp[0], sp[2], 0.0)), [(0.18, 1.0), (0.26, 0.0)]), t.math('MULTIPLY', t.maprange(sp[2], 1.60, 1.62, 0.0, 1.0), t.maprange(sp[2], 1.665, 1.685, 1.0, 0.0)))
        br = t.math('MULTIPLY', br, t.maprange(sp[1], -0.07, -0.09, 0.0, 1.0)); base = t.mix(br, base, (0.004, 0.004, 0.004)); metal = t.mixf(br, metal, 0.0); rough = t.mixf(br, rough, 1.0)      # breaths
    t.set(base=base, rough=rough, metal=metal, normal=t.bump(h, 0.12, 0.002)); return t.mat


def mail_mat():
    """riveted mail, ring by ring (Characters/Tools/mail_tex.py), wrapped round the hips: 10 mm rings, rust in the hollows"""
    import subprocess, tempfile
    d = tempfile.mkdtemp(prefix='mail_'); subprocess.run([sys.executable if 'python' in os.path.basename(sys.executable) else 'python3', '-I', os.path.join(os.path.dirname(os.path.abspath(__file__)), '..', '..', 'Characters', 'Tools', 'mail_tex.py'), d], check=True)
    t = NT('mail'); sp = t.sep(t.obj); ang = t.math('ARCTAN2', sp[1], sp[0]); uv = t.comb(t.math('MULTIPLY', ang, 14.0 / (2 * math.pi)), t.math('MULTIPLY', sp[2], 1 / 0.0744), 0.0)

    def img(f, data):
        n = t.node('ShaderNodeTexImage'); n.image = bpy.data.images.load(os.path.join(d, f)); n.image.pack(); n.image.colorspace_settings.name = 'Non-Color' if data else 'sRGB'; t._in(n.inputs[0], uv); return n.outputs[0]
    c = img('mail_diff.png', True); h = t.sep(c)[1]; ring = t.maprange(h, 0.2, 0.6, 0.0, 1.0); n = t.noise(40, 3, 0.6); steel = t.mix(t.maprange(h, 0.55, 0.9, 0.0, 1.0), (0.12, 0.12, 0.125), (0.42, 0.42, 0.43)); base = t.mix(ring, (0.010, 0.009, 0.008), steel)
    rust = t.math('MULTIPLY', t.ramp(t.noise(15, 4, 0.7), [(0.56, 0.0), (0.74, 1.0)]), 0.45); base = t.mix(rust, base, t.mix(ring, (0.02, 0.010, 0.005), (0.12, 0.052, 0.020)))
    t.set(base=base, rough=t.mixf(ring, 0.9, t.mixf(n, 0.30, 0.46)), metal=t.mixf(rust, t.mixf(ring, 0.1, 1.0), 0.2), normal=t.bump(h, 1.0, 0.003)); return t.mat


def leather_mat():
    t = NT('leather'); n = t.noise(60, 4, 0.6); cr = t.voronoi(220, feature='DISTANCE_TO_EDGE'); base = t.mix(n, (0.035, 0.018, 0.009), (0.11, 0.058, 0.026)); base = t.mix(t.ramp(cr, [(0.0, 0.6), (0.08, 0.0)]), base, (0.012, 0.007, 0.004))
    t.set(base=base, rough=t.mixf(n, 0.45, 0.7), normal=t.bump(t.ramp(cr, [(0.0, 0.0), (0.12, 1.0)]), 0.4, 0.001)); return t.mat


def limb(name, p0, p1, r0, r1, c, q, mid=1.0, n=2.2, flare0=1.0, flare1=1.0, flat=1.0):
    """tube of plate round a limb: thicker in the middle by `mid`, flared lips by flare0/flare1; flat squashes front to back"""
    p0 = np.array(p0, float); p1 = np.array(p1, float); rows = []
    for k, (t, f) in enumerate(((0.0, flare0), (0.07, 1.0), (0.5, mid), (0.93, 1.0), (1.0, flare1))):
        p = p0 * (1 - t) + p1 * t; r = (r0 * (1 - t) + r1 * t) * f; rows.append((p[0], p[1], p[2], r, r * flat, n))
    return L.sweep(name, rows, nu=12 * q, nv=10 * q, c=c, up=UP, cap=0.75)


def ring(name, p, a_, b_, n, c, q, w=0.006, th=0.0035, ax=(0, 0, 1), up=UP, flat=False, nu=20):
    """band round a plate: a rolled lip (round section) or, flat, a strap; p centre, a_/b_ the plate's half-widths there, ax the limb's axis"""
    p = np.array(p, float); ax = np.array(ax, float); ax /= np.linalg.norm(ax)
    prof = ((-1.0, 0.75), (-0.6, 1.0), (0.6, 1.0), (1.0, 0.75)) if flat else ((-1.0, 0.25), (0.0, 1.0), (1.0, 0.25))
    return L.sweep(name, [tuple(p + ax * w * t) + (a_ + th * k, b_ + th * k, n) for t, k in prof], nu=nu * q, nv=5 * q, c=c, up=up, cap=0.93)


def surf(row, phi):
    """point on a section (x, y, z, a, b, n) swept along z with up=UP, at angle phi from the front (-y), positive to +x"""
    x, y, z, a_, b_, n = row; e = 2.0 / n; s_, c_ = math.sin(phi), math.cos(phi)
    return (x + a_ * math.copysign(abs(s_) ** e, s_), y - b_ * math.copysign(abs(c_) ** e, c_), z)


CUIRASS = [(0, 0.0, 1.085, 0.150, 0.118, 2.5), (0, -0.004, 1.13, 0.146, 0.116, 2.4), (0, -0.022, 1.26, 0.192, 0.150, 2.3), (0, -0.026, 1.36, 0.205, 0.158, 2.3), (0, -0.012, 1.44, 0.185, 0.132, 2.4), (0, -0.002, 1.50, 0.13, 0.105, 2.4)]


def cuirass_y(x, z, front):
    """where the surface of the cuirass is at height z, x off the middle"""
    r = [float(np.interp(z, [q[2] for q in CUIRASS], [q[i] for q in CUIRASS])) for i in range(6)]; d = r[4] * max(0.0, 1 - (abs(x) / r[3]) ** r[5]) ** (1 / r[5]); return r[1] - d if front else r[1] + d


def cuirass_relief(Q):
    """the armourer's work on the breastplate: a keel down the middle, flutes that fan out from the waist, and the plackart, a second plate
    whose edge climbs to a point on the keel; a hollow down the spine behind"""
    x, z = Q[:, 0], Q[:, 2]; up = L.smoothstep(1.11, 1.17, z) * (1 - L.smoothstep(1.41, 1.47, z))
    front = 1 - L.smoothstep(-0.075, -0.02, Q[:, 1]); d = 0.0085 * np.exp(-(np.abs(x) / 0.013) ** 1.4) * front * up
    ph = np.arctan2(x, z - 1.02); fl = np.cos(ph * 26) * 0.5 + 0.5; edge = 1.325 - 0.62 * np.abs(x) ** 0.72 + 0.010 * np.cos(np.clip(np.abs(x) / 0.05, 0, 3) * math.pi)
    low = 1 - L.smoothstep(edge - 0.0015, edge + 0.0015, z); roll = np.exp(-((z - edge + 0.004) / 0.0035) ** 2)
    d = d + front * up * (0.0032 * low + 0.0022 * roll + 0.0030 * (fl ** 0.6 - 0.6) * (1 - low) * L.smoothstep(0.03, 0.07, np.abs(x)) * (1 - L.smoothstep(0.55, 0.8, np.abs(ph))) * (1 - L.smoothstep(1.37, 1.43, z)))
    return d - 0.007 * np.exp(-(x / 0.022) ** 2) * L.smoothstep(0.03, 0.08, Q[:, 1]) * up


def rivet(name, p, c, r=0.0042):
    return C.ball(name, tuple(p), r, c, seg=8)


def buckle(name, p, out, c, q, h=0.011, w=0.010):
    """a small plate buckle standing on the surface at p, its face along `out`"""
    p = np.array(p, float); o = np.array(out, float); o /= np.linalg.norm(o)
    return L.sweep(name, [tuple(p + np.array([0, 0, -h])) + (w * 0.9, 0.003, 5), tuple(p) + (w, 0.0036, 5), tuple(p + np.array([0, 0, h])) + (w * 0.9, 0.003, 5)], nu=8 * q, nv=5 * q, c=c, up=tuple(o), cap=0.8)


def limb_trim(a, name, bone, p0, p1, r0, r1, c, q, flare0=1.0, flare1=1.0, flat=1.0, mid=1.0, straps=(), back=(0, 1, 0), n=2.2, rolls=(True, True)):
    """rolled lips at both ends of a limb tube and leather straps with a buckle that show at its back"""
    p0 = np.array(p0, float); p1 = np.array(p1, float); ax = p1 - p0; bk = np.array(back, float)
    for k, (t, f) in enumerate(((0.035, 1 + (flare0 - 1) * 0.5), (0.965, 1 + (flare1 - 1) * 0.5))):
        if rolls[k]:
            r = (r0 * (1 - t) + r1 * t) * f; a((ring('%s_roll%d' % (name, k), p0 + ax * t, r, r * flat, n, c, q, ax=ax), bone, 'steel'))
    for k, t in enumerate(straps):
        r = (r0 * (1 - t) + r1 * t) * (1 + (mid - 1) * (1 - abs(t - 0.5) * 2)); pc = p0 + ax * t
        a((ring('%s_strap%d' % (name, k), pc, r + 0.0016, r * flat + 0.0016, n, c, q, w=0.011, th=0.0024, ax=ax, flat=True), bone, 'leather'))
        a((buckle('%s_buckle%d' % (name, k), pc + bk * (r * flat + 0.005), bk, c, q), bone, 'steel'))


def build(q, c):
    """returns [(object, bone, material key)]"""
    P = []; a = P.append
    # ---- head: sallet with a pointed visor and a bevor
    a((L.sweep('helm', [(0, 0.005, 1.585, 0.098, 0.112, 2.3), (0, 0.004, 1.63, 0.105, 0.122, 2.3), (0, 0.0, 1.70, 0.108, 0.128, 2.2), (0, 0.004, 1.775, 0.098, 0.118, 2.1), (0, 0.008, 1.825, 0.066, 0.082, 2.0), (0, 0.01, 1.848, 0.022, 0.03, 2.0)],
               nu=20 * q, nv=14 * q, c=c, up=UP, cap=0.5), 'head', 'helm'))
    a((L.sweep('visor', [(0, -0.058, 1.608, 0.066, 0.046, 2.1), (0, -0.088, 1.65, 0.078, 0.058, 2.0), (0, -0.112, 1.695, 0.068, 0.056, 2.0), (0, -0.094, 1.74, 0.08, 0.050, 2.0), (0, -0.066, 1.775, 0.072, 0.040, 2.1)],
               nu=16 * q, nv=10 * q, c=c, up=UP, cap=0.6), 'head', 'helm'))
    a((L.sweep('crest', [(0, 0.115, 1.68, 0.005, 0.012, 3), (0, 0.085, 1.80, 0.006, 0.016, 3), (0, 0.01, 1.855, 0.006, 0.016, 3), (0, -0.07, 1.80, 0.005, 0.012, 3)], nu=8 * q, nv=12 * q, c=c, up=(1, 0, 0), cap=0.4), 'head', 'steel'))
    a((L.sweep('bevor', [(0, -0.01, 1.50, 0.105, 0.105, 2.4), (0, -0.018, 1.545, 0.092, 0.10, 2.4), (0, -0.03, 1.60, 0.086, 0.098, 2.4), (0, -0.034, 1.625, 0.09, 0.10, 2.4)], nu=16 * q, nv=8 * q, c=c, up=UP, cap=0.85), 'neck_01', 'steel'))
    # brow band, liner rivets, visor pivots, the bevor's rolled lip
    a((ring('helm_brow', (0, 0.004, 1.762), 0.100, 0.120, 2.1, c, q, w=0.007, th=0.004), 'head', 'steel'))
    a((ring('helm_rim', (0, 0.005, 1.592), 0.0985, 0.1125, 2.3, c, q, w=0.006, th=0.004), 'head', 'steel'))
    for k in range(14):
        phi = 2 * math.pi * (k + 0.5) / 14
        if abs(math.atan2(math.sin(phi), math.cos(phi))) > 0.9: a((rivet('helm_rivet%d' % k, surf((0, 0.002, 1.662, 0.1065, 0.1245, 2.3), phi), c), 'head', 'steel'))
    for sx in (1, -1):
        a((C.ball('visor_pivot%d' % sx, (0.106 * sx, -0.012, 1.700), 0.013, c, seg=12, squash=(0.45, 1.0, 1.0)), 'head', 'steel'))
    a((ring('bevor_roll', (0, -0.034, 1.622), 0.090, 0.100, 2.4, c, q, w=0.006, th=0.004), 'neck_01', 'steel'))
    a((ring('gorget_roll', (0, -0.003, 1.497), 0.133, 0.107, 2.4, c, q, w=0.006, th=0.004), 'spine_03', 'steel'))
    # ---- trunk: globose breastplate, backplate in one, waist lames, mail skirt, belt
    cu = L.sweep('cuirass', CUIRASS, nu=24 * q, nv=16 * q, c=c, up=UP, cap=0.8)
    if q > 1:
        L.subsurf(cu, 2)
    L.displace_np(cu, cuirass_relief); a((cu, 'spine_03', 'steel'))
    for k, (z0, z1, w0, w1) in enumerate(((1.462, 1.505, 0.158, 0.128), (1.488, 1.535, 0.134, 0.106))):      # the gorget's lames: nothing but dark showed between the bevor and the cuirass
        a((L.sweep('gorget%d' % k, [(0, -0.006, z0, w0, w0 * 0.80, 2.4), (0, -0.008, (z0 + z1) / 2, (w0 + w1) / 2 + 0.003, (w0 + w1) / 2 * 0.82, 2.4), (0, -0.010, z1, w1, w1 * 0.92, 2.4)], nu=24 * q, nv=5 * q, c=c, up=UP, cap=0.9), 'spine_05', 'steel'))
        a((ring('gorget%d_roll' % k, (0, -0.006, z0 + 0.004), w0 + 0.001, (w0 + 0.001) * 0.80, 2.4, c, q, w=0.005, th=0.003, nu=24), 'spine_05', 'steel'))
    for k, (z0, z1, w0, w1) in enumerate(((1.035, 1.10, 0.168, 0.155), (0.985, 1.05, 0.182, 0.168), (0.935, 1.0, 0.196, 0.182))):
        a((L.sweep('fauld%d' % k, [(0, 0, z0, w0, w0 * 0.80, 2.4), (0, 0, (z0 + z1) / 2, (w0 + w1) / 2 + 0.004, (w0 + w1) / 2 * 0.80, 2.4), (0, 0, z1, w1, w1 * 0.80, 2.4)], nu=24 * q, nv=5 * q, c=c, up=UP, cap=0.9), 'pelvis', 'steel'))
        a((ring('fauld%d_roll' % k, (0, 0, z0 + 0.007), w0 + 0.001, (w0 + 0.001) * 0.80, 2.4, c, q, w=0.005, th=0.003, nu=24), 'pelvis', 'steel'))
        for j, phi in enumerate((0.55, -0.55, 1.35, -1.35, 2.2, -2.2, math.pi)):
            a((rivet('fauld%d_rivet%d' % (k, j), surf((0, 0, z1 - 0.014, (w0 + w1) / 2 + 0.002, ((w0 + w1) / 2 + 0.002) * 0.80, 2.4), phi), c), 'pelvis', 'steel'))
    a((L.sweep('skirt', [(0, 0, 0.80, 0.205, 0.165, 2.3), (0, 0, 0.88, 0.196, 0.158, 2.3), (0, 0, 0.96, 0.184, 0.148, 2.3)], nu=24 * q, nv=6 * q, c=c, up=UP, cap=0.9), 'pelvis', 'mail'))
    a((L.sweep('belt', [(0, 0, 1.062, 0.160, 0.128, 2.5), (0, 0, 1.08, 0.162, 0.130, 2.5), (0, 0, 1.098, 0.160, 0.128, 2.5)], nu=24 * q, nv=4 * q, c=c, up=UP, cap=0.92), 'spine_01', 'leather'))
    a((L.sweep('buckle', [(0, -0.133, 1.058, 0.022, 0.006, 5), (0, -0.136, 1.08, 0.024, 0.007, 5), (0, -0.133, 1.102, 0.022, 0.006, 5)], nu=10 * q, nv=4 * q, c=c, up=UP, cap=0.8), 'spine_01', 'steel'))
    for s, sx in (('l', 1), ('r', -1)):
        x = 0.085 * sx      # the strap that hangs the breastplate from the backplate, buckled in front
        rows = [(x, cuirass_y(x, z, True) - 0.0056, z, 0.0030, 0.0135, 4) for z in (1.350, 1.385, 1.42, 1.45, 1.475)] + [(x, y, z, 0.0026, 0.0135, 4) for y, z in ((-0.070, 1.514), (-0.030, 1.527), (0.030, 1.527), (0.068, 1.514))] + \
               [(x, cuirass_y(x, z, False) + 0.0022, z, 0.0026, 0.0135, 4) for z in (1.475, 1.45, 1.42, 1.385)]
        a((L.sweep('shoulder_strap_' + s, rows, nu=8 * q, nv=24 * q, c=c, up=(1, 0, 0), cap=0.8), 'spine_03', 'leather'))
        a((buckle('shoulder_buckle_' + s, (x, cuirass_y(x, 1.405, True) - 0.0095, 1.405), (0, -1, 0.1), c, q, h=0.013, w=0.0155), 'spine_03', 'steel')); a((rivet('shoulder_rivet_' + s, (x, cuirass_y(x, 1.362, True) - 0.0082, 1.362), c), 'spine_03', 'steel'))
        sh = np.array(J['shoulder_' + s]); el = np.array(J['elbow_' + s]); wr = np.array(J['wrist_' + s]); he = np.array(J['hand_end_' + s])
        hp = np.array(J['hip_' + s]); kn = np.array(J['knee_' + s]); an = np.array(J['ankle_' + s]); bl = np.array(J['ball_' + s]); toe = np.array(J['toe_' + s])
        # pauldron: three lames lapping down over the shoulder
        for k, (dx, dz, w, hgt) in enumerate(((-0.035, 0.030, 0.076, 0.052), (0.008, 0.010, 0.084, 0.058), (0.042, -0.028, 0.078, 0.054))):
            cx = sh[0] + dx * sx; a((L.sweep('pauldron_%s%d' % (s, k), [(cx - 0.062 * sx, 0, sh[2] + dz + 0.012, w * 0.75, hgt * 0.8, 2.3), (cx, 0, sh[2] + dz + 0.02, w, hgt, 2.2), (cx + 0.058 * sx, 0, sh[2] + dz - 0.03, w * 0.9, hgt * 0.95, 2.2),
                                                                      (cx + 0.074 * sx, 0, sh[2] + dz - 0.075, w * 0.72, hgt * 0.7, 2.3)], nu=14 * q, nv=8 * q, c=c, up=(0, 0, 1), cap=0.55), 'clavicle_' + s if k == 0 else 'upperarm_' + s, 'steel'))
            for j, sy in enumerate((-1, 1)):
                a((rivet('pauldron_%s%d_rivet%d' % (s, k, j), (cx + 0.034 * sx, sy * w * 0.94, sh[2] + dz - 0.008), c, r=0.0048), 'clavicle_' + s if k == 0 else 'upperarm_' + s, 'steel'))
        a((limb('rerebrace_' + s, sh + (el - sh) * 0.22, sh + (el - sh) * 0.9, 0.058, 0.052, c, q, mid=1.06, flare1=1.08), 'upperarm_' + s, 'steel'))
        limb_trim(a, 'rerebrace_' + s, 'upperarm_' + s, sh + (el - sh) * 0.22, sh + (el - sh) * 0.9, 0.058, 0.052, c, q, flare1=1.08, mid=1.06, straps=(0.5,))
        a((C.ball('couter_' + s, tuple(el + np.array([0.004 * sx, 0.012, 0])), 0.066, c, seg=16 * (2 if q > 1 else 1), squash=(1.0, 1.05, 1.0)), 'lowerarm_' + s, 'steel'))
        a((L.sweep('couter_fan_' + s, [(el[0] + 0.03 * sx, el[1] - 0.02, el[2] + 0.055, 0.012, 0.045, 2.5), (el[0] + 0.072 * sx, el[1] - 0.005, el[2], 0.014, 0.062, 2.5), (el[0] + 0.03 * sx, el[1] - 0.02, el[2] - 0.055, 0.012, 0.045, 2.5)],
                   nu=10 * q, nv=6 * q, c=c, up=UP, cap=0.6), 'lowerarm_' + s, 'steel'))
        a((limb('vambrace_' + s, el + (wr - el) * 0.12, el + (wr - el) * 0.93, 0.054, 0.042, c, q, mid=1.04, flare0=1.06, flare1=1.1), 'lowerarm_' + s, 'steel'))
        limb_trim(a, 'vambrace_' + s, 'lowerarm_' + s, el + (wr - el) * 0.12, el + (wr - el) * 0.93, 0.054, 0.042, c, q, flare0=1.06, flare1=1.1, mid=1.04, straps=(0.3, 0.72))
        a((limb('cuff_' + s, wr + (wr - el) * -0.02, wr + (he - wr) * 0.3, 0.056, 0.047, c, q, flare0=1.12, n=2.4), 'hand_' + s, 'steel'))
        limb_trim(a, 'cuff_' + s, 'hand_' + s, wr + (wr - el) * -0.02, wr + (he - wr) * 0.3, 0.056, 0.047, c, q, flare0=1.12, n=2.4, rolls=(True, False))
        # the gauntlet: a back plate with lames over the knuckles, four fingers and a thumb of small plates, half closed (a mitten until 28 Dec 2026)
        ln = float(np.linalg.norm(he - wr)); dn = (he - wr) / ln; pm = np.array([-sx, 0, 0.0]); pm = pm - dn * float(pm @ dn); pm /= np.linalg.norm(pm); wd = np.cross(dn, pm); wd *= -np.sign(wd[1]); k0 = wr + dn * 0.088      # wd: towards the thumb (forwards)
        if s == 'r':
            # the right gauntlet is closed round the haft: the back of the hand behind it, four fingers of three plates round its outside to the front, the thumb round the inside
            zc = he[2] + 0.012; rr = 0.0175 + 0.0108; gx, gy = he[0] - 0.004, he[1] - 0.034
            a((L.sweep('gauntlet_r', [tuple(wr + dn * 0.022) + (0.043, 0.027, 3.0), (gx, gy + 0.049, zc + 0.052, 0.043, 0.023, 3.0), (gx, gy + 0.046, zc, 0.044, 0.021, 3.0), (gx, gy + 0.045, zc - 0.044, 0.041, 0.018, 3.0)], nu=12 * q, nv=10 * q, c=c, up=(1, 0, 0), cap=0.7), 'hand_r', 'steel'))
            for f, dz in enumerate((0.0345, 0.0115, -0.0115, -0.0345)):
                rw = (0.0112, 0.0116, 0.0113, 0.0104)[f]; arc = [math.radians(v_) for v_ in (112, 172, 236, 292 - 8 * abs(f - 1))]
                a((L.sweep('knuckle_%d' % f, [(gx - 0.030, gy + 0.060, zc + dz, 0.0130, rw * 1.08, 2.6), (gx - 0.041, gy + 0.034, zc + dz, 0.0125, rw * 1.08, 2.6)], nu=8 * q, nv=4 * q, c=c, up=UP, cap=0.6), 'hand_r', 'steel'))
                for g in range(3):
                    p_, e_ = (np.array([gx + rr * math.cos(v_), gy + rr * math.sin(v_), zc + dz]) for v_ in (arc[g], arc[g + 1])); mv = (arc[g] + arc[g + 1]) / 2; m_ = np.array([gx + rr * 1.10 * math.cos(mv), gy + rr * 1.10 * math.sin(mv), zc + dz]); k_ = 1.0 - 0.06 * g
                    a((L.sweep('finger_r%d%d' % (f, g), [tuple(p_) + (rw * 1.06 * k_, rw * 1.05 * k_, 2.6), tuple(m_) + (rw * k_, rw * k_, 2.5), tuple(e_) + (rw * 0.94 * k_, rw * 0.94 * k_, 2.4)], nu=8 * q, nv=6 * q, c=c, up=UP, cap=0.6), 'hand_r', 'steel'))
            for g, (v0, v1, z0, z1) in enumerate(((68, -4, 0.050, 0.047), (-4, -78, 0.047, 0.036))):
                v0, v1 = math.radians(v0), math.radians(v1); p_, m_, e_ = (np.array([gx + rr * k_ * math.cos(v_), gy + rr * k_ * math.sin(v_), zc + z_]) for v_, z_, k_ in ((v0, z0, 1.1), ((v0 + v1) / 2, (z0 + z1) / 2, 1.16), (v1, z1, 1.04))); rw = 0.0138 - 0.0014 * g
                a((L.sweep('thumb_r%d' % g, [tuple(p_) + (rw * 1.05, rw * 1.05, 2.5), tuple(m_) + (rw, rw, 2.5), tuple(e_) + (rw * 0.9, rw * 0.9, 2.4)], nu=8 * q, nv=6 * q, c=c, up=UP, cap=0.6), 'hand_r', 'steel'))
        else:
            a((L.sweep('gauntlet_' + s, [tuple(wr + dn * 0.022) + (0.043, 0.026, 3.0), tuple(wr + dn * 0.055 - pm * 0.002) + (0.047, 0.025, 3.0), tuple(k0 - pm * 0.001) + (0.048, 0.021, 3.0)], nu=12 * q, nv=8 * q, c=c, up=(sx, 0, 0), cap=0.7), 'hand_' + s, 'steel'))
            for k, tt in enumerate((0.046, 0.066, 0.086)):
                a((ring('gauntlet_%s_lame%d' % (s, k), wr + dn * tt - pm * 0.0015, 0.0478, 0.0252 - 0.0018 * k, 3.0, c, q, w=0.005, th=0.0024, ax=dn, up=(sx, 0, 0)), 'hand_' + s, 'steel'))
            for f, (off, ls) in enumerate(((0.034, 0.96), (0.0115, 1.05), (-0.0115, 1.0), (-0.034, 0.82))):
                p_ = k0 + wd * off + dn * (0.004 - 0.004 * abs(f - 1.3)); an_ = 0.0
                for g, (sl, bend, rw) in enumerate(((0.040, 28, 0.0118), (0.028, 52, 0.0110), (0.023, 38, 0.0100))):
                    an_ += math.radians(bend); v = dn * math.cos(an_) + pm * math.sin(an_); e_ = p_ + v * sl * ls; upf = pm * math.cos(an_) - dn * math.sin(an_)
                    a((L.sweep('finger_%s%d%d' % (s, f, g), [tuple(p_ - v * 0.004) + (rw * 1.04, rw * 1.10, 2.6), tuple((p_ + e_) / 2) + (rw, rw, 2.5), tuple(e_) + (rw * 0.93, rw * 0.93, 2.4)], nu=8 * q, nv=6 * q, c=c, up=tuple(upf), cap=0.6), 'hand_' + s, 'steel')); p_ = e_
            p_ = wr + dn * 0.038 + wd * 0.040 + pm * 0.006
            for g, (sl, v, rw) in enumerate(((0.038, dn * 0.72 + wd * 0.42 + pm * 0.42, 0.0138), (0.032, dn * 0.80 - wd * 0.05 + pm * 0.60, 0.0122))):
                v = v / np.linalg.norm(v); e_ = p_ + v * sl; a((L.sweep('thumb_%s%d' % (s, g), [tuple(p_ - v * 0.004) + (rw * 1.05, rw * 1.05, 2.5), tuple((p_ + e_) / 2) + (rw, rw, 2.5), tuple(e_) + (rw * 0.9, rw * 0.9, 2.4)], nu=8 * q, nv=6 * q, c=c, up=tuple(np.cross(v, wd)), cap=0.6), 'hand_' + s, 'steel')); p_ = e_
        # legs: tasset, cuisse, poleyn with a side wing, greave, sabaton
        a((L.sweep('tasset_' + s, [(hp[0] + 0.012 * sx, -0.118, 0.955, 0.070, 0.012, 3.5), (hp[0] + 0.014 * sx, -0.128, 0.86, 0.078, 0.014, 3.5), (hp[0] + 0.016 * sx, -0.122, 0.775, 0.060, 0.011, 3.0)], nu=10 * q, nv=8 * q, c=c, up=UP, cap=0.7), 'thigh_' + s, 'steel'))
        a((limb('cuisse_' + s, hp + (kn - hp) * 0.08, hp + (kn - hp) * 0.9, 0.102, 0.076, c, q, mid=1.06, flare1=1.05), 'thigh_' + s, 'steel'))
        limb_trim(a, 'cuisse_' + s, 'thigh_' + s, hp + (kn - hp) * 0.08, hp + (kn - hp) * 0.9, 0.102, 0.076, c, q, flare1=1.05, mid=1.06, straps=(0.38, 0.7), rolls=(False, True))
        a((C.ball('poleyn_' + s, tuple(kn + np.array([0, -0.022, 0])), 0.074, c, seg=16 * (2 if q > 1 else 1), squash=(1.0, 1.05, 1.1)), 'calf_' + s, 'steel'))
        a((L.sweep('poleyn_wing_' + s, [(kn[0] + 0.045 * sx, kn[1] - 0.01, kn[2] + 0.06, 0.012, 0.045, 2.5), (kn[0] + 0.088 * sx, kn[1] + 0.005, kn[2], 0.014, 0.066, 2.5), (kn[0] + 0.045 * sx, kn[1] - 0.01, kn[2] - 0.06, 0.012, 0.045, 2.5)],
                   nu=10 * q, nv=6 * q, c=c, up=UP, cap=0.6), 'calf_' + s, 'steel'))
        a((L.sweep('greave_' + s, [tuple(kn + (an - kn) * 0.12) + (0.062, 0.066, 2.2), tuple(kn + (an - kn) * 0.35 + np.array([0, 0.012, 0])) + (0.066, 0.074, 2.2), tuple(kn + (an - kn) * 0.7) + (0.052, 0.056, 2.2), tuple(kn + (an - kn) * 0.97) + (0.046, 0.05, 2.2),
                                   tuple(an + np.array([0, -0.005, -0.03])) + (0.052, 0.058, 2.3)], nu=12 * q, nv=10 * q, c=c, up=UP, cap=0.75), 'calf_' + s, 'steel'))
        for k, (t, ga, gb, gy) in enumerate(((0.33, 0.0655, 0.0735, 0.011), (0.72, 0.0515, 0.0555, 0.0))):
            pc = kn + (an - kn) * t + np.array([0, gy, 0])
            a((ring('greave_%s_strap%d' % (s, k), pc, ga + 0.0016, gb + 0.0016, 2.2, c, q, w=0.011, th=0.0024, ax=an - kn, flat=True), 'calf_' + s, 'leather'))
            a((buckle('greave_%s_buckle%d' % (s, k), pc + np.array([0, gb + 0.005, 0]), (0, 1, 0), c, q), 'calf_' + s, 'steel'))
        a((ring('greave_%s_roll' % s, kn + (an - kn) * 0.14, 0.0625, 0.0665, 2.2, c, q, ax=an - kn), 'calf_' + s, 'steel'))
        a((L.sweep('tasset_%s_roll' % s, [(hp[0] + 0.016 * sx - 0.05, -0.1225, 0.781, 0.0048, 0.0048, 2.2), (hp[0] + 0.016 * sx, -0.1235, 0.777, 0.0052, 0.0052, 2.2), (hp[0] + 0.016 * sx + 0.05, -0.1225, 0.781, 0.0048, 0.0048, 2.2)], nu=8 * q, nv=8 * q, c=c, up=(0, 0, 1), cap=0.6), 'thigh_' + s, 'steel'))
        for j, dx in enumerate((-0.036, 0.036)):
            a((rivet('tasset_%s_rivet%d' % (s, j), (hp[0] + 0.012 * sx + dx, -0.1305, 0.935), c, r=0.0048), 'thigh_' + s, 'steel'))
            a((L.sweep('tasset_%s_strap%d' % (s, j), [(hp[0] + 0.012 * sx + dx, -0.131, 0.925, 0.009, 0.0022, 4), (hp[0] + 0.012 * sx + dx, -0.139, 0.965, 0.009, 0.0022, 4), (hp[0] + 0.011 * sx + dx * 0.9, -0.146, 1.005, 0.009, 0.0022, 4)], nu=8 * q, nv=6 * q, c=c, up=UP, cap=0.8), 'pelvis', 'leather'))
        a((L.sweep('sabaton_' + s, [(an[0], an[1] + 0.055, 0.045, 0.045, 0.042, 2.6), (an[0], an[1] - 0.02, 0.055, 0.05, 0.052, 2.4), (bl[0], bl[1] + 0.02, 0.045, 0.052, 0.042, 2.4), (bl[0], bl[1] - 0.04, 0.036, 0.047, 0.033, 2.4),
                                    (toe[0], toe[1] - 0.02, 0.026, 0.026, 0.022, 2.2), (toe[0], toe[1] - 0.06, 0.018, 0.008, 0.008, 2.0)], nu=12 * q, nv=12 * q, c=c, up=(0, 0, 1), cap=0.4), 'foot_' + s, 'steel'))
    # ---- halberd in the right hand, butt on the ground
    hx, hy = J['hand_end_r'][0] - 0.004, J['hand_end_r'][1] - 0.034
    a((L.sweep('shaft', [(hx, hy, 0.09, 0.0165, 0.0165, 2.2), (hx, hy, 0.6, 0.0175, 0.0175, 2.2), (hx, hy, 1.4, 0.0175, 0.0175, 2.2), (hx, hy, 2.02, 0.016, 0.016, 2.2)], nu=10 * q, nv=20 * q, c=c, up=UP, cap=0.7), 'hand_r', 'wood'))
    a((L.sweep('socket', [(hx, hy, 1.86, 0.021, 0.021, 2.4), (hx, hy, 1.96, 0.021, 0.021, 2.6), (hx, hy, 2.06, 0.019, 0.019, 3.0)], nu=10 * q, nv=6 * q, c=c, up=UP, cap=0.8), 'hand_r', 'iron'))
    # the 1997 pole axe (all four colours carry it): two flaring bits left and right of the haft, a short top spike, an iron shoe with a point at the butt
    for k, sgn in enumerate((1, -1)):
        a((L.sweep('axe%d' % k, [(hx + sgn * 0.012, hy, 1.975, 0.0085, 0.034, 4), (hx + sgn * 0.050, hy, 1.975, 0.0070, 0.030, 3.5), (hx + sgn * 0.090, hy, 1.975, 0.0055, 0.058, 3.2), (hx + sgn * 0.128, hy, 1.975, 0.0036, 0.112, 3.0),
                                 (hx + sgn * 0.158, hy, 1.975, 0.0020, 0.138, 2.8), (hx + sgn * 0.176, hy, 1.975, 0.0008, 0.128, 2.6)], nu=12 * q, nv=14 * q, c=c, up=(0, 0, 1), cap=0.35), 'hand_r', 'iron'))
    a((L.sweep('spike', [(hx, hy, 2.04, 0.014, 0.014, 4), (hx, hy, 2.11, 0.009, 0.009, 4), (hx, hy, 2.21, 0.0012, 0.0012, 3)], nu=8 * q, nv=10 * q, c=c, up=UP, cap=0.3), 'hand_r', 'iron'))
    a((L.sweep('shoe', [(hx, hy, 0.002, 0.0015, 0.0015, 3), (hx, hy, 0.075, 0.012, 0.012, 3), (hx, hy, 0.10, 0.0195, 0.0195, 2.4), (hx, hy, 0.20, 0.0195, 0.0195, 2.4)], nu=10 * q, nv=8 * q, c=c, up=UP, cap=0.6), 'hand_r', 'iron'))
    return P


def tint(bc, col, keep, sat_gate=0.0):
    """recolour only what is blue paint: weight by how blue the texel is"""
    lum = bc @ np.array([0.2126, 0.7152, 0.0722], np.float32); blue = np.clip((bc[..., 2] - np.maximum(bc[..., 0], bc[..., 1])) * 4.0, 0, 1)[..., None]
    return bc * (1 - blue) + blue * (bc * keep + (lum[..., None] ** 0.85) * np.array(col, np.float32) * 2.6 * (1 - keep))


WEAK = ('NOT photoreal at 1 m. The harness is forty clean swept solids: the lips, rivets, straps and buckles are simple solids baked into the normal map (no hinges, no strap holes), the helm has a painted-dark sight and breaths rather than cut ones, and the gauntlets\' fingers are frozen half closed. '
        'Nobody is inside: no arming doublet at the joints, no mail at the armpit or neck, so gaps between plates look into empty space when the limbs bend. '
        'The pole axe is merged into the mesh on hand_r rather than delivered as a separate weapon with a grip socket. Rest pose is a standing guard pose with the arms down, not the A pose of the Manny skeleton, so retargeted clips need a pose offset. '
        'Rigid one-bone skinning (correct for plate, wrong for the mail skirt and belt). No animation clips, no Physics Asset. The red and silver sets recolour only the blue paint of the base colour map.')


def main(mode):
    L.reset(); asset = 'SK_Knight_PR'; outdir = os.path.join(L.UNC, 'npc_knight_blue', 'Knight'); hc = L.coll('Source_Hi'); parts = build(4, hc)
    mats = {'steel': steel_mat('steel', seed=1.0), 'helm': steel_mat('helm', slit=True, seed=2.0), 'mail': mail_mat(), 'leather': leather_mat(), 'wood': T.wood_mat('ash', axis=2, grip=(0.6, 1.3), dark_from=(1.75, 1.9)), 'iron': T.iron_mat('iron', polish=(0, 0.105, 0.165, J['hand_end_r'][0] - 0.01), rust=-0.9, seed=3.0)}
    for i, (o, b, m) in enumerate(parts):
        if m in ('steel', 'helm', 'iron'):
            L.displace_np(o, lambda P_, i=i: 0.0005 * fbm(P_, 40 + i, 28, 3) + 0.00015 * fbm(P_, 90 + i, 120, 2))
        o.data.materials.append(mats[m])
    hi = [o for o, b, m in parts]; R_ = L.review_setup(ground='forrest_ground_01', ground_scale=0.5, exposure=-5.0)

    def shots(obs, tag, d):
        L.shot(R_, os.path.join(d, '%s_beauty.png' % tag), obs, az=28, el=8, fill=1.15, lens=70, spp=192, res=(900, 1200), dz=0.05)
        L.shot(R_, os.path.join(d, '%s_close.png' % tag), center=(0, 0, 1.5), radius=0.42, az=32, el=4, fill=0.9, lens=85, res=(1000, 800), spp=192, fstop=8)
        L.shot(R_, os.path.join(d, '%s_back.png' % tag), obs, az=200, el=10, fill=1.15, lens=70, res=(750, 1000), spp=128, dz=0.05)
    if mode == 'review':
        shots(hi, 'Knight_hi', L.REVIEW); return
    lo = C.rigid_lo([(o, b) for o, b, m in parts], 19000, asset, L.coll(asset)); arm = C.make_armature(asset + '_Armature', J, BONES, L.coll(asset))
    fams = ['npc_knight_blue', 'npc_knight_red', 'npc_knight_silver', 'npc_knight_red_attacking']; ids = L.origin_ids(fams)
    man, lods, files, vfiles = C.finish_creature(
        asset, 'character_humanoid', lo, hi, arm, outdir, 2048, families=fams + ['281-289 people/knight/blue', '271-279 people/knight/red', '291-299 people/knight/silver', '712 people/knight/red/attack'], origin=ids,
        dresses='castle guard in full plate, 1.85 m, with a 2.2 m pole axe (two bits) in the right hand: sallet with pointed visor and bevor, globose cuirass, three-lame pauldrons and fauld, mail skirt, tassets, winged couters and poleyns, greaves, pointed sabatons; blue painted steel worn to bare metal',
        weaknesses=WEAK, script=SCRIPT + ' final', extrude=0.006, maxdist=0.015, lod_ratios=(0.5, 0.25, 0.12), rigid=True,
        variants={'Red': lambda bc: tint(bc, (0.50, 0.06, 0.04), 0.15), 'Silver': lambda bc: tint(bc, (0.60, 0.61, 0.62), 0.1)},
        extra={'colour_families': {'npc_knight_blue': 'T_Knight_PR_BC.png', 'npc_knight_red': 'T_Knight_PR_Red_BC.png', 'npc_knight_silver': 'T_Knight_PR_Silver_BC.png', 'npc_knight_red_attacking': 'T_Knight_PR_Red_BC.png (the attack is a clip, not a mesh; no clip is delivered)'},
               'skeleton_note': 'bone names and hierarchy of the project humanoid (CONVENTIONS.md section 11 core set: root, pelvis, spine_01..05, neck_01..02, head, clavicle/upperarm/lowerarm/hand/thigh/calf/foot/ball _l/_r)', 'contact_crop': 0.95})
    man_p = os.path.join(outdir, 'manifest.json')
    shots([lo], 'render', outdir)
    C.pose(arm, {'upperarm_l': (0, 0, -35), 'lowerarm_l': (-40, 0, 0), 'thigh_l': (-30, 0, 0), 'calf_l': (35, 0, 0), 'thigh_r': (12, 0, 0), 'head': (0, 0, 25), 'spine_03': (0, 0, 8)})
    L.shot(R_, os.path.join(outdir, 'render_pose.png'), [lo], az=28, el=8, fill=1.15, lens=70, res=(750, 1000), spp=128, dz=0.05); C.pose(arm, {})
    for i, (suf, p) in enumerate(vfiles.items()):
        o = L.dup(lo, 'variant_' + suf, L.coll('Review')); o.modifiers.clear(); o.parent = None; o.location = ((i + 1) * 0.95, 0.15 * (i + 1), 0); o.data.materials.clear(); o.data.materials.append(L.game_material('MI_Knight_PR_' + suf, dict(files, BC=p)))
    vs = [o for o in bpy.data.objects if o.name.startswith('variant_')]
    L.shot(R_, os.path.join(outdir, 'render_variants.png'), [lo] + vs, az=15, el=8, fill=1.25, lens=70, res=(1400, 1000), spp=128, dz=0.05)
    for o in vs:
        bpy.data.objects.remove(o)
    L.save_blend()


if __name__ == '__main__':
    a = L.args(); main(a[0] if a else 'review')
