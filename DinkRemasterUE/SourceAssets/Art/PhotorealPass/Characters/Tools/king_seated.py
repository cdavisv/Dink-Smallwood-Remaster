"""King Daniel on his throne (picture 421-31, items/food): seats the standing king of run_townsfolk.sh, puts on his crown and cloak,
builds the throne and leaves one set piece on the root bone.

    blender -b -t 4 NPC/King/SK_King_Photoreal.blend --python Tools/king_seated.py -- [review|final]

What the 1997 picture shows and this keeps: the tall flared gold crown with rubies, the great purple cloak closed at the throat
that covers his arms and spills over the arm rests to the floor on both sides, its pale blue and red border, the scarlet doublet
with three gold buttons between, the green boots. The cloak is one piece of cloth a side, dropped over the seated king, the arm
rests and the floor column by column (rest() below), so it lies where a cloak would lie. Blender's cloth solver was tried and dropped:
it threw the cloth off his shoulders.
review: pictures only. final: NPC/King/SK_King_Photoreal.blend is replaced by the seated set piece (LOD0-3, slots Cloak and Throne
added) and the two texture sets are written to NPC/King/Textures."""
import bpy, bmesh, math, os, sys
import numpy as np
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path[:0] = [HERE, os.path.join(HERE, '..', '..', 'Unclaimed', 'tools')]
import pplib as L
import people as Pp
from pplib import NT, smoothstep, fbm
from prlib import OUT, log, args, save_blend
MODE = (args() or ['review'])[0]; DIR = str(OUT / 'NPC/King'); TEX = DIR + '/Textures'; REV = DIR + '/Review'; os.makedirs(REV, exist_ok=True); os.makedirs(TEX, exist_ok=True)
SIZE = 0.965          # the rig's man brought to the measure of the set piece before him (throne 0.94 m wide, crown just under the top rail)
D = bpy.data.objects; arm = next(o for o in D if o.type == 'ARMATURE'); lods = [D['SK_King_Photoreal_LOD%d' % i] for i in range(4)]
if max(L.co(lods[0])[:, 2]) < 1.5 or 'seated' in lods[0].keys(): raise SystemExit('this is not the standing king: run run_townsfolk.sh King body first')
his, los = [], []; hc = L.coll('King_Hi'); lc = L.coll('King_Game')


# ---------------------------------------------------------------------------------------------------- the pose
def turn(bone, axis, deg):
    bpy.context.view_layer.update(); pb = arm.pose.bones[bone]; h = arm.matrix_world @ pb.head
    ax = {'X': Vector((1, 0, 0)), 'Y': Vector((0, 1, 0)), 'Z': Vector((0, 0, 1))}.get(axis) if isinstance(axis, str) else axis
    pb.matrix = arm.matrix_world.inverted() @ Matrix.Translation(h) @ Matrix.Rotation(math.radians(deg), 4, ax) @ Matrix.Translation(-h) @ arm.matrix_world @ pb.matrix; bpy.context.view_layer.update()


def head_of(b): bpy.context.view_layer.update(); return np.array(arm.matrix_world @ arm.pose.bones[b].head)


def aim(bone, child, to):
    """turn a bone so that its child's head points at `to`"""
    a = Vector(head_of(child) - head_of(bone)).normalized(); b = Vector(np.asarray(to, float) - head_of(bone)).normalized(); ax = a.cross(b)
    if ax.length > 1e-6: turn(bone, ax.normalized(), math.degrees(a.angle(b)))


if arm.animation_data: arm.animation_data.action = None
arm.data.pose_position = 'POSE'; REST = {}
for sd in 'lr': d_ = arm.data.bones['ball_' + sd].head_local - arm.data.bones['foot_' + sd].head_local; REST[sd] = (math.hypot(d_.x, d_.y), d_.z)
for sd, s in (('l', 1), ('r', -1)):
    H = head_of('thigh_' + sd); aim('thigh_' + sd, 'calf_' + sd, H + np.array([s * .13, -.42, -.015])); K = head_of('calf_' + sd); aim('calf_' + sd, 'foot_' + sd, K + np.array([-s * .015, -.045, -.45]))
    # the sole flat again
    F = head_of('foot_' + sd); B = head_of('ball_' + sd); aim('foot_' + sd, 'ball_' + sd, F + np.array([s * .20 * REST[sd][0], -.98 * REST[sd][0], REST[sd][1]]))      # level, as he stands
    S = head_of('upperarm_' + sd); aim('upperarm_' + sd, 'lowerarm_' + sd, S + np.array([s * .105, -.045, -.255])); E = head_of('lowerarm_' + sd); aim('lowerarm_' + sd, 'hand_' + sd, E + np.array([-s * .045, -.24, -.075]))
turn('spine_03', 'X', -3); turn('head', 'X', 5)
kings = []
dg = bpy.context.evaluated_depsgraph_get()
for i, o in enumerate(lods):
    o.hide_viewport = False; o.hide_set(False); bpy.context.view_layer.update(); dg = bpy.context.evaluated_depsgraph_get()
    me = bpy.data.meshes.new_from_object(o.evaluated_get(dg), preserve_all_data_layers=True, depsgraph=dg); k = bpy.data.objects.new('king%d' % i, me); lc.objects.link(k)
    k.data.transform(o.matrix_world); k.matrix_world.identity(); k.vertex_groups.clear() if k.vertex_groups else None; kings.append(k)
P0 = L.co(kings[0]); stool = .15; soles = float(P0[P0[:, 1] < head_of('calf_l')[1] + .02][:, 2].min()); shift = np.array([0, 0, stool / SIZE - soles])
for k in kings: L.set_co(k, (L.co(k) + shift) * SIZE)
J = {b: (head_of(b) + shift) * SIZE for b in ('pelvis', 'neck_01', 'head', 'thigh_l', 'calf_l', 'foot_l', 'upperarm_l', 'lowerarm_l', 'hand_l', 'spine_05', 'upperarm_r')}
Q = L.co(kings[0]); hy = float(J['pelvis'][1]); zs = float(J['upperarm_l'][2])
lap = Q[(Q[:, 1] > hy - .28) & (Q[:, 1] < hy - .08) & (np.abs(Q[:, 0]) < .25) & (Q[:, 2] < J['pelvis'][2] + .1)]; seat = float(lap[:, 2].min()) + .012
yb = float(Q[(Q[:, 2] > seat + .30) & (Q[:, 2] < zs) & (np.abs(Q[:, 0]) < .12)][:, 1].max()) + .012; arm_top = float(J['hand_l'][2]) - .045; top = seat + 1.20
log('seated', 'seat', round(seat, 3), 'back', round(yb, 3), 'arm rest', round(arm_top, 3), 'shoulder', round(zs, 3), {k: v.round(3).tolist() for k, v in J.items()})


# ---------------------------------------------------------------------------------------------------- the throne
wood = Pp.wood_mat('throne_wood', (.105, .055, .026)); gold = Pp.gold_mat('throne_gold'); red = Pp.cloth_mat('cushion_red', (.26, .012, .018), dirt=0.0, worn=.8, sheen=.35, rough=.75); green = Pp.cloth_mat('cushion_green', (.03, .13, .04), dirt=.1, worn=.8, sheen=.8, rough=.75)


def add(hi, lo, mat):
    if hi is not None:
        if mat is not None: hi.data.materials.clear(); hi.data.materials.append(mat)
        his.append(hi)
    if lo is not None: los.append(lo)


def blk(nm, mn, mx, mat, bevel=.008, warp=.0015):
    add(L.box(nm + '_hi', mn, mx, hc, hi=True, bevel=bevel, warp=warp, seed=len(his)), L.box(nm, mn, mx, lc), mat)


def turned(nm, prof, at, rot=None, mat=None, seg=14, lores=None):
    M = Matrix.Translation(at) @ (rot or Matrix.Identity(4))
    for hi_ in (True, False):
        o = L.lathe(nm + ('_hi' if hi_ else ''), prof if hi_ or lores is None else lores, seg=48 if hi_ else seg, c=hc if hi_ else lc); o.data.transform(M); o.data.update()
        if hi_: L.subsurf(o, 1); add(o, None, mat)
        else: add(None, o, None)


def cushion(nm, mn, mx, mat, puff, tuft=None, nl=(14, 12)):
    """a stuffed cushion or back pad: rounded, full in the middle, drawn in at the buttons (tuft = rows of (u, v)), a welt round the edge. The face looks along +Z in
    its own frame; `mn`/`mx` = box, the third axis is the thickness"""
    mn = np.array(mn, float); mx = np.array(mx, float); c = (mn + mx) / 2; h = (mx - mn) / 2

    def fn(U, V):
        u = U * 2 - 1; v = V * 2 - 1; e = np.maximum(np.abs(u), np.abs(v)); body = (1 - np.abs(u) ** 6) * (1 - np.abs(v) ** 6); z = h[2] * (-1 + 2 * np.clip(body, 0, 1) ** .32) + puff * (1 - u * u) * (1 - v * v)
        for a, b in tuft or ():
            d2 = ((u - a) * h[0]) ** 2 + ((v - b) * h[1]) ** 2; z = z - .020 * np.exp(-d2 / .0009) - .008 * np.exp(-d2 / .006)
        if tuft:      # the pleats between the buttons run in diamonds
            p = np.abs(np.sin((u * h[0] + v * h[1]) * math.pi / .115)) * np.abs(np.sin((u * h[0] - v * h[1]) * math.pi / .115)); z = z + .006 * (p ** .5 - .5) * body
        return np.stack([c[0] + u * h[0], c[1] + v * h[1], c[2] + z], 1)
    # the plain mesh crowds its rows at the rounded rim: there a coarse one lay over 1 cm under the padding and the bake took the wood behind it
    k = 1.9 if tuft else 2.8; rim = lambda T: .5 + .5 * np.sign(T - .5) * (1 - np.clip(1 - np.abs(T * 2 - 1), 0, 1) ** k)
    a = L.grid_surface(nm + '_hi', fn, 160, 160, hc, closed_u=False); b = L.grid_surface(nm, lambda U, V: fn(rim(U), rim(V)), nl[0], nl[1], lc, closed_u=False); return a, b


yf = hy - .36
blk('seat', (-.34, yf, .03), (.34, yb + .02, seat - .065), wood); blk('apron', (-.30, yf - .012, .10), (.30, yf + .004, seat - .13), wood, bevel=.004)
blk('seatrail', (-.345, yf - .016, seat - .105), (.345, yf + .01, seat - .068), gold, bevel=.006, warp=0.0)
a, b = cushion('cushion', (-.325, yf - .006, seat - .068), (.325, yb, seat - .030), red, .022); add(a, b, red)
for sx in (-1, 1):
    x0, x1 = sorted((sx * .345, sx * .455)); xm = (x0 + x1) / 2
    blk('arm%d' % sx, (x0 + .012, yf + .03, .03), (x1 - .012, yb + .02, arm_top - .035), wood); blk('panel%d' % sx, (min(sx * .441, sx * .4475), yf + .10, .12), (max(sx * .441, sx * .4475), yb - .06, arm_top - .11), wood, bevel=.003)
    blk('armcap%d' % sx, (x0, yf - .02, arm_top - .036), (x1, yb + .02, arm_top), wood, bevel=.014)
    # the front post, turned, and the scroll the hand rests on
    post = [(0, 0), (.044, 0), (.047, .015), (.040, .035), (.030, .05), (.036, .075), (.045, .12), (.047, .20), (.040, .30), (.030, .36), (.026, .385), (.038, .40), (.040, .415), (.032, .43), (0, .43)]
    sc = (arm_top - .036) / .43; turned('post%d' % sx, [(r, z * sc) for r, z in post], (xm, yf + .012, 0), mat=wood, lores=[(r, z * sc) for r, z in post[1:] if z in (0, .035, .05, .12, .20, .36, .385, .40, .43)])
    turned('scroll%d' % sx, [(0, -.058), (.036, -.058), (.042, -.050), (.042, .050), (.036, .058), (0, .058)], (xm, yf - .022, arm_top - .030), Matrix.Rotation(math.radians(90), 4, 'Y'), wood)
    for s2 in (-1, 1): turned('boss%d%d' % (sx, s2), [(0, .012), (.014, .010), (.022, .004), (.024, 0), (.018, -.003), (0, -.003)], (xm + s2 * .058, yf - .022, arm_top - .030), Matrix.Rotation(math.radians(90 * s2), 4, 'Y'), gold, seg=12)
    turned('foot%d' % sx, [(0, 0), (.03, 0), (.045, .012), (.047, .028), (.036, .042), (0, .042)], (xm, yf + .012, 0), mat=gold)
    # back post with its finial
    blk('back_post%d' % sx, (sx * .405 - .042, yb + .015, 0), (sx * .405 + .042, yb + .105, top + .01), wood, bevel=.008); blk('back_cap%d' % sx, (sx * .405 - .055, yb + .003, top + .01), (sx * .405 + .055, yb + .117, top + .036), gold, bevel=.008, warp=0.0)
    turned('finial%d' % sx, [(0, 0), (.032, 0), (.036, .012), (.022, .026), (.017, .036), (.030, .055), (.044, .085), (.043, .110), (.030, .138), (.013, .155), (.015, .165), (.008, .178), (0, .181)], (sx * .405, yb + .06, top + .036), mat=gold)
    for i in range(7):      # nails along the back pad
        z = seat + .13 + i * (top - .20 - seat - .13) / 6
        turned('nail%d_%d' % (sx, i), [(0, .007), (.006, .006), (.010, .002), (.011, 0), (0, -.001)], (sx * .349, yb + .012, z), Matrix.Rotation(math.radians(90), 4, 'X'), gold, seg=8)
blk('back', (-.37, yb + .03, 0), (.37, yb + .09, top - .03), wood); blk('toprail', (-.37, yb + .012, top - .085), (.37, yb + .108, top - .045), gold, bevel=.010, warp=0.0)
bw, bz0, bz1 = .335, seat + .06, top - .11; rows = [(u, v) for j, v in enumerate(np.linspace(-.78, .78, 7)) for u in (np.linspace(-.66, .66, 3) if j % 2 == 0 else (-.33, .33))]
a, b = cushion('backpad', (-bw, -(bz1 - bz0) / 2, -.018), (bw, (bz1 - bz0) / 2, .018), red, .012, tuft=rows, nl=(24, 36)); M = Matrix.Translation((0, yb + .016, (bz0 + bz1) / 2)) @ Matrix.Rotation(math.radians(90), 4, 'X')
for o in (a, b): o.data.transform(M); o.data.update()
add(a, b, red)
for u, v in rows: turned('button', [(0, .006), (.007, .005), (.011, .001), (0, -.001)], (u * bw, yb - .002, (bz0 + bz1) / 2 + v * (bz1 - bz0) / 2), Matrix.Rotation(math.radians(90), 4, 'X'), gold, seg=8)


def crest(nm, nu, nv, c):
    """the arched head of the back: a gold-edged board with a sun in the middle"""
    def fn(U, V):
        x = (U * 2 - 1) * .345; arch = .165 * np.cos(np.clip(np.abs(x) / .345, 0, 1) * math.pi / 2) ** .8 + .012; z = top - .045 + V * arch
        return np.stack([x, np.full_like(x, yb + .04), z], 1)
    o = L.grid_surface(nm, fn, nu, nv, c, closed_u=False); L.mod(o, 'SOLIDIFY', thickness=.045, offset=-1.0 if L.vnormals(o)[:, 1].mean() < 0 else 1.0); L.apply_mods(o); L.fix_normals(o); return o


add(crest('crest_hi', 90, 12, hc), crest('crest', 17, 3, lc), wood)
arc = [(float(x), yb + .034, float(top - .045 + .165 * math.cos(abs(x) / .345 * math.pi / 2) ** .8 + .014)) for x in np.linspace(-.345, .345, 33)]
add(L.tube('crestrim_hi', arc, .015, 16, hc), L.tube('crestrim', arc[::2], .015, 6, lc), gold)
sun_z = top + .032
for hi_ in (True, False):
    d = L.lathe('sun' + ('_hi' if hi_ else ''), [(0, .020), (.022, .019), (.034, .013), (.040, .007), (.066, .004), (.072, 0), (0, -.004)], seg=192 if hi_ else 24, c=hc if hi_ else lc); q = L.co(d); th = np.arctan2(q[:, 1], q[:, 0]); r = np.hypot(q[:, 0], q[:, 1]); f = 1 - .30 * (np.abs(np.sin(th * 6)) ** .7) * smoothstep(.040, .070, r)
    q[:, 0] *= f; q[:, 1] *= f; L.set_co(d, q); d.data.transform(Matrix.Translation((0, yb + .034, sun_z)) @ Matrix.Rotation(math.radians(90), 4, 'X')); d.data.update(); add(d if hi_ else None, None if hi_ else d, gold)
ft = Q[Q[:, 2] < stool + .10]; sxw = float(np.abs(ft[:, 0]).max()) + .035; sy0, sy1 = float(ft[:, 1].min()) - .045, float(ft[:, 1].max()) + .035      # both feet stand on it
sy1 = min(sy1, yf - .02); blk('stool', (-sxw, sy0, .025), (sxw, sy1, stool - .050), wood); blk('stooltrim', (-sxw - .006, sy0 - .006, stool - .070), (sxw + .006, sy1 + .006, stool - .050), gold, bevel=.005, warp=0.0)
a, b = cushion('stoolpad', (-sxw + .008, sy0 + .008, stool - .052), (sxw - .008, sy1 - .008, stool - .010), green, .012); add(a, b, green)
for sx in (-1, 1):
    for y in (sy0 + .025, sy1 - .025): turned('stoolfoot', [(0, 0), (.02, 0), (.028, .01), (.026, .022), (0, .026)], (sx * (sxw - .025), y, 0), mat=gold, seg=10)

# ---------------------------------------------------------------------------------------------------- the crown
hz = Q[Q[:, 2] > J['head'][2] + .07]; hair_i = [i for i, m in enumerate(kings[0].data.materials) if m and m.name.endswith('_Hair')]
skin_i = [i for i, m in enumerate(kings[0].data.materials) if m and m.name.endswith('_Skin')]
sv = np.array(sorted({v for p in kings[0].data.polygons if p.material_index in skin_i for v in p.vertices})); S = Q[sv]; S = S[S[:, 2] > J['head'][2]]; crown_top = float(S[:, 2].max()); zc = crown_top - .072
ringp = S[np.abs(S[:, 2] - zc) < .010]; cx, cy = 0.0, float((ringp[:, 1].max() + ringp[:, 1].min()) / 2); rx = float(np.abs(ringp[:, 0]).max()) + .013; ry = float(np.ptp(ringp[:, 1]) / 2) + .013
Mc = Matrix.Translation((cx, cy, zc)) @ Matrix.Rotation(math.radians(4), 4, 'X'); NP_ = 10


def crown(nu, nv, nm, c):
    def fn(U, V):
        a = U * 2 * math.pi; w = V * 2; out = V < .5; t = np.where(out, w, 2 - w)                      # up the outside, over the edge, down the inside
        ph = (U * NP_) % 1.0; tri = 1 - np.abs(ph * 2 - 1); leaf = np.clip(tri, 0, 1) ** .72; h = .034 + .118 * leaf; z = -.014 + t * (h + .014); zz = np.clip(z, 0, None)
        r = 1 + 1.7 * zz ** 1.25 / .1 ** .25 * .55; bulge = .0035 * np.exp(-((ph - .5) / .10) ** 2) * smoothstep(.03, .06, zz)
        off = np.where(out, .0022, -.0012) + bulge * np.where(out, 1, .4); return np.stack([(rx * r + off) * np.cos(a), (ry * r + off) * np.sin(a), z], 1)
    o = L.grid_surface(nm, fn, nu, nv, c, closed_u=True); L.fix_normals(o); return o


ch, cl = crown(720, 60, 'crown_hi', hc), crown(80, 9, 'crown', lc); jewel = NT('ruby'); jewel.set(base=(.42, .006, .012), rough=.08, coat=1.0); pearl = NT('pearl'); pearl.set(base=(.78, .74, .66), rough=.22, coat=.6)
parts = [(ch, cl, gold)]
for z, rr in ((-.012, .0042), (.026, .0036)):
    for hi_ in (True, False):
        n = 360 if hi_ else 40; pts = [((rx + .003 + (.0009 * math.cos(i * math.pi) if hi_ else 0)) * (1 + .9 * max(z, 0)) * math.cos(i / n * 2 * math.pi), (ry + .003) * (1 + .9 * max(z, 0)) * math.sin(i / n * 2 * math.pi), z) for i in range(n + 1)]
        parts.append((L.tube('crownbead_hi', pts, rr, 10, hc), None, gold) if hi_ else (None, L.tube('crownbead', pts, rr, 5, lc), None))
for i in range(NP_):
    for k_, (m_, sz) in enumerate(((jewel.mat, .0085), (pearl.mat, .0042))):
        a = 2 * math.pi * (i + .5 + .5 * k_) / NP_; p = Vector(((rx + .0045) * 1.01 * math.cos(a), (ry + .0045) * 1.01 * math.sin(a), .007)); R_ = Matrix.Translation(p) @ Matrix.Rotation(a, 4, 'Z')
        for hi_ in (True, False):
            o = L.icosphere('gem', sz, 4 if hi_ else 1, hc if hi_ else lc, scale=(.55, .82, 1.12)); o.data.transform(R_); o.data.update(); parts.append((o, None, m_) if hi_ else (None, o, None))
        if k_ == 0:      # its claw setting
            o = L.lathe('claw_hi', [(sz * 1.02, -.001), (sz * 1.22, .001), (sz * 1.15, .0035), (sz * .92, .0042), (sz * .85, .001)], seg=32, c=hc, cap0=False, cap1=False); o.data.transform(R_ @ Matrix.Rotation(math.radians(90), 4, 'Y') @ Matrix.Diagonal((1.12, .82, 1, 1))); parts.append((o, None, gold))
    a = 2 * math.pi * (i + .5) / NP_; zt = .152; rt = 1 + 1.7 * zt ** 1.25 / .1 ** .25 * .55      # the ball at the tip of a point
    for hi_ in (True, False):
        o = L.icosphere('tip', .0062, 3 if hi_ else 1, hc if hi_ else lc); o.data.transform(Matrix.Translation(((rx * rt + .001) * math.cos(a), (ry * rt + .001) * math.sin(a), zt + .003))); parts.append((o, None, gold) if hi_ else (None, o, None))
for h_, l_, m_ in parts:
    for o in (h_, l_):
        if o is not None: o.data.transform(Mc); o.data.update()
    add(h_, l_, m_)
Mi = Mc.inverted()
for k in kings:      # the hair the crown covers lies inside it
    q = L.co(k); hv = np.array(sorted({v for p in k.data.polygons if p.material_index in hair_i for v in p.vertices})); w = q[hv]; loc = (np.c_[w, np.ones(len(w))] @ np.array(Mi).T)[:, :3]; m = loc[:, 2] > -.020; r = np.hypot(loc[:, 0] / rx, loc[:, 1] / ry)
    f = np.where(m & (r > .945), .945 / np.maximum(r, 1e-6), 1.0); blend = smoothstep(-.020, -.006, loc[:, 2]); f = 1 + (f - 1) * blend; loc[:, 0] *= f; loc[:, 1] *= f; loc[:, 2] = np.where(m, np.minimum(loc[:, 2], .055), loc[:, 2]); w = (np.c_[loc, np.ones(len(loc))] @ np.array(Mc).T)[:, :3]; q[hv] = w; L.set_co(k, q)

# ---------------------------------------------------------------------------------------------------- the cloak
NU, NV = 97, 121; ny = float(J['neck_01'][1]); CR = .106      # the collar lies on the shoulders under the beard
bvh = BVHTree.FromPolygons([tuple(p) for p in Q], [tuple(p.vertices) for p in kings[0].data.polygons if p.material_index not in hair_i])


def ring_z(a):
    """height of the shoulders under the collar, at the angle a from the front"""
    z = []
    for t in np.atleast_1d(a):
        h = bvh.ray_cast(Vector((CR * math.sin(t), ny - .006 - CR * math.cos(t), float(J['neck_01'][2]) + .035)), Vector((0, 0, -1)), .16)[0]; z.append(h.z if h is not None else float(J['neck_01'][2]) - .05)
    return np.array(z)


ta = np.linspace(0, math.pi, 25); tz = (ring_z(ta) + ring_z(-ta)) / 2; tz = np.array([np.mean(tz[max(0, i - 2):i + 3]) for i in range(25)]) + .014; collar_z = float(tz[0]); log('collar', tz.round(3).tolist())


def bez(p, t): a = 1 - t; return a[:, None] ** 3 * p[0] + 3 * (a ** 2 * t)[:, None] * p[1] + 3 * (a * t ** 2)[:, None] * p[2] + t[:, None] ** 3 * p[3]


def rest(sx, tree):
    """the cloth before it settles: already lying on him. Every column runs from the collar outward in its own direction, stretched like a string over whatever is
    highest there (shoulder, arm, arm rest), and drops from the arm rest to the floor. Until 28 Dec 2026 it began far out in the air, swung in and slid off the
    shoulders into his lap. u: 0 = the front edge, 1 = against the back of the throne"""
    u = np.linspace(0, 1, NU); a = np.radians(8 + u * 150); C0 = np.stack([CR * np.sin(a), ny - CR * np.cos(a) - .006, np.interp(a, ta, tz)], 1); hem = np.radians(47 + u * 59); P = np.zeros((NV, NU, 3)); XS, YF = .575, yf - .13; t = np.linspace(0, 1, 90)
    for k in range(NU):
        d = np.array([math.sin(hem[k]), -math.cos(hem[k])]); r = XS / d[0]
        if d[1] < 0: r = min(r, (YF - ny) / d[1])
        E = np.array([0, ny]) + d * r; E[1] = min(E[1], yb - .012); xy = C0[k, :2] + (E - C0[k, :2]) * t[:, None]; s_ = np.linalg.norm(xy - xy[0], axis=1); z = np.full(90, .03); z[0] = C0[k, 2]
        for m in range(4, 89):
            h = tree.ray_cast(Vector((xy[m, 0] * sx, xy[m, 1], C0[k, 2] + .03)), Vector((0, 0, -1)), 2.0)[0]
            if h is not None: z[m] = max(.03, h.z + .014)
        H = [0]
        for m in range(1, 90):      # the string: upper hull
            while len(H) > 1 and (z[H[-1]] - z[H[-2]]) * (s_[m] - s_[H[-2]]) <= (z[m] - z[H[-2]]) * (s_[H[-1]] - s_[H[-2]]): H.pop()
            H.append(m)
        fs = np.linspace(0, s_[-1], 600); fz = np.interp(fs, s_[H], z[H]); L_ = np.r_[0, np.cumsum(np.hypot(np.diff(fs), np.diff(fz)))]; q = np.interp(np.linspace(0, L_[-1], NV), L_, fs)
        P[:, k, :2] = xy[0] + (xy[-1] - xy[0]) * (q / s_[-1])[:, None]; P[:, k, 2] = np.interp(q, fs, fz)
    lift = lambda Q_: [float(h[0].z) if (h := tree.ray_cast(Vector((p[0] * sx, p[1], p[2] + (.10 if math.hypot(p[0], p[1] - ny) > .24 else .025))), Vector((0, 0, -1)), .16))[0] is not None else -1.0 for p in Q_.reshape(-1, 3)]
    for _ in range(14): P[2:, 1:-1] = P[2:, 1:-1] * .5 + .25 * (P[2:, :-2] + P[2:, 2:])
    for _ in range(9): P[2:-1] = P[2:-1] * .5 + .25 * (P[1:-2] + P[3:])      # cloth turns over the arm rest in a curve, not a crease
    v = np.linspace(0, 1, NV)[:, None]; g = smoothstep(.10, .55, v); w = smoothstep(-.03, .34, arm_top - P[..., 2]); ph = u * 38 + 2.4 * np.sin(u * 8 + sx) + .5 * np.sin(v * 5 + u * 3); fo = np.sin(ph) + .35 * np.sin(ph * 2.1 + 1.0 + sx)
    n = np.stack([np.sin(hem), -np.cos(hem)], 1); P[..., :2] += ((w * .030 + (1 - w) * g * .004) * fo)[..., None] * n; P[..., 2] += (1 - w) * g * .011 * (1 + fo) + .012 * (1 - w) * smoothstep(.04, .2, v)      # folds: soft over arm and shoulder, deep where it hangs
    sag = np.exp(-((v - .30) / .13) ** 2) * (1 - w) * .030 * np.sin(np.pi * np.clip(u * 1.15, 0, 1)); P[..., 2] -= sag
    z_ = np.array(lift(P)).reshape(NV, NU); P[2:, :, 2] = np.maximum(P[2:, :, 2], z_[2:] + .013)
    for _ in range(3): P[2:-1, 1:-1] = P[2:-1, 1:-1] * .5 + .125 * (P[1:-2, 1:-1] + P[3:, 1:-1] + P[2:-1, :-2] + P[2:-1, 2:])
    clear_ = lambda: np.maximum(P[..., 0], .500 * smoothstep(arm_top + .045, arm_top - .004, P[..., 2])); P[..., 0] = clear_()      # clear of the gold bosses on the arm rests
    for _ in range(2): P[2:-1, 1:-1] = P[2:-1, 1:-1] * .5 + .125 * (P[1:-2, 1:-1] + P[3:, 1:-1] + P[2:-1, :-2] + P[2:-1, 2:])
    z_ = np.array(lift(P)).reshape(NV, NU); P[2:, :, 2] = np.maximum(P[2:, :, 2], z_[2:] + .013); P[..., 0] = clear_(); nk = np.hypot(P[..., 0], P[..., 1] - ny); P[..., 2] = np.where(nk < .20, np.minimum(P[..., 2], C0[None, :, 2] + .004), P[..., 2]); P[..., 1] = np.minimum(P[..., 1], yb - .008); P[..., 2] = np.maximum(P[..., 2], .012); P[-1, :, 2] = .012; P[..., 0] *= sx
    return P.reshape(-1, 3)


def sheet(nm, P, nu, nv, c):
    idx = np.arange(nu * nv).reshape(nv, nu); F = np.stack([idx[:-1, :-1], idx[:-1, 1:], idx[1:, 1:], idx[1:, :-1]], -1).reshape(-1, 4)
    o = L.new_obj(nm, [tuple(p) for p in P], [tuple(int(i) for i in f) for f in F], c); uv = o.data.uv_layers.new(name='UVMap'); vi = np.array([l.vertex_index for l in o.data.loops]); uv.data.foreach_set('uv', np.stack([(vi % nu) / (nu - 1), 1 - (vi // nu) / (nv - 1)], 1).astype(np.float32).ravel()); return o


sc = bpy.context.scene; body = L.dup(kings[1], 'collide_body', lc); body.data.materials.clear(); body.vertex_groups.clear() if body.vertex_groups else None
thr = L.join([L.dup(o, o.name + '_c', lc) for o in los if not o.name.startswith(('crown', 'gem', 'tip', 'button', 'nail', 'sun', 'crest', 'finial'))], 'collide_throne'); floor = L.box('collide_floor', (-2, hy - 2, -.2), (2, hy + 1.5, 0), lc)
for o, th in ((body, .010), (thr, .008), (floor, .010)):
    m = o.modifiers.new('Collision', 'COLLISION'); o.collision.thickness_outer = th; o.collision.thickness_inner = .05 if o is not body else .02; o.collision.cloth_friction = 12 if o is not floor else 40; o.collision.damping = .4
bm_ = bmesh.new()
for o in [body] + [o for o in los if not o.name.startswith(('crown', 'gem', 'tip', 'button', 'nail', 'sun', 'crest', 'finial', 'back', 'toprail', 'cushion'))]:
    me_ = o.data.copy(); me_.transform(o.matrix_world); bm_.from_mesh(me_); bpy.data.meshes.remove(me_)
tree = BVHTree.FromBMesh(bm_); bm_.free(); cloths = []; rests = {sx: rest(sx, tree) for sx in (-1, 1)}
sims = [rests[-1].copy(), rests[1].copy()]; log('cloak', 'low', [q.min(0).round(3).tolist() for q in sims], 'high', [q.max(0).round(3).tolist() for q in sims])
if MODE == 'drape':      # the cloth alone, quick: as it began and as it lies
    for o in lods + his + kings[1:] + cloths + [body, thr, floor]: o.hide_render = True
    arm.hide_render = True; mv = bpy.data.materials.new('dv'); mv.use_nodes = True; mv.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (.12, .03, .25, 1); R = L.review_setup(ground='forrest_ground_01', ground_scale=.5, exposure=-4.6)
    for tag, src in (('fall', sims),):
        sh = [sheet('dv', p, NU, NV, lc) for p in src]
        for o in sh: o.data.materials.append(mv); o.data.polygons.foreach_set('use_smooth', [True] * len(o.data.polygons))
        for nm, az, el in (('a', 8, 10), ('b', 48, 16)): L.shot(R, REV + '/drape_%s_%s.png' % (tag, nm), [kings[0]] + los + sh, az=az, el=el, fill=1.25, lens=60, res=(700, 700), spp=12)
        for o in sh: bpy.data.objects.remove(o, do_unlink=True)
    raise SystemExit
for o in cloths + [body, thr, floor]: bpy.data.objects.remove(o, do_unlink=True)

velvet = NT('cloak'); at = velvet.node('ShaderNodeAttribute'); at.attribute_name = 'edge_m'; e_ = at.outputs['Fac']; n = velvet.noise(5, 5, .6); n2 = velvet.noise(90, 3, .6); col = (.070, .010, .165); base = velvet.mix(n, tuple(v * .75 for v in col), tuple(v * 1.25 for v in col))


def strip(a, b): return velvet.math('MULTIPLY', velvet.maprange(e_, a, a + .0015, 0.0, 1.0), velvet.maprange(e_, b - .0015, b, 1.0, 0.0))


tw = velvet.math('SINE', velvet.math('ADD', velvet.math('MULTIPLY', velvet.sep(velvet.uv)[0], 900.0), velvet.math('MULTIPLY', velvet.sep(velvet.uv)[1], 1300.0))); blue, redb, cord = strip(-.01, .030), strip(.046, .064), velvet.math('ADD', strip(.0305, .0345), strip(.0665, .0695))
base = velvet.mix(blue, base, velvet.mix(velvet.maprange(tw, -1, 1, 0, 1), (.16, .27, .52), (.30, .44, .70))); base = velvet.mix(redb, base, velvet.mix(velvet.maprange(tw, -1, 1, 0, 1), (.22, .008, .012), (.40, .020, .026))); base = velvet.mix(cord, base, (.70, .44, .12))
ao = velvet.ao(.05, 10); base = velvet.mix(velvet.math('MULTIPLY', velvet.ramp(ao, [(.35, 1.0), (.85, 0.0)]), .55), base, tuple(v * .25 for v in col)); band = velvet.math('ADD', blue, redb, clamp=True)
velvet.set(base=base, rough=velvet.mixf(band, velvet.mixf(n2, .66, .84), .50), metal=velvet.math('MULTIPLY', cord, .9), sheen=.35, normal=velvet.bump(velvet.math('ADD', velvet.math('ADD', velvet.math('MULTIPLY', n2, .5), velvet.math('MULTIPLY', velvet.math('MULTIPLY', tw, band), .5)), velvet.math('ADD', velvet.math('MULTIPLY', band, 1.0), velvet.math('MULTIPLY', cord, 2.2))), .35, .0012))
clo = []; chi = []; STEP = 3
for q, sx in zip(sims, (-1, 1)):
    G = q.reshape(NV, NU, 3)
    for _ in range(5):      # the solver's cell-size ripples
        G[1:-1, 1:-1] = G[1:-1, 1:-1] * .5 + .125 * (G[:-2, 1:-1] + G[2:, 1:-1] + G[1:-1, :-2] + G[1:-1, 2:])
    du = np.r_[np.zeros((1, NV)), np.cumsum(np.linalg.norm(np.diff(G, axis=1), axis=2).T, 0)].T; dv = np.cumsum(np.r_[np.zeros((1, NU)), np.linalg.norm(np.diff(G, axis=0), axis=2)], 0); edge = np.minimum(du, dv[-1] - dv)
    h = sheet('cloak%d_hi' % sx, G.reshape(-1, 3), NU, NV, hc); at_ = h.data.attributes.new('edge_m', 'FLOAT', 'POINT'); at_.data.foreach_set('value', edge.astype(np.float32).ravel()); L.subsurf(h, 2); L.displace_np(h, lambda P_: .0016 * (fbm(P_, 5, 34, 3) - .5)); h.data.materials.append(velvet.mat)
    l = sheet('cloak%d' % sx, G[::STEP, ::STEP].reshape(-1, 3), (NU - 1) // STEP + 1, (NV - 1) // STEP + 1, lc)
    for o in (h, l):      # the outside looks away from the king
        q_ = L.co(o); w_ = q_ - np.array([0, hy - .05, 0]); w_[:, 2] = .3
        if float((L.vnormals(o) * w_).sum()) < 0: o.data.flip_normals(); o.data.update()
    L.mod(h, 'SOLIDIFY', thickness=.006, offset=-1.0); L.apply_mods(h); Pp.rim(l, .009); l.data.uv_layers[0].name = 'UVMap'; chi.append(h); clo.append(l)
# the collar the cloak hangs from, and the clasp at the throat
for hi_ in (True, False):
    n = 96 if hi_ else 26; pts = [(CR * math.sin(a), ny - .006 - CR * math.cos(a), float(np.interp(min(a, 2 * math.pi - a), ta, tz)) + .004) for a in np.linspace(math.radians(6), math.radians(354), n)]; o = L.tube('collar' + ('_hi' if hi_ else ''), pts, .0155, 20 if hi_ else 7, hc if hi_ else lc)
    if hi_: at_ = o.data.attributes.new('edge_m', 'FLOAT', 'POINT'); at_.data.foreach_set('value', np.full(len(o.data.vertices), .5, np.float32)); L.displace_np(o, lambda P_: .002 * (fbm(P_, 8, 60, 3) - .5)); o.data.materials.append(velvet.mat); chi.append(o); o.data.uv_layers.new(name='UVMap') if not o.data.uv_layers else None
    else: L.smart_uv(o, angle=66, margin=.004); o.data.uv_layers[0].name = 'UVMap'; clo.append(o)
turned('clasp', [(0, .010), (.010, .009), (.018, .006), (.022, .002), (.023, 0), (0, -.004)], (0, ny - .006 - CR - .016, collar_z), Matrix.Rotation(math.radians(80), 4, 'X'), gold, seg=16); turned('claspgem', [(0, .016), (.006, .015), (.0095, .011), (.0105, .008), (0, .006)], (0, ny - .006 - CR - .016, collar_z), Matrix.Rotation(math.radians(80), 4, 'X'), jewel.mat, seg=10)

# ---------------------------------------------------------------------------------------------------- bake, join, pictures
for o in his + chi:
    if not o.data.uv_layers: o.data.uv_layers.new(name='UVMap')
    o.data.uv_layers[0].name = 'UVMap'
for o in los:
    if not o.data.uv_layers: L.smart_uv(o, angle=66, margin=.004)
    o.data.uv_layers[0].name = 'UVMap'; o.data.polygons.foreach_set('use_smooth', [True] * len(o.data.polygons))
if MODE == 'look':      # shape only: the sources in their own materials, no bake
    for o in lods + los + clo + kings[1:]: o.hide_render = True
    arm.hide_render = True; R = L.review_setup(ground='forrest_ground_01', ground_scale=.5, exposure=-4.6); all_ = [kings[0]] + his + chi
    for nm, az, el in (('a', 8, 10), ('b', 48, 16)): L.shot(R, REV + '/look_%s.png' % nm, all_, az=az, el=el, fill=1.25, lens=60, res=(900, 900), spp=24)
    raise SystemExit
game = {}
for nm, lo_, hi_, px in (('Throne', los, his, 2048), ('Cloak', clo, chi, 2048)):
    g = L.join(lo_, nm.lower() + '_game'); L.clean_mesh(g, dist=1e-6); L.pack_uv(g, margin=.004); px = px if MODE == 'final' else 1024
    files, st = L.bake_set(g, hi_, px, TEX if MODE == 'final' else REV, 'King_PR_' + nm, extrude=.010 if nm == 'Throne' else .022, maxdist=.028 if nm == 'Throne' else .050); L.assign(g, L.game_material('MI_King_PR_' + nm, files)); g.data.polygons.foreach_set('use_smooth', [True] * len(g.data.polygons)); L.activate(g); bpy.ops.object.shade_auto_smooth(angle=math.radians(50)) if nm == 'Throne' else None; L.apply_mods(g); game[nm] = g; log(nm, 'triangles', L.tri_count(g), st)
for o in his + chi: o.hide_render = True
for o in lods: o.hide_render = True
for i, k in enumerate(kings): k.hide_render = i != 0
arm.hide_render = True; R = L.review_setup(ground='forrest_ground_01', ground_scale=.5, exposure=-5.0); all_ = [kings[0], game['Throne'], game['Cloak']]; F = MODE == 'final'
L.shot(R, REV + '/king_front.png', all_, az=8, el=10, fill=1.25, lens=60, res=(1100, 1100), spp=48); L.shot(R, REV + '/king_side.png', all_, az=48, el=16, fill=1.25, lens=60, res=(1100, 1100), spp=48)
L.shot(R, REV + '/king_head.png', center=(0, cy - .02, zc - .02), radius=.24, az=-24, el=4, fill=.9, lens=85, res=(1100, 1100), spp=48); L.shot(R, REV + '/king_lap.png', center=(0, hy - .25, seat + .10), radius=.42, az=14, el=22, fill=.95, lens=70, res=(1100, 1100), spp=48)
if not F: save_blend(filepath=DIR + '/Work/king_seated_review.blend'); raise SystemExit
out = []
for i, (k, r) in enumerate(zip(kings, (1.0, .5, .25, .12))):
    parts_ = [k]
    for g in (game['Cloak'], game['Throne']):
        c = L.dup(g, g.name + '_%d' % i, lc)
        if r < 1: L.mod(c, 'DECIMATE', ratio=r); L.apply_mods(c)
        parts_.append(c)
    old = lods[i]; nm = old.name; bpy.data.objects.remove(old, do_unlink=True); o = L.join(parts_, nm); o.name = nm; o.data.name = nm; o['seated'] = 1; out.append(o)
P_ = L.co(out[0]); c = (P_.min(0) + P_.max(0)) / 2; c[2] = 0
for o in list(D):
    if o is not arm and o not in out: bpy.data.objects.remove(o, do_unlink=True)
for pb in arm.pose.bones: pb.matrix_basis.identity()
arm.data.pose_position = 'REST'
for i, o in enumerate(out):
    L.set_co(o, L.co(o) - c); o.vertex_groups.clear(); o.vertex_groups.new(name='root').add(list(range(len(o.data.vertices))), 1.0, 'REPLACE'); o.modifiers.clear(); o.modifiers.new('Armature', 'ARMATURE').object = arm; o.hide_render = i != 0; o.parent = None
    for m in o.data.materials:
        if m: m.name = m.name.split('.')[0]
    log('LOD', i, L.tri_count(o), [m.name for m in o.data.materials])
save_blend(filepath=DIR + '/SK_King_Photoreal.blend'); log('KING SEATED')
