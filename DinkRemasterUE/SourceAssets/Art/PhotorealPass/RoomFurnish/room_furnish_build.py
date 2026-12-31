"""Wall furnishings, windows and rugs of the plank-and-plaster house interiors (30 Dec 2026). Built with the prop kit
(Props/tools/props_build.py: same tiling scan sets, vertex-colour weathering and materials); the cloths and the window
panes have their own textures (textures.py).
    DINK_PP=<PhotorealPass> blender -b -t 4 --python room_furnish_build.py [-- name-filter ...]   -> RoomFurnish/_build/
Wall pieces: pivot at the floor below the middle of the piece, y = 0 the timber face of the wall, front -Y. Rugs: pivot in
the middle, on the floor."""
import os
PP = os.environ['DINK_PP']; HERE_ = os.path.join(PP, 'RoomFurnish')
_p = open(os.path.join(PP, 'Props', 'tools', 'props_build.py')).read()
exec(_p[:_p.index('\n# ---------------------------------------------------------------- modules\ndef prop_modules')])
_all = _p[_p.index('    oak = dict(dirt='):_p.index('    mods = prop_modules(rows)')]
OUT = os.path.join(HERE_, '_build'); os.makedirs(OUT, exist_ok=True)
TAG_PLAIN = 90          # cloth and pane surfaces with a picture of their own: no weathering
BACK = 0.022            # pieces fixed to the plaster reach this far behind the timber face


def turned(c, rx=0.0, ry=0.0, rz=0.0, s=1.0):
    """deform for lathe(): scale, turn about the origin, move to c"""
    R = np.array(Matrix.Rotation(rz, 3, 'Z') @ Matrix.Rotation(ry, 3, 'Y') @ Matrix.Rotation(rx, 3, 'X'))
    return lambda P: (P * s) @ R.T + np.array(c, float)


def cloth(m, X, Y, Z, U, V, slot, thick=0.008):
    """a hanging or lying cloth from grids (rows down, columns across): front with the picture, a back `thick` behind it, closed edge"""
    R, C = X.shape; F = []; front = np.stack([X, Y, Z], -1)
    du = np.gradient(front, axis=1); dv = np.gradient(front, axis=0); n = np.cross(du, dv); n /= np.linalg.norm(n, axis=-1, keepdims=True) + 1e-9
    if (n[..., 1].mean() > 0.2) or (abs(n[..., 1].mean()) < 0.2 and n[..., 2].mean() < 0):
        n = -n
    back = front - n * thick; G = R * C
    P = np.concatenate([front.reshape(-1, 3), back.reshape(-1, 3)]); uv = np.stack([U.ravel(), V.ravel()], -1); uv = np.concatenate([uv, uv])
    for i in range(R - 1):
        for j in range(C - 1):
            a, b, c, d = i * C + j, i * C + j + 1, (i + 1) * C + j + 1, (i + 1) * C + j
            F.append([a, b, c, d]); F.append([G + a, G + d, G + c, G + b])
    f = F[0]; k = np.cross(P[f[1]] - P[f[0]], P[f[2]] - P[f[0]])
    ring = [(0, j) for j in range(C)] + [(i, C - 1) for i in range(1, R)] + [(R - 1, j) for j in range(C - 2, -1, -1)] + [(i, 0) for i in range(R - 2, 0, -1)]
    for q in range(len(ring)):
        a = ring[q][0] * C + ring[q][1]; b = ring[(q + 1) % len(ring)][0] * C + ring[(q + 1) % len(ring)][1]
        F.append([b, a, G + a, G + b])
    if np.dot(k, n[0, 0]) < 0:
        F = [x[::-1] for x in F]
    m.add_uv(P, F, [[tuple(uv[i]) for i in f] for f in F], slot, TAG_PLAIN, True)


def rod(m, x0, x1, y, z, r=0.009, slot=2):
    """iron rod with rolled finials, held off the wall by two spikes"""
    m.tube([[x0, y, z], [(x0 + x1) / 2, y, z - 0.003], [x1, y, z]], r, slot, sides=10, tag=TAG_METAL, smooth=True)
    for (x, s) in ((x0, -1), (x1, 1)):
        lathe(m, [(0, -0.018), (0.012, -0.015), (0.019, 0.0), (0.012, 0.015), (0, 0.018)], slot, T_IRON, n=12, tag=TAG_METAL, deform=turned((x + s * 0.012, y, z)))
        xs = x - s * 0.07
        m.tube([[xs, BACK, z + 0.012], [xs, y + 0.012, z + 0.010], [xs, y, z - 0.013], [xs, y - 0.014, z - 0.002], [xs, y - 0.012, z + 0.014]], 0.0055, slot, sides=6, tag=TAG_METAL, smooth=True)


def tapestry(m, W=1.02, H=1.36, top=2.28):
    rod(m, -W / 2 - 0.05, W / 2 + 0.05, -0.045, top + 0.045)
    r = m.rng; v, u = np.mgrid[0:1:57j, 0:1:49j]; ph = r.uniform(0, 6.28, 4)
    fold = (0.30 + 0.70 * v) * (0.012 * np.sin(u * 13.0 + ph[0] + 0.5 * v) + 0.007 * np.sin(u * 22.0 + ph[1] - 0.7 * v)) + 0.006 * vnoise(np.stack([u.ravel() * 2, v.ravel() * 2, 0 * u.ravel()], -1), 5, 1.6).reshape(u.shape)
    x = (u - 0.5) * W * (1 - 0.012 * np.sin(v * 3.1)); z = top - v * H - 0.010 * v * np.sin(u * 5 + ph[2]) - 0.006 * (1 - v) * np.abs(np.sin(u * math.pi * 7))
    y = -0.040 - 0.004 * v - fold
    cloth(m, x, y, z, u, 1 - v, 0)
    for k in range(8):                                       # hanging loops of the same cloth over the rod
        c = -W / 2 + 0.035 + k * (W - 0.07) / 7; a = np.linspace(-0.15, math.pi + 0.15, 13)
        ra, ph_ = np.meshgrid(a, np.linspace(-0.024, 0.024, 3), indexing='ij')
        yy = -0.045 - 0.0135 * np.cos(ra); zz = top + 0.045 + 0.0135 * np.sin(ra)
        zz = np.where((ra < 0) | (ra > math.pi), top - 0.012, zz)
        cloth(m, c + ph_, yy, zz, 0.02 + 0 * ra + (ph_ + 0.03) * 0.3, 0.012 + 0 * ra, 0, 0.003)
    for k in range(34):                                      # warp fringe
        t = (k + 0.5) / 34; x_ = (t - 0.5) * W; j = int(t * 48); y_ = float(y[-1, j]); z_ = float(z[-1, j]); d = r.normal(0, 0.006, 2)
        m.tube([[x_, y_, z_ + 0.004], [x_ + d[0] * 0.4, y_, z_ - 0.03], [x_ + d[0], y_ + d[1] * 0.4, z_ - 0.065]], [0.0035, 0.0045, 0.002], 3, sides=4, tag=TAG_CLOTH, smooth=True, tile=0.4)


def pot(m, prof, slot, c, s=1.0, n=22, **k):
    lathe(m, [(a * s, b * s) for a, b in prof], slot, T_GLAZE, n=n, tag=TAG_CERAMIC, wob=0.012, deform=turned(c, **k))


PLATE_P = [(0, 0.0), (0.055, 0.0), (0.06, 0.004), (0.085, 0.008), (0.118, 0.02), (0.121, 0.024), (0.116, 0.026), (0.084, 0.015), (0.05, 0.0105), (0, 0.010)]
CUP_P = [(0, 0.0), (0.032, 0.0), (0.036, 0.004), (0.04, 0.05), (0.038, 0.088), (0.040, 0.094), (0.036, 0.095), (0.033, 0.088), (0.034, 0.02), (0, 0.012)]


def wall_shelf(m, W=0.96, z0=1.34, kind='A'):
    """two oak boards on shaped cheeks, set with the household's pots and plates. slots: 0 brown, 1 oak, 2 iron, 3 green, 4 blue, 5 linen, 6 tallow"""
    D = 0.21; r = m.rng; zs = (z0, z0 + 0.40)
    for sx in (-1, 1):
        x0 = sx * (W / 2 - 0.05); poly = [(BACK, z0 - 0.17), (-0.05, z0 - 0.16), (-0.10, z0 - 0.09), (-D + 0.02, z0 - 0.03), (-D + 0.02, z0 + 0.03), (-0.115, z0 + 0.12), (-0.105, z0 + 0.27), (-D + 0.035, z0 + 0.37), (-D + 0.035, z0 + 0.44), (-0.06, z0 + 0.52), (BACK, z0 + 0.54)]
        m.prism([(a, b) for a, b in poly], x0 - 0.012, x0 + 0.012, 1, T_TIMBER, tag=TAG_TIMBER, axis=0, mode='board', board=brd(m))
    for z in zs:
        board(m, [-W / 2, -D, z - 0.026], [W / 2, BACK, z], 0.005, 0.0012)
    board(m, [-W / 2 + 0.06, 0.0, z0 + 0.46], [W / 2 - 0.06, BACK, z0 + 0.52], 0.004, 0.001)
    board(m, [-W / 2 + 0.05, -0.052, z0 + 0.03], [W / 2 - 0.05, -0.040, z0 + 0.048], 0.003, 0.0008)      # plate rail
    xs = lambda n: np.linspace(-W / 2 + 0.15, W / 2 - 0.15, n)
    if kind == 'A':
        for i, x in enumerate(xs(3)):                        # plates standing on the lower board, leaning on the wall
            pot(m, PLATE_P, (0, 4, 0)[i], (x + r.normal(0, 0.01), -0.062, z0 + 0.119), 1.0, 30, rx=1.40, rz=float(r.normal(0, 0.05)))
        pot(m, JARS['Jug']['prof'], 3, (-0.30, -0.105, zs[1]), 0.42); pot(m, JARS['Bowl']['prof'], 0, (-0.04, -0.1, zs[1]), 0.48)
        pot(m, JARS['Bowl']['prof'], 0, (-0.045, -0.102, zs[1] + 0.024), 0.46); pot(m, JARS['Vase']['prof'], 4, (0.16, -0.10, zs[1]), 0.40); pot(m, JARS['Storage']['prof'], 0, (0.33, -0.11, zs[1]), 0.36)
        for x in (-0.1, 0.02):
            pot(m, CUP_P, 3, (x, -0.155, z0), 0.9, 16)
        hooks = (-0.28, -0.1, 0.09, 0.27)
        for i, x in enumerate(hooks):                        # cups on hooks under the lower board
            m.tube([[x, -0.13, z0 - 0.02], [x, -0.13, z0 - 0.045], [x, -0.142, z0 - 0.056], [x, -0.154, z0 - 0.046]], 0.0028, 2, sides=6, tag=TAG_METAL, smooth=True)
            if i != 2:
                pot(m, CUP_P, (0, 4, 0, 3)[i], (x + 0.004, -0.15, z0 - 0.145), 0.85, 16, rx=0.25)
                a = np.linspace(-1.35, 1.35, 9); m.tube([[x + 0.004, -0.145 - 0.0 - 0.005, z0 - 0.10 + 0.024 * math.sin(t)] if False else [x + 0.004 + 0.0, -0.150 + 0.030 + 0.022 * math.cos(t), z0 - 0.098 + 0.028 * math.sin(t)] for t in a], 0.0045, (0, 4, 0, 3)[i], sides=8, tag=TAG_CERAMIC, smooth=True, tile=T_GLAZE)
    else:
        pot(m, JARS['Storage']['prof'], 0, (-0.31, -0.105, z0), 0.42); pot(m, JARS['Storage']['prof'], 3, (-0.11, -0.10, z0), 0.36)
        for k in range(4):                                   # folded linen
            zc = z0 + 0.018 + k * 0.034; xa, xb = 0.08 + float(r.normal(0, 0.004)), 0.36 - 0.006 * k + float(r.normal(0, 0.004)); q = np.linspace(-math.pi / 2, math.pi / 2, 9)
            sec = [(-0.02, zc - 0.016)] + [(-0.158 + 0.004 * k - 0.016 * math.cos(t), zc + 0.016 * math.sin(t)) for t in q] + [(-0.02, zc + 0.016)]
            G = np.array([[[xa + (xb - xa) * i / 10, y_, z_ + 0.0022 * math.sin(i * 1.3 + k * 2 + 20 * y_) * (0 < i < 10)] for (y_, z_) in sec] for i in range(11)]); C_ = G.shape[1]
            Fq = [[i * C_ + j, i * C_ + j + 1, (i + 1) * C_ + j + 1, (i + 1) * C_ + j] for i in range(10) for j in range(C_ - 1)] + [[i * C_ + C_ - 1, i * C_, (i + 1) * C_, (i + 1) * C_ + C_ - 1] for i in range(10)] + [list(range(C_))[::-1], [10 * C_ + j for j in range(C_)]]
            Pq = G.reshape(-1, 3); nq = np.cross(Pq[Fq[0][1]] - Pq[Fq[0][0]], Pq[Fq[0][2]] - Pq[Fq[0][0]])
            m.add(Pq, Fq if nq[2] < 0 else [f_[::-1] for f_ in Fq], 5 if k != 2 else 7, T_LINEN, tag=TAG_CLOTH, smooth=True)
        pot(m, JARS['Jug']['prof'], 0, (0.27, -0.10, zs[1]), 0.44); pot(m, JARS['Vase']['prof'], 0, (0.05, -0.09, zs[1]), 0.34)
        lathe(m, [(0, 0), (0.05, 0), (0.055, 0.006), (0.05, 0.012), (0.014, 0.014), (0.012, 0.04), (0.018, 0.045), (0.018, 0.05), (0, 0.05)], 2, T_IRON, n=16, tag=TAG_METAL, deform=turned((-0.12, -0.12, zs[1])))
        lathe(m, [(0, 0), (0.0125, 0), (0.0125, 0.10), (0.010, 0.112), (0, 0.108)], 6, 2.5, n=12, tag=TAG_WAX, wob=0.03, deform=turned((-0.12, -0.12, zs[1] + 0.048)))
        for k, (t, h) in enumerate(((0.042, 0.215), (0.036, 0.235), (0.05, 0.20))):          # three old books
            x = -0.36 + 0.05 * k; m.block([x, -0.17, zs[1] + 0.001], [x + t, -0.01, zs[1] + h], (7, 0, 3)[k], 0.5, 0.006, 0.001, tag=TAG_CLOTH)
    m.stains = [([0, -0.1, zs[0]], 0.2, 0.3)]; m.rubs = [([0.1, -D, zs[0]], 0.3, 0.5), ([-0.2, -D, zs[1]], 0.25, 0.4)]; m.axis = (0.0, 1000.0)


def cloak(m, x, zt, slot, L=1.02, w0=0.05, w1=0.27, seed=1):
    """a wool cloak hung by its collar: pleats that open toward the hem, flat against the wall behind"""
    q = np.random.default_rng(seed); ph = q.uniform(0, 6.28, 5); n = 72
    prof = [(0, 0.0), (0.5, -0.004), (0.9, -0.03)] + [(1.0, -0.06 - (L - 0.06) * i / 26) for i in range(27)] + [(0.93, -L + 0.004), (0.90, -L + 0.12), (0, -L + 0.14)]

    def drape(P):
        t = np.clip(-P[:, 2] / L, 0, 1); a = np.arctan2(P[:, 1], P[:, 0]); q_ = np.hypot(P[:, 0], P[:, 1])
        wid = w0 + (w1 - w0) * (1 - np.exp(-2.6 * t)) / (1 - math.exp(-2.6)) + 0.02 * np.sin(t * 5 + ph[4]); dep = 0.035 + 0.055 * np.minimum(t * 3, 1)
        pl = 1 + (0.05 + 0.24 * np.minimum(t * 1.8, 1)) * (0.6 * np.cos(9 * a + ph[0] + 0.8 * t) + 0.4 * np.cos(14 * a + ph[1] - 1.1 * t))
        X = x + q_ * np.cos(a) * wid * (0.75 + 0.25 * pl); Y = -0.03 - dep * 0.5 + q_ * np.sin(a) * dep * pl
        Z = zt + P[:, 2] - 0.025 * t * np.cos(5 * a + ph[2])
        return np.stack([X, np.minimum(Y, -0.004), Z], -1)
    lathe(m, prof, slot, T_LINEN, n=n, tag=TAG_CLOTH, deform=drape)
    m.tube([[x - 0.02, -0.055, zt - 0.015], [x, -0.062, zt + 0.018], [x + 0.02, -0.055, zt - 0.015]], 0.004, slot, sides=6, tag=TAG_CLOTH, smooth=True, tile=0.4)


def peg_rail(m, W=1.02, z=1.86):
    """slots: 0 madder wool, 1 oak, 2 iron, 3 hessian, 4 rope, 5 olive"""
    board(m, [-W / 2, -0.012, z - 0.05], [W / 2, BACK, z + 0.05], 0.007, 0.0015)
    pegs = np.linspace(-W / 2 + 0.1, W / 2 - 0.1, 5)
    for x in pegs:
        m.tube([[x, 0.0, z - 0.004], [x, -0.05, z + 0.006], [x, -0.088, z + 0.022], [x, -0.10, z + 0.027]], [0.011, 0.009, 0.012, 0.008], 1, sides=10, tag=TAG_TIMBER, smooth=True)
    cloak(m, float(pegs[1]) - 0.02, z + 0.012, 0, seed=4)
    # a felt hat on the fourth peg
    lathe(m, [(0, 0.0), (0.05, 0.004), (0.085, 0.02), (0.098, 0.06), (0.104, 0.10), (0.16, 0.112), (0.205, 0.122), (0.208, 0.117), (0.16, 0.105), (0.10, 0.092), (0, 0.09)][::1], 3, T_HESS, n=32, tag=TAG_CLOTH, wob=0.03,
          deform=turned((float(pegs[3]) + 0.02, -0.145, z - 0.055), rx=-1.36, ry=0.1))
    # coil of rope over the last
    x = float(pegs[4])
    for k in range(4):
        rr = 0.105 + 0.007 * k; a = np.linspace(0, 2 * math.pi, 33)
        m.tube([[x + rr * 0.72 * math.sin(t) + 0.004 * k, -0.045 - 0.011 * k - 0.006 * math.sin(2 * t), z + 0.018 - rr * 1.3 * (1 - math.cos(t))] for t in a], 0.0075, 4, sides=7, tag=TAG_ROPE, smooth=True, tile=0.35, vrange=(0.5, 0.2))
    m.rubs = [([0, -0.1, z], 0.5, 0.3)]; m.axis = (0.0, 1000.0)


def bunch(m, x, y, z, L, slot, n=30, spread=0.075, spike=True):
    r = m.rng
    m.tube([[x, y, z + 0.045], [x, y, z - 0.01]], 0.0022, 4, sides=5, tag=TAG_ROPE, smooth=True, tile=0.35)
    for k in range(2):
        a = np.linspace(0, 2 * math.pi, 11); m.tube([[x + 0.013 * math.cos(t), y + 0.013 * math.sin(t), z - 0.03 - 0.005 * k] for t in a], 0.0025, 4, sides=5, tag=TAG_ROPE, smooth=True, tile=0.35)
    for i in range(n):
        a = r.uniform(0, 6.28); q = math.sqrt(r.uniform(0, 1)); l = L * r.uniform(0.72, 1.05); d = np.array([math.cos(a) * q * spread, math.sin(a) * q * spread * 0.62])
        d[1] = min(d[1], -y * 0.55)
        p = lambda t: [x + d[0] * (0.12 + 0.88 * t ** 1.4), y + d[1] * (0.12 + 0.88 * t ** 1.4), z - 0.0 - l * t + 0.03 * (1 - t)]
        m.tube([p(0), p(0.12), p(0.5)], [0.0022, 0.0018, 0.0016], 4, sides=4, tag=TAG_ROPE, smooth=True, tile=0.35)
        if spike:
            m.tube([p(0.42), p(0.55), p(0.7), p(0.85), p(1.0)], [0.002, 0.0075, 0.010, 0.0075, 0.002], slot, sides=5, tag=TAG_CLOTH, smooth=True, tile=0.3, rough=0.25)
        else:
            for t in (0.4, 0.52, 0.64, 0.76, 0.88, 0.98):
                c = np.array(p(t)); b = r.uniform(0, 6.28); e = c + np.array([math.cos(b) * 0.028, math.sin(b) * 0.018, -0.022]); e[1] = min(e[1], -0.006)
                m.tube([c, (c + e) / 2 + [0, 0, 0.004], e], [0.0015, 0.0095, 0.0015], slot, sides=4, tag=TAG_CLOTH, smooth=True, tile=0.3, shape=[1.0, 0.22, 1.0, 0.22])


def bulbs(m, x, y, z, slot, n=9, s=1.0):
    r = m.rng; L = n * 0.043 * s
    m.tube([[x, y, z + 0.05], [x, y - 0.002, z], [x + 0.006, y, z - L * 0.5], [x - 0.004, y, z - L]], [0.003, 0.010, 0.012, 0.006], 4, sides=7, tag=TAG_ROPE, smooth=True, tile=0.35)
    P_ = [(0, -0.034), (0.010, -0.034), (0.020, -0.029), (0.029, -0.020), (0.0345, -0.009), (0.036, 0.003), (0.033, 0.014), (0.026, 0.024), (0.017, 0.032), (0.010, 0.039), (0.006, 0.047), (0.004, 0.055), (0, 0.056)]
    for i in range(n):
        sd = (-1) ** i; k = s * r.uniform(0.85, 1.12)
        lathe(m, [(a * k, b * k) for a, b in P_], slot, 0.6, n=20, tag=TAG_WAX, wob=0.03, deform=turned((x + sd * 0.028 * s + r.normal(0, 0.004), y - 0.020 * s - 0.012 * (i % 3 == 0), z - 0.03 - i * 0.043 * s), ry=-sd * 0.75, rx=0.2))


def herbs(m, W=0.98, z=2.12):
    """slots: 0 olive, 1 oak, 2 iron, 3 hessian, 4 rope, 5 crust (onions), 6 tallow (garlic), 7 purple-brown"""
    y = -0.085
    m.tube([[-W / 2, y, z], [0, y, z - 0.006], [W / 2, y, z + 0.002]], 0.014, 1, sides=10, tag=TAG_TIMBER, smooth=True, rough=0.04)
    for x in (-W / 2 + 0.09, W / 2 - 0.09):
        board(m, [x - 0.02, y - 0.03, z - 0.032], [x + 0.02, BACK, z - 0.012], 0.004, 0.001)
    zz = z - 0.045
    bunch(m, -0.36, y, zz, 0.40, 0, 34); bunch(m, -0.17, y, zz, 0.34, 3, 22, 0.085, False)
    bulbs(m, 0.02, y, zz, 5, 10); bunch(m, 0.19, y, zz, 0.36, 7, 30); bulbs(m, 0.37, y, zz, 6, 8, 0.78)
    m.axis = (0.0, 1000.0)


def pans(m, W=1.0, z=1.92):
    """slots: 0 iron(brown glaze unused), 1 oak, 2 iron, 3 rope"""
    board(m, [-W / 2, -0.010, z - 0.04], [W / 2, BACK, z + 0.04], 0.006, 0.0015)
    def hook(x):
        m.tube([[x, 0.0, z + 0.012], [x, -0.022, z + 0.012], [x, -0.030, z - 0.02], [x, -0.045, z - 0.035], [x, -0.060, z - 0.022]], 0.0042, 2, sides=7, tag=TAG_METAL, smooth=True)
    def handle(x, z0, z1, w=0.013, y=-0.045):
        m.tube([[x, y, z0], [x, y - 0.002, (z0 + z1) / 2], [x, y, z1 + 0.02]], [w, w * 0.75, w * 0.9], 2, sides=8, tag=TAG_METAL, smooth=True, shape=[1, 0.6, 0.35, 0.6] * 2)
        a = np.linspace(0, 2 * math.pi, 15); m.tube([[x + 0.015 * math.sin(t), y, z1 + 0.028 + 0.017 * math.cos(t) * 1.0] for t in a], 0.0045, 2, sides=6, tag=TAG_METAL, smooth=True)
    for (x, R, h) in ((-0.34, 0.135, 0.045), (0.30, 0.105, 0.055)):           # two pans, their insides to the wall
        hook(x); top = z - 0.055; c = top - 0.24 - R
        lathe(m, [(0, 0.0), (R * 0.78, 0.0), (R * 0.84, 0.004), (R, h), (R * 1.01, h + 0.003), (R * 0.985, h + 0.003), (R * 0.82, 0.008), (0, 0.006)], 2, T_IRON, n=36, tag=TAG_METAL, wob=0.006, deform=turned((x, -0.062, c), rx=-1.50))
        handle(x, c + R * 0.96, top - 0.022)
    x = -0.08; hook(x); top = z - 0.055                                      # ladle
    handle(x, top - 0.34, top - 0.022, 0.009); lathe(m, [(0, 0), (0.03, 0.004), (0.048, 0.022), (0.052, 0.04), (0.049, 0.04), (0.044, 0.024), (0.028, 0.009), (0, 0.006)], 2, T_IRON, n=22, tag=TAG_METAL, deform=turned((x, -0.082, top - 0.385), rx=0.35))
    x = 0.08; hook(x)                                                        # wooden spoon on a thong
    m.tube([[x, -0.05, top + 0.012], [x, -0.048, top - 0.03]], 0.0025, 3, sides=5, tag=TAG_ROPE, smooth=True, tile=0.35)
    m.tube([[x, -0.046, top - 0.02], [x, -0.046, top - 0.2], [x, -0.048, top - 0.30], [x, -0.05, top - 0.335], [x, -0.052, top - 0.375], [x, -0.05, top - 0.405], [x, -0.048, top - 0.415]], [0.008, 0.007, 0.010, 0.024, 0.031, 0.022, 0.006], 1, sides=12, tag=TAG_TIMBER, smooth=True, shape=[1.0, 0.9, 0.55, 0.42, 0.55, 0.9] * 2)
    m.metal_b = 0.45; m.axis = (0.0, 1000.0)


def horn(m, P, rad, **k):
    """tube() turns its section frame where a path runs steeply upward, which pinches it: sweep the beam lying down instead"""
    n0 = len(m.V); m.tube(np.asarray(P)[:, [2, 0, 1]], rad, 0, tag=TAG_BONE2, smooth=True, tile=0.9, vrange=(0.5, 0.15), **k)
    m.V[n0:] = [[b, c, a] for a, b, c in m.V[n0:]]


def antlers(m, z=1.98):
    """slots: 0 bone, 1 oak, 2 iron"""
    sh = [(-0.105, z + 0.15), (0.0, z + 0.175), (0.105, z + 0.15), (0.12, z + 0.02), (0.09, z - 0.09), (0.0, z - 0.19), (-0.09, z - 0.09), (-0.12, z + 0.02)]
    m.prism(sh, -0.018, BACK, 1, T_TIMBER, tag=TAG_TIMBER, axis=1, mode='board', board=brd(m))
    m.rock([0, -0.045, z + 0.02], [0.105, 0.08, 0.15], 0, 0.8, seed=8, sub=3, tag=TAG_BONE2, lump=0.10, facets=0)
    r = m.rng
    for s in (-1, 1):
        base = [np.array(p) for p in ((0.035, -0.06, z + 0.07), (0.075, -0.085, z + 0.13), (0.165, -0.12, z + 0.19), (0.255, -0.145, z + 0.29), (0.285, -0.155, z + 0.41), (0.245, -0.165, z + 0.52), (0.19, -0.165, z + 0.585))]
        t = np.linspace(0, len(base) - 1, 25); P = np.stack([np.interp(t, range(len(base)), [b[k] for b in base]) for k in range(3)], -1)
        for _ in range(14):
            P[1:-1] = (P[:-2] + 2 * P[1:-1] + P[2:]) / 4
        P[:, 0] = P[:, 0] * s + r.normal(0, 0.0015, len(P)); rad = np.interp(np.linspace(0, 1, 25), [0, 0.05, 0.12, 0.6, 1], [0.022, 0.024, 0.016, 0.013, 0.004])
        horn(m, P, rad, sides=12, rough=0.03)
        for (i, d, l) in ((3, (0.10, -0.75, 0.55), 0.13), (6, (0.35, -0.6, 0.75), 0.11), (13, (0.9, -0.25, 0.5), 0.14), (18, (0.75, -0.1, 0.8), 0.13), (21, (-0.6, -0.1, 0.8), 0.08)):
            d = np.array(d) * [s, 1, 1]; d /= np.linalg.norm(d); a = P[i] - d * rad[i] * 0.6; k = np.linspace(0, 1, 7)[:, None]
            horn(m, a + d * l * k + np.array([0, 0, 1]) * 0.03 * k ** 2, np.interp(k[:, 0], [0, 0.2, 1], [rad[i] * 0.95, rad[i] * 0.7, 0.002]), sides=8, rough=0.03)
    for (x_, z_) in ((0, z + 0.135), (0, z - 0.14)):
        nail(m, (x_, -0.018, z_), -2, 0.007, 2)
    m.axis = (0.0, 1000.0)


def window(m, curtains):
    """a leaded casement in a deep oak casing. slots: 0 pane, 1 oak, 2 iron (lead cames), 3 linen, 4 brown glaze"""
    W, z0, z1, F_, D = 1.02, 0.96, 2.12, 0.075, 0.105; hx = W / 2
    for sx in (-1, 1):
        a, b = sorted([sx * hx, sx * (hx - F_)]); m.beam([a, -D, z0 - 0.01], [b, BACK, z1 + 0.01], 0.007, 0.0015, 6, hew=0.0012)
    m.beam([-hx - 0.03, -D - 0.012, z1 - F_], [hx + 0.03, BACK, z1 + 0.012], 0.008, 0.002, 6, hew=0.0012)
    m.beam([-hx - 0.055, -D - 0.075, z0 - 0.045], [hx + 0.055, BACK, z0 + 0.008], 0.010, 0.002, 6, hew=0.0015)      # sill board
    x0, x1, a0, a1 = -hx + F_, hx - F_, z0 + 0.005, z1 - F_
    m.beam([-0.024, -0.052, a0], [0.024, BACK, a1], 0.005, 0.001, 5, hew=0.0008)                                      # meeting stile
    for (la, lb) in ((x0, -0.022), (0.022, x1)):                                                                      # the two casements
        for (p, q) in (((la, a0), (la + 0.026, a1)), ((lb - 0.026, a0), (lb, a1)), ((la, a0), (lb, a0 + 0.03)), ((la, a1 - 0.03), (lb, a1))):
            m.beam([p[0], -0.040, p[1]], [q[0], BACK, q[1]], 0.004, 0.0006, 4, hew=0.0006)
        ga, gb, h0, h1 = la + 0.024, lb - 0.024, a0 + 0.028, a1 - 0.028
        V = [[ga, -0.012, h0], [gb, -0.012, h0], [gb, -0.012, h1], [ga, -0.012, h1]]
        uv = [((x - x0) / (x1 - x0), (z - a0) / (a1 - a0)) for x, _, z in V]
        m.add_uv(V, [[0, 1, 2, 3]], [uv], 0, TAG_PLAIN, False)
        U = lambda x: (x - x0) / (x1 - x0); Vv = lambda z: 1 - (z - a0) / (a1 - a0)                                   # lead cames on the lines of the pane picture
        for sg in (1, -1):
            for k in range(-9, 16):
                pts = []
                for z in np.linspace(h0, h1, 60):                    # u * 6 + sg * v * 9 = k
                    x = x0 + (k - sg * Vv(z) * 9) / 6 * (x1 - x0)
                    if ga <= x <= gb:
                        pts.append([x, -0.0145, z])
                if len(pts) >= 3:
                    m.tube([pts[0], pts[-1]], 0.0036, 2, sides=5, tag=TAG_METAL, smooth=True)
        m.tube([[(-0.036 if la < 0 else 0.036), -0.044, (a0 + a1) / 2 - 0.035], [(-0.036 if la < 0 else 0.036), -0.060, (a0 + a1) / 2], [(-0.036 if la < 0 else 0.036), -0.044, (a0 + a1) / 2 + 0.035]], 0.0045, 2, sides=6, tag=TAG_METAL, smooth=True)
    if curtains:
        zt = z1 + 0.055; rod(m, -hx - 0.05, hx + 0.05, -D - 0.05, zt, 0.008)
        for sx in (-1, 1):
            v, u = np.mgrid[0:1:33j, 0:1:41j]; ph = m.rng.uniform(0, 6.28, 3)
            tie = np.exp(-((v - 0.62) / 0.16) ** 2); wd = 0.27 * (1 - 0.50 * tie) + 0.03 * v
            y = -D - 0.052 - 0.021 * (0.6 + 0.4 * v) * (1 - 0.45 * tie) * np.cos(u * 6.28 * 5 + ph[0] + 0.5 * np.sin(v * 4)) - 0.012 * v
            x = sx * (hx + 0.035 - u * wd); z = zt - 0.010 - v * 1.24 - 0.012 * np.sin(u * 7 + ph[1]) * v
            cloth(m, x, y, z, u * 1.1, v * 3.0, 3, 0.005)
            zz = zt - 0.010 - 0.62 * 1.24; xc = sx * (hx + 0.035 - 0.27 * 0.25)
            a = np.linspace(0, 2 * math.pi, 21); m.tube([[xc + 0.082 * math.cos(t), -D - 0.056 + 0.034 * math.sin(t), zz + 0.010 * math.cos(t) * sx] for t in a], 0.007, 3, sides=7, tag=TAG_CLOTH, smooth=True, tile=0.4)
    else:
        pot(m, JARS['Jug']['prof'], 4, (0.27, -D - 0.005, z0 + 0.006), 0.36)
        pot(m, CUP_P, 4, (0.12, -D - 0.02, z0 + 0.006), 1.0, 16)
    m.rubs = [([0, -D - 0.07, z0], 0.35, 0.5)]; m.stains = [([-0.25, -D, z0], 0.2, 0.5)]; m.axis = (0.0, 1000.0)


def rag_rug(m, A=1.02, B=0.72):
    n = 72; rings = 9; ax = 0.30; P = []; U = []
    for i in range(rings + 1):
        q = i / rings
        for k in range(n):
            t = 2 * math.pi * k / n; u = q * ((1 - ax) * math.cos(t) + ax * math.copysign(1, math.cos(t)) * min(1.0, abs(math.cos(t)) * 6)); v = q * math.sin(t)
            wob = 1 + 0.010 * math.sin(5 * t + 1) + 0.007 * math.sin(9 * t); z = 0.013 + 0.0022 * math.sin(7 * t + 3 * q) * q
            P.append([u * A * (1 + (wob - 1) * q), v * B * (1 + (wob - 1) * q), z if i < rings else 0.006]); U.append((0.5 + 0.498 * u, 0.5 - 0.498 * v))
    base = len(P)
    for k in range(n):
        p = P[rings * n + k]; P.append([p[0] * 0.997, p[1] * 0.997, 0.0]); U.append(U[rings * n + k])
    F = []
    for i in range(rings):
        for k in range(n):
            a, b = i * n + k, i * n + (k + 1) % n; c, d = a + n, b + n; F.append([a, c, d, b] if i else [a, c, d])
    for k in range(n):
        a, b = rings * n + k, rings * n + (k + 1) % n; F.append([a, base + k, base + (k + 1) % n, b])
    F.append([base + k for k in range(n)][::-1])
    m.add_uv(P, F, [[U[i] for i in f] for f in F], 0, TAG_PLAIN, True)


def runner(m, L=2.3, W=0.84):
    v, u = np.mgrid[0:1:47j, 0:1:19j]; r = m.rng
    z = 0.010 + 0.0025 * vnoise(np.stack([u.ravel() * 2, v.ravel() * 5, 0 * u.ravel()], -1), 9, 1.3).reshape(u.shape); z = np.where((u == 0) | (u == 1) | (v == 0) | (v == 1), 0.0065, z)
    x = (v - 0.5) * L; y = (u - 0.5) * W * (1 + 0.012 * np.sin(v * 9))
    cloth(m, x, y, z, u, v, 0, 0.0055)
    for e in (0, 1):
        for k in range(30):
            y_ = ((k + 0.5) / 30 - 0.5) * W; s = 1 if e else -1; d = r.normal(0, 0.007)
            m.tube([[s * (L / 2 - 0.006), y_, 0.007], [s * (L / 2 + 0.035), y_ + d * 0.5, 0.006], [s * (L / 2 + 0.075), y_ + d, 0.0045]], [0.0035, 0.0045, 0.0025], 1, sides=4, tag=TAG_CLOTH, smooth=True, tile=0.4)


def picture_mat(name, stem, emit=False):
    mt = bpy.data.materials.new(name); mt.use_nodes = True; nt = mt.node_tree; b = nt.nodes['Principled BSDF']
    im = nt.nodes.new('ShaderNodeTexImage'); im.image = bpy.data.images.load(os.path.join(HERE_, 'Textures', 'T_Room_%s_BC.png' % stem))
    nt.links.new(im.outputs[0], b.inputs['Base Color']); b.inputs['Roughness'].default_value = 0.9
    if emit:
        nt.links.new(im.outputs[0], b.inputs['Emission Color']); b.inputs['Emission Strength'].default_value = 3.0
    MATREG[name] = {'picture': stem, 'emissive': emit}
    return mt


def main_room():
    sc = new_scene(); rows = board_rows('OakWeathered'); ns = dict(globals(), rows=rows)
    exec('if True:\n' + _all, ns); mats = ns['mats']
    for n_, st, em in (('tap_a', 'Tapestry_A', False), ('tap_b', 'Tapestry_B', False), ('rag', 'RagRug', False), ('runner', 'Runner', False), ('pane', 'Pane', True)):
        mats[n_] = picture_mat('MI_Room_' + st, st, em)
    mods = []

    def mk(name, slots, fn, note, ratio=(0.45, 0.18), **k):
        if ARGS and not any(a in name for a in ARGS):
            return
        m = Mod2(name, 1, 1, rows, 'prop', 'RoomFurnish'); m.slots = slots; m.streak_src = []; m.streak_w = []; m.floor0 = False; m.part = []; m._pid = 1
        m.paint.append(prop_paint(m, 'indoor')); m.lod_ratio = ratio; a0, u0, t0 = m.add, m.add_uv, m.tube

        def track(f):
            def g(*a, **q):
                n0 = len(m.V); m.part += [m._pid] * (n0 - len(m.part)); m._pid += 1; f(*a, **q); m.part += [m._pid] * (len(m.V) - len(m.part)); m._pid += 1
            return g
        m.add, m.add_uv, m.tube = track(a0), track(u0), track(t0)
        fn(m, **k); mods.append({'m': m, 'note': note})
    mk('SM_Room_Window_A', ['pane', 'oak', 'iron', 'linen', 'glaze_brown'], window, 'leaded casement, jug and cup on the sill', curtains=False)
    mk('SM_Room_Window_B', ['pane', 'oak', 'iron', 'linen', 'glaze_brown'], window, 'leaded casement with tied linen curtains', curtains=True)
    mk('SM_Room_Tapestry_A', ['tap_a', 'oak', 'iron', 'linen'], tapestry, 'woven hanging: two stags under a tree')
    mk('SM_Room_Tapestry_B', ['tap_b', 'oak', 'iron', 'linen'], tapestry, 'woven hanging: lozenges', W=0.98, H=1.28)
    mk('SM_Room_Shelf_Crockery', ['glaze_brown', 'oak', 'iron', 'glaze_green', 'glaze_blue', 'linen', 'tallow', 'madder'], wall_shelf, 'wall shelf: plates, jugs, bowls, cups on hooks', kind='A')
    mk('SM_Room_Shelf_Linen', ['glaze_brown', 'oak', 'iron', 'glaze_green', 'glaze_blue', 'linen', 'tallow', 'madder'], wall_shelf, 'wall shelf: store jars, folded linen, books, a candle', kind='B')
    mk('SM_Room_PegRail', ['madder', 'oak', 'iron', 'hessian', 'rope', 'hessian_olive'], peg_rail, 'peg rail: cloak, felt hat, coil of rope')
    mk('SM_Room_Herbs', ['hessian_olive', 'oak', 'iron', 'hessian', 'rope', 'crust', 'tallow', 'hessian_red'], herbs, 'drying pole: herbs, onions, garlic', ratio=(0.4, 0.14))
    mk('SM_Room_Pans', ['glaze_brown', 'oak', 'iron', 'rope'], pans, 'hook rail: two pans, ladle, wooden spoon')
    mk('SM_Room_Antlers', ['bone', 'oak', 'iron'], antlers, 'stag antlers on an oak shield')
    mk('SM_Room_RagRug', ['rag'], rag_rug, 'plaited oval rag rug, 2.0 x 1.4 m')
    mk('SM_Room_Runner', ['runner', 'linen'], runner, 'striped woven runner, 2.3 x 0.84 m')
    recs = export_modules(mods, mats, OUT, 'RoomFurnish.blend' if not ARGS else 'RoomFurnish_part.blend', write_materials=False)
    mj = os.path.join(OUT, 'modules.json'); old = json.load(open(mj)) if os.path.exists(mj) else []; names = [r_['name'] for r_ in recs]
    json.dump([o for o in old if o['name'] not in names] + recs, open(mj, 'w'), indent=1)
    print('ROOM DONE', len(recs))


main_room()
