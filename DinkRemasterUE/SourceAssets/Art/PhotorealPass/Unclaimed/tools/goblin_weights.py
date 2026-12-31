"""Skin weights of the goblins, piece by piece (28 Dec 2026).

Blender's automatic weights failed on the joined figure and fell back to plain distance: a hanging forearm followed the thigh beside it, the
face lagged behind the helmet when the head turned, jerkin and skirt followed the arms. The game mesh is a set of separate pieces (skin of head,
arms and legs, coat, skirt, belt, bracers, boots, plates), so every piece is told by its place on the body and may only follow the bones it
sits on; hard plates move as one. build_goblin.py calls reweight() before the export; for a figure that is already built:

    tools/bl.sh goblin_weights.py -- Hammer [look]        blend and FBX again, and render_pose.png; look = two quick pictures only (tmp)"""
import os, sys
import numpy as np
sm = lambda x, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
SPINE = [('pelvis', .66), ('spine_01', .74), ('spine_02', .82), ('spine_03', .90), ('spine_04', .975), ('spine_05', 1.04)]


def spine(z):
    out = {}; h = np.array([q[1] for q in SPINE])
    for i, (b, c) in enumerate(SPINE): out[b] = np.interp(z, h, np.eye(len(h))[i])
    return out


def legs(P, share):      # share of the thighs, the pelvis takes the rest; left and right meet softly in the middle
    l = sm(P[:, 0], -.09, .09); return {'thigh_l': share * l, 'thigh_r': share * (1 - l), 'pelvis': 1 - share}


def arm(P, s, hand=True):
    x = P[:, 0] * (1 if s == 'l' else -1); z, y = P[:, 2], P[:, 1]; a, b, c = np.array([.26, -.01, 1.0]), np.array([.34, -.05, .73]), np.array([.34, -.19, .50]); Q = np.stack([x, y, z], 1); u = (b - a) / np.linalg.norm(b - a); v = (c - b) / np.linalg.norm(c - b); bis = (u + v) / np.linalg.norm(u + v)
    lo = sm((Q - b) @ bis, -.055, .055); hn = sm((Q - c) @ v, -.03, .03) * (1 if hand else 0); cl = 1 - sm((Q - a) @ np.array([.75, 0, -.66]), -.09, .07); return {'clavicle_' + s: (1 - lo) * cl, 'upperarm_' + s: (1 - lo) * (1 - cl), 'lowerarm_' + s: lo * (1 - hn), 'hand_' + s: lo * hn}


FAULD = False      # the figure wears the steel hoops


def fauld(P):
    d = .55 * (1 - sm(P[:, 2], .46, .66)); l = sm(P[:, 0], -.26, .26); return {'pelvis': 1 - d, 'thigh_l': d * l, 'thigh_r': d * (1 - l)}


def leg(P, s):
    z, y = P[:, 2], P[:, 1]; kn = 1 - sm(z, .28, .38); an = 1 - sm(z + .35 * (y + .02), .075, .135); ba = an * (1 - sm(y, -.15, -.09)); return {'thigh_' + s: 1 - kn, 'calf_' + s: kn * (1 - an), 'foot_' + s: kn * (an - ba), 'ball_' + s: kn * ba}


def piece(P, W, rim=None):
    """weights of one piece (P its points, W the weights it has, rim the way of each point to the cut edge of the skin) -> (what it was taken for, {bone: array})"""
    lo, hi = P.min(0), P.max(0); m = (lo + hi) / 2; size = hi - lo; one = np.ones(len(P)); top = max(W, key=W.get); both = lo[0] < -.09 and hi[0] > .09; s = 'l' if m[0] > 0 else 'r'
    if W[top] > .93: return 'rigid ' + top, {top: one}
    if size.max() < .085 and abs(m[0]) < .16: return ('head bit', {'head': one}) if m[2] > 1.09 else ('coat bit', {b: one * float(v[0]) for b, v in spine(m[2:3]).items()})
    if both:
        if lo[2] < .30 and hi[2] < .80:
            z = P[:, 2]; l = legs(P, 1 - sm(z, .50, .64)); kn = 1 - sm(z, .28, .38); return 'hose', {'pelvis': l['pelvis'], **{'thigh_' + q: l['thigh_' + q] * (1 - kn) for q in 'lr'}, **{'calf_' + q: l['thigh_' + q] * kn for q in 'lr'}}
        if hi[2] < .76 and size[2] < .11 and lo[2] > .575: return 'belt', {'pelvis': one}
        if hi[2] > 1.22 and lo[2] > .9:
            h = np.maximum(sm(P[:, 2], 1.05, 1.13), sm(-P[:, 1], .13, .19)); n = sm(P[:, 2], 1.0, 1.08)
            if rim is not None: k = sm(rim, .008, .06); h, n = h * k, n * k      # the cut edge of the neck stays in the collar when the head tilts
            return 'head', {'head': h, 'neck_01': (1 - h) * n, 'spine_05': (1 - h) * (1 - n)}
        if lo[2] > .97: return 'collar', {'spine_05': one}
        if .44 < lo[2] < .575 and hi[2] < .64 and size[2] < .11: return 'fauld', fauld(P)      # steel hoops: they swing with the hips and hardly bend
        if FAULD and lo[2] < .47 and .58 < hi[2] < .70: return 'skirt', fauld(P)               # the leather under them goes with them
        z = P[:, 2]; dn = .90 * (1 - sm(z, .50, .67)); w = {b: v * (1 - dn) for b, v in spine(z).items()}; l = legs(P, dn); w['thigh_l'], w['thigh_r'] = l['thigh_l'], l['thigh_r']
        for q, g in (('l', 1), ('r', -1)):      # the shoulders of the coat give way to the arm a little, but not under the gorget
            c = .55 * sm(P[:, 0] * g, .19, .27) * sm(z, .90, 1.02); w = {b: v * (1 - c) for b, v in w.items()}; w['clavicle_' + q] = c
        return 'coat', w
    if hi[2] < .36: return 'boot', leg(P, s)
    if m[2] < .45 and lo[2] > .24: return 'knee', {'thigh_' + s: .45 * one, 'calf_' + s: .55 * one}
    ax = np.abs(P[:, 0])
    if .62 < m[2] < .93 and ax.max() < .275 and size[2] < .12: return 'strap', spine(P[:, 2])      # straps on the flanks of the cuirass
    if ax.min() < .135 and size[2] > .20 and hi[2] > .95:      # the arming jacket: shoulder with the coat, sleeve with the arm
        k = sm(ax, .17, .27); w = {b: v * k for b, v in arm(P, s).items()}
        for b, v in spine(P[:, 2]).items(): w[b] = w.get(b, 0) + (1 - k) * .5 * v
        w['clavicle_' + s] = w['clavicle_' + s] + (1 - k) * .5; return 'sleeve', w
    if hi[2] < .72 and lo[2] < .25: return 'leg', leg(P, s)
    if lo[2] > .97 and hi[2] > 1.14 and ax.min() < .20:      # the cap of the shoulder is strapped to the gorget: its inner edge stays there (it swung into the collar with the arm)
        u = .45 * sm(ax, .19, .36); g = .85 * (1 - sm(ax, .16, .30)); return 'cap', {'upperarm_' + s: u, 'spine_05': g * (1 - u), 'clavicle_' + s: (1 - g) * (1 - u)}
    if lo[2] > .80 and size[2] < .30: c = float(np.interp(m[2], (.95, 1.10), (.12, .55))); return 'plate', {'clavicle_' + s: one * c, 'upperarm_' + s: one * (1 - c)}
    if hi[2] < .74 and lo[2] > .46: return 'bracer', {'lowerarm_' + s: one}
    return 'arm', arm(P, s)


def reweight(o, say=True):
    me = o.data; n = len(me.vertices); G = [g.name for g in o.vertex_groups]; co = np.array([v.co for v in me.vertices]); p = list(range(n)); W = np.zeros((n, len(G)))
    def f(a):
        while p[a] != a: p[a] = p[p[a]]; a = p[a]
        return a
    for e in me.edges: p[f(e.vertices[0])] = f(e.vertices[1])
    r = np.array([f(i) for i in range(n)])
    for v in me.vertices:
        for w in v.groups: W[v.index, w.group] = w.weight
    global FAULD
    use = {}
    for q in me.polygons:
        for e in q.edge_keys: use[e] = use.get(e, 0) + 1
    edge = np.array(sorted({v for e, k in use.items() if k == 1 for v in e if co[v, 2] < 1.16}), int)
    new = {}; seen = []; box = [(co[r == q].min(0), co[r == q].max(0)) for q in np.unique(r)]; FAULD = any(b[0] < -.2 and h[0] > .2 and .44 < b[2] < .575 and h[2] < .64 and h[2] - b[2] < .11 for b, h in box)
    for q in np.unique(r):
        i = np.flatnonzero(r == q); e_ = edge[r[edge] == q] if len(edge) else edge; rim = np.sqrt(((co[i][:, None] - co[e_][None]) ** 2).sum(2)).min(1) if len(e_) and co[i][:, 2].max() > 1.2 else None; kind, w = piece(co[i], dict(zip(G, W[i].mean(0))), rim); seen.append(kind)
        for b, x in w.items(): new.setdefault(b, np.zeros(n))[i] += np.asarray(x)
    B = sorted(new); M = np.stack([new[b] for b in B], 1); drop = np.argsort(-M, 1)[:, 4:]; np.put_along_axis(M, drop, 0, 1); M[M < .01] = 0; tot = M.sum(1); assert tot.min() > .5, tot.min(); M /= tot[:, None]
    for g in list(o.vertex_groups): o.vertex_groups.remove(g)
    for j, b in enumerate(B):
        g = o.vertex_groups.new(name=b)
        for i in np.flatnonzero(M[:, j]): g.add([int(i)], float(M[i, j]), 'REPLACE')
    if say: print('WEIGHTS', o.name, {k: seen.count(k) for k in sorted(set(seen))}, 'most bones on a point', int((M > 0).sum(1).max()))


if __name__ == '__main__':
    import bpy
    sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); import pplib as L, creature as C
    a = sys.argv[sys.argv.index('--') + 1:]; kind = a[0]; look = 'look' in a; asset = 'SK_Goblin_%s_PR' % kind; d = os.path.join(L.UNC, 'goblin_' + kind.lower(), 'Goblin_' + kind); bpy.ops.wm.open_mainfile(filepath=os.path.join(d, asset + '.blend'))
    D = bpy.data.objects; lods = [D[asset + '_LOD%d' % i] for i in range(4)]; ar = D[asset + '_Armature']
    for o in lods: reweight(o)
    for o in D:
        if o.type == 'MESH' and o is not lods[0]: o.hide_render = True      # source parts (skin_lo) stood in the pictures too
    if 'review_ground' in D: D.remove(D['review_ground'])
    POSE = ({'upperarm_l': (0, 0, -30), 'lowerarm_l': (-35, 0, 0), 'thigh_l': (-28, 0, 0), 'calf_l': (30, 0, 0), 'thigh_r': (14, 0, 0), 'head': (0, 0, 22), 'spine_03': (0, 0, 8)}, {'upperarm_r': (-55, 0, 10), 'lowerarm_r': (-45, 0, 0), 'upperarm_l': (30, 0, 0), 'thigh_r': (-35, 0, 0), 'calf_r': (40, 0, 0), 'thigh_l': (25, 0, 0), 'calf_l': (15, 0, 0), 'head': (0, 30, 0), 'spine_02': (12, 0, 0)})
    R = L.review_setup(ground='forrest_ground_01', ground_scale=0.5, exposure=-5.0)
    if look:
        for i, (q, az) in enumerate(((POSE[0], 30), (POSE[1], -35), (POSE[1], 160))): C.pose(ar, q); L.shot(R, os.path.expanduser('~/Work/ArtDec23Notes/tmp/gw_%s_%d.png' % (kind, i)), [lods[0]], az=az, el=8, fill=1.15, lens=70, res=(600, 800), spp=12, dz=0.05)
        sys.exit(0)
    for i, o in enumerate(lods): C.export_skeletal(os.path.join(d, '%s_LOD%d.fbx' % (asset, i)), ar, o)
    C.pose(ar, POSE[0]); L.shot(R, os.path.join(d, 'render_pose.png'), [lods[0]], az=30, el=8, fill=1.15, lens=70, res=(750, 1000), spp=64, dz=0.05); C.pose(ar, {}); L.save_blend()
