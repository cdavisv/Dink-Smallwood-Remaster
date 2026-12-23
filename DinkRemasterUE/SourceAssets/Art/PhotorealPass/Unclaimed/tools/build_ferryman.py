"""ferryman (426 people/boatman/c12r3-): the ferryman of Hell on SCR_085 (s7-hell.c makes him, s7-boat.c is his script).

A hooded figure stands in the bow of a clinker-built boat and works one long sweep over the port side; a pierced iron
lantern hangs from a gallows post in the bow. One skinned mesh on a 15-bone rig of its own and one looping clip, Row,
3.2 s (the 16 pictures at sp_frame_delay 200). +X is the bow, +Y port, z = 0 the surface the boat floats on.

    ~/Work/ArtDec23Notes/bl.sh blender -b --factory-startup -t 4 --python-exit-code 1 --python build_ferryman.py -- review|final|export

review: the dense source only, three renders into Unclaimed/_review. final: game mesh, bake, rig, clip, LODs, .blend,
manifest and renders. export (after final): Export/SK_Ferryman_PR_LOD0..2.fbx and Export/A_Ferryman_Row.fbx for
DINK_PHOTOREAL_ONLY=ferryman Scripts/import_photoreal_art.sh.
"""
import bpy, bmesh, math, os, sys, json
import numpy as np
from mathutils import Matrix, Vector, Quaternion
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pplib as L
import creature as C
from pplib import NT, smoothstep, fbm

SCRIPT = 'build_ferryman.py'
ASSET = 'SK_Ferryman_PR'
OUT = os.path.join(L.UNC, 'ferryman', 'Ferryman')
PX = 4096
FPS = 30
FRAMES = 96                                  # 3.2 s: 16 pictures x 200 ms (s7-hell.c sp_frame_delay)

# ------------------------------------------------------------------ hull lines
X0, LEN = -3.5, 7.2
NSTRAKE = 7
THICK = 0.035


def _eb(v, a): return np.clip((np.asarray(v, float) - a) / (1 - a), 0, 1)
def _es(v, a): return np.clip((a - np.asarray(v, float)) / a, 0, 1)
def beam(v): return 1.08 * np.maximum(np.sin(np.pi * np.clip(v, 0, 1) ** 0.9), 0) ** 0.46
def keel(v): return -0.26 + 0.95 * _eb(v, 0.78) ** 2.2 + 0.55 * _es(v, 0.20) ** 2.2
def sheer(v): return 0.62 + 1.80 * _eb(v, 0.60) ** 2 + 0.70 * _es(v, 0.40) ** 2
def v_of(x): return (x - X0) / LEN


def hull_point(s, v, inset=0.0, clinker=False):
    """s 0 (keel) .. 1 (sheer) on the port side; v 0 (stern) .. 1 (bow). inset moves the point inboard along the section."""
    s = np.asarray(s, float); v = np.asarray(v, float); a = s * np.pi / 2
    B = beam(v); K = keel(v); S = sheer(v); zf = 1 - np.cos(a) ** 1.3
    y = B * np.sin(a) ** 0.7; z = K + (S - K) * zf
    x = X0 + LEN * v + 0.25 * _eb(v, 0.78) ** 2 * zf ** 1.5 - 0.35 * _es(v, 0.20) ** 2 * zf ** 1.5
    # outward direction in the section plane (numerically)
    da = 1e-3; a2 = np.clip(a + da, 0, np.pi / 2); a1 = np.clip(a - da, 0, np.pi / 2)
    ty = B * (np.sin(a2) ** 0.7 - np.sin(a1) ** 0.7); tz = (S - K) * (np.cos(a1) ** 1.3 - np.cos(a2) ** 1.3)
    ln = np.sqrt(ty * ty + tz * tz) + 1e-9; ny = tz / ln; nz = -ty / ln
    off = -inset
    if clinker:
        k = s * NSTRAKE; off = off + 0.020 * (1 - (k - np.floor(k))) * np.clip(B / 0.25, 0, 1)
    return np.stack([x, y + ny * off, z + nz * off], -1)


def half_breadth(x, z):
    v = v_of(x); K = keel(v); S = sheer(v); zf = np.clip((z - K) / max(S - K, 1e-6), 0, 1)
    return float(beam(v) * (1 - (1 - zf) ** (2 / 1.3)) ** 0.35)


def hull(hi, c):
    nu, nv = (2 * NSTRAKE * 30 + 1, 300) if hi else (35, 46)

    def fn(U, V):
        u = 2 * U - 1; P = hull_point(np.abs(u), 0.004 + 0.992 * V, clinker=hi); P[:, 1] *= np.where(u < 0, -1.0, 1.0); return P
    o = L.grid_surface('hull', fn, nu, nv, c, closed_u=False)
    o.data.update()
    if sum(f.normal.y * f.center.y for f in o.data.polygons) < 0:                 # normals must point out of the boat
        o.data.flip_normals()
    L.mod(o, 'SOLIDIFY', thickness=THICK, offset=-1.0, use_even_offset=True); L.apply_mods(o)
    o.data.polygons.foreach_set('use_smooth', [True] * len(o.data.polygons)); return o


def spine(hi, c):
    """stern post, keel and stem in one timber, with the horn the stem ends in"""
    pts = []
    for s in np.linspace(1, 0.06, 14):
        p = hull_point(s, 0.0); pts.append((p[0] - 0.03, 0, p[2], 0.085, 0.05, 5))
    for v in np.linspace(0.03, 0.97, 40):
        p = hull_point(0.0, v); pts.append((p[0], 0, p[2] - 0.03, 0.085, 0.05, 5))
    for s in np.linspace(0.06, 1, 16):
        p = hull_point(s, 1.0); pts.append((p[0] + 0.03, 0, p[2], 0.085, 0.05, 5))
    top = hull_point(1.0, 1.0)
    for dx, dz, k in ((0.07, 0.14, 0.9), (0.10, 0.28, 0.7), (0.06, 0.40, 0.45)):
        pts.append((top[0] + dx, 0, top[2] + dz, 0.085 * k, 0.05 * k, 4))
    ts = hull_point(1.0, 0.0); pts = [(ts[0] - 0.05, 0, ts[2] + 0.16, 0.06, 0.04, 4)] + pts
    return L.sweep('spine', pts, nu=24 if hi else 6, nv=260 if hi else 54, c=c, up=(0, 1, 0), cap=0.5)


def rails(hi, c):
    out = []
    for sg in (1, -1):
        vs = np.linspace(0.012, 0.988, 160 if hi else 40); P = hull_point(np.ones_like(vs), vs)
        rows = [(p[0], sg * (p[1] + 0.012), p[2] + 0.012, 0.05, 0.04, 4) for p in P]
        out.append(L.sweep('rail_%d' % sg, rows, nu=20 if hi else 5, nv=len(vs), c=c, up=(0, 0, 1), cap=0.4))
    return out


def ribs(hi, c):
    out = []
    for i, x in enumerate(np.arange(-2.85, 2.9, 0.55)):
        v = v_of(x); n = 60 if hi else 11; s = np.linspace(-0.93, 0.93, n)
        P = hull_point(np.abs(s), np.full(n, v), inset=THICK + 0.03); P[:, 1] *= np.sign(s + 1e-12)
        rows = [(p[0], p[1], p[2], 0.035, 0.032, 5) for p in P]
        out.append(L.sweep('rib_%d' % i, rows, nu=16 if hi else 4, nv=n, c=c, up=(1, 0, 0), cap=0.5))
    return out


def beam_box(name, a, b, w, h, c, hi, up=(0, 0, 1), n=7, taper=1.0):
    """straight squared timber from a to b: w across, h along `up`"""
    a = np.array(a, float); b = np.array(b, float); k = 16 if hi else 5
    rows = [tuple(a + (b - a) * t) + (w / 2 * (1 + (taper - 1) * t), h / 2 * (1 + (taper - 1) * t), n) for t in np.linspace(0, 1, 4)]
    return L.sweep(name, rows, nu=32 if hi else 4, nv=max(k, 5) if not hi else 40, c=c, up=up, cap=0.82)


FLOOR = 0.10


def boards(hi, c):
    out = []
    for j, y in enumerate(np.arange(-0.6, 0.61, 0.2)):
        xs = [x for x in np.arange(-3.0, 3.0, 0.05) if half_breadth(x, FLOOR) > abs(y) + 0.13]
        if len(xs) < 8:
            continue
        gap = 0.012 if hi else 0.0
        out.append(beam_box('board_%d' % j, (xs[0], y, FLOOR - 0.016), (xs[-1], y, FLOOR - 0.016), 0.2 - gap, 0.032, c, hi, n=9))
    for i, (x, z) in enumerate(((-1.75, 0.50), (-0.35, 0.46))):                # two thwarts
        hb = half_breadth(x, z) - 0.02
        out.append(beam_box('thwart_%d' % i, (x, -hb, z), (x, hb, z), 0.26, 0.045, c, hi, n=8))
    return out


# ------------------------------------------------------------------ gallows post and lantern
PX_, PTOP = 3.15, 4.40
HOOK = np.array((4.30, 0.0, 4.13))            # where the lantern's ring hangs under the arm
LANT_TOP = HOOK[2] - 0.30


def gallows(hi, c):
    v = v_of(PX_); zp = float(sheer(v)) - 0.10; hb = half_breadth(PX_, zp) - 0.02
    post = beam_box('post', (PX_, 0, float(keel(v)) + 0.05), (PX_, 0, PTOP), 0.24, 0.24, c, hi, up=(1, 0, 0), n=7)
    cap = L.lathe('post_cap', [(0.0, PTOP + 0.16), (0.10, PTOP + 0.05), (0.175, PTOP), (0.175, PTOP - 0.035), (0.0, PTOP - 0.035)], seg=4, c=c)
    L.xform(cap, Matrix.Translation((PX_, 0, 0)) @ Matrix.Rotation(math.radians(45), 4, 'Z')); cap.data.polygons.foreach_set('use_smooth', [False] * len(cap.data.polygons))
    partner = beam_box('partner', (PX_, -hb, zp), (PX_, hb, zp), 0.42, 0.06, c, hi, n=8)
    arm = beam_box('arm', (PX_ - 0.05, 0, 3.92), (HOOK[0] + 0.14, 0, HOOK[2] + 0.165), 0.15, 0.17, c, hi, up=(0, 1, 0), n=7, taper=0.8)
    brace = beam_box('brace', (PX_ + 0.03, 0, 3.22), (PX_ + 0.80, 0, 4.10), 0.11, 0.11, c, hi, up=(0, 1, 0), n=6)
    pin = beam_box('pin', (PX_ - 0.48, 0, 4.02), (PX_ + 0.05, 0, 4.02), 0.11, 0.11, c, hi, up=(0, 1, 0), n=6)
    return [post, cap, partner, arm, brace, pin]


def irons(hi, c):
    """straps on the post and the hook under the arm (boat bone)"""
    seg = 40 if hi else 4; out = []
    for i, z in enumerate((3.30, 3.86, 4.16)):
        o = L.lathe('strap_%d' % i, [(0.172, z - 0.035), (0.182, z - 0.035), (0.182, z + 0.035), (0.172, z + 0.035)], seg=4, c=c, cap0=False, cap1=False)
        L.xform(o, Matrix.Translation((PX_, 0, 0)) @ Matrix.Rotation(math.radians(45), 4, 'Z')); o.data.polygons.foreach_set('use_smooth', [False] * len(o.data.polygons)); out.append(o)
    eye = L.ring('hook_eye', 0.045, 0.012, c, seg=24 if hi else 8, sides=10 if hi else 4)
    L.xform(eye, Matrix.Translation((HOOK[0], 0, HOOK[2] + 0.045)) @ Matrix.Rotation(math.pi / 2, 4, 'X')); out.append(eye)
    band = L.lathe('hook_band', [(0.095, -0.03), (0.103, -0.03), (0.103, 0.03), (0.095, 0.03)], seg=4, c=c, cap0=False, cap1=False)
    L.xform(band, Matrix.Translation((HOOK[0], 0, HOOK[2] + 0.165)) @ Matrix.Rotation(math.radians(70), 4, 'Y') @ Matrix.Rotation(math.radians(45), 4, 'Z')); out.append(band)
    return out


LR, LH = 0.165, 0.50                             # lantern body radius and height


def lantern(hi, c):
    """returns (iron parts, glowing parts); the bone pivot is HOOK"""
    seg = 48 if hi else 12; cx, zt = HOOK[0], LANT_TOP; iron = []; glow = []
    for i in range(3):                           # chain
        o = L.ring('link_%d' % i, 0.034, 0.009, c, seg=20 if hi else 6, sides=8 if hi else 3)
        L.xform(o, Matrix.Translation((cx, 0, HOOK[2] - 0.045 - 0.058 * i)) @ Matrix.Rotation(math.pi / 2 * (i % 2), 4, 'Z') @ Matrix.Rotation(math.pi / 2, 4, 'X') @ Matrix.Diagonal((1, 1.35, 1, 1)))
        iron.append(o)
    top = L.ring('lantern_ring', 0.04, 0.011, c, seg=20 if hi else 6, sides=8 if hi else 3)
    L.xform(top, Matrix.Translation((cx, 0, zt + 0.075)) @ Matrix.Rotation(math.pi / 2, 4, 'X')); iron.append(top)
    capz = zt - 0.17
    cap = L.lathe('lantern_cap', [(0.0, zt + 0.04), (0.03, zt + 0.03), (0.045, zt - 0.02), (0.10, zt - 0.09), (LR + 0.035, capz - 0.005), (LR + 0.035, capz - 0.03), (LR - 0.005, capz - 0.03)], seg=seg, c=c, cap1=False)
    zb = capz - 0.03 - LH
    body = L.lathe('lantern_body', [(LR, capz - 0.03), (LR, zb)], seg=seg * (4 if hi else 1), c=c, cap0=False, cap1=False)
    if hi:
        L.mod(body, 'SUBSURF', levels=3, render_levels=3).subdivision_type = 'SIMPLE'; L.apply_mods(body)
    base = L.lathe('lantern_base', [(LR - 0.005, zb), (LR + 0.03, zb), (LR + 0.03, zb - 0.03), (LR - 0.03, zb - 0.07), (0.05, zb - 0.085), (0.0, zb - 0.12)], seg=seg, c=c, cap0=False)
    for o in (cap, body, base):
        L.xform(o, Matrix.Translation((cx, 0, 0)))
    iron += [cap, base]
    if hi:
        for k in range(8):
            a = 2 * math.pi * (k + 0.5) / 8; p = (cx + (LR + 0.006) * math.cos(a), (LR + 0.006) * math.sin(a))
            iron.append(L.tube('lantern_bar_%d' % k, [(p[0], p[1], capz - 0.03), (p[0], p[1], zb)], 0.011, sides=8, c=c))
        for k, z in enumerate((capz - 0.03 - LH * 0.33, capz - 0.03 - LH * 0.66)):
            o = L.ring('lantern_band_%d' % k, LR + 0.004, 0.011, c, seg=48, sides=8, squash=1.6); L.xform(o, Matrix.Translation((cx, 0, z))); iron.append(o)
    glow.append(body)
    return iron, glow


# ------------------------------------------------------------------ the sweep (oar) and its crutch
LOCK_X = 2.05
_vl = v_of(LOCK_X)
LOCK = np.array((LOCK_X, float(beam(_vl)) - 0.03, float(sheer(_vl)) + 0.24))
IN_LEN, OUT_LEN = 1.25, 3.25
GRIP = (0.50, 0.95)                           # hands, metres inboard of the crutch: left (port), right


def oar_dir(phi, delta):
    """unit vector from the crutch to the blade: phi = sweep towards the bow, delta = dip below the horizontal (radians)"""
    return np.array((math.sin(phi) * math.cos(delta), math.cos(phi) * math.cos(delta), -math.sin(delta)))


REST_PHI, REST_DELTA = math.radians(5), math.radians(22.6)
D0 = oar_dir(REST_PHI, REST_DELTA)


def oar(hi, c):
    pt = lambda d: tuple(LOCK + D0 * d)
    rows = [pt(-IN_LEN) + (0.020, 0.020, 2), pt(-IN_LEN + 0.03) + (0.027, 0.027, 2), pt(-0.6) + (0.029, 0.029, 2), pt(0.0) + (0.032, 0.032, 2), pt(1.2) + (0.029, 0.029, 2),
            pt(2.15) + (0.024, 0.024, 2), pt(2.35) + (0.018, 0.045, 3), pt(2.6) + (0.012, 0.085, 3.5), pt(3.0) + (0.010, 0.092, 4), pt(OUT_LEN - 0.05) + (0.008, 0.075, 4), pt(OUT_LEN) + (0.006, 0.04, 3)]
    up = np.cross(D0, np.cross((0, 0, 1), D0)); up /= np.linalg.norm(up)
    shaft = L.sweep('oar', rows, nu=28 if hi else 6, nv=220 if hi else 20, c=c, up=tuple(up), cap=0.5)
    collar = L.sweep('oar_collar', [pt(-0.11) + (0.039, 0.039, 2), pt(-0.05) + (0.041, 0.041, 2), pt(0.05) + (0.041, 0.041, 2), pt(0.11) + (0.039, 0.039, 2)], nu=24 if hi else 6, nv=24 if hi else 5, c=c, up=tuple(up), cap=0.8)
    return [shaft], [collar]


def crutch(hi, c):
    """the carved crutch on the port rail the sweep works in (boat bone)"""
    b = LOCK - np.array((0, 0, 0.24)); out = [beam_box('crutch_foot', b + (-0.17, 0.0, 0.03), b + (0.17, 0.0, 0.03), 0.10, 0.09, c, hi, n=6)]
    for i, dx in enumerate((-0.075, 0.075)):
        rows = [(LOCK[0] + dx, LOCK[1], b[2] + 0.05, 0.03, 0.035, 4), (LOCK[0] + dx * 1.05, LOCK[1], LOCK[2] - 0.05, 0.027, 0.032, 4), (LOCK[0] + dx * 1.25, LOCK[1], LOCK[2] + 0.07, 0.02, 0.026, 3)]
        out.append(L.sweep('crutch_horn_%d' % i, rows, nu=16 if hi else 5, nv=24 if hi else 5, c=c, up=(1, 0, 0), cap=0.4))
    return out


# ------------------------------------------------------------------ the figure
FIG = np.array((LOCK_X - 0.62, 0.08, FLOOR))
YAW = math.radians(10)
MFIG = Matrix.Translation(Vector(FIG)) @ Matrix.Rotation(YAW, 4, 'Z')
def fw(p): return np.array(MFIG @ Vector(p))                    # figure space -> boat space
SH = {'l': (0.07, 0.24, 1.57), 'r': (0.07, -0.24, 1.57)}
L1, L2 = 0.41, 0.39
HIP_Z = 0.95
ZS = (1.06, 1.26, 1.45, 1.70, 1.98)                           # spine_01, spine_02, spine_03, head, head tail


def lean_x(z): return 0.11 * float(smoothstep(0.9, 1.65, z))    # the stoop of the rest pose


def robe(hi, c):
    rows = [(0.02, 0, 0.0, 0.40, 0.37, 2.3), (0.02, 0, 0.12, 0.37, 0.34, 2.3), (0.02, 0, 0.5, 0.30, 0.27, 2.2), (0.01, 0, 0.95, 0.245, 0.21, 2.2), (lean_x(1.2), 0, 1.2, 0.215, 0.185, 2.2),
            (lean_x(1.42), 0, 1.42, 0.25, 0.20, 2.3), (lean_x(1.57), 0, 1.57, 0.265, 0.17, 2.4), (lean_x(1.68), 0, 1.68, 0.13, 0.115, 2.0), (lean_x(1.74), 0, 1.74, 0.09, 0.09, 2.0)]
    o = L.sweep('robe', rows, nu=220 if hi else 28, nv=260 if hi else 30, c=c, up=(1, 0, 0), cap=0.6)
    P = L.co(o); ang = np.arctan2(P[:, 1], P[:, 0] - 0.02); z = P[:, 2]; r = np.hypot(P[:, 1], P[:, 0] - 0.02) + 1e-9
    low = smoothstep(1.25, 0.2, z)                                # folds deepen towards the hem
    wob = fbm(P * np.array((1, 1, 0.35)), 21, 1.6, 3); ang = ang + 0.9 * wob + 0.25 * np.sin(2.3 * z + 1.0)
    d = 0.034 * low * np.sin(5 * ang + 1.3 + 0.8 * np.sin(2.1 * z)) * (0.55 + 0.9 * np.abs(wob))
    if hi:
        d = d + 0.011 * low * np.sin(11 * ang + 4.0 * z + 2.0 * np.sin(3 * ang)) * (0.3 + 1.4 * np.abs(fbm(P, 33, 2.5, 2))) + 0.006 * smoothstep(1.6, 0.9, z) * np.sin(23 * ang + 1.7 * np.sin(6 * z)) * (0.4 + low)
        d = d + 0.006 * fbm(P, 3, 9.0, 3) + 0.012 * smoothstep(1.0, 1.25, z) * smoothstep(1.5, 1.25, z) * np.sin(z * 55 + 2 * np.sin(4 * ang))     # the cord's gathers at the waist
    rad = np.stack([(P[:, 0] - 0.02) / r, P[:, 1] / r, np.zeros_like(r)], 1) * (z > 0.004)[:, None] * (z < 1.6)[:, None]
    L.set_co(o, P + rad * d[:, None]); return o


def cord(hi, c):
    o = L.ring('cord', 0.205, 0.016, c, seg=64 if hi else 14, sides=10 if hi else 4, squash=1.0)
    L.xform(o, Matrix.Translation((lean_x(1.2) + 0.005, 0, 1.19)) @ Matrix.Diagonal((0.93, 1.06, 1, 1)) @ Matrix.Rotation(math.radians(-6), 4, 'Y'))
    tail = L.sweep('cord_tail', [(lean_x(1.2) + 0.20, 0.06, 1.185, 0.014, 0.014, 2), (lean_x(1.2) + 0.235, 0.07, 1.05, 0.013, 0.013, 2), (0.245, 0.075, 0.80, 0.013, 0.013, 2), (0.25, 0.07, 0.62, 0.02, 0.02, 2)],
                   nu=10 if hi else 4, nv=30 if hi else 5, c=c, up=(0, 1, 0), cap=0.5)
    return [o, tail]


HEAD = np.array((0.215, 0.0, 1.80))
FACE = np.array((0.80, 0.0, -0.60)) / math.hypot(0.80, 0.60)


def hood(hi, c):
    seg = 96 if hi else 18; o = C.ball('hood', tuple(HEAD), 1.0, c, seg=seg, squash=(0.205, 0.180, 0.235))
    P = L.co(o); q = (P - HEAD) / np.array((0.205, 0.180, 0.235)); up = np.clip(q[:, 2], 0, 1); back = np.clip(-q[:, 0], -1, 1)
    peak = smoothstep(0.35, 1.0, up * (0.75 + 0.25 * back))
    P = P + np.outer(peak ** 1.6, (-0.085, 0, 0.20)); P[:, 1] *= 1 - 0.55 * peak ** 2                    # the point of the hood
    drape = smoothstep(-0.2, -1.0, q[:, 2]); P = P + np.outer(drape, (-0.07, 0, -0.10)); P[:, 1] *= 1 + 0.45 * drape
    P = P + np.outer(smoothstep(0.2, 1.0, q @ FACE), FACE * 0.07)                                         # the cowl stands forward of the face
    if hi:
        P = P + L.vnormals(o) * (0.006 * fbm(P, 11, 14.0, 3) + 0.006 * np.sin(q[:, 2] * 9 + 3 * q[:, 1]) * (1 - peak))[:, None]
    L.set_co(o, P)
    bm = bmesh.new(); bm.from_mesh(o.data); bm.faces.ensure_lookup_table()
    kill = [f for f in bm.faces if ((np.array(f.calc_center_median()) - HEAD) / np.array((0.205, 0.180, 0.235))) @ FACE > 0.70]
    bmesh.ops.delete(bm, geom=kill, context='FACES'); bm.to_mesh(o.data); bm.free()
    L.mod(o, 'SOLIDIFY', thickness=0.022, offset=-1.0); L.apply_mods(o); o.data.polygons.foreach_set('use_smooth', [True] * len(o.data.polygons))
    void = C.ball('hood_void', tuple(HEAD + np.array((-0.02, 0, -0.01))), 1.0, c, seg=32 if hi else 10, squash=(0.165, 0.145, 0.19))
    mantle = C.ball('mantle', (lean_x(1.56) - 0.01, 0, 1.585), 1.0, c, seg=80 if hi else 16, squash=(0.235, 0.345, 0.135))
    if hi:
        Pm = L.co(mantle); Pm = Pm + L.vnormals(mantle) * (0.008 * fbm(Pm, 5, 11.0, 3) + 0.010 * fbm(Pm, 8, 4.0, 2))[:, None]; L.set_co(mantle, Pm)
    return o, void, mantle


def ik(S, W, pole):
    """elbow of a two-bone arm from shoulder S to wrist W; the wrist is pulled in when it is out of reach. Returns (E, W')"""
    S = np.array(S, float); W = np.array(W, float); d = np.linalg.norm(W - S); dc = min(max(d, abs(L1 - L2) + 0.02), (L1 + L2) * 0.985); u = (W - S) / max(d, 1e-9)
    a = (L1 * L1 - L2 * L2 + dc * dc) / (2 * dc); h = math.sqrt(max(L1 * L1 - a * a, 0.0)); p = np.array(pole, float); p = p - u * (p @ u); p /= np.linalg.norm(p) + 1e-9
    return S + u * a + p * h, S + u * dc


def grip_point(side, D=None, lock=None): return (LOCK if lock is None else lock) + (D0 if D is None else D) * (-GRIP[0 if side == 'l' else 1])


def wrist_rest(side):
    g = grip_point(side); n = fw(SH[side]) - g; n = n - D0 * (n @ D0); n /= np.linalg.norm(n); return g + n * 0.085, n


def pole(side): return np.array(MFIG.to_3x3() @ Vector((-0.25, 0.55 if side == 'l' else -0.55, -0.8)))


def arm_rest(side):
    S = fw(SH[side]); W, n = wrist_rest(side); E, W2 = ik(S, W, pole(side)); return S, E, W


def sleeves(hi, c):
    out = []
    for side in 'lr':
        S, E, W = arm_rest(side); a = (E - S) / np.linalg.norm(E - S); b = (W - E) / np.linalg.norm(W - E)
        rows = [tuple(S - a * 0.07) + (0.115, 0.125, 2.1), tuple(S + a * 0.06) + (0.105, 0.115, 2.1), tuple((S + E) / 2) + (0.092, 0.10, 2.1), tuple(E) + (0.088, 0.095, 2.1),
                tuple(E + (W - E) * 0.55 - np.array((0, 0, 0.012))) + (0.085, 0.105, 2.1), tuple(W - b * 0.05 - np.array((0, 0, 0.035))) + (0.082, 0.13, 2.2), tuple(W + b * 0.015 - np.array((0, 0, 0.055))) + (0.080, 0.15, 2.3)]
        o = L.sweep('sleeve_' + side, rows, nu=120 if hi else 14, nv=140 if hi else 14, c=c, up=(0, 0, 1), cap=0.12)
        if hi:
            P = L.co(o); t = np.clip(((P - S) @ (W - S)) / ((W - S) @ (W - S)), 0, 1); N = L.vnormals(o)
            d = 0.009 * np.sin(t * 38 + 3 * np.sin(P[:, 2] * 30)) * smoothstep(0.02, 0.2, t) * smoothstep(1.0, 0.85, t) + 0.005 * fbm(P, 7, 16.0, 3)
            L.set_co(o, P + N * d[:, None])
        out.append(o)
    return out


def hands(hi, c):
    out = {}
    for side in 'lr':
        g = grip_point(side); W, n = wrist_rest(side); a = D0; b = np.cross(a, n); r0 = 0.03; parts = []
        M = np.stack([a, n, b], 1)                                   # columns: along the shaft, towards the wrist, across
        palm = C.ball('palm', (0, 0, 0), 1.0, c, seg=28 if hi else 8, squash=(0.052, 0.022, 0.046)); P = L.co(palm) @ M.T + (g + n * (r0 + 0.020)); L.set_co(palm, P); parts.append(palm)
        for k, da in enumerate((-0.036, -0.012, 0.012, 0.036)):       # four fingers round the shaft
            th = np.linspace(math.radians(35), math.radians(285), 18 if hi else 6); rad = r0 + 0.011
            pts = [g + a * (da + 0.004 * math.sin(t)) + n * (rad * math.cos(t)) + b * (rad * math.sin(t)) for t in th]
            parts.append(L.tube('finger_%d' % k, pts, list(np.linspace(0.0125, 0.008, len(pts))), sides=10 if hi else 4, c=c))
        th = np.linspace(math.radians(-25), math.radians(-150), 10 if hi else 4); rad = r0 + 0.012
        parts.append(L.tube('thumb', [g + a * (-0.062 + 0.02 * i / len(th)) + n * (rad * math.cos(t)) + b * (rad * math.sin(t)) for i, t in enumerate(th)], list(np.linspace(0.015, 0.010, len(th))), sides=10 if hi else 4, c=c))
        fore = (W - arm_rest(side)[1]); fore /= np.linalg.norm(fore)
        parts.append(L.tube('wrist', [g + n * (r0 + 0.012), W - fore * 0.01, W - fore * 0.13], [0.034, 0.029, 0.031], sides=16 if hi else 6, c=c))
        o = L.join(parts, 'hand_' + side); L.fix_normals(o)
        if hi:
            L.mod(o, 'REMESH', mode='VOXEL', voxel_size=0.0028, use_smooth_shade=True); L.apply_mods(o); L.mod(o, 'SMOOTH', factor=0.5, iterations=4); L.apply_mods(o)
            Ph = L.co(o); L.set_co(o, Ph + L.vnormals(o) * (0.0012 * fbm(Ph, 9, 120.0, 3))[:, None])
        o.data.polygons.foreach_set('use_smooth', [True] * len(o.data.polygons)); out[side] = o
    return out


# ------------------------------------------------------------------ materials of the dense source
def _wood(name, su, sv, tint, char=0.0, ember=False, nails=False, pale=False):
    t = NT(name); m = t.mapping(t.uv, scale=(su, sv, 1.0)); s = t.scan('rough_wood', vec=m, proj='FLAT'); sp = t.sep(t.pos); n = t.noise(3.0, 4, 0.6); n2 = t.noise(22.0, 4, 0.6)
    base = t.mix(1.0, s['diff'], tint, blend='MULTIPLY'); base = t.hsv(base, v=t.maprange(n, 0.3, 0.7, 0.75, 1.25))
    grime = t.math('MULTIPLY', t.ramp(n2, [(0.42, 0.0), (0.68, 1.0)]), 0.55); base = t.mix(grime, base, (0.012, 0.010, 0.009))
    rough = t.maprange(s['rough'], 0, 1, 0.55, 0.95) if 'rough' in s else 0.8; em = None; bumpsrc = None
    if char:
        ch = t.math('MULTIPLY', t.maprange(t.math('ADD', sp[2], t.math('MULTIPLY', t.math('SUBTRACT', n, 0.5), 0.5)), 0.02, char, 1.0, 0.0, interp='SMOOTHSTEP'), 0.92)
        base = t.mix(ch, base, (0.010, 0.009, 0.008)); rough = t.mixf(ch, rough, 0.9)
        if ember:
            cell = t.voronoi(55.0, feature='DISTANCE_TO_EDGE'); crack = t.ramp(cell, [(0.0, 1.0), (0.035, 0.0)]); low = t.maprange(sp[2], -0.05, 0.16, 1.0, 0.0, interp='SMOOTHSTEP')
            glow = t.math('MULTIPLY', t.math('MULTIPLY', crack, low), t.ramp(t.noise(7.0, 2, 0.5), [(0.45, 0.0), (0.6, 1.0)])); em = t.mix(glow, (0, 0, 0), (0.55, 0.11, 0.012))
    if nails:
        uv = t.sep(t.uv); sgirth = t.math('ABSOLUTE', t.math('SUBTRACT', t.math('MULTIPLY', uv[0], 2.0), 1.0)); a = t.math('FRACT', t.math('MULTIPLY', sgirth, float(NSTRAKE))); b = t.math('FRACT', t.math('MULTIPLY', uv[1], 44.0))
        da = t.math('MULTIPLY', t.math('SUBTRACT', a, 0.16), 0.25); db = t.math('MULTIPLY', t.math('SUBTRACT', b, 0.5), LEN / 44.0)
        dist = t.math('SQRT', t.math('ADD', t.math('MULTIPLY', da, da), t.math('MULTIPLY', db, db))); nail = t.ramp(dist, [(0.011, 1.0), (0.014, 0.0)]); stain = t.ramp(dist, [(0.012, 0.5), (0.05, 0.0)])
        base = t.mix(stain, base, (0.02, 0.012, 0.008)); base = t.mix(nail, base, (0.03, 0.028, 0.027)); rough = t.mixf(nail, rough, 0.5); bumpsrc = nail
        seam = t.ramp(a, [(0.0, 1.0), (0.05, 0.0)]); base = t.mix(t.math('MULTIPLY', seam, 0.75), base, (0.008, 0.007, 0.006))               # tar in the laps
    if pale:                                                      # the sweep: leather on the grip, a scorched blade
        uv = t.sep(t.uv); grip = t.ramp(uv[1], [(0.085, 1.0), (0.092, 0.0)]); wrap = t.ramp(t.math('FRACT', t.math('ADD', t.math('MULTIPLY', uv[1], 260.0), t.math('MULTIPLY', uv[0], 1.0))), [(0.0, 0.25), (0.12, 1.0)])
        base = t.mix(grip, base, t.mix(wrap, (0.006, 0.005, 0.004), (0.035, 0.022, 0.014))); rough = t.mixf(grip, rough, 0.6); bumpsrc = t.math('MULTIPLY', grip, wrap)
        tip = t.maprange(t.math('ADD', uv[1], t.math('MULTIPLY', t.math('SUBTRACT', n2, 0.5), 0.10)), 0.80, 0.93, 0.0, 1.0, interp='SMOOTHSTEP'); base = t.mix(tip, base, (0.012, 0.010, 0.009))
        edge = t.math('MULTIPLY', t.maprange(uv[1], 0.955, 0.995, 0.0, 1.0), t.ramp(t.noise(60.0, 2, 0.5), [(0.4, 0.0), (0.62, 1.0)])); em = t.mix(edge, (0, 0, 0), (0.6, 0.13, 0.015))
    nrm = t.normalmap(s['nor_gl'], 1.0)
    if bumpsrc is not None:
        nrm = t.bump(bumpsrc, 0.6, 0.002, normal=nrm)
    t.set(base=base, rough=rough, metal=0.0, normal=nrm, emission=em if em is not None else (0.0, 0.0, 0.0), emission_strength=1.0 if em is not None else 0.0); return t.mat


def _iron(name, holes=False):
    t = NT(name); n = t.noise(26.0, 5, 0.65); n2 = t.noise(5.0, 3, 0.5); rust = t.ramp(t.math('ADD', t.math('MULTIPLY', n, 0.6), t.math('MULTIPLY', n2, 0.4)), [(0.50, 0.0), (0.66, 1.0)])
    base = t.mix(n, (0.020, 0.019, 0.018), (0.045, 0.042, 0.040)); base = t.mix(t.math('MULTIPLY', rust, 0.75), base, t.mix(n, (0.085, 0.032, 0.012), (0.16, 0.07, 0.025)))
    rough = t.mixf(rust, t.mixf(n, 0.42, 0.62), 0.88); metal = t.math('SUBTRACT', 1.0, t.math('MULTIPLY', rust, 0.65)); bump = t.bump(t.math('ADD', n, t.math('MULTIPLY', rust, 0.6)), 0.5, 0.0012); em = (0.0, 0.0, 0.0)
    if holes:                                                     # the pierced lantern of the 1997 pictures: rows of round holes with the candle behind
        sp = t.sep(t.pos); ang = t.math('ARCTAN2', sp[1], t.math('SUBTRACT', sp[0], float(HOOK[0])))
        a = t.math('FRACT', t.math('MULTIPLY', t.math('ADD', ang, math.pi), 16.0 / (2 * math.pi))); zb = LANT_TOP - 0.20 - LH; row = t.math('MULTIPLY', t.math('SUBTRACT', sp[2], zb), 7.0 / LH); b = t.math('FRACT', row)
        da = t.math('MULTIPLY', t.math('SUBTRACT', a, 0.5), 2 * math.pi * LR / 16.0); db = t.math('MULTIPLY', t.math('SUBTRACT', b, 0.5), LH / 7.0)
        dist = t.math('SQRT', t.math('ADD', t.math('MULTIPLY', da, da), t.math('MULTIPLY', db, db))); hole = t.ramp(dist, [(0.0125, 1.0), (0.0155, 0.0)]); halo = t.ramp(dist, [(0.014, 0.35), (0.03, 0.0)])
        flick = t.maprange(t.noise(9.0, 2, 0.5), 0.3, 0.7, 0.75, 1.0)
        em = t.mix(hole, t.mix(halo, (0, 0, 0), (0.30, 0.10, 0.015)), t.mix(flick, (1.0, 0.45, 0.07), (1.0, 0.72, 0.26))); base = t.mix(hole, base, (0.5, 0.3, 0.1)); metal = t.math('MULTIPLY', metal, t.math('SUBTRACT', 1.0, hole)); rough = t.mixf(hole, rough, 0.5)
        bump = t.bump(t.math('SUBTRACT', t.math('ADD', n, t.math('MULTIPLY', rust, 0.6)), t.math('MULTIPLY', hole, 3.0)), 0.6, 0.0015)
    t.set(base=base, rough=rough, metal=metal, normal=bump, emission=em, emission_strength=1.0 if holes else 0.0); return t.mat


def _cloth(name):
    t = NT(name); s = t.scan('hessian_230', scale=2.6, proj='BOX', blend=0.35); sp = t.sep(t.pos); n = t.noise(4.0, 5, 0.6); n2 = t.noise(31.0, 4, 0.65); g = t.sep(t.gnormal)
    base = t.mix(1.0, s['diff'], (0.050, 0.054, 0.040), blend='MULTIPLY'); base = t.hsv(base, v=t.maprange(n, 0.25, 0.75, 0.45, 1.7))
    ash = t.math('MULTIPLY', t.math('MULTIPLY', t.maprange(g[2], 0.15, 0.9, 0.0, 1.0), t.ramp(n2, [(0.4, 0.0), (0.7, 1.0)])), 0.5); base = t.mix(ash, base, (0.10, 0.098, 0.075))            # ash settled on what faces up
    wear = t.math('MULTIPLY', t.ramp(t.pointiness, [(0.52, 0.0), (0.60, 1.0)]), 0.35); base = t.mix(wear, base, (0.085, 0.085, 0.06))
    hem = t.maprange(t.math('ADD', sp[2], t.math('MULTIPLY', t.math('SUBTRACT', n2, 0.5), 0.22)), FLOOR + 0.02, FLOOR + 0.42, 1.0, 0.0, interp='SMOOTHSTEP'); base = t.mix(t.math('MULTIPLY', hem, 0.85), base, (0.010, 0.008, 0.007))
    singe = t.math('MULTIPLY', t.maprange(sp[2], FLOOR + 0.25, FLOOR + 0.5, 1.0, 0.0), t.ramp(n2, [(0.55, 0.0), (0.7, 1.0)])); base = t.mix(t.math('MULTIPLY', singe, 0.5), base, (0.07, 0.03, 0.012))
    t.set(base=base, rough=t.maprange(s['rough'], 0, 1, 0.82, 1.0) if 'rough' in s else 0.92, metal=0.0, normal=t.bump(n2, 0.25, 0.0015, normal=t.normalmap(s['nor_gl'], 1.4)), emission=(0.0, 0.0, 0.0), emission_strength=0.0)
    return t.mat


def _plain(name, col, rough=0.9, bump=None):
    t = NT(name); n = t.noise(70.0, 4, 0.6); n2 = t.noise(9.0, 3, 0.5); base = t.mix(n2, tuple(c * 0.55 for c in col), tuple(min(1.0, c * 1.3) for c in col))
    kw = dict(base=base, rough=rough, metal=0.0, emission=(0.0, 0.0, 0.0), emission_strength=0.0)
    if bump:
        v = t.voronoi(bump, feature='DISTANCE_TO_EDGE'); kw['normal'] = t.bump(t.math('ADD', t.ramp(v, [(0.0, 0.0), (0.1, 1.0)]), t.math('MULTIPLY', n, 0.5)), 0.5, 0.0008)
        kw['base'] = t.mix(t.ramp(v, [(0.0, 0.7), (0.08, 0.0)]), base, tuple(c * 0.25 for c in col))
    t.set(**kw); return t.mat


def build(hi, c):
    """parts = [(object, weights)], weights = bone name or fn(P) -> {bone: w array}"""
    parts = []; mats = {}
    if hi:
        mats = {'hull': _wood('hull', 7.0, 5.0, (0.46, 0.21, 0.115), char=0.85, ember=True, nails=True), 'timber': _wood('timber', 2.0, 3.0, (0.40, 0.20, 0.115), char=0.6, ember=True),
                'post': _wood('post_wood', 2.0, 4.0, (0.36, 0.21, 0.13)), 'oar': _wood('oar_wood', 1.0, 9.0, (1.15, 0.98, 0.66), pale=True), 'iron': _iron('iron'), 'pierced': _iron('pierced', holes=True),
                'cloth': _cloth('sackcloth'), 'void': _plain('void', (0.0015, 0.0015, 0.0015), 1.0), 'skin': _plain('dead_skin', (0.20, 0.19, 0.165), 0.72, bump=260.0), 'rope': _plain('rope', (0.16, 0.12, 0.07), 0.95, bump=420.0),
                'leather': _plain('leather', (0.03, 0.02, 0.013), 0.7, bump=300.0)}

    def add(obs, w, mat):
        for o in (obs if isinstance(obs, (list, tuple)) else [obs]):
            if hi:
                o.data.materials.clear(); o.data.materials.append(mats[mat])
            parts.append((o, w))
    add(hull(hi, c), 'boat', 'hull'); add(spine(hi, c), 'boat', 'timber'); add(rails(hi, c), 'boat', 'timber'); add(ribs(hi, c), 'boat', 'timber'); add(boards(hi, c), 'boat', 'timber')
    add(gallows(hi, c), 'boat', 'post'); add(irons(hi, c), 'boat', 'iron'); add(crutch(hi, c), 'boat', 'post')
    iron, glow = lantern(hi, c); add(iron, 'lantern', 'iron'); add(glow, 'lantern', 'pierced')
    shaft, collar = oar(hi, c); add(shaft, 'oar', 'oar'); add(collar, 'oar', 'leather')

    def M3(P): return (np.asarray(P) - FIG) @ np.array(MFIG.to_3x3())            # boat space -> figure space (rows)

    def w_robe(P):
        z = M3(P)[:, 2]; cuts = [(0.25, 0.75), (ZS[0] - 0.07, ZS[0] + 0.07), (ZS[1] - 0.07, ZS[1] + 0.07), (ZS[2] - 0.07, ZS[2] + 0.07), (ZS[3] - 0.04, ZS[3] + 0.03)]
        names = ['boat', 'pelvis', 'spine_01', 'spine_02', 'spine_03', 'head']; k = [smoothstep(a, b, z) for a, b in cuts]; w = {}
        for i, nm in enumerate(names):
            w[nm] = (k[i - 1] if i else 1.0) * ((1 - k[i]) if i < len(k) else 1.0)
        return w

    def w_hood(P):
        z = M3(P)[:, 2]; k = smoothstep(1.60, 1.70, z); return {'spine_03': 1 - k, 'head': k}

    def w_sleeve(side):
        S, E, W = arm_rest(side)

        def fn(P):
            P = np.asarray(P); t1 = ((P - S) @ (E - S)) / ((E - S) @ (E - S)); t2 = ((P - E) @ (W - E)) / ((W - E) @ (W - E)); sh = smoothstep(-0.12, 0.22, t1); el = smoothstep(-0.16, 0.16, t2 * np.linalg.norm(W - E) / 0.4 + (t1 - 1) * 0.0)
            el = smoothstep(0.84, 1.0, t1) * 0.5 + smoothstep(0.0, 0.16, t2) * 0.5
            return {'spine_03': 1 - sh, 'upperarm_' + side: sh * (1 - el), 'lowerarm_' + side: sh * el}
        return fn
    for o in (robe(hi, c),):
        o.data.transform(MFIG); add(o, w_robe, 'cloth')
    for o in cord(hi, c):
        o.data.transform(MFIG); add(o, w_robe, 'rope')
    hd, void, mantle = hood(hi, c)
    for o, m_, w in ((hd, 'cloth', w_hood), (void, 'void', 'head'), (mantle, 'cloth', 'spine_03')):
        o.data.transform(MFIG); add(o, w, m_)
    for o, side in zip(sleeves(hi, c), 'lr'):
        add(o, w_sleeve(side), 'cloth')
    for side, o in hands(hi, c).items():
        add(o, 'hand_' + side, 'skin')
    return parts


# ------------------------------------------------------------------ rig
def bones():
    B = [('root', (0, 0, 0), (0, 0.3, 0), None), ('boat', (0, 0, 0.0), (0.5, 0, 0.0), 'root'), ('lantern', tuple(HOOK), tuple(HOOK - np.array((0, 0, 0.3))), 'boat'),
         ('oar', tuple(LOCK), tuple(LOCK + D0 * 0.6), 'boat'), ('pelvis', tuple(fw((0.01, 0, HIP_Z))), tuple(fw((0.01, 0, ZS[0]))), 'boat')]
    prev = 'pelvis'
    for nm, z0, z1 in (('spine_01', ZS[0], ZS[1]), ('spine_02', ZS[1], ZS[2]), ('spine_03', ZS[2], ZS[3]), ('head', ZS[3], ZS[4])):
        B.append((nm, tuple(fw((lean_x(z0), 0, z0))), tuple(fw((lean_x(z1), 0, z1))), prev)); prev = nm
    for side in 'lr':
        S, E, W = arm_rest(side); f = (W - E) / np.linalg.norm(W - E)
        B += [('upperarm_' + side, tuple(S), tuple(E), 'spine_03'), ('lowerarm_' + side, tuple(E), tuple(W), 'upperarm_' + side), ('hand_' + side, tuple(W), tuple(W + f * 0.09), 'lowerarm_' + side)]
    return B


def rot_about(p, axis, ang):
    return Matrix.Translation(Vector(p)) @ Matrix.Rotation(ang, 4, Vector(axis)) @ Matrix.Translation(-Vector(p))


def swing(a, b):
    a = Vector(a).normalized(); b = Vector(b).normalized(); return a.rotation_difference(b).to_matrix().to_4x4()


def stroke(q):
    """q 0..1 -> (phi, delta, base lean): 0-0.5625 the drive (pictures 9-16, 1), -0.8125 the blade lifted and swung forward with the
    body bent over the loom (2-5), -1 the catch as he straightens (6-8)."""
    s = lambda a, b, x: float(smoothstep(a, b, x))
    A = math.radians(24); dip = REST_DELTA; air = math.radians(-5)
    if q < 0.5625:
        u = q / 0.5625; phi = A - 2 * A * (0.5 - 0.5 * math.cos(math.pi * u) * 0.6 + (u - 0.5) * 0.4)
    else:
        phi = -A + 2 * A * s(0.585, 0.86, q)
    delta = dip + (air - dip) * (s(0.50, 0.60, q) - s(0.84, 0.965, q))
    lean = math.radians(5 + 9 * s(0.1, 0.55, q) + 25 * (s(0.52, 0.66, q) - s(0.76, 0.93, q)) - 9 * s(0.86, 1.0, q))
    return phi, delta, lean


def pose(q, R):
    """delta matrices (boat space) of every bone at phase q. R = rest data: head positions and rest directions."""
    D = {'root': Matrix.Identity(4)}; tau = 2 * math.pi
    D['boat'] = Matrix.Translation((0, 0, 0.018 * math.sin(tau * q + 0.6))) @ Matrix.Rotation(math.radians(1.5) * math.sin(tau * q + 2.2), 4, 'X') @ Matrix.Rotation(math.radians(0.5) * math.sin(tau * q + 0.4), 4, 'Y')
    D['lantern'] = D['boat'] @ rot_about(HOOK, (0, 1, 0), math.radians(5.5) * math.sin(tau * q - 1.1) + math.radians(1.8) * math.sin(2 * tau * q)) @ rot_about(HOOK, (1, 0, 0), math.radians(2.5) * math.sin(tau * q + 2.0))
    phi, delta, lean0 = stroke(q); d = oar_dir(phi, delta)
    D['oar'] = D['boat'] @ Matrix.Translation(Vector(LOCK)) @ swing(D0, d) @ Matrix.Translation(-Vector(LOCK))
    left = Vector(MFIG.to_3x3() @ Vector((0, 1, 0))); fwd = Vector(MFIG.to_3x3() @ Vector((1, 0, 0))); lean = lean0
    reach = 0.5 - 0.5 * math.cos(math.pi * min(q / 0.5625, 1.0)) if q < 0.5625 else 1 - float(smoothstep(0.6, 0.9, q))
    for it in range(80):
        Dp = D['boat'] @ Matrix.Translation(fwd * (0.10 * reach - 0.03)) @ rot_about(R['pelvis'], left, 0.15 * lean) @ rot_about(R['pelvis'], (0, 0, 1), math.radians(-7) * (2 * reach - 1))
        D['pelvis'] = Dp; prev = Dp
        for nm, k in (('spine_01', 0.30), ('spine_02', 0.30), ('spine_03', 0.25)):
            prev = prev @ rot_about(R[nm], left, k * lean); D[nm] = prev
        ok = True; arms = {}
        for side in 'lr':
            S = np.array(D['spine_03'] @ Vector(R['upperarm_' + side])); Wt = np.array(D['oar'] @ Vector(R['hand_' + side])); E, W = ik(S, Wt, np.array(D['spine_03'].to_3x3() @ Vector(pole(side))))
            arms[side] = (S, E, W, Wt); ok = ok and np.linalg.norm(W - Wt) < 0.004
        if ok:
            break
        lean += math.radians(1.0)
    D['head'] = D['spine_03'] @ rot_about(R['head'], left, -0.55 * lean + math.radians(4) * math.sin(tau * q + 1.0)) @ rot_about(R['head'], (0, 0, 1), math.radians(9) * math.sin(tau * q - 0.4))
    for side in 'lr':
        S, E, W, Wt = arms[side]; Rp = D['spine_03'].to_3x3().to_4x4()
        Ru = swing(Rp @ Vector(R['dir_upperarm_' + side]), E - S) @ Rp; D['upperarm_' + side] = Matrix.Translation(Vector(S)) @ Ru @ Matrix.Translation(-Vector(R['upperarm_' + side]))
        Rl = swing(Ru @ Vector(R['dir_lowerarm_' + side]), W - E) @ Ru; D['lowerarm_' + side] = Matrix.Translation(Vector(E)) @ Rl @ Matrix.Translation(-Vector(R['lowerarm_' + side]))
        D['hand_' + side] = D['oar']
    return D, lean


def animate(arm):
    R = {}
    for b in arm.data.bones:
        R[b.name] = Vector(b.head_local); R['dir_' + b.name] = (Vector(b.tail_local) - Vector(b.head_local)).normalized()
    rest = {b.name: b.matrix_local.copy() for b in arm.data.bones}; parent = {b.name: (b.parent.name if b.parent else None) for b in arm.data.bones}
    act = bpy.data.actions.new('Ferryman_Row'); arm.animation_data_create(); arm.animation_data.action = act; leans = []
    for f in range(FRAMES + 1):
        q = ((f % FRAMES) / FRAMES + 0.5) % 1.0                  # frame 1 is picture 1: late in the drive
        D, lean = pose(q, R); leans.append(lean)
        for pb in arm.pose.bones:
            nm = pb.name; Dp = D[parent[nm]] if parent[nm] else Matrix.Identity(4); basis = rest[nm].inverted() @ Dp.inverted() @ D[nm] @ rest[nm]
            pb.rotation_mode = 'QUATERNION'; pb.rotation_quaternion = basis.to_quaternion(); pb.location = basis.to_translation()
            pb.keyframe_insert('rotation_quaternion', frame=f + 1); pb.keyframe_insert('location', frame=f + 1)
    for fc in _fcurves(act):                                     # quaternions stay on one side of the sphere from key to key
        for kp in fc.keyframe_points:
            kp.interpolation = 'LINEAR'
    for pb in arm.pose.bones:
        _unflip(act, pb.name)
    print('ROW: lean %.0f..%.0f deg' % (math.degrees(min(leans)), math.degrees(max(leans)))); return act


def _fcurves(act):
    out = []
    for layer in act.layers:
        for strip in layer.strips:
            for slot in act.slots:
                bag = strip.channelbag(slot)
                if bag:
                    out += list(bag.fcurves)
    return out


def _unflip(act, bone):
    cu = [fc for fc in _fcurves(act) if fc.data_path == 'pose.bones["%s"].rotation_quaternion' % bone]
    if len(cu) != 4:
        return
    cu.sort(key=lambda fc: fc.array_index); n = len(cu[0].keyframe_points); prev = None
    for i in range(n):
        qv = np.array([c.keyframe_points[i].co[1] for c in cu])
        if prev is not None and qv @ prev < 0:
            qv = -qv
            for k, c in enumerate(cu):
                c.keyframe_points[i].co[1] = qv[k]
        prev = qv
    for c in cu:
        c.update()


# ------------------------------------------------------------------ assembly
def weigh(o, w):
    P = L.co(o)
    if isinstance(w, str):
        o.vertex_groups.new(name=w).add(list(range(len(P))), 1.0, 'REPLACE'); return
    W = w(P); tot = sum(np.asarray(v, float) * np.ones(len(P)) for v in W.values())
    for nm, arr in W.items():
        arr = np.asarray(arr, float) * np.ones(len(P)) / np.maximum(tot, 1e-9); g = o.vertex_groups.new(name=nm)
        for i in np.nonzero(arr > 0.003)[0]:
            g.add([int(i)], float(arr[i]), 'REPLACE')


WEAK = ('The 1997 pictures are cropped renders of a larger scene: the boat aft of the figure, the far side of the hull and the whole stroke between pictures 5 and 8 are read into them, not copied. '
        'The figure is cloth over nothing: no face (a black void in the hood), no legs or feet under the robe, hands of four fused fingers that never open; the robe below the hips does not move. '
        'One texture set for boat and figure: about 450 px per metre on the hull, so the nail heads and the weave soften at arm\'s length. The lantern gives no light of its own, only its emissive holes; the flame behind them is a flat glow.')


def renders(R_, obs, tag, d, pose_fn=None, spp=48):
    L.shot(R_, os.path.join(d, '%s_1997.png' % tag), obs, az=-135, el=40, fill=0.9, lens=90, res=(1200, 900), spp=spp)
    L.shot(R_, os.path.join(d, '%s_figure.png' % tag), center=tuple(FIG + np.array((0.25, 0.3, 1.25))), radius=1.35, az=150, el=10, fill=0.9, lens=70, res=(1000, 1000), spp=spp)
    L.shot(R_, os.path.join(d, '%s_port.png' % tag), obs, az=-178, el=8, fill=0.92, lens=70, res=(1400, 900), spp=spp)
    L.shot(R_, os.path.join(d, '%s_lantern.png' % tag), center=(HOOK[0] - 0.4, 0, HOOK[2] - 0.45), radius=0.95, az=-150, el=5, fill=0.9, lens=85, res=(900, 900), spp=spp)


def main(mode):
    if mode == 'export':
        return export()
    L.reset(); hc = L.coll('Source_Hi'); hi_parts = build(True, hc); hi = [o for o, w in hi_parts]
    print('HI', sum(L.tri_count(o) for o in hi), 'triangles in', len(hi), 'objects'); sys.stdout.flush()
    R_ = L.review_setup(ground='burned_ground_01', ground_scale=0.5, exposure=-4.4, sun_rot=-140.0, sun_elev=38.0)
    if R_['ground'] is not None:
        R_['ground'].location.z = -0.02
    if mode == 'review':
        renders(R_, hi, 'Ferryman_hi', L.REVIEW, spp=32); return
    ac = L.coll(ASSET); lo_parts = build(False, ac)
    for o, w in lo_parts:
        weigh(o, w)
    lo = L.join([o for o, w in lo_parts], ASSET + '_LOD0'); lo.data.materials.clear()
    for l in list(lo.data.uv_layers):
        lo.data.uv_layers.remove(l)
    L.clean_mesh(lo); lo.data.polygons.foreach_set('use_smooth', [True] * len(lo.data.polygons)); L.smart_uv(lo, angle=66, margin=0.004); L.pack_uv(lo, margin=0.004)
    print('LOD0', L.tri_count(lo)); sys.stdout.flush()
    ac['dink_class'] = 'creature'; ac['dink_tex_px'] = PX
    files, stats = L.bake_set(lo, hi, PX, OUT, 'Ferryman_PR', extrude=0.03, maxdist=0.07, emissive=True, spp_ao=24, margin=12)
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = None
    e = Image.open(files['E']).convert('RGB').resize((1024, 1024), Image.LANCZOS); e.save(files['E'], optimize=True)
    gm = L.game_material('MI_Ferryman_PR', files, emissive_strength=12.0); L.assign(lo, gm)
    arm = C.make_armature(ASSET + '_Armature', {}, bones(), ac); lo.parent = arm; m = lo.modifiers.new('Armature', 'ARMATURE'); m.object = arm
    L.activate(lo); bpy.ops.object.vertex_group_limit_total(group_select_mode='ALL', limit=4); bpy.ops.object.vertex_group_normalize_all(group_select_mode='ALL', lock_active=False)
    rig = {'method': 'by part: rigid parts weigh 1.0 on one bone, the robe, hood and sleeves are blended along the body by height and along each arm', 'max_influences': max(sum(1 for g in v.groups if g.weight > 1e-4) for v in lo.data.vertices),
           'unweighted_vertices': sum(1 for v in lo.data.vertices if not any(g.weight > 1e-4 for g in v.groups))}
    act = animate(arm)
    lods = [lo] + [C.lod_keep_weights(lo, r, ASSET + '_LOD%d' % (i + 1)) for i, r in enumerate((0.5, 0.25))]
    for o in hi:
        o.hide_render = True; o.hide_viewport = True
    for o in lods[1:]:
        o.hide_render = True
    sc = bpy.context.scene; sc.render.fps = FPS; sc.frame_start = 1; sc.frame_end = FRAMES + 1
    for f, tag in ((1, 'render'), (25, 'render_p05'), (49, 'render_p09'), (73, 'render_p13')):      # pictures 1, 5, 9 and 13 of the 16
        sc.frame_set(f); renders(R_, [lo], tag, OUT) if f == 1 else L.shot(R_, os.path.join(OUT, tag + '.png'), [lo], az=-135, el=42, fill=0.86, lens=90, res=(1200, 900), spp=48)
    sc.frame_set(1); st = L.mesh_stats(lo); soft, hard = L.BUDGET['creature']; blend = os.path.join(OUT, ASSET + '.blend')
    for o in R_['coll'].objects:
        o.hide_render = True
    L.save_blend(blend)
    clips = {'Row': {'loop': True, 'frames': FRAMES, 'fps': FPS, 'duration_s': FRAMES / FPS, 'action': act.name, 'what': 'one stroke of the sweep: 16 pictures x 200 ms (s7-hell.c sp_frame_delay 200)'}}
    json.dump(clips, open(os.path.join(OUT, 'clips.json'), 'w'), indent=1)
    man = {'name': ASSET, 'class': 'creature', 'fbx': L.rel(os.path.join(OUT, 'Export', ASSET + '_LOD0.fbx')), 'lod_fbx': [L.rel(os.path.join(OUT, 'Export', '%s_LOD%d.fbx' % (ASSET, i))) for i in range(3)],
           'source_blend': L.rel(blend), 'build': 'Unclaimed/tools/build_ferryman.py final, then export (through ~/Work/ArtDec23Notes/bl.sh or tools/bl.sh)',
           'dimensions_m': st['dimensions_m'], 'bounds_min_m': st['bounds_min_m'], 'bounds_max_m': st['bounds_max_m'], 'lod0_triangles': st['triangles'],
           'lod1_triangles': L.tri_count(lods[1]), 'lod2_triangles': L.tri_count(lods[2]), 'triangle_budget': {'soft': soft, 'hard': hard, 'within_soft': st['triangles'] <= soft},
           'textures': [{'file': L.rel(p), 'size_px': list(Image.open(p).size), 'channels': {'BC': 'base colour sRGB', 'N': 'tangent normal, OpenGL (green up; flip green on import)', 'ORM': 'R occlusion, G roughness, B metallic',
                                                                                              'E': 'emissive colour sRGB (lantern holes, embers on the scorched strakes and the blade)'}[k]} for k, p in files.items()],
           'materials': ['MI_Ferryman_PR'], 'material_exception': 'a creature: one baked set for the boat, the lantern and the figure on one rig',
           'rig': {'root_bone': 'root', 'bones': [b.name for b in arm.data.bones], 'bone_count': len(arm.data.bones), 'weights': rig, 'rest_pose': 'upright at the sweep, mid-drive',
                   'animation': 'Row (clips.json): in place, 96 frames at 30 fps, loops', 'skeleton': 'bespoke (CONVENTIONS.md section 11: one root bone named root)'},
           'validation': {k: st[k] for k in ('non_manifold_edges', 'open_edges', 'loose_verts', 'zero_area_faces', 'uv_range', 'transforms_applied')}, 'bake_stats': stats,
           'pivot': 'the boat\'s middle on the surface it floats on; the bow on +X, the sweep to port (+Y)', 'families': ['426 people/boatman/c12r3-'], 'origin_ids': [],
           'supersedes': 'the 1997 picture card of the script-made sprite', 'dresses': 'the ferryman of Hell (s7-hell.c on SCR_085): a hooded figure in ash-grey sackcloth rowing a scorched clinker boat with one pale sweep, a pierced iron lantern on a gallows post in the bow',
           'third_party': ['polyhaven rough_wood (CC0)', 'polyhaven hessian_230 (CC0)', 'polyhaven burned_ground_01 (CC0, review renders only)'], 'status': 'imported: /Game/Dink/Photoreal/Creatures/Ferryman, bound as the creatures.json class row `ferryman`',
           'known_weaknesses': WEAK}
    json.dump(man, open(os.path.join(OUT, 'manifest.json'), 'w'), indent=1); print('MANIFEST', OUT)


def export():
    sys.path.insert(0, os.path.join(L.PP, 'Creatures', 'Tools')); keep = list(sys.argv); sys.argv = sys.argv[:sys.argv.index('--') + 1]
    import crlib
    sys.argv = keep; bpy.ops.wm.open_mainfile(filepath=os.path.join(OUT, ASSET + '.blend')); arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    files, verdict = crlib.export_skeletal(ASSET, arm, os.path.join(OUT, 'Export'), {'Row': 'Ferryman_Row'}, 'A_Ferryman', FPS)
    print('[UE] exported', files)


if __name__ == '__main__':
    a = L.args(); main(a[0] if a else 'review')
