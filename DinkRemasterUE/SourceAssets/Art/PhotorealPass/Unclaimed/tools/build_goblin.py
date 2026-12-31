"""goblin_hammer (761-769), goblin_horned (781-789: Mog, script-made) and goblin_soldier (801-809): one goblin body under
three kits, on the bone names of the project humanoid skeleton.

Rebuilt 16 Nov 2026 (Fable packet GP-Q3). The first build was one blob with the clothes painted on it. Now the body is
bare skin (a heavy-shouldered, long-armed brute, olive, not cartoon green) and every garment is its own shell lifted off
it with a real hem: jerkin or scale coat, breeches, boots with cuffs, bracers, a belt; helmet, pauldrons, weapon and
shield are separate solids, and in the game mesh the gear is rigid: every vertex of the helmet rides `head`, of the
weapon `hand_r`, of the shield `lowerarm_l` (classified by the nearest source part, weight 1).

    tools/bl.sh build_goblin.py <Soldier|Hammer|Horned|all> [review|final]
"""
import bpy, math, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import pplib as L
import creature as C
import build_tools as T
import build_bonca as B
from pplib import NT, smoothstep, fbm
from goblin_weights import reweight

SCRIPT = 'build_goblin.py'
J = {'pelvis': (0, 0.02, 0.62), 'spine_01': (0, 0.025, 0.70), 'spine_02': (0, 0.03, 0.78), 'spine_03': (0, 0.015, 0.86), 'spine_04': (0, -0.005, 0.94), 'spine_05': (0, -0.02, 1.01), 'neck_01': (0, -0.045, 1.07), 'neck_02': (0, -0.065, 1.12),
     'head': (0, -0.095, 1.20), 'head_top': (0, -0.095, 1.34), 'jaw': (0, -0.18, 1.115), 'nose': (0, -0.25, 1.185), 'brow': (0, -0.20, 1.245)}
R = {'pelvis': (0.16, 0.125, 0.12), 'spine_01': (0.17, 0.13, 0.1), 'spine_02': (0.18, 0.14, 0.1), 'spine_03': (0.20, 0.15, 0.1), 'spine_04': (0.225, 0.17, 0.12), 'spine_05': (0.215, 0.16, 0.11), 'neck_01': 0.095, 'neck_02': 0.088,
     'head': (0.125, 0.14, 0.125), 'jaw': (0.105, 0.095, 0.068), 'nose': (0.036, 0.06, 0.036), 'brow': (0.112, 0.055, 0.034)}
E = [('pelvis', 'spine_01'), ('spine_01', 'spine_02'), ('spine_02', 'spine_03'), ('spine_03', 'spine_04'), ('spine_04', 'spine_05'), ('spine_05', 'neck_01'), ('neck_01', 'neck_02'), ('neck_02', 'head'), ('head', 'jaw'), ('head', 'nose'), ('head', 'brow')]
for s, sx in (('l', 1), ('r', -1)):
    J.update({'clav_' + s: (0.07 * sx, -0.01, 1.02), 'shoulder_' + s: (0.26 * sx, -0.01, 1.0), 'elbow_' + s: (0.335 * sx, -0.05, 0.73), 'wrist_' + s: (0.335 * sx, -0.19, 0.50), 'hand_' + s: (0.335 * sx, -0.235, 0.42),
              'hip_' + s: (0.115 * sx, 0.02, 0.58), 'knee_' + s: (0.16 * sx, -0.09, 0.33), 'ankle_' + s: (0.145 * sx, 0.02, 0.09), 'ball_' + s: (0.155 * sx, -0.1, 0.04), 'toe_' + s: (0.16 * sx, -0.2, 0.035),
              'ear_' + s: (0.14 * sx, -0.05, 1.23), 'eartip_' + s: (0.205 * sx, 0.0, 1.27)})
    R.update({'shoulder_' + s: 0.108, 'elbow_' + s: 0.072, 'wrist_' + s: 0.058, 'hand_' + s: (0.062, 0.068, 0.075), 'hip_' + s: (0.11, 0.115, 0.125), 'knee_' + s: 0.08, 'ankle_' + s: 0.06, 'ball_' + s: (0.065, 0.09, 0.045), 'toe_' + s: (0.06, 0.05, 0.035),
              'ear_' + s: (0.045, 0.018, 0.05), 'eartip_' + s: (0.016, 0.01, 0.016)})
    E += [('spine_05', 'shoulder_' + s), ('shoulder_' + s, 'elbow_' + s), ('elbow_' + s, 'wrist_' + s), ('wrist_' + s, 'hand_' + s), ('pelvis', 'hip_' + s), ('hip_' + s, 'knee_' + s), ('knee_' + s, 'ankle_' + s), ('ankle_' + s, 'ball_' + s),
          ('ball_' + s, 'toe_' + s), ('head', 'ear_' + s), ('ear_' + s, 'eartip_' + s)]
BONES = [('root', (0, 0, 0), (0, 0.1, 0), None), ('pelvis', 'pelvis', 'spine_01', 'root')] + [('spine_%02d' % i, 'spine_%02d' % i, 'spine_%02d' % (i + 1) if i < 5 else 'neck_01', 'pelvis' if i == 1 else 'spine_%02d' % (i - 1)) for i in range(1, 6)] + \
        [('neck_01', 'neck_01', 'neck_02', 'spine_05'), ('neck_02', 'neck_02', 'head', 'neck_01'), ('head', 'head', 'head_top', 'neck_02')]
for s in 'lr':
    BONES += [('clavicle_' + s, 'clav_' + s, 'shoulder_' + s, 'spine_05'), ('upperarm_' + s, 'shoulder_' + s, 'elbow_' + s, 'clavicle_' + s), ('lowerarm_' + s, 'elbow_' + s, 'wrist_' + s, 'upperarm_' + s), ('hand_' + s, 'wrist_' + s, 'hand_' + s, 'lowerarm_' + s),
              ('thigh_' + s, 'hip_' + s, 'knee_' + s, 'pelvis'), ('calf_' + s, 'knee_' + s, 'ankle_' + s, 'thigh_' + s), ('foot_' + s, 'ankle_' + s, 'ball_' + s, 'calf_' + s), ('ball_' + s, 'ball_' + s, 'toe_' + s, 'foot_' + s)]
GEAR = {}                     # source part name -> bone it rides rigidly in the game mesh


def skin_mat():
    """olive goblin hide: mottled, warty, darker and browner in the creases, pale at lips and knuckles"""
    t = NT('goblin_skin'); mouth = t.attr('mouth'); warm = t.attr('warm'); n = t.noise(14, 5, 0.65); n2 = t.noise(120, 4, 0.6); cell = t.voronoi(430, feature='DISTANCE_TO_EDGE'); fold = t.noise(34, 5, 0.7)
    wart = t.ramp(t.voronoi(95, feature='F1'), [(0.0, 1.0), (0.13, 0.0)]); skin = t.ramp(n, [(0.25, (0.040, 0.058, 0.016)), (0.55, (0.078, 0.100, 0.030)), (0.85, (0.130, 0.150, 0.050))])
    mott = t.ramp(t.noise(5.5, 4, 0.6, vec=t.mapping(loc=(3, 1, 7))), [(0.5, 0.0), (0.66, 1.0)]); skin = t.mix(t.math('MULTIPLY', mott, 0.55), skin, t.mix(n2, (0.060, 0.046, 0.018), (0.105, 0.082, 0.032)))
    skin = t.mix(t.math('MULTIPLY', wart, 0.35), skin, (0.15, 0.15, 0.07)); skin = t.mix(t.math('MULTIPLY', t.ramp(cell, [(0.0, 1.0), (0.1, 0.0)]), 0.4), skin, (0.016, 0.024, 0.009)); skin = t.mix(t.math('MULTIPLY', warm, 0.55), skin, (0.150, 0.082, 0.034)); skin = t.mix(mouth, skin, (0.07, 0.014, 0.014))
    ao = t.ao(0.03, 10); skin = t.mix(t.math('MULTIPLY', t.ramp(ao, [(0.35, 1.0), (0.85, 0.0)]), 0.7), skin, (0.012, 0.012, 0.008))
    nrm = t.bump(t.math('ADD', t.math('MULTIPLY', fold, 1.1), t.math('ADD', wart, t.math('MULTIPLY', t.ramp(cell, [(0.0, 0.0), (0.3, 1.0)]), 0.35))), 0.6, 0.0016)
    t.set(base=skin, rough=t.mixf(n2, 0.50, 0.70), normal=nrm, sss=0.05, sss_scale=0.006); return t.mat


def leather_mat(name, dark, light):
    """worn hide: creased, scuffed pale on the high spots, dark and greasy in the folds"""
    t = NT(name); n = t.noise(55, 4, 0.6); n1 = t.noise(8, 5, 0.7); cr = t.voronoi(560, feature='DISTANCE_TO_EDGE'); fo = t.noise(1.0, 5, 0.7, vec=t.mapping(scale=(26, 26, 85), rot=(0.25, 0.1, 0))); col = t.mix(n1, dark, light); pore = t.noise(700, 2, 0.5)
    col = t.mix(t.ramp(cr, [(0.0, 0.35), (0.08, 0.0)]), col, tuple(v * 0.25 for v in dark)); col = t.mix(t.math('MULTIPLY', t.ramp(t.pointiness, [(0.52, 0.0), (0.62, 1.0)]), 0.5), col, tuple(min(1.0, v * 2.3) for v in light))
    ao = t.ao(0.02, 8); col = t.mix(t.math('MULTIPLY', t.ramp(ao, [(0.4, 1.0), (0.85, 0.0)]), 0.7), col, (0.008, 0.006, 0.004)); h = t.math('ADD', t.math('ADD', t.math('MULTIPLY', t.ramp(cr, [(0.0, 0.0), (0.16, 1.0)]), 0.38), t.math('MULTIPLY', fo, 2.2)), t.math('MULTIPLY', pore, 0.25))      # grain, then the creases of wear
    t.set(base=col, rough=t.mixf(n, 0.42, 0.7), metal=0.0, normal=t.bump(h, 0.5, 0.0014)); return t.mat


def cloth_mat(name, dark, light):
    """the hose: coarse woven wool, the weave standing as two crossing ribs, pilled and dirty, darker in the folds"""
    t = NT(name); n1 = t.noise(7, 5, 0.7); n2 = t.noise(90, 3, 0.6); wa = t.wave(520, distortion=0.6, detail=1.0, direction='Z'); wb = t.wave(520, distortion=0.6, detail=1.0, direction='X'); wc = t.wave(520, distortion=0.6, detail=1.0, direction='Y')
    weave = t.math('MULTIPLY', wa, t.math('MAXIMUM', wb, wc)); col = t.mix(n1, dark, light); col = t.mix(t.math('MULTIPLY', weave, 0.35), col, tuple(min(1.0, v * 1.5) for v in light))
    dirt = t.ramp(t.noise(11, 4, 0.7, vec=t.mapping(loc=(5, 2, 1))), [(0.5, 0.0), (0.75, 1.0)]); col = t.mix(t.math('MULTIPLY', dirt, 0.5), col, (0.035, 0.028, 0.016))
    ao = t.ao(0.02, 8); col = t.mix(t.math('MULTIPLY', t.ramp(ao, [(0.4, 1.0), (0.85, 0.0)]), 0.6), col, (0.008, 0.008, 0.005))
    t.set(base=col, rough=t.mixf(n2, 0.78, 0.92), metal=0.0, normal=t.bump(t.math('ADD', weave, t.math('MULTIPLY', n2, 0.5)), 0.45, 0.0009), sheen=0.3); return t.mat


def plate_mat(name, tone, seed=0.0, rust=0.35):
    """hammered plate: tone = (dark, bright) of the worked face. Planishing dimples, long scratches, bright worn metal on every rim and ridge,
    brown rust and grime in the hollows and under the rims."""
    dark, bright = tone
    t = NT(name); n1 = t.noise(30, 5, 0.7, vec=t.mapping(loc=(seed, 0, 0))); n2 = t.noise(240, 3, 0.6); dim = t.voronoi(85, vec=t.mapping(loc=(0, seed, 0)), feature='SMOOTH_F1', smooth=0.6)
    scratch = t.noise(3.0, 2, 0.5, vec=t.mapping(scale=(14, 14, 320), rot=(0.5, 0.3, seed))); face = t.mix(t.math('ADD', t.math('MULTIPLY', n1, 0.6), t.math('MULTIPLY', scratch, 0.4)), dark, bright)
    ao = t.ao(0.015, 12); rm = t.ramp(t.math('ADD', t.math('MULTIPLY', n1, 0.7), t.math('MULTIPLY', t.math('SUBTRACT', 1.0, ao), 1.1)), [(0.62 - 0.2 * rust, 0.0), (0.86 - 0.2 * rust, 1.0)])
    base = t.mix(t.math('MULTIPLY', rm, 0.8), face, t.mix(n2, (0.050, 0.020, 0.008), (0.120, 0.052, 0.020)))
    edge = t.math('MULTIPLY', t.ramp(t.pointiness, [(0.52, 0.0), (0.58, 1.0)]), t.ramp(t.noise(70, 3, 0.6), [(0.3, 0.3), (0.7, 1.0)])); hi = tuple(min(0.75, v * 2.6 + 0.1) for v in bright)
    base = t.mix(edge, base, hi); metal = t.mixf(rm, 1.0, 0.15); rough = t.mixf(edge, t.mixf(rm, t.mixf(scratch, 0.30, 0.46), 0.82), 0.24)
    h = t.math('ADD', t.math('MULTIPLY', dim, -0.9), t.math('MULTIPLY', n2, 0.25)); t.set(base=base, rough=rough, metal=metal, normal=t.bump(h, 0.32, 0.0012)); return t.mat


IRON = ((0.052, 0.048, 0.045), (0.185, 0.175, 0.165)); BLACK = ((0.008, 0.009, 0.012), (0.036, 0.040, 0.050)); STEEL = ((0.16, 0.16, 0.165), (0.40, 0.40, 0.41)); BRASS = ((0.20, 0.115, 0.022), (0.52, 0.34, 0.075))


def scale_mat():
    """the soldier's coat: iron scales laced in rows, each row lapping the one below. Blued almost black (801-809), every scale a little off
    its neighbour, the rounded lower lips worn to bright metal, rust and dirt in the gaps. Rows run round the trunk (angle about Z) so the
    coat and its skirt share one pattern."""
    w, hgt, rad = 0.026, 0.021, 0.19
    t = NT('scales'); P = t.sep(t.obj); th = t.math('ARCTAN2', P[0], t.math('MULTIPLY', t.math('SUBTRACT', P[1], 0.02), -1.0)); u = t.math('MULTIPLY', th, rad / w); v = t.math('MULTIPLY', P[2], 1.0 / hgt)
    row = t.math('FLOOR', v); odd = t.math('MODULO', row, 2.0); uu = t.math('ADD', u, t.math('MULTIPLY', odd, 0.5)); fu = t.math('SUBTRACT', t.math('FRACT', uu), 0.5); fv = t.math('FRACT', v)
    low = t.math('MAXIMUM', t.math('MULTIPLY', t.math('SUBTRACT', 0.55, fv), 1.0 / 0.55), 0.0); d = t.math('SQRT', t.math('ADD', t.math('POWER', t.math('MULTIPLY', fu, 2.0), 2.0), t.math('POWER', low, 2.0)))
    mask = t.ramp(d, [(0.84, 1.0), (0.97, 0.0)]); lip = t.math('MULTIPLY', t.ramp(d, [(0.60, 0.0), (0.86, 1.0)]), t.math('MULTIPLY', mask, t.ramp(fv, [(0.45, 1.0), (0.6, 0.0)])))
    cid = t.comb(t.math('FLOOR', uu), row, 0.0); rnd = t.noise(1.0, 0, 0.5, vec=t.mapping(vec=cid, scale=(7.31, 3.17, 1.0), loc=(0.37, 0.71, 0.5)), typ='FBM'); n2 = t.noise(160, 3, 0.6)
    face = t.mix(rnd, BLACK[0], BLACK[1]); face = t.mix(t.math('MULTIPLY', n2, 0.35), face, (0.055, 0.060, 0.072)); wear = t.math('MULTIPLY', t.ramp(t.noise(26, 4, 0.7, vec=t.mapping(loc=(2, 4, 1))), [(0.36, 0.05), (0.68, 1.0)]), t.mixf(rnd, 0.35, 0.95)); face = t.mix(t.math('MULTIPLY', lip, wear), face, (0.25, 0.255, 0.27))
    rust = t.ramp(t.noise(16, 4, 0.7), [(0.56, 0.0), (0.72, 1.0)]); face = t.mix(t.math('MULTIPLY', rust, 0.45), face, (0.095, 0.042, 0.016)); near = t.ramp(d, [(0.97, 0.0), (1.30, 1.0)]); gap = t.mix(near, t.mix(rust, (0.004, 0.004, 0.005), (0.030, 0.014, 0.006)), t.mix(rust, t.mix(n2, (0.010, 0.011, 0.014), (0.030, 0.033, 0.041)), (0.060, 0.027, 0.011)))      # the shadow of the lip, then the scale of the next row
    col = t.mix(mask, gap, face); ao = t.ao(0.02, 8); col = t.mix(t.math('MULTIPLY', t.ramp(ao, [(0.4, 1.0), (0.85, 0.0)]), 0.6), col, (0.006, 0.006, 0.006))
    # each scale hangs from its top: tucked under the row above, lifted most at its lower lip, a faint ridge down its middle
    h = t.math('MULTIPLY', mask, t.math('ADD', t.math('ADD', 0.30, t.math('MULTIPLY', t.math('SUBTRACT', 1.0, fv), 0.60)), t.math('MULTIPLY', t.math('SUBTRACT', 0.5, t.math('ABSOLUTE', fu)), 0.25)))
    t.set(base=col, rough=t.mixf(mask, 0.62, t.mixf(lip, t.mixf(n2, 0.36, 0.54), 0.30)), metal=t.math('MULTIPLY', t.mixf(mask, 0.8, 1.0), t.mixf(rust, 1.0, 0.3)), normal=t.bump(h, 0.9, 0.0028)); return t.mat


def _relax_border(bm, rings=5, it=22, loop=110):
    """the cut of a garment follows the body mesh in steps: drop the corners that hang by a point, relax the rows next to the border, then
    the border loop along itself"""
    import bmesh
    for _ in range(6):                                           # a border vertex must have exactly two border edges, and no face may be all border
        bad = [v for v in bm.verts if v.is_boundary and sum(1 for e in v.link_edges if e.is_boundary) != 2] + [v for v in bm.verts if not v.link_faces]
        bad += [v for f in bm.faces if all(e.is_boundary for e in f.edges) for v in f.verts]
        if not bad: break
        bmesh.ops.delete(bm, geom=list(set(bad)), context='VERTS')
    # islands too small to be a garment (a few faces left under an arm)
    seen = set(); small = []
    for v in bm.verts:
        if v in seen: continue
        comp = [v]; seen.add(v); k = 0
        while k < len(comp):
            for e in comp[k].link_edges:
                o = e.other_vert(comp[k])
                if o not in seen: seen.add(o); comp.append(o)
            k += 1
        if len(comp) < 400: small += comp
    if small: bmesh.ops.delete(bm, geom=small, context='VERTS')
    near = set(v for v in bm.verts if v.is_boundary)
    for _ in range(rings):
        near |= set(e.other_vert(v) for v in list(near) for e in v.link_edges)
    for _ in range(it):
        bmesh.ops.smooth_vert(bm, verts=list(near), factor=0.5, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    bv = [v for v in bm.verts if v.is_boundary]
    for _ in range(loop):
        new = {}
        for v in bv:
            nb = [e.other_vert(v) for e in v.link_edges if e.is_boundary]
            if len(nb) == 2: new[v] = v.co * 0.5 + (nb[0].co + nb[1].co) * 0.25
        for v, p in new.items(): v.co = p


def _lip(bm, off, bead, rings=3, deep=1.0):
    """A rolled edge all round the cut: the border is drawn out over a raised bead and turned in until it meets the skin, so a hem, a plate
    rim or a cuff has thickness and nothing shows between the garment and the body."""
    import bmesh
    from mathutils import Vector
    bm.normal_update(); bm.verts.ensure_lookup_table(); info = {}
    for v in bm.verts:
        if not v.is_boundary: continue
        d = Vector((0, 0, 0))
        for f in v.link_faces: d += v.co - f.calc_center_median()
        n = v.normal.copy(); d -= n * d.dot(n); d = d.normalized() if d.length > 1e-9 else Vector((0, 0, 0)); info[v] = [v.co.copy(), d, n]
    nbr = dict((v, [e.other_vert(v) for e in v.link_edges if e.is_boundary and e.other_vert(v) in info]) for v in info)
    for _ in range(8):                                           # the roll is even along the rim: average its direction with the neighbours on the loop
        nd = {}
        for v, (p, d, n) in info.items():
            dd = d * 2.0; nn = n * 2.0
            for o in nbr[v]: dd += info[o][1]; nn += info[o][2]
            nn = nn.normalized() if nn.length > 1e-9 else n; dd -= nn * dd.dot(nn); nd[v] = (dd.normalized() if dd.length > 1e-9 else d, nn)
        for v, (dd, nn) in nd.items(): info[v][1] = dd; info[v][2] = nn
    prof = ((0.55, 0.55), (1.2, 0.05), (1.1, -1.0)) if rings == 3 else ((0.85, 0.42), (1.1, -1.0))          # (out along the surface, along the normal) in beads; -1 = down to the skin
    edges = [e for e in bm.edges if e.is_boundary]; src = dict((v, v) for v in info)
    for a, b_ in prof:
        key = lambda v: (round(v.co.x, 6), round(v.co.y, 6), round(v.co.z, 6))
        bypos = dict((key(v), o) for v, o in src.items())                      # an extruded vertex sits on its source: find it by position
        r = bmesh.ops.extrude_edge_only(bm, edges=edges); nv = [g for g in r['geom'] if isinstance(g, bmesh.types.BMVert)]; edges = [g for g in r['geom'] if isinstance(g, bmesh.types.BMEdge)]; src = {}
        for v in nv:
            o = bypos.get(key(v))
            if o is None: continue
            p0, d, n = info[o]; src[v] = o; v.co = p0 + d * (a * bead) + n * (b_ * bead if b_ >= 0 else -min(off + 0.005, deep))
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces)


def _isocut(body, m):
    """The part of the surface where m > 0.5, cut through the triangles along the line m = 0.5 itself. Dropping whole vertices left a stepped
    edge, and relaxing those steps folded the triangles next to it: every armhole ended in a frill. -> (points, normals, triangles)"""
    P = L.co(body).astype(np.float64); N = L.vnormals(body).astype(np.float64); body.data.calc_loop_triangles(); T_ = np.zeros(len(body.data.loop_triangles) * 3, np.int32); body.data.loop_triangles.foreach_get('vertices', T_); T_ = T_.reshape(-1, 3); m = np.asarray(m, np.float64) - 0.5
    E_ = np.unique(np.sort(np.concatenate([T_[:, [0, 1]], T_[:, [1, 2]], T_[:, [2, 0]]]), 1), axis=0); hit = (m[E_[:, 0]] * m[E_[:, 1]]) < 0; X = E_[hit]; t = m[X[:, 0]] / (m[X[:, 0]] - m[X[:, 1]])
    best = {}                                                                     # a cut that passes close to a vertex takes the vertex along: no slivers
    for (a, b), tt in zip(X.tolist(), t.tolist()):
        v, w, q = (a, b, tt) if tt < 0.5 else (b, a, 1 - tt)
        if q < 0.22 and (v not in best or q < best[v][0]): best[v] = (q, w)
    P0 = P.copy(); N0 = N.copy()
    for v, (q, w) in best.items(): P[v] = P0[v] * (1 - q) + P0[w] * q; N[v] = N0[v] * (1 - q) + N0[w] * q; m[v] = 0.0
    new = {}; Pn = []; Nn = []; F = []

    def cut(a, b):
        k = (a, b) if a < b else (b, a)
        if k not in new: q = m[k[0]] / (m[k[0]] - m[k[1]]); new[k] = len(P) + len(Pn); Pn.append(P[k[0]] * (1 - q) + P[k[1]] * q); Nn.append(N[k[0]] * (1 - q) + N[k[1]] * q)
        return new[k]
    M_ = m[T_]; full = (M_ >= 0).all(1) & (M_ > 0).any(1); F = T_[full].tolist()
    for tri in T_[(M_ > 0).any(1) & (M_ < 0).any(1)].tolist():
        poly = []
        for i in range(3):
            a, b = tri[i], tri[(i + 1) % 3]
            if m[a] >= 0: poly.append(a)
            if m[a] * m[b] < 0: poly.append(cut(a, b))
        F += [[poly[0], poly[i], poly[i + 1]] for i in range(1, len(poly) - 1)]
    A = np.concatenate([P, np.array(Pn).reshape(-1, 3)]); B_ = np.concatenate([N, np.array(Nn).reshape(-1, 3)]); F = np.array(F); u, inv = np.unique(F, return_inverse=True); nn = B_[u]; return A[u], nn / np.maximum(1e-9, np.linalg.norm(nn, axis=1))[:, None], inv.reshape(-1, 3)


def shell(body, name, mask, offset, c, mat, wrinkle=0.0035, relax=5, bead=0.004, tris=None, lo_c=None, deep=1.0, fit=None):
    """A garment: the part of the body surface where mask > 0.5, lifted off the skin by `offset`, its cut relaxed into a clean line and
    rolled in to the skin (_lip). mask is per body vertex. Returns (source, game part): the game part is the same surface thinned to
    about `tris` triangles before its lip is made, so the rim survives."""
    import bmesh
    # the masks are steps on a voxel mesh: cut there, a coat had a frayed armhole, notches and small holes. The cut follows the mask blurred over the surface.
    ed = np.zeros(len(body.data.edges) * 2, np.int32); body.data.edges.foreach_get('vertices', ed); ed = ed.reshape(-1, 2); mask = np.asarray(mask, np.float64); deg = np.bincount(ed.ravel(), minlength=len(mask))
    for _ in range(8): mask = 0.5 * mask + 0.5 * (np.bincount(ed[:, 0], mask[ed[:, 1]], len(mask)) + np.bincount(ed[:, 1], mask[ed[:, 0]], len(mask))) / np.maximum(deg, 1)
    P, N, F = _isocut(body, mask); P = P + N * (offset + wrinkle * np.sin(P[:, 2] * 60 + 3 * np.sin(P[:, 0] * 22) + 2 * np.sin(P[:, 1] * 17)) + 0.002 * min(1.0, wrinkle / 0.0015) * fbm(P, 9, 14, 3))[:, None]
    import bpy
    me = bpy.data.meshes.new(name); me.from_pydata(P.tolist(), [], F.tolist()); me.update(); o = bpy.data.objects.new(name, me); c.objects.link(o)
    bm = bmesh.new(); bm.from_mesh(me); _relax_border(bm, rings=3, it=3, loop=14); bm.to_mesh(me); bm.free(); me.update()
    L.mod(o, 'SMOOTH', factor=0.5, iterations=relax); L.apply_mods(o)
    if fit: L.set_co(o, fit(L.co(o)))
    # a garment hangs: it does not show every muscle under it
    lo = None
    if tris:
        lo = L.dup(o, name + '_lo', lo_c or c); cut = max(200, int(tris * 0.72))
        if L.tri_count(lo) > cut: L.mod(lo, 'DECIMATE', ratio=cut / L.tri_count(lo)); L.apply_mods(lo)
        bm = bmesh.new(); bm.from_mesh(lo.data); _lip(bm, offset, bead, rings=2, deep=deep); bm.to_mesh(lo.data); bm.free(); lo.data.update()
    bm = bmesh.new(); bm.from_mesh(o.data); _lip(bm, offset, bead, rings=3, deep=deep); bm.to_mesh(o.data); bm.free(); o.data.update(); o.data.materials.append(mat)
    o.data.polygons.foreach_set('use_smooth', [True] * len(o.data.polygons)); return o, lo


def hand(s, sx, grip, c):
    """A fist with separate fingers: four fingers wrap round the grip from the palm (behind the shaft) by the outside of the hand to the
    front, the thumb comes round the inside and lies over the first finger. Its own fine voxel mesh, rigid on the hand bone."""
    w = np.array(J['wrist_' + s]); h = np.array(J['hand_' + s]); ax = np.array([h[0], h[1] - 0.01]); Jh = {}; Eh = []; Rh = {}
    Jh['w'] = (w[0], w[1] - 0.005, w[2] + 0.015); Rh['w'] = 0.052; Jh['p'] = (h[0], h[1] + 0.040, h[2] + 0.012); Rh['p'] = (0.052, 0.030, 0.062); Eh.append(('w', 'p'))
    Jh['q'] = (h[0], h[1] - 0.005, h[2]); Rh['q'] = (0.030, 0.030, 0.058); Eh.append(('p', 'q'))                                      # the heel of the hand fills the grip round the shaft
    rr = grip + 0.0135
    for i, dz in enumerate((-0.046, -0.0155, 0.0155, 0.046)):
        prev = 'p'
        for k, tt in enumerate((0.0, 0.32, 0.64, 0.96)):
            a = math.radians(90 + sx * tt * (252 - 9 * abs(i - 1.5))); nm = 'f%d%d' % (i, k); Jh[nm] = (ax[0] + rr * math.cos(a) * (1.0 + 0.10 * (k == 0)), ax[1] + rr * math.sin(a) * (1.0 + 0.10 * (k == 0)), h[2] + dz + 0.004 * k)
            Rh[nm] = (0.0152, 0.0146, 0.0134, 0.0118)[k] * (0.92 if i == 0 else 1.0); Eh.append((prev, nm)); prev = nm
    prev = 'p'
    for k, tt in enumerate((0.0, 0.42, 0.84)):                                                                                       # thumb: the other way round, above the first finger
        a = math.radians(90 - sx * (30 + tt * 170)); nm = 't%d' % k; Jh[nm] = (ax[0] + (rr + 0.004) * math.cos(a), ax[1] + (rr + 0.004) * math.sin(a), h[2] + 0.074 - 0.012 * k)
        Rh[nm] = (0.0185, 0.0165, 0.0140)[k]; Eh.append((prev, nm)); prev = nm
    o = C.graph_body('hand_' + s, Jh, Eh, Rh, c, seg=0.3, voxel=0.0021, smooth=5); Pq = L.co(o); L.set_co(o, Pq + L.vnormals(o) * (0.0012 * fbm(Pq, 5, 60, 3))[:, None])
    # 30 Dec 2026: knuckles, folds across the joints, tendons over the back of the hand, a cleft between the fingers (the fist was four smooth sausages)
    Pq = L.co(o); N_ = L.vnormals(o); d = np.zeros(len(Pq)); X = {k: np.array(v, float) for k, v in Jh.items()}; crease = np.zeros(len(Pq))
    for i in range(4):
        q = [X['f%d%d' % (i, k)] for k in range(4)]
        for k in range(3):
            a, b = q[k], q[k + 1]; u = (b - a) / np.linalg.norm(b - a); near = np.exp(-(np.linalg.norm(Pq - a, axis=1) / 0.017) ** 2); out = a - np.array([ax[0], ax[1], a[2]]); out /= np.linalg.norm(out); back = smoothstep(0.0, 0.7, N_ @ out); s_ = (Pq - a) @ u
            d += near * back * 0.0062 * (1.25 if k == 0 else 0.80); g_ = near * back * sum(np.exp(-((s_ - o_) / 0.0016) ** 2) for o_ in ((-0.0052, 0.0, 0.0052) if k else (0.0,)))
            d -= 0.0026 * g_; crease = np.maximum(crease, 0.5 * g_)
        a, b = X['w'], q[0]; u = b - a; l_ = np.linalg.norm(u); u /= l_; s_ = np.clip((Pq - a) @ u, 0, l_); off_ = np.linalg.norm(Pq - (a + s_[:, None] * u), axis=1); d += 0.0024 * np.exp(-(((Pq - a - s_[:, None] * u)[:, 2]) / 0.0045) ** 2) * smoothstep(0.35, 0.9, s_ / l_) * (off_ < 0.05) * smoothstep(0.1, 0.6, N_[:, 1])
    d += 0.0010 * fbm(Pq, 11, 130, 3); L.set_co(o, Pq + N_ * d[:, None]); C.set_attr(o, 'mouth', np.clip(crease, 0, 0.45)); return o


def nails(s, sx, grip, c):
    """dark horn nails on the last joints of the fist (dense source only: they are baked)"""
    from mathutils import Matrix, Vector
    h = np.array(J['hand_' + s]); ax = np.array([h[0], h[1] - 0.01]); rr = grip + 0.0135; out = []
    for i, dz in enumerate((-0.046, -0.0155, 0.0155, 0.046)):
        a = math.radians(90 + sx * 1.00 * (252 - 9 * abs(i - 1.5))); n = Vector((math.cos(a), math.sin(a), 0)); t = Vector((-math.sin(a), math.cos(a), 0)) * sx; p = Vector((ax[0], ax[1], h[2] + dz + 0.012)) + n * (rr + 0.0108)
        o = C.ball('nail', (0, 0, 0), 1.0, c, seg=20, squash=(0.0115, 0.0088, 0.0034)); L.xform(o, Matrix.Translation(p) @ Matrix((t, Vector((0, 0, 1)), n)).transposed().to_4x4()); out.append(o)
    return out


def hoop(name, z0, z1, lift, c, top=(0.249, 0.153), hem=(0.285, 0.205), cy=0.012, seg=88, lo=False):
    """one steel hoop of the fauld, lying on the leather skirt (same plan as skirt()), with a rolled lower rim"""
    prof = [(0.000, z1), (0.004, z1 + 0.001), (0.0055, (z0 + z1) / 2), (0.006, z0 + 0.013), (0.0100, z0 + 0.008), (0.0112, z0 + 0.003), (0.0095, z0 - 0.001), (0.004, z0), (0.000, z0 + 0.010), (0.000, z1)]
    if lo: prof = [(-0.004, z1 - 0.004), (0.0035, z1 + 0.001), (0.0060, z0 + 0.013), (0.0112, z0 + 0.004), (0.0090, z0 - 0.001), (-0.002, z0 + 0.004)]      # the game version is drawn, not thinned: thinning tore the hoops
    o = L.lathe(name, [(1.0 + e, zz) for e, zz in prof], seg=seg, c=c, cap0=False, cap1=False); Pb = L.co(o); r_ = np.linalg.norm(Pb[:, :2], axis=1); k = Pb[:, :2] / r_[:, None]; e = r_ - 1.0 + lift; t = np.clip((Pb[:, 2] - 0.415) / 0.237, 0, 1)
    Pb[:, 0] = k[:, 0] * (top[0] + (hem[0] - top[0]) * (1 - t) ** 0.8 + e); Pb[:, 1] = k[:, 1] * (top[1] + (hem[1] - top[1]) * (1 - t) ** 0.8 + e) + cy - 0.02 * (1 - t); L.set_co(o, Pb); L.fix_normals(o); return o


def band(name, z0, z1, rx, ry, cy, thick, c, seg=72, flare=0.0, lo=False):
    """a strap round the trunk: rounded-oblong section, elliptical plan"""
    hz = (z1 - z0) / 2; prof = [(1.0, -hz + 0.003), (1.0 + thick * 0.8, -hz), (1.0 + thick, -hz + 0.004), (1.0 + thick + flare, hz - 0.004), (1.0 + thick * 0.8 + flare, hz), (1.0 + flare, hz - 0.003), (1.0, -hz + 0.003)]
    if lo: prof = [(1.0 - 0.002, -hz + 0.002), (1.0 + thick, -hz), (1.0 + thick + flare, hz), (1.0 - 0.002 + flare, hz - 0.002)]
    o = L.lathe(name, prof, seg=seg, c=c, cap0=False, cap1=False); Pb = L.co(o); k = Pb[:, :2] / np.maximum(1e-9, np.linalg.norm(Pb[:, :2], axis=1))[:, None]; e = np.linalg.norm(Pb[:, :2], axis=1) - 1.0
    Pb[:, 0] = k[:, 0] * (rx + e); Pb[:, 1] = k[:, 1] * (ry + e) + cy; Pb[:, 2] += (z0 + z1) / 2; L.set_co(o, Pb); L.fix_normals(o); return o


def skirt(name, c, top=(0.246, 0.150), hem=(0.285, 0.205), z0=0.415, z1=0.652, cy=0.012, thick=0.007, hang=0.006):
    """the skirt of a coat: one tube round both thighs from under the belt to the hem, flaring, hanging in shallow folds, with a rolled hem
    and a closed underside (so that a body lying on its back shows cloth, not daylight)."""
    n = 14; prof = []
    for k in range(n + 1):
        t = k / n; prof.append((1.0, t))
    prof = [(0.0, 0.93)] + [(1.0, 0.985), (1.0 + 0.012, 1.0)] + [(1.012, 1.0 - 1.0 * k / n) for k in range(1, n + 1)] + [(1.004, -0.022), (0.975, -0.018), (0.955, 0.10), (0.0, 0.16)]
    o = L.lathe(name, prof, seg=96, c=c, cap0=False, cap1=False); Pb = L.co(o); r = np.linalg.norm(Pb[:, :2], axis=1); k = Pb[:, :2] / np.maximum(1e-9, r)[:, None]; t = np.clip(Pb[:, 2], -0.03, 1.0); ang = np.arctan2(k[:, 1], k[:, 0])
    fold = (1 - smoothstep(0.55, 1.0, t)) * (hang * np.sin(ang * 9 + 1.3) + 0.6 * hang * np.sin(ang * 17 + 0.4)); rx = top[0] + (hem[0] - top[0]) * (1 - t) ** 0.8; ry = top[1] + (hem[1] - top[1]) * (1 - t) ** 0.8
    Pb[:, 0] = k[:, 0] * (rx * r + fold * (r > 0.5)); Pb[:, 1] = k[:, 1] * (ry * r + fold * (r > 0.5)) + cy - 0.02 * (1 - t) * (r > 0.5); Pb[:, 2] = z0 + (z1 - z0) * Pb[:, 2]; L.set_co(o, Pb); L.fix_normals(o); return o


def dome(name, r, h, c, lames=0, seg=40, thick=0.007, lo=False):
    """a raised plate (pauldron cap): a shallow dome with a rolled rim and its own thickness; lames = extra overlapping plates below it"""
    from mathutils import Matrix
    def one(nm, r, h, z):
        prof = [(0.0, h)] + [(r * math.sin(a), h * math.cos(a) ** 0.9) for a in np.linspace(0.18, 1.42, 9)] + [(r * 1.035, h * 0.05), (r * 1.045, -0.006), (r * 1.02, -0.012), (r * 0.94, 0.0)] + \
               [(r * 0.93 * math.sin(a), (h - thick) * math.cos(a) ** 0.9) for a in np.linspace(1.42, 0.18, 7)] + [(0.0, h - thick)]
        if lo: prof = [(0.0, h)] + [(r * math.sin(a), h * math.cos(a) ** 0.9) for a in np.linspace(0.28, 1.40, 6)] + [(r * 1.045, -0.004), (r * 1.02, -0.012), (r * 0.90, 0.002)]      # drawn game version: outside, rolled rim, a turn inwards
        o = L.lathe(nm, prof, seg=seg, c=c, cap0=False, cap1=False); Pb = L.co(o); Pb[:, 2] += z; L.set_co(o, Pb); return o
    obs = [one(name, r, h, 0.0)]
    for k in range(lames):
        obs.append(one(name + '_l%d' % k, r * (1.0 - 0.02 * (k + 1)), h * 0.9, -0.034 * (k + 1)))
    return obs


def over(o, M, under, zin, rmax, clear=0.006, lift=(-0.012, 0.075), w=None):
    """Lay a plate made about its own z axis over what is under it (`under`: objects in world space), then place it by the matrix M. Seen down
    its axis every point of the plate's inner side, zin(r), must clear the surface below by `clear`: the plate is raised (or let down a
    little) by a smooth field, both sides alike, so it keeps its thickness. Free-standing domes were pierced by the shoulder they cover."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    trees = []
    for u in under:
        u.data.calc_loop_triangles(); trees.append(BVHTree.FromPolygons([v.co[:] for v in u.data.vertices], [tuple(q.vertices) for q in u.data.loop_triangles], all_triangles=True))
    NT_, NR = 64, 18; F = np.full((NT_, NR), np.nan); Mi = M.inverted(); rs = np.linspace(0, rmax, NR); down = (M.to_3x3() @ Vector((0, 0, -1))).normalized()
    for i in range(NT_):
        a = 2 * math.pi * i / NT_
        for j, r in enumerate(rs):
            o0 = M @ Vector((r * math.cos(a), r * math.sin(a), zin(r) + lift[1] + 0.02)); best = None
            for tr in trees:
                hit = tr.ray_cast(o0, down, 0.40)
                if hit[0] is not None: z_ = (Mi @ hit[0]).z; best = z_ if best is None else max(best, z_)
            if best is not None: F[i, j] = np.clip(best + clear - zin(r), *lift)
    F[np.isnan(F)] = lift[0]; pad = lambda A: np.concatenate([np.roll(A[:, 1:2], NT_ // 2, 0), A, A[:, -1:]], 1)

    def blur(A, k):
        for _ in range(k): Q = pad(A); A = (np.roll(A, 1, 0) + np.roll(A, -1, 0) + Q[:, :-2] + Q[:, 2:] + 2 * A) / 6
        return A
    G = F.copy()
    for _ in range(12): G = blur(np.maximum(G, F), 5)                              # a smooth field that lies over the needed one
    G += max(0.0, float(np.percentile(F - G, 97))); P = L.co(o); r = np.hypot(P[:, 0], P[:, 1]); a = np.arctan2(P[:, 1], P[:, 0]) % (2 * math.pi); fi = a / (2 * math.pi) * NT_; i0 = fi.astype(int) % NT_; ti = fi - np.floor(fi)
    fj = np.clip(r / rmax * (NR - 1), 0, NR - 1.001); j0 = fj.astype(int); tj = fj - j0; i1 = (i0 + 1) % NT_
    d = (G[i0, j0] * (1 - tj) + G[i0, j0 + 1] * tj) * (1 - ti) + (G[i1, j0] * (1 - tj) + G[i1, j0 + 1] * tj) * ti; P[:, 2] += d * (1.0 if w is None else w(r)); L.set_co(o, P); L.xform(o, M); L.fix_normals(o); return o


def goblin(kind, c, lc=None):
    """-> (source parts, game parts): game parts = [(object, weight)] made part by part (see game_mesh)."""
    from mathutils import Matrix, Vector
    GEAR.clear(); soldier = kind == 'Soldier'; horned = kind == 'Horned'; plate = not soldier
    Rb = dict(R)
    for s in 'lr': Rb['hand_' + s] = (0.034, 0.034, 0.046)                                                     # the fists are their own meshes (hand)
    body = C.graph_body('body', J, E, Rb, c, voxel=0.006, smooth=8); L.subsurf(body, 1); Pq = L.co(body); N = L.vnormals(body); x, y, z = Pq[:, 0], Pq[:, 1], Pq[:, 2]
    mouth = np.exp(-((z - (1.118 - 0.6 * x * x)) / 0.009) ** 2) * smoothstep(-0.19, -0.23, y) * (1 - smoothstep(0.075, 0.09, np.abs(x)))
    eye = np.exp(-(((np.abs(x) - 0.052) / 0.022) ** 2 + ((z - 1.213) / 0.014) ** 2)) * smoothstep(-0.17, -0.21, y)
    nost = np.exp(-(((np.abs(x) - 0.016) / 0.008) ** 2 + ((z - 1.168) / 0.007) ** 2)) * smoothstep(-0.24, -0.27, y)
    lid = np.exp(-(((np.abs(x) - 0.052) / 0.030) ** 2 + ((z - 1.232) / 0.008) ** 2)) * smoothstep(-0.17, -0.21, y)       # a heavy lid over each eye
    L.set_co(body, Pq + N * (-0.014 * mouth - 0.016 * eye - 0.007 * nost + 0.004 * lid + 0.003 * fbm(Pq, 5, 26, 3) + 0.004 * fbm(Pq, 7, 9, 2))[:, None])
    # 30 Dec 2026: an old brute's face. Furrows over the brow, a frown between the eyes, folds from the nose to the corners of the mouth, pouches under the
    # eyes, wide nostrils, cheekbones, a hollow in the ear, warts
    Pq = L.co(body); N = L.vnormals(body); xa = np.abs(x); G_ = lambda q, w_: np.exp(-(q / w_) ** 2); front = smoothstep(-0.13, -0.19, y); d = np.zeros(len(Pq))
    for k_, zf in enumerate((1.262, 1.276, 1.290)): d -= 0.0034 * G_(z - zf - 0.004 * np.cos(x * 40 + k_), 0.0028) * (1 - smoothstep(0.075, 0.105, xa)) * smoothstep(-0.12, -0.17, y)
    for xf in (0.008,): d -= 0.0040 * G_(xa - xf - 0.10 * np.maximum(0, z - 1.236), 0.0030) * G_(z - 1.240, 0.020) * front
    t_ = np.clip((1.176 - z) / 0.070, 0, 1); fold_ = G_(xa - (0.034 + 0.046 * t_ ** 0.8), 0.0050) * smoothstep(1.100, 1.112, z) * (1 - smoothstep(1.170, 1.184, z)) * front; d -= 0.0060 * fold_; d += 0.0050 * G_(xa - (0.050 + 0.050 * t_ ** 0.8), 0.012) * smoothstep(1.108, 1.125, z) * (1 - smoothstep(1.165, 1.185, z)) * front
    for k_, (dz_, dep) in enumerate(((0.0245, 0.0030), (0.0330, 0.0020))): d -= dep * G_(np.hypot((xa - 0.052) / 1.5, z - 1.218) - dz_, 0.0026) * (z < 1.212) * (xa > 0.020) * front
    d += 0.0060 * G_(np.hypot(xa - 0.086, (z - 1.185) * 1.4), 0.022) * smoothstep(-0.10, -0.15, y); d += 0.0065 * G_(np.hypot(xa - 0.026, (z - 1.176) * 1.1), 0.011) * smoothstep(-0.21, -0.24, y)
    for k_ in range(3): d -= 0.0022 * G_((z - 1.213) - (k_ - 1) * 0.30 * (xa - 0.075), 0.0020) * smoothstep(0.080, 0.088, xa) * (1 - smoothstep(0.100, 0.112, xa)) * smoothstep(-0.10, -0.14, y)
    ea = np.array([0.150, -0.045, 1.236]); eb = np.array([0.196, 0.0, 1.267]); Pe = np.stack([xa, y, z], 1); te = np.clip((Pe - ea) @ (eb - ea) / float((eb - ea) @ (eb - ea)), 0, 1); de = np.linalg.norm(Pe - (ea + te[:, None] * (eb - ea)), axis=1); earz = smoothstep(0.138, 0.150, xa) * (z > 1.16) * smoothstep(0.1, 0.6, -N[:, 1])
    d -= 0.0095 * G_(de, 0.026 * (1 - 0.6 * te)) * earz; d += 0.0025 * G_(de - 0.030 * (1 - 0.6 * te), 0.006) * earz
    rg = np.random.default_rng(12); hd_ = np.flatnonzero((z > 1.09) & (y < 0.02)); warts = Pq[rg.choice(hd_, 26, replace=False)] if len(hd_) > 26 else []
    for q_ in warts: w_ = rg.uniform(0.0022, 0.0042); d += w_ * 0.75 * np.exp(-(np.linalg.norm(Pq - q_, axis=1) / w_) ** 2)
    L.set_co(body, Pq + N * d[:, None]); C.set_attr(body, 'warm', np.clip(0.9 * G_(np.hypot(xa, (z - 1.180) * 1.2), 0.030) * smoothstep(-0.21, -0.25, y) + 0.6 * smoothstep(0.165, 0.200, xa) * (z > 1.18) + 0.5 * fold_ + 0.5 * G_(np.hypot(xa - 0.052, z - 1.20), 0.026) * front, 0, 1))
    C.set_attr(body, 'mouth', np.clip(mouth + 0.8 * nost, 0, 1)); body.data.materials.append(skin_mat())
    ax = np.abs(x); arm = smoothstep(0.245, 0.27, ax - 0.05 * smoothstep(0.92, 1.0, z))                       # 1 on the arms (outside the trunk)
    # what each garment covers, as signed distances (metres, > 0 inside), so that its cut is a clean line. The armhole runs where the arm leaves the trunk, not
    # along an upright plane (that left a flap of breastplate down the inside of the arm); the neck opening lies square to the neck, which leans forward.
    sh = np.array(J['shoulder_l']); el = np.array(J['elbow_l']); Pa = np.stack([ax, y, z], 1); ta = np.clip((Pa - sh) @ (el - sh) / float((el - sh) @ (el - sh)), 0, 1); d_arm = np.linalg.norm(Pa - (sh + ta[:, None] * (el - sh)), axis=1) - (R['shoulder_l'] + (R['elbow_l'] - R['shoulder_l']) * ta)
    lv = ['pelvis'] + ['spine_%02d' % i for i in range(1, 6)]; zz = [J[k][2] for k in lv]; rx = np.interp(z, zz, [R[k][0] for k in lv]); ry = np.interp(z, zz, [R[k][1] for k in lv]); cy = np.interp(z, zz, [J[k][1] for k in lv])
    d_trunk = (np.sqrt((x / rx) ** 2 + ((y - cy) / ry) ** 2) - 1) * rx; armhole = np.where(z > 0.70, d_arm - d_trunk + 0.012, 0.257 - ax); neck = (y + 0.02) * -0.38 + (z - 1.01) * 0.92
    F_ = dict(coat=np.minimum.reduce([z - 0.598, 0.074 + 0.62 * np.maximum(0, ax - 0.10) - neck, armhole]), hose=np.minimum.reduce([z - 0.19, 0.625 - z, 0.257 - ax]), boots=0.235 - z, bracer=np.minimum.reduce([ax - 0.257, z - 0.485, 0.665 - z]),
              greave=np.minimum.reduce([z - 0.105, 0.335 - z, 0.257 - ax]),
              sleeve=np.minimum.reduce([(0.60 - ta) * 0.28, ax - 0.105, z - 0.80, 0.045 - neck, 0.075 - d_arm]), sole=0.024 - z + 0.010 * smoothstep(0.02, 0.07, y),
              plack=np.minimum.reduce([z - 0.600, 0.792 + 0.050 * np.exp(-(x / 0.055) ** 2) * (y < 0) - z, d_arm - d_trunk, 0.257 - ax]))      # not on the inside of the arms, which hang against the flanks      # closed all round (an open back left the calf in a round hole and the heel in an arch)
    coat, hose, boots, bracer, greave = (np.clip(0.5 + F_[k] / 0.03, 0, 1) for k in ('coat', 'hose', 'boots', 'bracer', 'greave'))
    nm_ = NT('nail'); nn_ = nm_.noise(60, 4, 0.7); nm_.set(base=nm_.mix(nn_, (0.034, 0.026, 0.014), (0.120, 0.096, 0.052)), rough=nm_.mixf(nn_, 0.34, 0.52), normal=nm_.bump(nm_.noise(1.0, 3, 0.6, vec=nm_.mapping(scale=(60, 60, 520))), 0.3, 0.0006)); nail_m = nm_.mat; im = T.iron_mat('iron', rust=0.5, seed={'Soldier': 5.0, 'Hammer': 9.0, 'Horned': 13.0}[kind]); hm = B.tooth_mat(); rope_m = leather_mat('cord', (0.30, 0.24, 0.14), (0.56, 0.47, 0.30)); wm = T.wood_mat('shaft', axis=2, light=(0.24, 0.14, 0.06), dark=(0.085, 0.045, 0.02))
    boot_m = leather_mat('boot', (0.020, 0.012, 0.007), (0.060, 0.036, 0.018)); belt_m = leather_mat('belt', (0.030, 0.016, 0.008), (0.085, 0.048, 0.022))
    hose_m = cloth_mat('hose', (0.016, 0.034, 0.012), (0.040, 0.078, 0.028)) if not soldier else cloth_mat('hose', (0.034, 0.036, 0.014), (0.080, 0.080, 0.032))
    # 761-769: heavy dark plate, a yellow gorget, green hose.  781-789 (Mog): bright steel.  801-809: near-black coat, steel helmet and greaves
    body_m = scale_mat() if soldier else plate_mat('cuirass', STEEL if horned else IRON, seed=3.0 if horned else 1.0, rust=0.3 if horned else 0.45)
    trim_m = plate_mat('trim', BRASS if kind == 'Hammer' else STEEL, seed=6.0, rust=0.2); pauld_m = plate_mat('pauldron', STEEL if horned else IRON if plate else BLACK, seed=8.0)
    skirt_m = body_m if soldier else leather_mat('fauld', (0.050, 0.014, 0.010), (0.130, 0.040, 0.022)) if horned else leather_mat('fauld', (0.026, 0.015, 0.008), (0.080, 0.046, 0.022))
    hi = [body]; lo = []                                              # lo: (object, relative share of the triangle budget)

    def garment(name, mask, offset, mat, share, **kw):
        o, g = shell(body, name, mask, offset, c, mat, tris=int(share * 270), lo_c=lc, **kw); hi.append(o); lo.append((g, None)); return o
    def only(o, mat, bone=None, on=None):
        """detail that is only in the dense source and reaches the game as baked relief"""
        o.data.materials.append(mat); o['on'] = on if on else [q.name for q in hi if 'on' not in q][-1]; hi.append(o)
        if bone: GEAR[o.name.split('.')[0]] = bone
        return o
    trees_ = {}
    def hit_(on, org, d):
        """first point of `on` along a ray (its own search tree: the scene-wide query took a second for every rivet)"""
        from mathutils.bvhtree import BVHTree
        if on.name not in trees_: trees_[on.name] = BVHTree.FromPolygons([v.co[:] for v in on.data.vertices], [tuple(q.vertices) for q in on.data.polygons])
        h_ = trees_[on.name].ray_cast(Vector(org), Vector(d).normalized()); return None if h_[0] is None else (h_[0], h_[1])
    def rivet(on, org, d, mat, rad=0.0058, bone=None):
        h_ = hit_(on, org, d)
        if h_ is None: return None
        nn = Vector(h_[1]); nn = -nn if nn.dot(Vector(d)) > 0 else nn; o = C.ball('rivet' + ('_' + bone if bone else ''), (0, 0, 0), rad, c, seg=16, squash=(1, 1, 0.55)); L.xform(o, Matrix.Translation(Vector(h_[0])) @ nn.to_track_quat('Z', 'Y').to_matrix().to_4x4()); return only(o, mat, bone, on.name)
    def buckle(on, org, d, up, mat, w_=0.013, bone=None):
        h_ = hit_(on, org, d)
        if h_ is None: return None
        nn = Vector(h_[1]); nn = -nn if nn.dot(Vector(d)) > 0 else nn; M_ = Matrix.Translation(Vector(h_[0]) + nn * 0.001) @ nn.to_track_quat('Z', 'Y').to_matrix().to_4x4()
        o = L.ring('buckle_r' + ('_' + bone if bone else ''), w_, 0.0026, c, seg=36, sides=8); L.xform(o, M_); only(o, mat, bone, on.name); o = L.sweep('buckle_t' + ('_' + bone if bone else ''), [(-w_, 0, 0.001, 0.0017, 0.0017, 2.2), (0, 0, 0.0035, 0.0017, 0.0017, 2.2), (w_, 0, 0.002, 0.0012, 0.0012, 2.2)], nu=10, nv=12, c=c); L.xform(o, M_); only(o, mat, bone, on.name)
    def waist(Q, more=0.0):
        """tuck the foot of the coat under the belt and the skirt: its hips stood out through both"""
        k = np.hypot(Q[:, 0] / 0.247, (Q[:, 1] - 0.018) / 0.156); lim = 1.0 + more + 1.6 * np.maximum(0, Q[:, 2] - 0.652) / 0.05; f = np.where(k > lim, lim / np.maximum(k, 1e-6), 1.0)
        Q = Q.copy(); Q[:, 0] *= f; Q[:, 1] = (Q[:, 1] - 0.018) * f + 0.018
        if plate:            # a beaten breastplate: a keel down the front, a channel down the spine between two shallow swells
            fr = smoothstep(0.0, -0.08, Q[:, 1]); bk = smoothstep(0.04, 0.12, Q[:, 1]); up = smoothstep(0.62, 0.70, Q[:, 2]); a_ = np.abs(Q[:, 0])
            Q[:, 1] += up * (-fr * (0.013 * np.exp(-a_ / 0.030) + 0.006 * np.exp(-((a_ - 0.095) / 0.045) ** 2 - ((Q[:, 2] - 0.92) / 0.06) ** 2)) + bk * (0.006 * np.exp(-((a_ - 0.075) / 0.05) ** 2) - 0.004 * np.exp(-(a_ / 0.018) ** 2)))
            Q += (0.0016 * fbm(Q, 21, 13, 3))[:, None] * np.stack([np.sign(Q[:, 0]) * 0.6, np.sign(Q[:, 1]) * 0.8, np.zeros(len(Q))], 1)
        return Q
    garment('hose', hose, 0.005, hose_m, 7.0, wrinkle=0.003, bead=0.003)
    coat_o = garment('coat', coat, 0.028 if plate else 0.018, body_m, 17.0, wrinkle=0.0003 if plate else 0.0015, relax=150 if plate else 14, bead=0.006 if plate else 0.0045, deep=0.015 if plate else 1.0, fit=waist)
    # an arming jacket under the armour: its sleeves close the armholes, where daylight and a torn lip showed (30 Dec 2026)
    def quilt(Q):            # channels stitched down the arm, padded between
        Q = Q.copy(); Qa = np.stack([np.abs(Q[:, 0]), Q[:, 1], Q[:, 2]], 1); u_ = (el - sh) / np.linalg.norm(el - sh); q_ = Qa - sh; q_ -= (q_ @ u_)[:, None] * u_; l_ = np.linalg.norm(q_, axis=1); e1 = np.cross(u_, (0, 1.0, 0)); e1 /= np.linalg.norm(e1); an = np.arctan2(q_ @ np.cross(u_, e1), q_ @ e1)
        h_ = 0.0042 * (np.abs(np.sin(an * 8)) ** 0.55 - 0.75) * smoothstep(0.03, 0.07, l_); n_ = q_ / np.maximum(l_, 1e-6)[:, None]; Q[:, 0] += np.sign(Q[:, 0]) * n_[:, 0] * h_; Q[:, 1] += n_[:, 1] * h_; Q[:, 2] += n_[:, 2] * h_; return Q
    sleeve_o = garment('sleeve', np.clip(0.5 + F_['sleeve'] / 0.03, 0, 1), 0.012, cloth_mat('jacket', (0.050, 0.034, 0.018), (0.125, 0.090, 0.050)), 7.0, wrinkle=0.0030, bead=0.0045, relax=3, fit=quilt)
    garment('sole', np.clip(0.5 + F_['sole'] / 0.02, 0, 1), 0.0165, leather_mat('sole', (0.010, 0.007, 0.005), (0.032, 0.021, 0.012)), 3.4, wrinkle=0.0002, relax=20, bead=0.004)
    if plate:      # the lower plate of the cuirass laps over the breastplate and rises to a point on the keel; two straps with buckles close each side
        plack_o = garment('plackart', np.clip(0.5 + F_['plack'] / 0.03, 0, 1), 0.035, body_m, 12.0, wrinkle=0.0003, relax=150, bead=0.005, deep=0.012, fit=lambda Q: waist(Q, 0.035))
        for x_ in np.linspace(-0.17, 0.17, 11):
            zt = 0.792 + 0.050 * math.exp(-(x_ / 0.055) ** 2) - 0.019; rivet(plack_o, (x_, -1.0, zt), (0, 1, 0), trim_m); rivet(plack_o, (x_, 1.0, 0.773), (0, -1, 0), trim_m)
        for zs in (0.690, 0.752):
            st_o = garment('side_strap', np.clip(0.5 + np.minimum.reduce([0.0125 - np.abs(z - zs), 0.062 - np.abs(y - 0.012), ax - 0.13, d_arm - d_trunk, 0.257 - ax]) / 0.03, 0, 1), 0.0385, belt_m, 1.4, wrinkle=0.0004, relax=20, bead=0.0022, deep=0.008, fit=lambda Q: waist(Q, 0.055))
            for sx in (1, -1): buckle(st_o, (sx * 1.0, -0.030, zs), (-sx, 0, 0), None, trim_m); rivet(st_o, (sx * 1.0, 0.055, zs), (-sx, 0, 0), trim_m, 0.0045)
    garment('boots', boots, 0.010, boot_m, 9.0, wrinkle=0.0015, bead=0.005)
    garment('bracers', bracer, 0.008, leather_mat('bracer', (0.022, 0.013, 0.007), (0.070, 0.040, 0.018)), 4.0, wrinkle=0.001, bead=0.004)
    def shin(Q):             # a ridge down the shin
        Q = Q.copy(); xc = np.interp(Q[:, 2], (0.09, 0.33), (0.145, 0.16)); Q[:, 1] -= 0.009 * np.exp(-np.abs(np.abs(Q[:, 0]) - xc) / 0.016) * smoothstep(0.0, -0.05, Q[:, 1] - np.interp(Q[:, 2], (0.09, 0.33), (0.02, -0.09))); return Q
    greave_m = plate_mat('greave', IRON if kind == 'Hammer' else STEEL, seed=4.0, rust=0.5); greave_o = garment('greaves', greave, 0.017, greave_m, 6.0, wrinkle=0.0003, relax=20, bead=0.005, fit=shin)
    if True:      # the two straps that hold them
        for zs in (0.165, 0.275): garment('greave_strap', np.clip(0.5 + np.minimum.reduce([z - zs + 0.013, zs + 0.013 - z, 0.257 - ax]) / 0.03, 0, 1), 0.0225, belt_m, 1.6, wrinkle=0.0006, relax=20, bead=0.0025, fit=shin)
        for sx in (1, -1):
            for zs in (0.165, 0.275): buckle(hi[-1] if zs > 0.2 else hi[-2], (sx * 1.0, 0.0 if zs < 0.2 else -0.055, zs), (-sx, 0, 0), None, trim_m, 0.0125)
    for zs in (0.545, 0.625): bs_o = garment('bracer_strap', np.clip(0.5 + np.minimum.reduce([0.0105 - np.abs(z - zs), ax - 0.257]) / 0.03, 0, 1), 0.0125, belt_m, 1.2, wrinkle=0.0005, relax=12, bead=0.0022); [buckle(bs_o, (sx * 1.0, -0.19 + 0.55 * (zs - 0.50), zs), (-sx, 0, 0), None, trim_m, 0.0115) for sx in (1, -1)]
    # skin that no one can see is not in the game mesh: everything well inside a garment
    cov = (np.maximum.reduce([hose, coat, boots, bracer]) > 0.5).astype(np.float32); ed = np.zeros(len(body.data.edges) * 2, np.int32); body.data.edges.foreach_get('vertices', ed); ed = ed.reshape(-1, 2)
    for _ in range(9):
        m2 = cov.copy(); np.minimum.at(m2, ed[:, 0], cov[ed[:, 1]]); np.minimum.at(m2, ed[:, 1], cov[ed[:, 0]]); cov = m2
    import bmesh
    skin = L.dup(body, 'skin_lo', lc); bm = bmesh.new(); bm.from_mesh(skin.data); bm.verts.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[v for v in bm.verts if cov[v.index] > 0.5], context='VERTS'); bm.to_mesh(skin.data); bm.free()
    lo.append((skin, 46.0))

    def part(o, mat, share, bone=None, low=None):
        """a piece of the figure; low = its own drawn game version (thin plates and straps tear when they are thinned)"""
        if mat is not None: o.data.materials.append(mat)
        hi.append(o); lo.append((o, share) if low is None else (low, None))
        if bone: GEAR[o.name] = bone
        return o
    for s, sx in (('l', 1), ('r', -1)):
        hd = hand(s, sx, 0.019 if s == 'r' else 0.016, c); hd.data.materials.append(body.data.materials[0]); part(hd, None, 7.0, 'hand_' + s)
        for nl in nails(s, sx, 0.019 if s == 'r' else 0.016, c): only(nl, nail_m, 'hand_' + s)
        if plate:            # a cop over each knee
            cop = dome('cop', 0.074, 0.044, c, seg=48)[0]; over(cop, Matrix.Translation((0.158 * sx, -0.118, 0.352)) @ Matrix.Rotation(math.radians(84), 4, 'X') @ Matrix.Diagonal((0.94, 1.0, 1.0, 1.0)), [body, greave_o, hi[1]], lambda r_: 0.037 * max(0.0, 1 - (r_ / 0.0755) ** 2) ** 0.45, 0.078, clear=0.005, lift=(-0.02, 0.05)); copl = dome('cop_lo', 0.074, 0.044, c, seg=26, lo=True)[0]; over(copl, Matrix.Translation((0.158 * sx, -0.118, 0.352)) @ Matrix.Rotation(math.radians(84), 4, 'X') @ Matrix.Diagonal((0.94, 1.0, 1.0, 1.0)), [body, greave_o, hi[1]], lambda r_: 0.037 * max(0.0, 1 - (r_ / 0.0755) ** 2) ** 0.45, 0.078, clear=0.005, lift=(-0.02, 0.05)); part(cop, greave_m, 0, low=copl)
            for a_ in (0, 180): rivet(cop, (0.158 * sx + 0.052 * math.cos(math.radians(a_)), -1.0, 0.352), (0, 1, 0), trim_m, 0.0052)
    sk = skirt('skirt', c, top=(0.249, 0.153) if plate else (0.246, 0.150), hang=0.0035 if plate else 0.006); part(sk, skirt_m, 8.0)
    if plate:                # the wide foot of the 1997 armour: three steel hoops over the leather, each lapping the next
        for k, (za, zb) in enumerate(((0.560, 0.622), (0.514, 0.576), (0.468, 0.530))):
            ho = hoop('fauld%d' % k, za, zb, 0.0165 - 0.0045 * k, c); part(ho, body_m, 0, low=hoop('fauld_lo%d' % k, za, zb, 0.0165 - 0.0045 * k, c, seg=52, lo=True))
            for a_ in (28, 62, 118, 152, 208, 242, 298, 332): rivet(ho, (0.6 * math.cos(math.radians(a_)), 0.6 * math.sin(math.radians(a_)), za + 0.026), (-math.cos(math.radians(a_)), -math.sin(math.radians(a_)), 0), trim_m, 0.0052)
    part(band('belt', 0.596, 0.646, 0.258, 0.168, 0.018, 0.007, c), belt_m, 0, low=band('belt_lo', 0.596, 0.646, 0.258, 0.168, 0.018, 0.007, c, seg=48, lo=True))
    for o in (L.box('buckle_a', (-0.034, -0.166, 0.588), (-0.026, -0.150, 0.654), c, hi=True, bevel=0.003), L.box('buckle_b', (0.026, -0.166, 0.588), (0.034, -0.150, 0.654), c, hi=True, bevel=0.003),
              L.box('buckle_c', (-0.034, -0.166, 0.646), (0.034, -0.150, 0.654), c, hi=True, bevel=0.003), L.box('buckle_d', (-0.034, -0.166, 0.588), (0.034, -0.150, 0.596), c, hi=True, bevel=0.003),
              L.box('buckle_e', (-0.030, -0.170, 0.617), (0.006, -0.160, 0.625), c, hi=True, bevel=0.003)):
        part(o, trim_m, 0.12)
    # gorget: a collar plate round the neck that sits on the coat and closes its neck opening; tipped forward under the hanging jaw
    gp = [(0.117, 0.078), (0.123, 0.086), (0.131, 0.084), (0.134, 0.076), (0.135, 0.030), (0.150, 0.012), (0.205, -0.022), (0.232, -0.044), (0.243, -0.047), (0.247, -0.056), (0.238, -0.062), (0.200, -0.036), (0.146, -0.002), (0.126, 0.024), (0.124, 0.070), (0.117, 0.078)]
    g = L.lathe('gorget', gp, seg=56, c=c, cap0=False, cap1=False); GM = Matrix.Translation((0, -0.026, 1.040)) @ Matrix.Rotation(math.radians(9), 4, 'X') @ Matrix.Diagonal((1.0, 0.80, 1.0, 1.0))
    over(g, GM, [coat_o], lambda r: float(np.interp(r, (0.126, 0.146, 0.200, 0.238), (0.024, -0.002, -0.036, -0.062))), 0.247, clear=0.005, lift=(-0.060, 0.110), w=lambda r: 0.72 + 0.28 * smoothstep(0.134, 0.160, r)); gl = L.lathe('gorget_lo', [gp[k_] for k_ in (1, 3, 4, 5, 6, 8, 9, 10, 11, 12)], seg=44, c=c, cap0=False, cap1=False); over(gl, GM, [coat_o], lambda r: float(np.interp(r, (0.126, 0.146, 0.200, 0.238), (0.024, -0.002, -0.036, -0.062))), 0.247, clear=0.005, lift=(-0.060, 0.110), w=lambda r: 0.72 + 0.28 * smoothstep(0.134, 0.160, r)); part(g, trim_m, 0, low=gl)
    t = NT('eye'); nrm = t.sep(t.gnormal); t.set(base=t.mix(t.ramp(t.math('MULTIPLY', nrm[1], -1.0), [(0.86, 0.0), (0.9, 1.0)]), (0.55, 0.30, 0.03), (0.01, 0.008, 0.005)), rough=0.06, coat=1.0, coat_rough=0.03)
    for sx in (1, -1):
        hit = C.surface_hit(body, (0.052 * sx, -1.0, 1.213), (0, 1, 0)); ey = (hit[0][1] if hit else -0.22) + 0.0085; part(C.ball('eye', (0.052 * sx, ey, 1.213), 0.0185, c, seg=14, squash=(1, 0.8, 0.85)), t.mat, 0.45)
        for up_ in (1, -1):      # an upper lid that hangs over the eye and a lower one: the eyeball sat in its hole like a button
            V_ = []; F_ = []; na, nb_ = 24, 8; b0_, b1_ = (105, 20) if up_ > 0 else (-105, -30)
            for ja in range(na + 1):
                u_ = math.radians(-86 + 172 * ja / na); ro = math.cos(u_)
                for jb in range(nb_ + 2):
                    be = math.radians(b0_ + (b1_ - b0_) * min(jb, nb_) / nb_); k_ = 0.90 if jb > nb_ else 1.0 + 0.05 * math.sin(jb * 2.1) * (jb > 3)      # the last row turns in to the eyeball
                    V_.append((0.052 * sx + 0.0225 * k_ * math.sin(u_), ey - 0.0172 * k_ * ro * math.cos(be), 1.213 + 0.0182 * k_ * ro * math.sin(be)))
            F_ = [(a_ * (nb_ + 2) + b_, (a_ + 1) * (nb_ + 2) + b_, (a_ + 1) * (nb_ + 2) + b_ + 1, a_ * (nb_ + 2) + b_ + 1) for a_ in range(na) for b_ in range(nb_ + 1)]
            ld = L.new_obj('lid', V_, F_ if up_ < 0 else [q_[::-1] for q_ in F_], c); ld.data.materials.append(body.data.materials[0]); part(ld, None, 0.6)
        face = lambda z_, x_=0.05: next((h_[0][1] for h_ in (C.surface_hit(body, (x_ * sx, -1.0, z_), (0, 1, 0)),) if h_), -0.22); ty = face(1.112) + 0.008
        # the tusk leans out far enough to pass in front of the upper lip (28 Dec 2026: its tip ran into the lip and came out above it)
        lean = max([0.30] + [(ty - face(z_, 0.053) + 0.0105 - 0.006 * (z_ - 1.106) / 0.040) / (z_ - 1.106) for z_ in (1.122, 1.130, 1.138, 1.146)]); rise = 0.040 / max(1.0, lean / 0.9); log_tusk = round(lean, 2); print('TUSK', kind, sx, 'lean', log_tusk, 'rise', round(rise, 3))
        part(C.cone('tusk', (0.05 * sx, ty, 1.106), (0.056 * sx, ty - lean * rise, 1.106 + rise), 0.0095, c, nu=8, nv=5), hm, 0.3)
        # pauldrons: a domed cap over the shoulder with two lames down the upper arm, tipped outwards; they hide the armhole of the coat
        M = Matrix.Translation((0.262 * sx, -0.012, 1.040)) @ Matrix.Rotation(math.radians(38 * sx), 4, 'Y') @ Matrix.Diagonal((1.0, 0.94, 1.0, 1.0))
        under = [body, coat_o, sleeve_o]; zi = lambda R_, h: (lambda r: (h - 0.007) * max(0.0, 1 - (r / (R_ * 1.02)) ** 2) ** 0.45)      # the lowest lame first, each next one over it, the cap over all
        for k in (1, 0):
            M2 = Matrix.Translation(((0.292 + 0.022 * k) * sx, -0.014, 0.985 - 0.048 * k)) @ Matrix.Rotation(math.radians((58 + 12 * k) * sx), 4, 'Y') @ Matrix.Diagonal((1.0, 0.92, 1.0, 1.0))
            o = dome('lame', 0.112 - 0.006 * k, 0.044, c, seg=56)[0]; over(o, M2, under, zi(0.112 - 0.006 * k, 0.044), 0.118 - 0.006 * k); ol = dome('lame_lo', 0.112 - 0.006 * k, 0.044, c, seg=34, lo=True)[0]; over(ol, M2, under, zi(0.112 - 0.006 * k, 0.044), 0.118 - 0.006 * k); part(o, pauld_m, 0, low=ol); under.append(o)
        o = dome('pauldron', 0.128, 0.062, c, lames=0, seg=64)[0]; over(o, M, under, zi(0.128, 0.062), 0.134, clear=0.004); ol = dome('pauldron_lo', 0.128, 0.062, c, seg=44, lo=True)[0]; over(ol, M, under, zi(0.128, 0.062), 0.134, clear=0.004); part(o, pauld_m, 0, low=ol); cap_o = o
        for a_ in range(0, 360, 30): q_ = M @ Vector((0.108 * math.cos(math.radians(a_)), 0.108 * math.sin(math.radians(a_)), 0.20)); rivet(cap_o, tuple(q_), tuple((M.to_3x3() @ Vector((0, 0, -1))).normalized()), trim_m, 0.0055)
        if horned:
            for k, a in enumerate((-40, 0, 40)):
                d = np.array([math.sin(math.radians(a)) * 0.4 + 0.75 * sx, 0, 1.0]); d[1] = math.sin(math.radians(a)) * 0.6; d /= np.linalg.norm(d); b0 = np.array([0.262 * sx, -0.012, 1.040]) + d * np.array([0.11, 0.11, 0.07]); hit = C.surface_hit(cap_o, tuple(b0 + d * 0.2), tuple(-d)); b0 = hit[0] - d * 0.012 if hit else b0
                part(C.cone('pspike', tuple(b0), tuple(b0 + d * 0.085), 0.018, c, nu=8, nv=5), pauld_m, 0.25)
    hr = np.array(J['hand_r']); hl = np.array(J['hand_l']); hy = J['head'][1]; helm_m = plate_mat('helm', STEEL if (soldier or horned) else IRON, seed=11.0, rust=0.3)

    def gear(o, mat, bone, share=1.0, low=None):
        return part(o, mat, share, bone, low)
    if soldier:
        gear(L.sweep('helm', [(0, hy, 1.254, 0.141, 0.164, 2.2), (0, hy, 1.300, 0.138, 0.160, 2.2), (0, hy, 1.350, 0.111, 0.129, 2.1), (0, hy, 1.380, 0.073, 0.085, 2.0), (0, hy, 1.392, 0.030, 0.036, 2.0), (0, hy, 1.394, 0.006, 0.007, 2.0)], nu=56, nv=36, c=c, up=(0, 1, 0), cap=0.5), helm_m, 'head', 12.0)
        gear(band('helm_rim', 1.242, 1.280, 0.1425, 0.1655, hy, 0.0065, c, seg=64), helm_m, 'head', low=band('helm_rim_lo', 1.242, 1.280, 0.1425, 0.1655, hy, 0.0065, c, seg=44, lo=True))
        gear(C.cone('finial', (0, hy, 1.372), (0, hy + 0.004, 1.468), 0.030, c, nu=16, nv=14, sharp=1.9), helm_m, 'head', 0.9)      # the point of the 1997 helmet (801), on a low comb from brow to neck; a crest stood off the bowl like a handle here
        by = [(0.163, 1.300), (0.156, 1.319), (0.144, 1.338), (0.128, 1.356), (0.106, 1.373), (0.079, 1.387), (0.042, 1.396)]      # the bowl's own outline, front and back
        gear(L.sweep('crest', [(0, hy + y_, z_, 0.0065, 0.009, 3) for y_, z_ in by] + [(0, hy, 1.399, 0.0065, 0.009, 3)] + [(0, hy - y_, z_, 0.0065, 0.009, 3) for y_, z_ in by[::-1]], nu=16, nv=70, c=c, up=(1, 0, 0), cap=0.4), helm_m, 'head', 2.0)
        # the nose guard follows the bridge in front of it and ends above the tip (28 Dec 2026: it ran through the nose and came out below)
        face = lambda z_: min(h_[0][1] for h_ in [C.surface_hit(body, (x_, -1.0, z_), (0, 1, 0)) for x_ in (-0.010, 0, 0.010)] if h_); path = [(0, hy - 0.1740, 1.285, 0.015, 0.0045, 4)]
        for z_, w_ in ((1.250, 0.015), (1.228, 0.0145), (1.208, 0.0135), (1.190, 0.0115)): path.append((0, min(face(z_) - 0.0075, path[-1][1] + 0.004), z_, w_, 0.0045, 4))
        print('NASAL', [round(p_[1], 3) for p_ in path]); gear(L.sweep('nasal', path, nu=16, nv=20, c=c, up=(0, 1, 0), cap=0.5), helm_m, 'head', 0.8)
        # a round shield of flat planks, a little dished, with an iron boss over the fist, an iron tyre and two leather straps round the forearm
        # (30 Dec 2026: the boss was part of the boards, and the planks ran up and down over it like rubber)
        SM = Matrix.Translation((hl[0] + 0.152, hl[1] - 0.02, hl[2] + 0.2)) @ Matrix.Rotation(math.radians(-80), 4, 'Y') @ Matrix.Rotation(math.radians(8), 4, 'X')
        shield = L.lathe('shield', [(0, 0.034), (0.12, 0.038), (0.24, 0.047), (0.333, 0.059), (0.333, 0.073), (0.24, 0.061), (0.12, 0.052), (0, 0.048)], seg=64, c=c, cap0=False, cap1=False); L.xform(shield, SM)
        sm = NT('shield'); n = sm.noise(40, 5, 0.65); gr = sm.noise(1.0, 5, 0.65, vec=sm.mapping(scale=(50, 50, 2.5))); fine = sm.noise(1.0, 4, 0.7, vec=sm.mapping(scale=(160, 160, 5))); pl = sm.wave(3.6, distortion=0.06, detail=1.0, direction='Y'); seam = sm.ramp(pl, [(0.0, 1.0), (0.012, 0.0)])
        tone = sm.noise(1.0, 1, 0.5, vec=sm.mapping(scale=(0.01, 13.0, 0.01))); wear = sm.ramp(sm.noise(7, 5, 0.7), [(0.52, 0.0), (0.72, 1.0)]); col = sm.mix(gr, (0.045, 0.027, 0.013), (0.150, 0.088, 0.042)); col = sm.mix(sm.ramp(tone, [(0.35, 0.0), (0.65, 0.65)]), col, (0.070, 0.050, 0.032)); col = sm.mix(sm.math('MULTIPLY', wear, 0.45), col, (0.190, 0.135, 0.085)); col = sm.mix(seam, col, (0.010, 0.007, 0.004))
        sm.set(base=col, rough=sm.mixf(n, 0.55, 0.82), normal=sm.bump(sm.math('SUBTRACT', sm.math('ADD', gr, sm.math('MULTIPLY', fine, 0.6)), sm.math('MULTIPLY', seam, 3.0)), 0.6, 0.0012))
        gear(shield, sm.mat, 'lowerarm_l', 3.6)
        rim = L.ring('shield_rim', 0.335, 0.013, c, seg=64, sides=10, squash=1.0, z=0.066); L.xform(rim, SM); gear(rim, helm_m, 'lowerarm_l', 1.6)       # iron tyre round the boards
        boss = L.lathe('boss', [(0, -0.030), (0.022, -0.028), (0.044, -0.020), (0.060, -0.005), (0.066, 0.014), (0.069, 0.024), (0.076, 0.029), (0.100, 0.031), (0.103, 0.034), (0.100, 0.041)], seg=48, c=c, cap0=False, cap1=False); L.xform(boss, SM); gear(boss, helm_m, 'lowerarm_l', 1.4)
        q_ = SM.to_3x3() @ Vector((0, 0, 1))
        for a_ in range(0, 360, 45): rivet(boss, tuple(SM @ Vector((0.088 * math.cos(math.radians(a_)), 0.088 * math.sin(math.radians(a_)), -0.10))), tuple(q_), trim_m, 0.0065, 'lowerarm_l')
        el = Vector((0.34, -0.05, 0.73)); fa = Vector((0.34, -0.19, 0.50)); ax = (el - fa).normalized(); xa = (Vector((1, 0, 0)) - ax * ax.x).normalized(); B_ = Matrix((xa, ax.cross(xa), ax)).transposed().to_4x4()
        for k_, t_ in enumerate((0.34, 0.74)):
            m_ = fa.lerp(el, t_); l_ = SM.inverted() @ m_; g0 = (0.068, 0.080)[k_]; d_ = (SM @ Vector((0, 0, float(np.interp(math.hypot(l_.x, l_.y), (0, 0.12, 0.24, 0.333), (0.048, 0.052, 0.061, 0.073))))) - m_).dot(q_) / xa.dot(q_) + 0.002; a_ = (d_ + g0) / 2      # the straps end in the boards, never in front of them
            e_ = [band('enarme%d%s' % (k_, x_), -0.016, 0.016, a_, g0 + 0.002, 0.0, 0.0035, c, seg=g_, lo=bool(x_)) for x_, g_ in (('', 48), ('_lo', 20))]; print('ENARME', k_, round(d_, 3))
            for o_ in e_: L.xform(o_, Matrix.Translation(m_ + xa * (a_ - g0)) @ B_)
            gear(e_[0], belt_m, 'lowerarm_l', 0.5, low=e_[1])
        gear(L.sweep('pole', [(hr[0], hr[1] - 0.01, 0.0, 0.015, 0.015, 2.1), (hr[0], hr[1] - 0.01, 0.9, 0.016, 0.016, 2.1), (hr[0], hr[1] - 0.01, 1.78, 0.014, 0.014, 2.1)], nu=30, nv=60, c=c, up=(0, 1, 0), cap=0.7), wm, 'hand_r', 1.6)
        # the bill of 801: a broad cleaver blade with a hooked beak, edge outwards
        gear(L.sweep('blade', [(hr[0] + 0.005, hr[1] - 0.01, 1.52, 0.006, 0.05, 4), (hr[0] - 0.09, hr[1] - 0.01, 1.56, 0.005, 0.13, 3.4), (hr[0] - 0.21, hr[1] - 0.01, 1.62, 0.0012, 0.17, 3)], nu=30, nv=30, c=c, up=(0, 0, 1), cap=0.3), im, 'hand_r', 1.8)
        gear(L.sweep('spike', [(hr[0], hr[1] - 0.01, 1.74, 0.014, 0.014, 4), (hr[0], hr[1] - 0.01, 1.86, 0.009, 0.009, 4), (hr[0], hr[1] - 0.01, 2.02, 0.001, 0.001, 3)], nu=20, nv=24, c=c, up=(0, 1, 0), cap=0.3), im, 'hand_r', 0.6)
        for zc in (1.50, 1.70):                                    # the bill is socketed and banded to its pole
            # five turns of pale cord, as in the 1997 picture; the game version is drawn, not thinned (the bands that stood here came out torn)
            ro = L.join([L.ring('w', 0.0185, 0.0048, c, seg=40, sides=10, z=(q - 2) * 0.0088) for q in range(5)], 'lashing%d' % int(zc * 10)); L.displace_np(ro, lambda Q: 0.0009 * np.sin(np.arctan2(Q[:, 1], Q[:, 0]) * 14 + Q[:, 2] * 900))
            prof = [(0.0145, -0.0225)] + [(rr_, (q - 2) * 0.0088 + dz_) for q in range(5) for rr_, dz_ in ((0.0232, -0.0012), (0.0232, 0.0012), (0.0195, 0.0044))] + [(0.0145, 0.0225)]
            rl = L.lathe('lash_lo', prof, seg=12, c=c, cap0=False, cap1=False); ML = Matrix.Translation((hr[0], hr[1] - 0.01, zc)) @ Matrix.Rotation(math.radians(6), 4, 'Y'); L.xform(ro, ML); L.xform(rl, ML)
            ro.data.materials.append(rope_m); hi.append(ro); lo.append((rl, None)); GEAR[ro.name] = 'hand_r'
    else:
        gear(L.sweep('cap', [(0, hy, 1.262, 0.141, 0.164, 2.2), (0, hy, 1.306, 0.138, 0.160, 2.2), (0, hy, 1.350, 0.110, 0.128, 2.1), (0, hy, 1.376, 0.074, 0.086, 2.0), (0, hy, 1.388, 0.032, 0.037, 2.0), (0, hy, 1.390, 0.006, 0.007, 2.0)], nu=56, nv=36, c=c, up=(0, 1, 0), cap=0.5), helm_m, 'head', 12.0)
        rim_o = gear(band('helm_rim', 1.250, 1.288, 0.1425, 0.1655, hy, 0.0065, c, seg=64), helm_m, 'head', low=band('helm_rim_lo', 1.250, 1.288, 0.1425, 0.1655, hy, 0.0065, c, seg=44, lo=True))
        for a_ in range(15, 375, 30): rivet(rim_o, (0.5 * math.cos(math.radians(a_)), hy + 0.5 * math.sin(math.radians(a_)), 1.269), (-math.cos(math.radians(a_)), -math.sin(math.radians(a_)), 0), trim_m, 0.0056, 'head')
        by = [(0.168, 1.292), (0.163, 1.312), (0.150, 1.333), (0.133, 1.352), (0.110, 1.370), (0.082, 1.384), (0.044, 1.393)]
        gear(L.sweep('crest', [(0, hy + y_, z_, 0.0075, 0.0085, 3) for y_, z_ in by] + [(0, hy, 1.396, 0.0075, 0.0085, 3)] + [(0, hy - y_, z_, 0.0075, 0.0085, 3) for y_, z_ in by[::-1]], nu=16, nv=70, c=c, up=(1, 0, 0), cap=0.4), helm_m, 'head', 1.8)
        if not horned: gear(C.cone('finial', (0, hy, 1.384), (0, hy + 0.004, 1.446), 0.021, c, nu=16, nv=12, sharp=1.7), helm_m, 'head', 0.7)      # 761 carries a short point
        if horned:                                                 # Mog (781): bull horns on the helmet, a spiked club
            for sx in (1, -1):
                gear(C.cone('horn', (0.105 * sx, hy, 1.305), (0.27 * sx, hy - 0.05, 1.46), 0.036, c, bend=(0.07 * sx, 0.0, -0.035), nu=12, nv=12), hm, 'head', 1.0)
                # the socket sits on the horn's own axis, where it leaves the helmet; its game version is drawn, not thinned (28 Dec 2026: the ring lay across the horn and was thinned to a torn strip)
                ax_ = Vector((0.1525 * sx, -0.025, 0.0425)).normalized(); Mx = Matrix.Translation(Vector((0.105 * sx, hy, 1.305)) + ax_ * 0.004) @ ax_.to_track_quat('Z', 'Y').to_matrix().to_4x4()
                prof = [(0.050, 0.0), (0.0495, 0.012), (0.044, 0.021), (0.0405, 0.032), (0.0415, 0.038), (0.0405, 0.043), (0.036, 0.0445), (0.030, 0.042)]
                sh = L.lathe('horn_socket', prof, seg=48, c=c); L.xform(sh, Mx); L.subsurf(sh, 1); L.apply_mods(sh); sl = L.lathe('horn_socket_lo', prof, seg=16, c=c); L.xform(sl, Mx)
                sh.data.materials.append(helm_m); hi.append(sh); lo.append((sl, None)); GEAR['horn_socket'] = 'head'
            gear(L.sweep('club', [(hr[0], hr[1] - 0.01, 0.16, 0.019, 0.019, 2.2), (hr[0], hr[1] - 0.01, 0.62, 0.023, 0.023, 2.2), (hr[0], hr[1] - 0.01, 0.98, 0.045, 0.045, 2.2), (hr[0], hr[1] - 0.01, 1.22, 0.07, 0.07, 2.3), (hr[0], hr[1] - 0.01, 1.30, 0.05, 0.05, 2.2)], nu=30, nv=60, c=c, up=(0, 1, 0), cap=0.8), wm, 'hand_r', 4.0)
            for k in range(14):
                a = k * 2.4; zc = 1.02 + 0.2 * (k % 7) / 6.0; rr = 0.05 + 0.02 * ((zc - 1.0) / 0.22); d = np.array([math.cos(a), math.sin(a), 0.15]); b0 = np.array([hr[0], hr[1] - 0.01, zc]) + d * rr * 0.8
                gear(C.cone('cspike', tuple(b0), tuple(b0 + d * 0.085), 0.016, c, nu=8, nv=5), im, 'hand_r', 0.22)
        else:
            gear(L.sweep('shaft', [(hr[0], hr[1] - 0.01, 0.12, 0.018, 0.018, 2.2), (hr[0], hr[1] - 0.01, 0.6, 0.02, 0.02, 2.2), (hr[0], hr[1] - 0.01, 1.18, 0.02, 0.02, 2.2)], nu=30, nv=50, c=c, up=(0, 1, 0), cap=0.7), wm, 'hand_r', 1.6)
            head = L.sweep('hammer', [(hr[0], hr[1] - 0.2, 1.1, 0.07, 0.07, 7), (hr[0], hr[1] - 0.17, 1.1, 0.082, 0.082, 7), (hr[0], hr[1] - 0.01, 1.1, 0.085, 0.085, 6), (hr[0], hr[1] + 0.15, 1.1, 0.082, 0.082, 7), (hr[0], hr[1] + 0.18, 1.1, 0.07, 0.07, 7)], nu=48, nv=40, c=c, up=(0, 0, 1), cap=0.8)
            L.displace_np(head, lambda Q: 0.0006 * fbm(Q, 3, 40, 3) - 0.0022 * np.maximum(0, fbm(Q, 8, 22, 3) - 0.25) + 0.004 * smoothstep(0.128, 0.134, np.abs(Q[:, 1] - hr[1] + 0.01))); gear(head, plate_mat('hammer', ((0.070, 0.080, 0.095), (0.210, 0.230, 0.265)), seed=15.0, rust=0.35), 'hand_r', 2.6)
    allo = hi + [o for o, w in lo if o not in hi]
    zmin = min(L.co(o)[:, 2].min() for o in hi)              # stand it on the ground
    for o in allo:
        Pq = L.co(o); Pq[:, 2] -= zmin; L.set_co(o, Pq)
    return hi, lo


def game_mesh(lo, total, name, c, angle=72, margin=0.003):
    """The game mesh is made part by part, not by thinning the joined source (which tears thin garments into slivers): every part gets
    triangles by its share, garments arrive already thinned with their rims whole (weight None)."""
    import bmesh
    fixed = sum(L.tri_count(o) for o, w in lo if w is None); wsum = sum(w for o, w in lo if w is not None); cps = []
    for o, w in lo:
        d = L.dup(o, o.name + '_g', c) if w is not None else o; L.apply_mods(d); d.data.materials.clear()
        if w is not None:
            want = max(24, int((total - fixed) * w / wsum))
            if L.tri_count(d) > want: L.mod(d, 'DECIMATE', ratio=want / L.tri_count(d)); L.apply_mods(d)
        for a in list(d.data.attributes):
            if a.name == 'mouth': d.data.attributes.remove(a)
        cps.append(d)
    g = L.join(cps, name); g.name = name; g.data.name = name
    for l in list(g.data.uv_layers): g.data.uv_layers.remove(l)
    bm = bmesh.new(); bm.from_mesh(g.data); bmesh.ops.triangulate(bm, faces=bm.faces); bm.to_mesh(g.data); bm.free()
    L.clean_mesh(g); g.data.polygons.foreach_set('use_smooth', [True] * len(g.data.polygons)); L.smart_uv(g, angle=angle, margin=margin); L.pack_uv(g, margin=margin)
    print('GAME MESH', name, L.tri_count(g), 'triangles'); return g


def set_apart(hi, lop):
    """gives every piece and its game part the same place of its own for the bake ('xp', see pplib.bake_set)"""
    mains = [o for o in hi[1:] if 'on' not in o]; lows = [o for o, w in lop if o.name.split('.')[0] != 'skin_lo']; skin = [o for o, w in lop if o.name.split('.')[0] == 'skin_lo']; assert len(mains) == len(lows) and len(skin) == 1, (len(mains), len(lows)); at = {hi[0].name: (0, 0, 0)}
    def put(o, v):
        if 'xp' not in o.data.attributes: o.data.attributes.new('xp', 'FLOAT_VECTOR', 'POINT')
        o.data.attributes['xp'].data.foreach_set('vector', np.tile(np.array(v, np.float32), len(o.data.vertices)))
    for k, (a, b) in enumerate(zip(mains, lows), 1):
        ca, cb = [np.array([v.co for v in o.data.vertices]) for o in (a, b)]; d = np.abs(ca.min(0) - cb.min(0)).max(); assert d < 0.06, (a.name, b.name, d)      # really the same piece
        v = (k % 8 * 2.5, k // 8 * 2.5, 0); at[a.name] = v; put(a, v); put(b, v)
    put(hi[0], (0, 0, 0)); put(skin[0], (0, 0, 0))
    for o in hi:
        if 'on' in o: put(o, at[o['on']])


def rigid_gear(lods, hi, arm, outdir, asset):
    """Gear does not bend: every game-mesh vertex whose nearest source part is a piece of gear rides that part's bone, weight 1."""
    from mathutils.bvhtree import BVHTree
    import bmesh
    trees = []
    for o in hi:
        bm = bmesh.new(); bm.from_mesh(o.data); trees.append((GEAR.get(o.name.split('.')[0]), BVHTree.FromBMesh(bm))); bm.free()
    for i, o in enumerate(lods):
        n = 0
        for v in o.data.vertices:
            best = (1e9, None)
            for bone, tr in trees:
                hit = tr.find_nearest(v.co)
                if hit[0] is not None and hit[3] < best[0]: best = (hit[3], bone)
            if best[1]:
                for g in o.vertex_groups: g.remove([v.index])
                o.vertex_groups[best[1]].add([v.index], 1.0, 'REPLACE'); n += 1
        print('RIGID', o.name, n, 'of', len(o.data.vertices)); reweight(o); C.export_skeletal(os.path.join(outdir, '%s_LOD%d.fbx' % (asset, i)), arm, o)


WEAK = ('NOT photoreal at 1 m. The body is a joint-graph sculpt (no modelled muscle, hands are mittens round the weapon, the face is pressed-in eyes and mouth with ball eyes and two tusks, no lids or nostrils). '
        'Garments are shells lifted off that body: real hems, but no cloth simulation, and they bend with the automatic skin weights of the body. Helmet, weapon and shield are rigid on their bone; pauldrons are skinned. '
        'Decimated game mesh without joint loops. Clips are the poses made for the knight (clips_monsters.py). The horned goblin (Mog) is the same body in another kit, not a bigger build.')
KITS = {'Soldier': dict(fam='goblin_soldier', seq='801-809 foes/goblin/soldier/walk', dresses='goblin soldier, 1.37 m (2.0 m to the spike of his bill): olive warty skin, iron scale coat over breeches, crested helmet with a nasal, iron pauldrons, round wooden shield on the left arm, a broad-bladed bill in the right hand'),
        'Hammer': dict(fam='goblin_hammer', seq='761-769 foes/goblin/hammer/walk', dresses='goblin with a war hammer, 1.37 m: olive warty skin, studded leather jerkin, breeches, boots, iron skullcap, a square-headed iron hammer on a 1.1 m shaft in the right hand'),
        'Horned': dict(fam='goblin_horned', seq='781-789 foes/goblin/horns/walk', dresses='horned goblin (Mog), 1.37 m before the class row scales him up: olive skin, red-brown studded jerkin, spiked iron pauldrons, a helmet with bull horns, a spiked club in the right hand')}


def main(kind, mode):
    L.reset(); asset = 'SK_Goblin_%s_PR' % kind; kt = KITS[kind]; outdir = os.path.join(L.UNC, kt['fam'], 'Goblin_' + kind); hi, lop = goblin(kind, L.coll('Source_Hi'), L.coll('Game_Parts'))
    if mode == 'finish':      # the bake is done and saved: gear weights, export and pictures from the saved figure (the parts above only fill GEAR)
        bpy.ops.wm.open_mainfile(filepath=os.path.join(outdir, asset + '.blend')); hi = list(bpy.data.collections['Source_Hi'].objects)
        for o in list(bpy.data.collections['Review'].objects): bpy.data.objects.remove(o, do_unlink=True)
    R_ = L.review_setup(ground='forrest_ground_01', ground_scale=0.5, exposure=-5.0)

    def shots(obs, tag, d, more=True):
        L.shot(R_, os.path.join(d, '%s_beauty.png' % tag), obs, az=30, el=8, fill=1.15, lens=70, spp=96, res=(900, 1200), dz=0.05)
        L.shot(R_, os.path.join(d, '%s_close.png' % tag), center=(0, -0.08, 1.15), radius=0.3, az=26, el=4, fill=0.9, lens=85, res=(1000, 800), spp=96, fstop=8)
        if not more: return
        L.shot(R_, os.path.join(d, '%s_hand.png' % tag), center=(-0.33, -0.24, 0.47), radius=0.14, az=-40, el=10, fill=0.9, lens=85, res=(800, 800), spp=96)
        L.shot(R_, os.path.join(d, '%s_back.png' % tag), obs, az=205, el=12, fill=1.15, lens=70, spp=96, res=(900, 1200), dz=0.05)
    if mode == 'review':
        for o, w in lop:
            if o not in hi: o.hide_render = True
        shots(hi, 'Goblin_%s_hi' % kind, L.REVIEW); return
    if mode == 'finish':
        lods = [bpy.data.objects['%s_LOD%d' % (asset, i)] for i in range(4)]; lo = lods[0]; arm = bpy.data.objects[asset + '_Armature']
    else:
        px = int(os.environ.get('DINK_GOBLIN_PX', '4096'))
        for o in hi: L.apply_mods(o)
        set_apart(hi, lop); lo = game_mesh(lop, 48000, asset, L.coll(asset)); arm = C.make_armature(asset + '_Armature', J, BONES, L.coll(asset)); ids = L.origin_ids([kt['fam']]) if kind != 'Horned' else {}
        man, lods, files, vfiles = C.finish_creature(asset, 'character_humanoid', lo, hi, arm, outdir, px, families=[kt['fam'], kt['seq']], origin=ids, dresses=kt['dresses'], weaknesses=WEAK, script=SCRIPT + ' ' + kind + ' final', extrude=0.007, maxdist=0.016,
                          lod_ratios=(0.5, 0.25, 0.12), third_party=['rusty_metal_02'], extra={'contact_crop': 0.95, 'skeleton_note': 'bone names and hierarchy of the project humanoid core set (CONVENTIONS.md section 11), goblin proportions'})
    rigid_gear(lods, hi, arm, outdir, asset)
    for o in bpy.data.collections['Game_Parts'].objects:
        if o is not lo: o.hide_render = True      # skin_lo stood in the pictures behind the posed figure
    shots([lo], 'render', outdir if mode in ('final', 'finish') else L.REVIEW, more=False)
    C.pose(arm, {'upperarm_l': (0, 0, -30), 'lowerarm_l': (-35, 0, 0), 'thigh_l': (-28, 0, 0), 'calf_l': (30, 0, 0), 'thigh_r': (14, 0, 0), 'head': (0, 0, 22), 'spine_03': (0, 0, 8)})
    L.shot(R_, os.path.join(outdir, 'render_pose.png'), [lo], az=30, el=8, fill=1.15, lens=70, res=(750, 1000), spp=96, dz=0.05); C.pose(arm, {}); L.save_blend()


if __name__ == '__main__':
    a = L.args(); kinds = list(KITS) if a[0] == 'all' else a[0].split(','); mode = a[1] if len(a) > 1 else 'review'
    for k in kinds:
        main(k, mode)
