"""npc_knight_blue (281-289 people/knight/blue), npc_knight_red (271-279), npc_knight_silver (291-299): a guard in full
plate with the 1997 pole axe (two bits, a top spike, a shod butt). One mesh, three base-colour sets.
Since 30 Nov 2026 the plates have rolled lips, rivets, a brow band and visor pivots, and leather straps with buckles
(shoulders, the backs of the arms and legs, the tassets).

Every armour piece is its own swept solid and belongs to exactly one bone of the project humanoid skeleton
(CONVENTIONS.md section 11), so the skinning is rigid, as plate is.

    tools/bl.sh build_knight.py [review|final]
"""
import bpy, bmesh, math, os, sys
import numpy as np
sys.path.insert(0, os.environ.get('KNIGHT_TOOLS') or os.path.dirname(os.path.abspath(__file__)))
import pplib as L
import creature as C
import build_tools as T
from pplib import fbm


class NT(L.NT):
    """the plates are baked apart from each other (bake_apart): textures follow the point attribute `rest`, where the part sits on the knight"""
    def __init__(s, name): super().__init__(name); s.obj = s.attr('rest', 'Vector')


T.NT = NT
_sweep = L.sweep


def swept(*a, **k): o = _sweep(*a, **k); o['swept'] = 1; return o


L.sweep = swept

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
    t = NT(name); lip = t.attr('lip'); n1 = t.noise(9, 5, 0.65, vec=t.mapping(loc=(seed, 0, 0))); n2 = t.noise(70, 4, 0.6); n3 = t.noise(260, 3, 0.6)
    coat = t.ramp(n1, [(0.25, (0.012, 0.030, 0.105)), (0.55, (0.022, 0.055, 0.175)), (0.85, (0.040, 0.085, 0.235))])
    scr = t.noise(3.0, 3, 0.6, vec=t.mapping(scale=(8, 8, 190), rot=(0.4, 0.2, seed))); scr2 = t.noise(3.0, 3, 0.6, vec=t.mapping(scale=(170, 9, 9), rot=(0.1, 0.5, 0.3)))
    wear = t.math('MULTIPLY', t.ramp(t.pointiness, [(0.505, 0.0), (0.56, 1.0)]), t.ramp(n2, [(0.25, 0.3), (0.7, 1.0)]))
    wear = t.math('MAXIMUM', wear, t.math('MULTIPLY', t.ramp(t.math('MAXIMUM', scr, scr2), [(0.70, 0.0), (0.76, 1.0)]), 0.8))
    wear = t.math('MAXIMUM', wear, t.ramp(t.noise(5, 4, 0.7, vec=t.mapping(loc=(0, seed, 4))), [(0.68, 0.0), (0.80, 0.45)]))        # patches rubbed through
    wear = t.math('MAXIMUM', wear, t.math('MULTIPLY', lip, t.ramp(t.noise(34, 4, 0.65), [(0.30, 0.35), (0.62, 1.0)])))             # rolled lips lose their paint first
    steel = t.mix(n3, (0.30, 0.31, 0.33), (0.56, 0.57, 0.58)); base = t.mix(wear, coat, steel)
    ao = t.ao(0.03, 12); grime = t.math('MULTIPLY', t.ramp(ao, [(0.4, 1.0), (0.85, 0.0)]), t.ramp(n2, [(0.2, 0.5), (0.8, 1.0)])); base = t.mix(t.math('MULTIPLY', grime, 0.85), base, (0.020, 0.016, 0.012))
    rust = t.math('MULTIPLY', t.ramp(t.noise(26, 5, 0.7, vec=t.mapping(loc=(3, 1, seed))), [(0.66, 0.0), (0.74, 1.0)]), t.ramp(ao, [(0.5, 1.0), (0.98, 0.25)])); base = t.mix(t.math('MULTIPLY', rust, 0.8), base, t.mix(n3, (0.09, 0.035, 0.012), (0.22, 0.09, 0.03)))
    metal = t.mixf(rust, t.mixf(grime, t.mixf(wear, 0.75, 1.0), 0.2), 0.0); rough = t.mixf(wear, t.mixf(n2, 0.30, 0.46), t.mixf(n3, 0.22, 0.36)); rough = t.mixf(grime, rough, 0.8); rough = t.mixf(rust, rough, 0.85)
    h = t.math('ADD', t.math('MULTIPLY', t.noise(28, 3, 0.5), 0.5), t.math('MULTIPLY', t.math('MAXIMUM', scr, scr2), -0.25))
    if slit:
        sp = t.sep(t.obj); m = t.math('MULTIPLY', t.ramp(t.math('ABSOLUTE', t.math('SUBTRACT', sp[2], 1.7175)), [(0.0036, 1.0), (0.0050, 0.0)]), t.maprange(sp[1], -0.050, -0.062, 0.0, 1.0))
        m = t.math('MULTIPLY', m, t.ramp(t.math('ABSOLUTE', sp[0]), [(0.012, 0.0), (0.018, 1.0)])); base = t.mix(m, base, (0.004, 0.004, 0.004)); metal = t.mixf(m, metal, 0.0); rough = t.mixf(m, rough, 1.0)
        h = t.math('ADD', h, t.math('MULTIPLY', m, -6.0))
        br = t.math('MULTIPLY', t.ramp(t.voronoi(95, feature='F1', vec=t.comb(sp[0], sp[2], 0.0)), [(0.18, 1.0), (0.26, 0.0)]), t.math('MULTIPLY', t.maprange(sp[2], 1.60, 1.62, 0.0, 1.0), t.maprange(sp[2], 1.665, 1.685, 1.0, 0.0)))
        br = t.math('MULTIPLY', br, t.maprange(sp[1], -0.07, -0.09, 0.0, 1.0)); base = t.mix(br, base, (0.004, 0.004, 0.004)); metal = t.mixf(br, metal, 0.0); rough = t.mixf(br, rough, 1.0)      # breaths
    t.set(base=base, rough=rough, metal=metal, normal=t.bump(h, 0.12, 0.002)); return t.mat


def mail_mat(flat=False):
    """riveted mail, ring by ring (Characters/Tools/mail_tex.py), wrapped round the hips: 10 mm rings, rust in the hollows"""
    import subprocess, tempfile
    d = tempfile.mkdtemp(prefix='mail_'); subprocess.run([sys.executable if 'python' in os.path.basename(sys.executable) else 'python3', '-I', os.path.join(os.path.dirname(os.path.abspath(L.__file__)), '..', '..', 'Characters', 'Tools', 'mail_tex.py'), d], check=True)
    t = NT('mail'); sp = t.sep(t.obj); ang = t.math('ARCTAN2', sp[1], sp[0]); uv = t.comb(t.math('MULTIPLY', sp[0], 1 / .0744), t.math('MULTIPLY', sp[2], 1 / .0744), 0.0) if flat else t.comb(t.math('MULTIPLY', ang, 14.0 / (2 * math.pi)), t.math('MULTIPLY', sp[2], 1 / 0.0744), 0.0)

    def img(f, data):
        n = t.node('ShaderNodeTexImage'); n.image = bpy.data.images.load(os.path.join(d, f)); n.image.pack(); n.image.colorspace_settings.name = 'Non-Color' if data else 'sRGB'; t._in(n.inputs[0], uv); return n.outputs[0]
    c = img('mail_diff.png', True); h = t.sep(c)[1]; ring = t.maprange(h, 0.2, 0.6, 0.0, 1.0); n = t.noise(40, 3, 0.6); steel = t.mix(t.maprange(h, 0.55, 0.9, 0.0, 1.0), (0.12, 0.12, 0.125), (0.42, 0.42, 0.43)); base = t.mix(ring, (0.010, 0.009, 0.008), steel)
    rust = t.math('MULTIPLY', t.ramp(t.noise(15, 4, 0.7), [(0.56, 0.0), (0.74, 1.0)]), 0.45); base = t.mix(rust, base, t.mix(ring, (0.02, 0.010, 0.005), (0.12, 0.052, 0.020)))
    t.set(base=base, rough=t.mixf(ring, 0.9, t.mixf(n, 0.30, 0.46)), metal=t.mixf(rust, t.mixf(ring, 0.1, 1.0), 0.2), normal=t.bump(h, 1.0, 0.003)); return t.mat


def leather_mat():
    t = NT('leather'); n = t.noise(60, 4, 0.6); cr = t.voronoi(220, feature='DISTANCE_TO_EDGE'); base = t.mix(n, (0.035, 0.018, 0.009), (0.11, 0.058, 0.026)); base = t.mix(t.ramp(cr, [(0.0, 0.6), (0.08, 0.0)]), base, (0.012, 0.007, 0.004))
    t.set(base=base, rough=t.mixf(n, 0.45, 0.7), normal=t.bump(t.ramp(cr, [(0.0, 0.0), (0.12, 1.0)]), 0.4, 0.001)); return t.mat


def shell(name, fn, nu, nv, c, th=0.0028, turn=0.004, lift=True):
    """a plate with a real edge: the surface fn(U, V) with its border turned inwards by th along the inner normal (two extra rows all round)"""
    u = np.r_[0, 0, np.linspace(0, 1, nu), 1, 1]; v = np.r_[0, 0, np.linspace(0, 1, nv), 1, 1]; U, V = np.meshgrid(u, v); P = np.asarray(fn(U.ravel(), V.ravel()), float).reshape(len(v), len(u), 3); e = 1e-3
    q = lambda a, b: np.asarray(fn(np.clip(a, 0, 1).ravel(), np.clip(b, 0, 1).ravel()), float).reshape(len(v), len(u), 3); Tu = q(U + e, V) - q(U - e, V); Tv = q(U, V + e) - q(U, V - e); N = np.cross(Tu, Tv); N /= np.linalg.norm(N, axis=2)[..., None] + 1e-12
    if lift is not True: N *= np.sign((N * (P - np.array(lift, float))).sum(2).mean())                          # outwards from this point
    d = np.zeros(P.shape[:2]); d[0] = d[-1] = 1; d[:, 0] = d[:, -1] = 1; P = P - N * (d * turn)[..., None]; n1, n2 = len(v), len(u)
    uvU = np.r_[-turn, 0, np.linspace(0, 1, nu), 1, 1 + turn]; Vt = P.reshape(-1, 3); F = [(j * n2 + i, j * n2 + i + 1, (j + 1) * n2 + i + 1, (j + 1) * n2 + i) for j in range(n1 - 1) for i in range(n2 - 1)]
    ob = L.new_obj(name, Vt, F, c); bm = bmesh.new(); bm.from_mesh(ob.data); bmesh.ops.remove_doubles(bm, verts=bm.verts, dist=1e-6); bmesh.ops.dissolve_degenerate(bm, edges=bm.edges, dist=1e-6); bm.faces.ensure_lookup_table()
    m = bm.faces[len(bm.faces) // 2]; k = P[n1 // 2, n2 // 2]; Nk = N[n1 // 2, n2 // 2]; f = min(bm.faces, key=lambda f: (f.calc_center_median() - __import__('mathutils').Vector(k)).length)
    if f.normal.dot(__import__('mathutils').Vector(Nk)) < 0: bmesh.ops.reverse_faces(bm, faces=bm.faces)
    bm.to_mesh(ob.data); bm.free(); ob['sheet'] = 1; return ob


def spaulder(s, sx, sh, el, q, c):
    """the shoulder: a cop over the joint and four lames down the arm, each lapping over the next with a rolled, riveted lower edge"""
    out = []; ax = (el - sh) / np.linalg.norm(el - sh); o = np.array([sx, 0, 0.0]); o -= ax * (o @ ax); o /= np.linalg.norm(o); f = np.array([0, -1.0, 0]); f -= ax * (f @ ax); f /= np.linalg.norm(f); ce = sh + np.array([-.004 * sx, .004, -.004])
    D = o * .50 - ax * .866; X = np.cross(D, f); X /= np.linalg.norm(X); Y = np.cross(D, X)                          # the cop's pole looks up and out

    def cop(U, V):
        a = 2 * np.pi * U; b = np.radians(6 + 82 * V); r = .0955 + .0045 * np.exp(-((V - .97) / .035) ** 2) - .0035 * np.exp(-((V - .90) / .03) ** 2); ridge = .0065 * np.exp(-((np.sin(a) * np.sin(b)) / .10) ** 2) * np.sin(b) ** .5
        n = np.outer(np.cos(b), D) + np.outer(np.sin(b) * np.cos(a), X) + np.outer(np.sin(b) * np.sin(a), Y); return ce + n * (r + ridge)[:, None] * np.array([1.0, 1.06, .96])
    nu, nv = (96, 60) if q > 1 else (24, 10); ob = L.grid_surface('spaulder_cop_' + s, lambda U, V: cop(U, V), nu, nv, c, closed_u=True, pole0=True); L.fix_normals(ob); out.append((ob, {'clavicle_' + s: .55, 'upperarm_' + s: .45}, 'steel'))
    for k in range(4):
        t0 = -.012 + .031 * k; h = .046; R = .0880 - .0032 * k; half = math.radians(142 - 9 * k)

        def lame(U, V, t0=t0, R=R, half=half):
            a = (U - .5) * 2 * half; r = R + .0055 * V + .0036 * np.exp(-((V - .955) / .045) ** 2) - .0022 * np.exp(-((V - .84) / .05) ** 2); r = r * (1 - .05 * np.abs(a) / half) + .0022 * np.exp(-(np.abs(np.abs(U - .5) - .492) / .010) ** 2); dip = .010 * np.cos(a) - .004
            n = np.outer(np.cos(a), o) + np.outer(np.sin(a), f) * 1.05; return ce + n * r[:, None] + np.outer(t0 + h * V + dip * V, ax)
        nu, nv = (110, 26) if q > 1 else (28, 6); w = {0: {'clavicle_' + s: .3, 'upperarm_' + s: .7}, 1: {'clavicle_' + s: .12, 'upperarm_' + s: .88}}.get(k, {'upperarm_' + s: 1.0}); out.append((shell('spaulder_%s%d' % (s, k), lame, nu, nv, c, lift=ce), w, 'steel'))
        for j, a in enumerate((-.80, 0.0, .80)): out.append((rivet('spaulder_%s%d_rivet%d' % (s, k, j), lame(np.array([.5 + a / 2]), np.array([.42]))[0], c, r=.0046), w, 'steel'))
    return out


def limb(name, p0, p1, r0, r1, c, q, mid=1.0, n=2.2, flare0=1.0, flare1=1.0, flat=1.0):
    """tube of plate round a limb: thicker in the middle by `mid`, flared lips by flare0/flare1; flat squashes front to back"""
    p0 = np.array(p0, float); p1 = np.array(p1, float); rows = []
    for k, (t, f) in enumerate(((0.0, flare0), (0.07, 1.0), (0.5, mid), (0.93, 1.0), (1.0, flare1))):
        p = p0 * (1 - t) + p1 * t; r = (r0 * (1 - t) + r1 * t) * f; rows.append((p[0], p[1], p[2], r, r * flat, n))
    return L.sweep(name, rows, nu=16 * q, nv=10 * q, c=c, up=UP, cap=0.75)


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


def keel(ob, ce, face, h):
    """a cop is beaten to a ridge across the bend of the joint, with a shallow flute above and below"""
    P = L.co(ob); d = P - np.array(ce, float); n = d / (np.linalg.norm(d, axis=1)[:, None] + 1e-9); f = L.smoothstep(-.1, .6, n @ np.array(face, float)); L.set_co(ob, P + n * (f * (h * np.exp(-(np.abs(d[:, 2]) / .011) ** 1.5) - .0028 * np.exp(-((np.abs(d[:, 2]) - .030) / .008) ** 2)))[:, None])


def rivet(name, p, c, r=0.0042):
    return C.ball(name, tuple(p), r, c, seg=6 if c and c.name.startswith('Game') else 16)


def buckle(name, p, out, c, q, h=0.011, w=0.010):
    """a small plate buckle standing on the surface at p, its face along `out`"""
    p = np.array(p, float); o = np.array(out, float); o /= np.linalg.norm(o)
    return L.sweep(name, [tuple(p + np.array([0, 0, -h])) + (w * 0.9, 0.003, 5), tuple(p) + (w, 0.0036, 5), tuple(p + np.array([0, 0, h])) + (w * 0.9, 0.003, 5)], nu=8 * q, nv=5 * q, c=c, up=tuple(o), cap=0.8)


def limb_trim(a, name, bone, p0, p1, r0, r1, c, q, flare0=1.0, flare1=1.0, flat=1.0, mid=1.0, straps=(), back=(0, 1, 0), n=2.2, rolls=(True, True)):
    """rolled lips at both ends of a limb tube and leather straps with a buckle that show at its back"""
    p0 = np.array(p0, float); p1 = np.array(p1, float); ax = p1 - p0; bk = np.array(back, float)
    for k, (t, f) in enumerate(((0.035, 1 + (flare0 - 1) * 0.5), (0.965, 1 + (flare1 - 1) * 0.5))):
        if rolls[k]:
            r = (r0 * (1 - t) + r1 * t) * f; a((ring('%s_roll%d' % (name, k), p0 + ax * t, r, r * flat, n, c, q, ax=ax, nu=16), bone, 'steel'))
    for k, t in enumerate(straps):
        r = (r0 * (1 - t) + r1 * t) * (1 + (mid - 1) * (1 - abs(t - 0.5) * 2)); pc = p0 + ax * t
        a((ring('%s_strap%d' % (name, k), pc, r + 0.0016, r * flat + 0.0016, n, c, q, w=0.011, th=0.0024, ax=ax, flat=True, nu=16), bone, 'leather'))
        a((buckle('%s_buckle%d' % (name, k), pc + bk * (r * flat + 0.005), bk, c, q), bone, 'iron'))


def build(q, c):
    """returns [(object, bone, material key)]"""
    P = []; a = P.append
    # ---- head: sallet with a pointed visor and a bevor
    a((L.sweep('helm', [(0, 0.005, 1.585, 0.098, 0.112, 2.3), (0, 0.004, 1.63, 0.105, 0.122, 2.3), (0, 0.0, 1.70, 0.108, 0.128, 2.2), (0, 0.004, 1.775, 0.098, 0.118, 2.1), (0, 0.008, 1.825, 0.066, 0.082, 2.0), (0, 0.01, 1.848, 0.022, 0.03, 2.0)],
               nu=26 * q, nv=18 * q, c=c, up=UP, cap=0.5), 'head', 'helm'))
    def visor(U, V):
        f = (U - .5) * 2; ph = f * math.radians(104); z = 1.603 + .166 * V - .020 * np.abs(f) ** 3 * (V - .35) * 2; rz = [1.585, 1.63, 1.70, 1.775, 1.825]
        A = np.interp(z, rz, [.098, .105, .108, .098, .066]) + .0055; B = np.interp(z, rz, [.112, .122, .128, .118, .082]) + .0055; low = L.smoothstep(1.7145, 1.7115, z)
        beak = np.exp(-((z - 1.678) / .052) ** 2) * (.040 * np.clip(np.cos(ph), 0, 1) ** 3 + .012 * np.exp(-np.abs(f) / .05)) + .0065 * low * np.clip(np.cos(ph), 0, 1) ** .7 - .011 * np.exp(-((z - 1.7175) / .0036) ** 4) * L.smoothstep(.60, .54, np.abs(f)) * L.smoothstep(.022, .030, np.abs(f)); flute = .0016 * np.cos(ph * 22) * np.exp(-((z - 1.645) / .018) ** 2) * L.smoothstep(.08, .2, np.abs(f)) * L.smoothstep(.75, .55, np.abs(f))
        e = 2 / 2.25; return np.stack([(A + flute) * np.sign(np.sin(ph)) * np.abs(np.sin(ph)) ** e, .001 - (B + flute) * np.sign(np.cos(ph)) * np.abs(np.cos(ph)) ** e - beak, z], 1)
    nu, nv = (220, 150) if q > 1 else (34, 15); a((shell('visor', visor, nu, nv, c, lift=(0, .02, 1.69)), 'head', 'helm'))
    a((L.sweep('crest', [(0, 0.115, 1.68, 0.005, 0.012, 3), (0, 0.085, 1.80, 0.006, 0.016, 3), (0, 0.01, 1.855, 0.006, 0.016, 3), (0, -0.07, 1.80, 0.005, 0.012, 3)], nu=8 * q, nv=12 * q, c=c, up=(1, 0, 0), cap=0.4), 'head', 'steel'))
    a((L.sweep('bevor', [(0, -0.01, 1.50, 0.105, 0.105, 2.4), (0, -0.018, 1.545, 0.092, 0.10, 2.4), (0, -0.03, 1.60, 0.086, 0.098, 2.4), (0, -0.034, 1.625, 0.09, 0.10, 2.4)], nu=24 * q, nv=8 * q, c=c, up=UP, cap=0.85), 'neck_01', 'steel')); a((ring('gorget_lip', (0, -0.0155, 1.5365), 0.0985, 0.1045, 2.4, c, q, w=0.006, th=0.0042, nu=24), 'spine_05', 'steel'))
    # brow band, liner rivets, visor pivots, the bevor's rolled lip
    a((ring('helm_brow', (0, 0.004, 1.762), 0.100, 0.120, 2.1, c, q, w=0.007, th=0.004, nu=26), 'head', 'steel'))
    a((ring('helm_rim', (0, 0.005, 1.592), 0.0985, 0.1125, 2.3, c, q, w=0.006, th=0.004, nu=26), 'head', 'steel'))
    for k in range(14):
        phi = 2 * math.pi * (k + 0.5) / 14
        if abs(math.atan2(math.sin(phi), math.cos(phi))) > 0.9: a((rivet('helm_rivet%d' % k, surf((0, 0.002, 1.662, 0.1065, 0.1245, 2.3), phi), c), 'head', 'steel'))
    for sx in (1, -1):
        a((C.ball('visor_pivot%d' % sx, (0.106 * sx, -0.012, 1.700), 0.013, c, seg=12, squash=(0.45, 1.0, 1.0)), 'head', 'steel'))
    a((ring('bevor_roll', (0, -0.034, 1.622), 0.090, 0.100, 2.4, c, q, w=0.006, th=0.004, nu=24), 'neck_01', 'steel'))
    a((ring('gorget_roll', (0, -0.003, 1.497), 0.133, 0.107, 2.4, c, q, w=0.006, th=0.004), 'spine_03', 'steel'))
    # ---- trunk: globose breastplate, backplate in one, waist lames, mail skirt, belt
    cu = L.sweep('cuirass', CUIRASS, nu=24 * q, nv=16 * q, c=c, up=UP, cap=0.8)
    L.subsurf(cu, 2 if q > 1 else 1)
    L.displace_np(cu, cuirass_relief); a((cu, 'spine_03', 'steel'))
    for k, (z0, z1, w0, w1) in enumerate(((1.462, 1.505, 0.158, 0.128), (1.488, 1.535, 0.134, 0.106))):      # the gorget's lames: nothing but dark showed between the bevor and the cuirass
        a((L.sweep('gorget%d' % k, [(0, -0.006, z0, w0 * (.88, 1)[k], w0 * 0.91, 2.2), (0, -0.008, (z0 + z1) / 2, (w0 * (.88, 1)[k] + w1) / 2 + 0.003, (w0 + w1) / 2 * 0.92, 2.3), (0, -0.010, z1, w1, w1 * 0.96, 2.4)], nu=24 * q, nv=5 * q, c=c, up=UP, cap=0.9), 'spine_05', 'steel'))
        a((ring('gorget%d_roll' % k, (0, -0.006, z0 + 0.004), w0 * (.88, 1)[k] + 0.001, (w0 + 0.001) * 0.91, 2.2, c, q, w=0.005, th=0.003, nu=24), 'spine_05', 'steel'))
    for k, (z0, z1, w0, w1) in enumerate(((1.035, 1.10, 0.168, 0.155), (0.985, 1.05, 0.182, 0.168), (0.935, 1.0, 0.196, 0.182))):
        a((L.sweep('fauld%d' % k, [(0, 0, z0, w0, w0 * 0.80, 2.4), (0, 0, (z0 + z1) / 2, (w0 + w1) / 2 + 0.004, (w0 + w1) / 2 * 0.80, 2.4), (0, 0, z1, w1, w1 * 0.80, 2.4)], nu=24 * q, nv=5 * q, c=c, up=UP, cap=0.9), 'pelvis', 'steel'))
        a((ring('fauld%d_roll' % k, (0, 0, z0 + 0.007), w0 + 0.001, (w0 + 0.001) * 0.80, 2.4, c, q, w=0.005, th=0.003, nu=24), 'pelvis', 'steel'))
        for j, phi in enumerate((0.55, -0.55, 1.35, -1.35, 2.2, -2.2, math.pi)):
            a((rivet('fauld%d_rivet%d' % (k, j), surf((0, 0, z1 - 0.014, (w0 + w1) / 2 + 0.002, ((w0 + w1) / 2 + 0.002) * 0.80, 2.4), phi), c), 'pelvis', 'steel'))
    a((L.sweep('skirt', [(0, 0, 0.80, 0.205, 0.165, 2.3), (0, 0, 0.88, 0.196, 0.158, 2.3), (0, 0, 0.96, 0.184, 0.148, 2.3)], nu=24 * q, nv=6 * q, c=c, up=UP, cap=0.9), 'pelvis', 'mail'))
    a((L.sweep('belt', [(0, 0, 1.062, 0.160, 0.128, 2.5), (0, 0, 1.08, 0.162, 0.130, 2.5), (0, 0, 1.098, 0.160, 0.128, 2.5)], nu=24 * q, nv=4 * q, c=c, up=UP, cap=0.92), 'spine_01', 'leather'))
    a((L.sweep('buckle', [(0, -0.133, 1.058, 0.022, 0.006, 5), (0, -0.136, 1.08, 0.024, 0.007, 5), (0, -0.133, 1.102, 0.022, 0.006, 5)], nu=10 * q, nv=4 * q, c=c, up=UP, cap=0.8), 'spine_01', 'iron'))
    for s, sx in (('l', 1), ('r', -1)):
        def on(x, z, front):
            hit = C.surface_hit(cu, (x, -.5 if front else .5, z), (0, 1 if front else -1, 0)); return float(hit[0][1]) if hit else cuirass_y(x, z, front)
        x = 0.085 * sx      # the strap that hangs the breastplate from the backplate, buckled in front
        rows = [(x, on(x, z, True) - 0.0030, z, 0.0034, 0.0135, 4) for z in (1.335, 1.355, 1.375, 1.395, 1.415, 1.435, 1.448, 1.458)] + [(x, y, z, 0.0026, 0.0135, 4) for y, z in ((-0.080, 1.478), (-0.030, 1.486), (0.030, 1.486), (0.076, 1.478))] + \
               [(x, on(x, z, False) + 0.0026, z, 0.0034, 0.0135, 4) for z in (1.458, 1.448, 1.435, 1.415, 1.395, 1.375)]
        a((L.sweep('shoulder_strap_' + s, rows, nu=8 * q, nv=24 * q, c=c, up=(1, 0, 0), cap=0.8), 'spine_03', 'leather'))
        a((buckle('shoulder_buckle_' + s, (x, on(x, 1.405, True) - 0.0095, 1.405), (0, -1, 0.1), c, q, h=0.013, w=0.0155), 'spine_03', 'iron')); a((rivet('shoulder_rivet_' + s, (x, on(x, 1.362, True) - 0.0082, 1.362), c), 'spine_03', 'steel'))
        sh = np.array(J['shoulder_' + s]); el = np.array(J['elbow_' + s]); wr = np.array(J['wrist_' + s]); he = np.array(J['hand_end_' + s])
        hp = np.array(J['hip_' + s]); kn = np.array(J['knee_' + s]); an = np.array(J['ankle_' + s]); bl = np.array(J['ball_' + s]); toe = np.array(J['toe_' + s])
        P += spaulder(s, sx, sh, el, q, c)
        a((limb('rerebrace_' + s, sh + (el - sh) * 0.22, sh + (el - sh) * 0.9, 0.058, 0.052, c, q, mid=1.06, flare1=1.08), 'upperarm_' + s, 'steel'))
        limb_trim(a, 'rerebrace_' + s, 'upperarm_' + s, sh + (el - sh) * 0.22, sh + (el - sh) * 0.9, 0.058, 0.052, c, q, flare1=1.08, mid=1.06, straps=(0.5,))
        a((C.ball('couter_' + s, tuple(el + np.array([0.004 * sx, 0.012, 0])), 0.066, c, seg=16 * (2 if q > 1 else 1), squash=(1.0, 1.05, 1.0)), 'lowerarm_' + s, 'steel')); keel(P[-1][0], el + np.array([.004 * sx, .012, 0]), (0, 1, 0), .010)
        a((L.sweep('couter_fan_' + s, [(el[0] + 0.03 * sx, el[1] - 0.02, el[2] + 0.055, 0.012, 0.045, 2.5), (el[0] + 0.072 * sx, el[1] - 0.005, el[2], 0.014, 0.062, 2.5), (el[0] + 0.03 * sx, el[1] - 0.02, el[2] - 0.055, 0.012, 0.045, 2.5)],
                   nu=16 * q, nv=11 * q, c=c, up=UP, cap=0.6), 'lowerarm_' + s, 'steel'))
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
        a((C.ball('poleyn_' + s, tuple(kn + np.array([0, -0.022, 0])), 0.074, c, seg=16 * (2 if q > 1 else 1), squash=(1.0, 1.05, 1.1)), 'calf_' + s, 'steel')); keel(P[-1][0], kn + np.array([0, -.022, 0]), (0, -1, 0), .012)
        a((L.sweep('poleyn_wing_' + s, [(kn[0] + 0.045 * sx, kn[1] - 0.01, kn[2] + 0.06, 0.012, 0.045, 2.5), (kn[0] + 0.088 * sx, kn[1] + 0.005, kn[2], 0.014, 0.066, 2.5), (kn[0] + 0.045 * sx, kn[1] - 0.01, kn[2] - 0.06, 0.012, 0.045, 2.5)],
                   nu=16 * q, nv=11 * q, c=c, up=UP, cap=0.6), 'calf_' + s, 'steel'))
        a((L.sweep('greave_' + s, [tuple(kn + (an - kn) * 0.12) + (0.062, 0.066, 2.2), tuple(kn + (an - kn) * 0.35 + np.array([0, 0.012, 0])) + (0.066, 0.074, 2.2), tuple(kn + (an - kn) * 0.7) + (0.052, 0.056, 2.2), tuple(kn + (an - kn) * 0.97) + (0.046, 0.05, 2.2),
                                   tuple(an + np.array([0, -0.005, -0.03])) + (0.052, 0.058, 2.3)], nu=12 * q, nv=10 * q, c=c, up=UP, cap=0.75), 'calf_' + s, 'steel'))
        for k, (t, ga, gb, gy) in enumerate(((0.33, 0.0655, 0.0735, 0.011), (0.72, 0.0515, 0.0555, 0.0))):
            pc = kn + (an - kn) * t + np.array([0, gy, 0])
            a((ring('greave_%s_strap%d' % (s, k), pc, ga + 0.0016, gb + 0.0016, 2.2, c, q, w=0.011, th=0.0024, ax=an - kn, flat=True, nu=16), 'calf_' + s, 'leather'))
            a((buckle('greave_%s_buckle%d' % (s, k), pc + np.array([0, gb + 0.005, 0]), (0, 1, 0), c, q), 'calf_' + s, 'iron'))
        a((ring('greave_%s_roll' % s, kn + (an - kn) * 0.14, 0.0625, 0.0665, 2.2, c, q, ax=an - kn), 'calf_' + s, 'steel'))
        a((L.sweep('tasset_%s_roll' % s, [(hp[0] + 0.016 * sx - 0.05, -0.1225, 0.781, 0.0048, 0.0048, 2.2), (hp[0] + 0.016 * sx, -0.1235, 0.777, 0.0052, 0.0052, 2.2), (hp[0] + 0.016 * sx + 0.05, -0.1225, 0.781, 0.0048, 0.0048, 2.2)], nu=8 * q, nv=8 * q, c=c, up=(0, 0, 1), cap=0.6), 'thigh_' + s, 'steel'))
        for j, dx in enumerate((-0.036, 0.036)):
            a((rivet('tasset_%s_rivet%d' % (s, j), (hp[0] + 0.012 * sx + dx, -0.1305, 0.935), c, r=0.0048), 'thigh_' + s, 'steel'))
            a((L.sweep('tasset_%s_strap%d' % (s, j), [(hp[0] + 0.012 * sx + dx, -0.131, 0.925, 0.009, 0.0022, 4), (hp[0] + 0.012 * sx + dx, -0.139, 0.965, 0.009, 0.0022, 4), (hp[0] + 0.011 * sx + dx * 0.9, -0.146, 1.005, 0.009, 0.0022, 4)], nu=8 * q, nv=6 * q, c=c, up=UP, cap=0.8), 'pelvis', 'leather'))
        a((L.sweep('sabaton_' + s, [(an[0], an[1] + 0.055, 0.045, 0.045, 0.042, 2.6), (an[0], an[1] - 0.02, 0.055, 0.05, 0.052, 2.4), (bl[0], bl[1] + 0.02, 0.045, 0.052, 0.042, 2.4), (bl[0], bl[1] - 0.04, 0.036, 0.047, 0.033, 2.4),
                                    (toe[0], toe[1] - 0.02, 0.026, 0.026, 0.022, 2.2), (toe[0], toe[1] - 0.06, 0.018, 0.008, 0.008, 2.0)], nu=12 * q, nv=12 * q, c=c, up=(0, 0, 1), cap=0.4), 'foot_' + s, 'steel'))
        if q > 1: L.subsurf(P[-1][0], 1)
        L.displace_np(P[-1][0], lambda Q: (lambda w, t: w * (.0034 * (t % 1.0) - .0017 + .0012 * np.exp(-(((t % 1.0) - .93) / .06) ** 2)))(L.smoothstep(.035, .0, Q[:, 1]) * L.smoothstep(-.275, -.24, Q[:, 1]) * L.smoothstep(.006, .016, Q[:, 2]), -Q[:, 1] / .0235))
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


SPP = int(os.environ.get('KNIGHT_SPP', '128'))


def patch(c):
    """a swatch of flat mail inside the trunk: the body the port puts under the plates wears it (npcs.py body uv)"""
    ob = L.new_obj('mail_patch', [(-.06, 0, 1.25), (.06, 0, 1.25), (.06, 0, 1.37), (-.06, 0, 1.37)], [(0, 1, 2, 3)], c); ob['sheet'] = 1; return ob


def lips(o, P):
    """the rim of a shell: points within 5 mm of an open edge"""
    bm = bmesh.new(); bm.from_mesh(o.data); E = np.array([v.co[:] for v in bm.verts if v.is_boundary]); bm.free(); from mathutils.kdtree import KDTree
    if not len(E): return np.zeros(len(P))
    t = KDTree(len(E)); [t.insert(q, i) for i, q in enumerate(E)]; t.balance(); return np.clip(1.6 - np.array([t.find(q)[2] for q in P]) / .006, 0, .9)


def light_uv(o):
    """a tube keeps its round-and-along map in true proportions (one clean seam at the back or inside); the few shapes without one are unwrapped"""
    me = o.data; P = L.co(o); a3 = sum(p.area for p in me.polygons)
    if o.get('sheet') or not me.uv_layers:
        L.activate(o); bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.select_all(action='SELECT')
        if not me.uv_layers: bpy.ops.mesh.uv_texture_add()
        if o.get('sheet'): bpy.ops.uv.unwrap(method='ANGLE_BASED', margin=0)
        else: bpy.ops.uv.sphere_project(direction='ALIGN_TO_OBJECT', scale_to_bounds=False) if False else bpy.ops.uv.smart_project(angle_limit=math.radians(80), island_margin=.01)
        bpy.ops.object.mode_set(mode='OBJECT')
    uv = np.zeros(len(me.loops) * 2); me.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)
    if not o.get('sheet') and len(set(uv[:, 1].round(4))) < 200 and uv.min() > -1e-6 and uv.max() < 1 + 1e-6 and o.get('swept'):
        ed = {}                                                     # girth and length measured on the mesh: one step in u, one step in v
        gu = []; gv = []
        for p in me.polygons:
            li = list(p.loop_indices); vi = list(p.vertices)
            for k in range(len(li)):
                a, b = uv[li[k]], uv[li[(k + 1) % len(li)]]; d = np.linalg.norm(P[vi[k]] - P[vi[(k + 1) % len(vi)]]); du, dv = abs(a - b)
                if du > 1e-6 and dv < 1e-6: gu.append(d / du)
                elif dv > 1e-6 and du < 1e-6: gv.append(d / dv)
        uv *= [np.percentile(gu, 75), np.median(gv)]
    else:
        a2 = sum(abs(np.dot(uv[list(p.loop_indices)][:, 0], np.roll(uv[list(p.loop_indices)][:, 1], 1)) - np.dot(uv[list(p.loop_indices)][:, 1], np.roll(uv[list(p.loop_indices)][:, 0], 1))) / 2 for p in me.polygons); uv *= math.sqrt(a3 / max(a2, 1e-12))
    nm = o.name; k = 1.5 if nm.startswith(('helm', 'visor', 'crest')) else .55 if nm.startswith(('shaft',)) else .7 if nm.startswith(('sabaton', 'skirt', 'greave', 'cuisse')) else 1.2 if nm.startswith(('cuirass', 'bevor', 'spaulder', 'gorget')) else 1.0
    me.uv_layers.active.data.foreach_set('uv', (uv * k).ravel()); me.uv_layers.active.name = 'UVMap'
    for l in [l for l in me.uv_layers if l != me.uv_layers.active]: me.uv_layers.remove(l)


def game_mesh(parts, asset, c):
    """the light parts, their bones, their maps laid out together; `part` tells the bake which plate a point belongs to"""
    obs = []
    for i, (o, w, m) in enumerate(parts):
        L.fix_normals(o) if not o.get('sheet') else None; light_uv(o); n = len(o.data.vertices)
        for b, v in ({w: 1.0} if isinstance(w, str) else w).items(): o.vertex_groups.new(name=b).add(list(range(n)), v, 'REPLACE')
        a = o.data.attributes.new('part', 'INT', 'POINT'); a.data.foreach_set('value', np.full(n, i, np.int32)); o.data.materials.clear(); obs.append(o)
    lo = L.join(obs, asset); lo.name = lo.data.name = asset; bm = bmesh.new(); bm.from_mesh(lo.data); bmesh.ops.triangulate(bm, faces=bm.faces); bm.to_mesh(lo.data); bm.free(); lo.data.polygons.foreach_set('use_smooth', [True] * len(lo.data.polygons)); L.pack_uv(lo, margin=.0018, average=False)
    me = lo.data; uv = np.zeros(len(me.loops) * 2); me.uv_layers.active.data.foreach_get('uv', uv); T_ = uv.reshape(-1, 3, 2); a = np.abs((T_[:, 1, 0] - T_[:, 0, 0]) * (T_[:, 2, 1] - T_[:, 0, 1]) - (T_[:, 1, 1] - T_[:, 0, 1]) * (T_[:, 2, 0] - T_[:, 0, 0])) / 2
    pt = np.zeros(len(me.vertices), np.int32); me.attributes['part'].data.foreach_get('value', pt); fv = np.array([p.vertices[0] for p in me.polygons]); k = next(i for i, (o, w, m) in enumerate(parts) if m == 'mail_patch') if any(m == 'mail_patch' for _, _, m in parts) else None
    print('GAME MESH', L.tri_count(lo), 'map used %.3f' % a.sum(), 'texels per cm2 %.1f' % (a.sum() * 4096 ** 2 / sum(p.area for p in me.polygons) / 1e4), 'uv', uv.min().round(3), uv.max().round(3))
    if k is not None:
        q = T_[pt[fv] == k].reshape(-1, 2); print('MAIL PATCH uv centre', ((q.min(0) + q.max(0)) / 2).round(4), 'half', (np.ptp(q, axis=0).min() / 2 * .94).round(4))
    return lo


def lattice(i): return np.array([(i % 14 - 7) * 3.0, (i // 14 + 2) * 3.0, 0.0])


def bake_apart(orig):
    """every plate is baked away from the others, so that no strap, rivet or lip smears onto the plate behind it (until 30 Dec 2026 they did);
    the shade in the laps comes from the standing knight, baked on the game mesh itself, and goes into occlusion, paint and roughness"""
    def bake(lo, hi, px, outdir, tname, **kw):
        sc = bpy.context.scene; L.use_hip_gpu(sc); me = lo.data; hid = [o for o in sc.objects if o.type == 'MESH' and o is not lo and not o.hide_render]
        for o in hid: o.hide_render = True
        A = px // 2; img = bpy.data.images.new('ao_rest', A, A, float_buffer=True, is_data=True); m = bpy.data.materials.new('ao_rest'); m.use_nodes = True; n = m.node_tree.nodes.new('ShaderNodeTexImage'); n.image = img; m.node_tree.nodes.active = n; m.use_backface_culling = False
        me.materials.clear(); me.materials.append(m); L.activate(lo); lo.hide_render = False; sc.cycles.samples = 48; sc.world = sc.world or bpy.data.worlds.new('W'); sc.world.light_settings.distance = .09
        bpy.ops.object.bake(type='AO', margin=12, margin_type='EXTEND', use_clear=True, save_mode='INTERNAL'); a = np.zeros(A * A * 4, np.float32); img.pixels.foreach_get(a); ao = np.repeat(np.repeat(a.reshape(A, A, 4)[..., 0], 2, 0), 2, 1); ao[:-1] = (ao[:-1] + ao[1:]) / 2; ao[:, :-1] = (ao[:, :-1] + ao[:, 1:]) / 2
        me.materials.clear()
        for o in hid: o.hide_render = False
        P = L.co(lo); pt = np.zeros(len(P), np.int32); me.attributes['part'].data.foreach_get('value', pt); L.set_co(lo, P + np.array([lattice(i) for i in range(pt.max() + 1)])[pt]); keep = [L.co(o) for o in hi]
        for i, o in enumerate(hi): L.set_co(o, keep[i] + lattice(i))

        def post(res):
            k = np.clip((1 - ao) * 1.15 - .12, 0, 1)[..., None]; res['ao'][..., :1] *= ao[..., None] ** .8; g = k ** 1.3 * .72; res['bc'][..., :3] = res['bc'][..., :3] * (1 - g) + np.array([.018, .014, .010]) * g; res['rough'][..., :1] += (.82 - res['rough'][..., :1]) * g; res['metal'][..., :1] *= 1 - .7 * g
        kw['post'] = post; out = orig(lo, hi, px, outdir, tname, **kw); L.set_co(lo, P)
        for o, q in zip(hi, keep): L.set_co(o, q)
        return out
    return bake


def main(mode):
    L.reset(); asset = 'SK_Knight_PR'; outdir = os.environ.get('KNIGHT_OUT') or os.path.join(L.UNC, 'npc_knight_blue', 'Knight'); rev = os.environ.get('KNIGHT_REVIEW') or L.REVIEW; hc = L.coll('Source_Hi'); parts = build(4, hc)
    mats = {'steel': steel_mat('steel', seed=1.0), 'helm': steel_mat('helm', slit=True, seed=2.0), 'mail': mail_mat(), 'leather': leather_mat(), 'wood': T.wood_mat('ash', axis=2, grip=(0.6, 1.3), dark_from=(1.75, 1.9)), 'iron': T.iron_mat('iron', polish=(0, 0.105, 0.165, J['hand_end_r'][0] - 0.01), rust=-0.9, seed=3.0)}
    parts.append((patch(hc), 'spine_03', 'mail_patch')); mats['mail_patch'] = mail_mat(flat=True)
    for i, (o, b, m) in enumerate(parts):
        P_ = L.co(o); a_ = o.data.attributes.new('rest', 'FLOAT_VECTOR', 'POINT'); a_.data.foreach_set('vector', P_.astype(np.float32).ravel()); C.set_attr(o, 'lip', np.ones(len(P_)) * (.9 if any(k in o.name for k in ('_roll', 'helm_brow', 'helm_rim', 'crest', 'rivet', 'pivot', 'knuckle')) else 0) if not o.name.startswith(('spaulder', 'visor')) or '_pivot' in o.name else lips(o, P_))
        if m in ('steel', 'helm', 'iron'):
            L.displace_np(o, lambda P_, i=i: 0.0005 * fbm(P_, 40 + i, 28, 3) + 0.00015 * fbm(P_, 90 + i, 120, 2))
        o.data.materials.append(mats[m])
    hi = [o for o, b, m in parts]; R_ = L.review_setup(ground='forrest_ground_01', ground_scale=0.5, exposure=-5.0)

    def shots(obs, tag, d):
        L.shot(R_, os.path.join(d, '%s_beauty.png' % tag), obs, az=28, el=8, fill=1.15, lens=70, spp=SPP, res=(900, 1200), dz=0.05)
        L.shot(R_, os.path.join(d, '%s_close.png' % tag), center=(0, 0, 1.5), radius=0.42, az=32, el=4, fill=0.9, lens=85, res=(1000, 800), spp=SPP, fstop=8)
        L.shot(R_, os.path.join(d, '%s_back.png' % tag), obs, az=200, el=10, fill=1.15, lens=70, res=(750, 1000), spp=SPP, dz=0.05)
    if mode == 'review':
        shots(hi, 'Knight_hi', rev); return
    gc = L.coll('Game_Parts'); light = build(1, gc) + [(patch(gc), 'spine_03', 'mail_patch')]; assert [o.name.split('.')[0] for o, _, _ in light] == [o.name.split('.')[0] for o, _, _ in parts], 'the two builds differ'
    lo = game_mesh(light, asset, L.coll(asset)); L.bake_set = bake_apart(L.bake_set)
    if mode == 'mesh': L.save_blend(os.path.join(rev, 'mesh.blend')); return
    arm = C.make_armature(asset + '_Armature', J, BONES, L.coll(asset))
    fams = ['npc_knight_blue', 'npc_knight_red', 'npc_knight_silver', 'npc_knight_red_attacking']; ids = L.origin_ids(fams)
    man, lods, files, vfiles = C.finish_creature(
        asset, 'character_humanoid', lo, hi, arm, outdir, int(os.environ.get('KNIGHT_PX', '4096')), families=fams + ['281-289 people/knight/blue', '271-279 people/knight/red', '291-299 people/knight/silver', '712 people/knight/red/attack'], origin=ids,
        dresses='castle guard in full plate, 1.85 m, with a 2.2 m pole axe (two bits) in the right hand: sallet with pointed visor and bevor, globose cuirass, three-lame pauldrons and fauld, mail skirt, tassets, winged couters and poleyns, greaves, pointed sabatons; blue painted steel worn to bare metal',
        weaknesses=WEAK, script=SCRIPT + ' final', extrude=0.010, maxdist=0.024, lod_ratios=(0.5, 0.25, 0.12), rigid=True,
        variants={'Red': lambda bc: tint(bc, (0.50, 0.06, 0.04), 0.15), 'Silver': lambda bc: tint(bc, (0.60, 0.61, 0.62), 0.1)},
        extra={'colour_families': {'npc_knight_blue': 'T_Knight_PR_BC.png', 'npc_knight_red': 'T_Knight_PR_Red_BC.png', 'npc_knight_silver': 'T_Knight_PR_Silver_BC.png', 'npc_knight_red_attacking': 'T_Knight_PR_Red_BC.png (the attack is a clip, not a mesh; no clip is delivered)'},
               'skeleton_note': 'bone names and hierarchy of the project humanoid (CONVENTIONS.md section 11 core set: root, pelvis, spine_01..05, neck_01..02, head, clavicle/upperarm/lowerarm/hand/thigh/calf/foot/ball _l/_r)', 'contact_crop': 0.95})
    man_p = os.path.join(outdir, 'manifest.json')
    shots([lo], 'render', outdir)
    C.pose(arm, {'upperarm_l': (0, 0, -35), 'lowerarm_l': (-40, 0, 0), 'thigh_l': (-30, 0, 0), 'calf_l': (35, 0, 0), 'thigh_r': (12, 0, 0), 'head': (0, 0, 25), 'spine_03': (0, 0, 8)})
    L.shot(R_, os.path.join(outdir, 'render_pose.png'), [lo], az=28, el=8, fill=1.15, lens=70, res=(750, 1000), spp=SPP, dz=0.05); C.pose(arm, {})
    for i, (suf, p) in enumerate(vfiles.items()):
        o = L.dup(lo, 'variant_' + suf, L.coll('Review')); o.modifiers.clear(); o.parent = None; o.location = ((i + 1) * 0.95, 0.15 * (i + 1), 0); o.data.materials.clear(); o.data.materials.append(L.game_material('MI_Knight_PR_' + suf, dict(files, BC=p)))
    vs = [o for o in bpy.data.objects if o.name.startswith('variant_')]
    L.shot(R_, os.path.join(outdir, 'render_variants.png'), [lo] + vs, az=15, el=8, fill=1.25, lens=70, res=(1400, 1000), spp=SPP, dz=0.05)
    for o in vs:
        bpy.data.objects.remove(o)
    L.save_blend()


if __name__ == '__main__':
    a = L.args(); main(a[0] if a else 'review')
