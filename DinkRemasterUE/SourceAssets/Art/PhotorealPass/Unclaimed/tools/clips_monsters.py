"""Animation clips for the rigged monsters that had none: slayer, dragon, stone giant, knight (the bonca has clips_bonca.py).

Each source (Unclaimed/<family>/<Name>/SK_<Name>_PR.blend) has a rig and no action. This adds <Name>_Idle, _Walk, _Attack,
_Hit and _Death (30 fps, in place: the root never moves; export_monster_ue.py writes them to Export/ for Unreal) and
SM_<Name>_Corpse_PR.fbx, the LOD0 mesh frozen in the last frame of the death clip (what lies on the ground afterwards).

Poses are built in armature space, parent first, as turns about the body's own axes through each bone's head, so nothing
depends on bone rolls. All rigs face -Y, left is +X. Conventions of the helpers:
  sw(bone, deg)    swing: + carries the far end of a hanging limb FORWARD, raises a bone that points forward
  yaw(bone, deg)   + turns to the animal's left
  roll(bone, deg)  + drops the left side

What each is meant to do, from the 1997 frames:
  slayer       641-649 prowls on four limbs, the long fore blades reaching ahead, tail whipping; 632-638 rears and slashes
               both blades down; dead (645) it lies on its side
  dragon       202-208 stands upright and treads, wings beating, tail curling (it has no attack sequence: it spits fire
               while walking, so Attack is authored but not bound); dead (212/216) it lies torn open (corpse kit asset)
  stone giant  821-829 knuckle-walks on its long arms; 812-818 swings both fists overhead and slams them down; dead
               (825) it lies as a heap of its own stones
  knight       271-299 marches with the halberd; 712-718 chops overhead; dead (275) he lies on his back (corpse kit asset)

usage: tools/bl.sh clips_monsters.py <slayer|dragon|giant|knight> build [review] [export]
"""
import bpy, sys, os, math
from mathutils import Matrix, Quaternion, Vector
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__))); sys.dont_write_bytecode = True
import landing

A = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
WHO = A[0] if A else 'slayer'
HERE = os.path.dirname(os.path.abspath(__file__)); UNC = os.path.dirname(HERE)
SRC = {'slayer': ('slayer', 'Slayer'), 'dragon': ('dragon', 'Dragon'), 'giant': ('stone_giant', 'Stone_Giant'), 'knight': ('npc_knight_blue', 'Knight'),
       'goblin_hammer': ('goblin_hammer', 'Goblin_Hammer'), 'goblin_horned': ('goblin_horned', 'Goblin_Horned'), 'goblin_soldier': ('goblin_soldier', 'Goblin_Soldier')}[WHO]
DIR = os.path.join(UNC, *SRC); NAME = SRC[1]; BLEND = os.path.join(DIR, 'SK_%s_PR.blend' % NAME)
FPS = 30; TAU = math.tau
ARM = None
META = {}


def _turn(bone, axis, deg):
    if abs(deg) < 1e-6 or bone not in ARM.pose.bones: return
    pb = ARM.pose.bones[bone]; h = pb.matrix.to_translation()
    pb.matrix = Matrix.Translation(h) @ Matrix.Rotation(math.radians(deg), 4, axis) @ Matrix.Translation(-h) @ pb.matrix
    bpy.context.view_layer.update()


def sw(bone, deg): _turn(bone, 'X', -deg)
def yaw(bone, deg): _turn(bone, 'Z', deg)
def roll(bone, deg): _turn(bone, 'Y', deg)
def move(bone, d):
    pb = ARM.pose.bones[bone]; pb.matrix = Matrix.Translation(Vector(d)) @ pb.matrix; bpy.context.view_layer.update()
def ease(t): t = min(1.0, max(0.0, t)); return t * t * (3 - 2 * t)
def bump(t, a, b): return 0.0 if t <= a or t >= b else math.sin(math.pi * (t - a) / (b - a)) ** 2
def head_z(bone): return ARM.pose.bones[bone].matrix.to_translation().z
def chain(prefix, n, fn, first=1):
    for i in range(n): fn('%s_%02d' % (prefix, i + first), i)


def hind(side, swing, lift, digit=True):
    """A digitigrade hind leg (thigh forward-down, calf back-down, foot down): swing + = foot forward, lift 0..1 folds it off the ground."""
    s = '_' + side
    sw('thigh' + s, swing + 14 * lift); sw('calf' + s, -30 * lift - .3 * swing); sw('foot' + s, 22 * lift - .5 * swing)
    if digit: sw('ball' + s, -(swing + 6 * lift) * .25)


def tail(n, sway, lift, lag, ph, k0=.4, k1=.16):
    for i in range(n):
        yaw('tail_%02d' % (i + 1), sway * (k0 + k1 * i) * math.sin(ph - lag * i)); sw('tail_%02d' % (i + 1), lift * (.5 + .12 * i) * math.sin(2 * ph - lag * i * 1.3))


# ------------------------------------------------------------------------------------------------ slayer
def sl_fore(side, swing, lift):
    s = '_' + side
    sw('upperarm' + s, swing + 10 * lift); sw('lowerarm' + s, 16 * lift - .25 * swing); sw('hand' + s, 10 * lift - .3 * swing)


def sl_idle(t):
    ph = TAU * t; br = math.sin(2 * ph)
    move('pelvis', (0, 0, -.01 + .01 * math.sin(ph))); sw('spine_01', 1.5 * br); sw('spine_02', -1.0 * br)
    yaw('neck_01', 6 * math.sin(ph)); yaw('head', 8 * math.sin(ph - .7)); sw('head', 3 * math.sin(2 * ph + 1))
    sl_fore('l', 2 * math.sin(ph), 0); sl_fore('r', -2 * math.sin(ph), 0)
    tail(7, 9, 2.5, .5, ph)


def sl_walk(t, k=1.0):
    ph = TAU * t
    move('pelvis', (0, 0, -.02 + .02 * math.cos(2 * ph))); yaw('pelvis', 5 * math.sin(ph)); roll('pelvis', 3 * math.sin(ph + .5))
    yaw('spine_01', -4 * math.sin(ph)); yaw('spine_02', -5 * math.sin(ph)); yaw('neck_01', 3 * math.sin(ph)); sw('head', 2 * math.sin(2 * ph))
    for side, o in (('l', 0.0), ('r', math.pi)):
        hind(side, 22 * k * math.sin(ph + o), max(0.0, math.cos(ph + o)) ** 1.4)
        f = ph + o + math.pi                                 # the fore limb moves with the opposite hind leg
        sl_fore(side, 15 * k * math.sin(f), max(0.0, math.cos(f)) ** 1.4)
    tail(7, 12, 3, .55, ph + math.pi)


def sl_attack(t):
    up = bump(t, 0.0, .55); cut = ease((t - .38) / .2) * (1 - ease((t - .78) / .22))
    move('pelvis', (0, .06 * up - .14 * cut, .05 * up - .06 * cut))
    sw('pelvis', 14 * up - 10 * cut); sw('spine_01', 10 * up - 12 * cut); sw('spine_02', 8 * up - 12 * cut); sw('neck_01', -10 * up + 6 * cut); sw('head', -8 * up + 10 * cut)
    for s in ('l', 'r'):
        sw('upperarm_' + s, 55 * up - 40 * cut); sw('lowerarm_' + s, 30 * up - 22 * cut); sw('hand_' + s, 25 * up - 16 * cut)
        hind(s, -8 * up + 6 * cut, 0)
    yaw('upperarm_l', 8 * up); yaw('upperarm_r', -8 * up)
    chain('tail', 7, lambda b, i: (sw(b, (-4 * up + 7 * cut) * (.5 + .15 * i)), yaw(b, 8 * cut * math.sin(TAU * t * 2 - i * .7))))


def sl_hit(t):
    k = bump(t, 0.0, 1.0) * (1.25 - .5 * t)
    move('pelvis', (0, .06 * k, -.03 * k)); sw('pelvis', 5 * k); roll('pelvis', 5 * k); sw('spine_02', 6 * k); yaw('spine_02', 10 * k); yaw('neck_01', 12 * k); sw('head', 12 * k)
    sl_fore('l', -8 * k, .3 * k); sl_fore('r', 6 * k, 0); hind('l', -5 * k, 0); hind('r', 5 * k, .2 * k)
    chain('tail', 7, lambda b, i: yaw(b, -7 * k * (.5 + .2 * i)))


def sl_death(t):
    st = bump(t, 0.0, .35); fall = ease((t - .2) / .45); rest = ease((t - .6) / .4)
    hip = head_z('pelvis')
    move('pelvis', (-.25 * fall, .05 * st, -(hip - .30) * fall + .04 * st)); sw('pelvis', 8 * st); roll('pelvis', 6 * st + 82 * fall)
    sw('spine_01', 6 * st - 6 * rest); sw('spine_02', 6 * st - 8 * rest); yaw('spine_02', -6 * fall); sw('neck_01', 14 * st - 16 * rest); sw('head', 16 * st - 12 * rest); yaw('head', 10 * st)
    sl_fore('l', 30 * fall, .6 * fall); sl_fore('r', -22 * fall + 10 * st, .2 * fall); yaw('upperarm_l', 20 * fall); yaw('upperarm_r', 14 * fall)
    hind('l', 26 * fall, .8 * fall); hind('r', -14 * fall + 10 * st, .4 * fall)
    chain('tail', 7, lambda b, i: (yaw(b, 9 * st * math.sin(TAU * t * 2 - i) * (1 - rest) + 30 * rest), sw(b, 5 * st - (4 + 3.2 * i) * rest * .6)))
    drop = ease((t - .30) / .32); land(ease((t - .22) / .36), LIMBS)
    for q, d in (('l', 0), ('r', .10)):
        k = ease((t - .42 - d) / .32); up = q == 'r'
        for b, z in (('thigh', .20 if up else .09), ('calf', .13 if up else .06), ('foot', .07 if up else .04), ('upperarm', .16 if up else .07), ('lowerarm', .10 if up else .05), ('hand', .05)): settle('%s_%s' % (b, q), z, k)
    for b, z, d in (('neck_01', .15, 0), ('head', .08, .05)): settle(b, z, ease((t - .40 - d) / .26))
    for i in range(7): settle('tail_%02d' % (i + 1), max(.02, .13 - .02 * i), ease((t - .36 - .035 * i) / .28))


# ------------------------------------------------------------------------------------------------ dragon
def dr_wings(beat, fold=0.0):
    """beat -1..1: the wings' stroke (+ = up). The arm leads, the fingers follow and spread on the way down."""
    for s, k in (('l', 1), ('r', -1)):
        roll('wing_01_' + s, -k * (16 * beat - 30 * fold)); roll('wing_02_' + s, -k * (12 * beat - 34 * fold)); yaw('wing_01_' + s, k * 22 * fold)
        for f, w in (('f1', .6), ('f2', 1.0), ('f3', 1.4)): roll('wing_%s_%s' % (f, s), -k * (7 * beat * w - 20 * fold * w))


def dr_neck(pitch, turn=0.0, jaw=0.0):
    for b, k in (('neck_01', .8), ('neck_02', 1.0), ('neck_03', 1.2)): sw(b, pitch * k); yaw(b, turn * k)
    sw('head', -pitch * 1.6); yaw('head', turn * .8); sw('jaw', -jaw)


def dr_idle(t):
    ph = TAU * t; br = math.sin(2 * ph)
    move('pelvis', (0, 0, -.012 + .012 * math.sin(ph))); sw('spine_01', 1.2 * br); sw('spine_02', -1.6 * br)
    dr_wings(.35 * math.sin(ph), fold=.25); dr_neck(2.5 * math.sin(ph + .4), 7 * math.sin(ph), 3 + 3 * br)
    sw('upperarm_l', 4 * br); sw('upperarm_r', -4 * br); tail(7, 10, 3, .5, ph)


def dr_walk(t, k=1.0):
    ph = TAU * t
    move('pelvis', (0, 0, -.03 + .03 * math.cos(2 * ph))); yaw('pelvis', 5 * math.sin(ph)); roll('pelvis', 3.5 * math.sin(ph + .5)); sw('pelvis', -3)
    yaw('spine_01', -3 * math.sin(ph)); yaw('spine_02', -3 * math.sin(ph))
    for side, o in (('l', 0.0), ('r', math.pi)): hind(side, 20 * k * math.sin(ph + o), max(0.0, math.cos(ph + o)) ** 1.4)
    dr_wings(math.sin(2 * ph), fold=0.0); dr_neck(2 * math.sin(2 * ph + .5), 4 * math.sin(ph)); sw('upperarm_l', 8 * math.sin(ph + math.pi)); sw('upperarm_r', 8 * math.sin(ph))
    tail(7, 13, 4, .5, ph + math.pi)


def dr_attack(t):
    back = bump(t, 0.0, .5); out = ease((t - .35) / .15) * (1 - ease((t - .75) / .25))
    move('pelvis', (0, .05 * back - .12 * out, -.03 * out)); sw('pelvis', 5 * back - 8 * out); sw('spine_02', 6 * back - 8 * out)
    dr_neck(14 * back - 16 * out, 0, 34 * out + 6 * back); dr_wings(.9 * back - .8 * out, fold=0.0)
    for s in ('l', 'r'): sw('upperarm_' + s, 20 * out); hind(s, -5 * back + 4 * out, 0)
    chain('tail', 7, lambda b, i: sw(b, (-5 * back + 6 * out) * (.5 + .15 * i)))


def dr_hit(t):
    k = bump(t, 0.0, 1.0) * (1.25 - .5 * t)
    move('pelvis', (0, .07 * k, -.03 * k)); sw('pelvis', 6 * k); roll('pelvis', 4 * k); dr_neck(10 * k, 14 * k, 16 * k); dr_wings(-.8 * k, fold=.3 * k)
    hind('l', -6 * k, 0); hind('r', 5 * k, .2 * k); chain('tail', 7, lambda b, i: yaw(b, -6 * k * (.5 + .2 * i)))


def lowest(skip=()): return landing.lowest(ARM, skip)
def settle(bone, z, k, most=75.0): landing.settle(ARM, bone, z, k, most)


def ground(skip=()):
    """Set the body down: the lowest point of the skin (without the limbs named in skip, which are laid by hand) touches the ground."""
    move('pelvis', (0, 0, -.015 - lowest(skip)))


def land(k, limbs):
    """A fall: at k 0 the figure stands on whatever reaches lowest, at k 1 its trunk lies on the ground and the limbs, which are laid
    afterwards link by link (settle), no longer hold it up."""
    move('pelvis', (0, 0, -.015 - (1 - k) * lowest() - k * lowest(limbs)))


def drop_weapon(hand, k, side, z=.05, spread=32.0):
    """The weapon in a dead hand falls flat: the hand turns until the far end of what it holds lies on the ground, pointing past the head and away from the body."""
    pb = ARM.pose.bones[hand]
    if hand not in drop_weapon.tip:
        ob = min((o for o in bpy.data.objects if o.type == 'MESH' and any(m.type == 'ARMATURE' for m in o.modifiers)), key=lambda o: len(o.data.vertices)); gi = ob.vertex_groups[hand].index; h = pb.bone.head_local
        drop_weapon.tip[hand] = max((v.co.copy() for v in ob.data.vertices if any(g.group == gi and g.weight > .6 for g in v.groups)), key=lambda c: (c - h).length)
    d = (pb.matrix @ pb.bone.matrix_local.inverted()) @ drop_weapon.tip[hand] - pb.head; up = ARM.pose.bones['head'].head - ARM.pose.bones['pelvis'].head
    flat = Matrix.Rotation(math.radians(-side * spread), 3, 'Z') @ Vector((up.x, up.y, 0)).normalized(); e = max(-.5, min(.5, (z - pb.head.z) / d.length)); want = flat * math.sqrt(1 - e * e) + Vector((0, 0, e))
    q = Quaternion().slerp(d.normalized().rotation_difference(want), k); h = pb.head.copy(); pb.matrix = Matrix.Translation(h) @ q.to_matrix().to_4x4() @ Matrix.Translation(-h) @ pb.matrix; bpy.context.view_layer.update()


drop_weapon.tip = {}
def spread(bone, side, away, k):
    """a limb of a body on its back swings flat over the ground until it points `away` degrees from the head, on its own side (+1 left)"""
    pb = ARM.pose.bones[bone]; d = pb.tail - pb.head; up = ARM.pose.bones['head'].head - ARM.pose.bones['pelvis'].head; up = Vector((up.x, up.y, 0)).normalized(); left = Vector((up.y, -up.x, 0))      # on his back, head to +Y, his left stays at +X
    want = up * math.cos(math.radians(away)) + left * side * math.sin(math.radians(away)); a = math.atan2(d.x * want.y - d.y * want.x, d.x * want.x + d.y * want.y) * k
    h = pb.head.copy(); pb.matrix = Matrix.Translation(h) @ Matrix.Rotation(a, 4, 'Z') @ Matrix.Translation(-h) @ pb.matrix; bpy.context.view_layer.update()


LIMBS = ('neck_', 'head', 'jaw', 'upperarm', 'lowerarm', 'hand', 'thigh', 'calf', 'foot', 'ball', 'tail', 'finger', 'thumb')


def dr_death(t):
    """Struck, it rears and flares its wings; the hind legs give way under it; it topples on its left side, the wing beneath swept back flat on the
    ground; neck and tail come down after the trunk, the head last, and the upper wing sags over its back. The body lies on the ground at the end (until
    30 Dec 2026 it hung two metres up, propped on the tip of the lower wing)."""
    st = bump(t, 0.0, .36); buck = ease((t - .14) / .30); x = min(1.0, max(0.0, (t - .30) / .32)); top = x ** 1.9; jolt = bump(t, .62, .78); late = ease((t - .46) / .34); last = ease((t - .56) / .36)
    move('pelvis', (.10 * top, .08 * st + .06 * buck, 0)); sw('pelvis', 9 * st - 10 * buck * (1 - top) - 12 * top); roll('pelvis', 5 * st + 78 * top - 4 * jolt)
    sw('spine_01', -8 * buck - 4 * last); sw('spine_02', 5 * st - 8 * buck - 6 * last)
    dr_neck(13 * st - 9 * buck * (1 - top) - 8 * last, 9 * st, 22 * st + 7 * last)
    for b, k in (('neck_01', 5), ('neck_02', 7), ('neck_03', 8)): roll(b, -k * 1.6 * top * (1 - late))      # the neck is dragged after the trunk
    hind('l', 16 * buck + 6 * top, .75 * buck + .1 * top); hind('r', -6 * buck + 10 * st, .95 * buck - .35 * top); sw('upperarm_l', 22 * top); sw('upperarm_r', -12 * top + 20 * st); sw('lowerarm_r', 16 * last)
    ground(('wing', 'tail_0', 'neck_02', 'neck_03', 'head', 'jaw', 'upperarm', 'lowerarm', 'hand'))
    dr_wings(.9 * st - .5 * buck * (1 - top), fold=.15 * buck)
    for b, k in (('wing_01_l', 62), ('wing_02_l', 26)): sw(b, -k * min(1.0, 1.7 * x))                         # swept back before the body lands on it
    sw('wing_01_r', 30 * late); roll('wing_02_r', -14 * last); sw('wing_02_r', 34 * last)
    for b in ('wing_01_l', 'wing_02_l', 'wing_f1_l', 'wing_f2_l', 'wing_f3_l'): settle(b, .05, top)
    for f, k in (('f1', 10), ('f2', 16), ('f3', 22)): roll('wing_%s_r' % f, -k * last)
    settle('wing_02_r', 1.2, .35 * last)                          # picture 212: this wing still stands from the carcass, sagging backwards
    for b in ('wing_f1_r', 'wing_f2_r', 'wing_f3_r'): settle(b, .3, .5 * last)
    settle('thigh_r', .62, .8 * late); settle('calf_r', .30, .8 * last); settle('foot_r', .12, .8 * last)      # the upper leg sinks onto the lower one
    chain('tail', 7, lambda b, i: yaw(b, 9 * st * math.sin(TAU * t * 2 - i) * (1 - late) + 5 * late))
    for i, z in enumerate((.26, .21, .17, .14, .11, .08, .05)): settle('tail_%02d' % (i + 1), z, ease((t - .44 - .03 * i) / .30))
    for b, z, d in (('neck_01', .36, 0), ('neck_02', .27, .03), ('neck_03', .22, .06), ('head', .17, .09)): settle(b, z, ease((t - .48 - d) / .24))
    for b in ('upperarm_l', 'lowerarm_l', 'upperarm_r', 'lowerarm_r'): settle(b, .08, late if b.endswith('_l') else .4 * last)


# ------------------------------------------------------------------------------------------------ stone giant
def gi_leg(side, swing, lift):
    s = '_' + side
    sw('thigh' + s, swing + 12 * lift); sw('calf' + s, -24 * lift - .3 * swing); sw('foot' + s, 12 * lift - .5 * swing)


def gi_arm(side, swing, lift):
    s = '_' + side
    sw('upperarm' + s, swing + 8 * lift); sw('lowerarm' + s, 14 * lift - .35 * swing); sw('hand' + s, 8 * lift - .4 * swing)


def gi_idle(t):
    ph = TAU * t; br = math.sin(2 * ph)
    move('pelvis', (0, 0, -.008 + .008 * math.sin(ph))); roll('pelvis', 1.0 * math.sin(ph)); sw('spine_01', 1.0 * br); sw('spine_02', -1.4 * br)
    yaw('neck_01', 5 * math.sin(ph)); yaw('head', 6 * math.sin(ph - .6)); gi_arm('l', 1.5 * br, 0); gi_arm('r', -1.5 * br, 0)


def gi_walk(t, k=1.0):
    ph = TAU * t
    move('pelvis', (0, 0, -.025 + .025 * math.cos(2 * ph))); yaw('pelvis', 7 * math.sin(ph)); roll('pelvis', 5 * math.sin(ph + .5))   # a heavy body thrown from side to side
    yaw('spine_01', -5 * math.sin(ph)); yaw('spine_02', -6 * math.sin(ph)); roll('spine_02', -3 * math.sin(ph + .5)); yaw('head', 4 * math.sin(ph)); sw('head', 2 * math.sin(2 * ph))
    for side, o in (('l', 0.0), ('r', math.pi)):
        gi_leg(side, 18 * k * math.sin(ph + o), max(0.0, math.cos(ph + o)) ** 1.4)
        f = ph + o + math.pi; gi_arm(side, 12 * k * math.sin(f), 0)
    stand()
    for side, o in (('l', 0.0), ('r', math.pi)):            # the knuckles stand on the ground and are lifted only to be carried forward
        f = ph + o + math.pi; plant('lowerarm_' + side, 'hand_' + side, ARM.data.bones['hand_' + side].tail_local.z + .16 * max(0.0, math.cos(f)) ** 1.4, -28, 28)


def gi_attack(t):
    up = ease(t / .4) * (1 - ease((t - .45) / .12)); slam = ease((t - .45) / .12) * (1 - ease((t - .8) / .2))
    hip = head_z('pelvis')
    move('pelvis', (0, .10 * up - .10 * slam, .12 * up - .06 * slam)); sw('pelvis', 24 * up - 6 * slam); sw('spine_01', 14 * up - 8 * slam); sw('spine_02', 12 * up - 10 * slam); sw('head', -10 * up + 10 * slam)
    for s, k in (('l', 1), ('r', -1)):
        sw('upperarm_' + s, 118 * up - 16 * slam); sw('lowerarm_' + s, 26 * up - 20 * slam); sw('hand_' + s, 18 * up - 14 * slam); yaw('upperarm_' + s, -k * 14 * (up + slam))   # the fists meet overhead and come down together
        gi_leg(s, -6 * up + 4 * slam, 0)


def gi_hit(t):
    k = bump(t, 0.0, 1.0) * (1.25 - .5 * t)
    move('pelvis', (0, .05 * k, -.02 * k)); sw('pelvis', 5 * k); roll('pelvis', 4 * k); sw('spine_02', 6 * k); yaw('spine_02', 10 * k); yaw('head', 12 * k)
    gi_arm('l', -8 * k, .3 * k); gi_arm('r', 5 * k, 0); gi_leg('l', -4 * k, 0); gi_leg('r', 4 * k, .15 * k)


def gi_death(t):
    st = bump(t, 0.0, .3); fall = ease((t - .15) / .5); rest = ease((t - .55) / .45)
    hip = head_z('pelvis')
    # sprite 825: it pitches forward and lies sprawled, a heap of its own stones, arms thrown out ahead, legs trailing
    move('pelvis', (0, -.45 * fall + .04 * st, -(hip - .42) * fall)); sw('pelvis', 6 * st - 53 * fall); roll('pelvis', 8 * rest)
    sw('spine_01', -4 * fall); sw('spine_02', -4 * fall); sw('neck_01', 8 * rest); sw('head', 12 * rest); yaw('head', 24 * rest)
    for s, k in (('l', 1), ('r', -1)):
        # angles from straight down, summed along the chain: the arm ends level ahead of it, the leg level behind, the foot turned back
        sw('upperarm_' + s, (119 + 8 * k) * fall); yaw('upperarm_' + s, k * (26 + 8 * k) * fall); sw('lowerarm_' + s, (6 - 6 * k) * fall); sw('hand_' + s, 4 * fall)
        sw('thigh_' + s, -(73 + 4 * k) * fall); yaw('thigh_' + s, k * 22 * fall); sw('calf_' + s, (64 + 6 * k) * fall); sw('foot_' + s, -108 * fall)
    land(ease((t - .20) / .45), LIMBS); late = ease((t - .45) / .3)
    for s in 'lr':
        for b, z in (('thigh', .24), ('calf', .18), ('foot', .10), ('upperarm', .24), ('lowerarm', .20), ('hand', .16)): settle('%s_%s' % (b, s), z, late)


# ------------------------------------------------------------------------------------------------ knight
SPN = ('spine_01', 'spine_02', 'spine_03', 'spine_04', 'spine_05')


def kn_leg(side, swing, lift):
    s = '_' + side
    sw('thigh' + s, swing + 22 * lift); sw('calf' + s, -44 * lift - max(0.0, -swing) * .35); sw('foot' + s, 12 * lift - .25 * swing)


def kn_carry(k=1.0, tilt=0.0):
    """The halberd (fused to hand_r, its shaft along the hanging forearm) is carried upright: the forearm lifts and the hand
    turns back by as much, so the shaft stays vertical. tilt + leans its head back, - forward."""
    sw('upperarm_r', 8 * k); sw('lowerarm_r', 40 * k); yaw('upperarm_r', 5 * k); sw('hand_r', -48 * k + tilt)


def kn_idle(t):
    ph = TAU * t; br = math.sin(2 * ph)
    move('pelvis', (.006 * math.sin(ph), 0, -.004 + .004 * br)); roll('pelvis', .8 * math.sin(ph))
    for b in SPN[2:]: sw(b, -.5 * br)
    yaw('neck_01', 6 * math.sin(ph)); yaw('head', 8 * math.sin(ph - .5)); kn_carry(); sw('upperarm_l', 2 * br); sw('lowerarm_l', 8 + 2 * br)


def kn_walk(t, k=1.0):
    ph = TAU * t
    move('pelvis', (0, 0, -.018 + .018 * math.cos(2 * ph))); yaw('pelvis', 5 * math.sin(ph)); roll('pelvis', 2.5 * math.sin(ph + .5)); sw('pelvis', -3)
    for b in SPN: yaw(b, -1.6 * math.sin(ph))
    sw('spine_03', -2); yaw('head', 2 * math.sin(ph))
    for side, o in (('l', 0.0), ('r', math.pi)): kn_leg(side, 24 * k * math.sin(ph + o), max(0.0, math.cos(ph + o)) ** 1.3 * min(1.6, k))
    kn_carry(); sw('upperarm_r', 3 * math.sin(ph)); sw('upperarm_l', 20 * math.sin(ph + math.pi)); sw('lowerarm_l', 14 + 8 * math.sin(ph + math.pi))


def kn_attack(t):
    """712-718: the axe goes up and back over the head, then comes down in front of him as he bends. The right hand works the
    shaft as a lever (forward and up to raise the head back, pulled down to the hip to throw it forward), the left hand guides."""
    up = ease(t / .4) * (1 - ease((t - .45) / .13)); chop = ease((t - .45) / .13) * (1 - ease((t - .8) / .2)); carry = 1 - max(up, chop)
    move('pelvis', (0, .03 * up - .08 * chop, -.05 * chop)); sw('pelvis', 4 * up - 10 * chop); yaw('pelvis', -8 * up + 6 * chop)
    for b in SPN: sw(b, 2.0 * up - 5 * chop); yaw(b, -2 * up + 2 * chop)
    kn_carry(carry)
    sw('upperarm_r', 38 * up - 42 * chop); sw('lowerarm_r', 30 * up + 16 * chop); sw('hand_r', -34 * up - 44 * chop)
    if WHO == 'goblin_soldier':      # he fights with one hand and holds the shield out before him, the arm nearly straight: bent, the shoulder went through the boards
        sw('upperarm_l', 44 * up + 30 * chop); yaw('upperarm_l', -6 * (up + chop)); sw('lowerarm_l', 10 * up + 12 * chop)
    else:
        sw('upperarm_l', 58 * up + 50 * chop); yaw('upperarm_l', -26 * (up + chop)); sw('lowerarm_l', 50 * up + 30 * chop)
    kn_leg('l', 16 * chop - 4 * up, 0); kn_leg('r', -14 * chop, 0); sw('head', 6 * up - 8 * chop)


def kn_hit(t):
    k = bump(t, 0.0, 1.0) * (1.25 - .5 * t)
    move('pelvis', (0, .05 * k, -.03 * k)); sw('pelvis', 5 * k)
    for b in SPN: sw(b, 2.2 * k); yaw(b, 2.5 * k)
    yaw('head', 14 * k); sw('head', 8 * k); kn_carry(1 - .4 * k); sw('upperarm_l', -24 * k); roll('upperarm_l', -16 * k); kn_leg('l', -10 * k, 0); kn_leg('r', 6 * k, .2 * k)


def kn_death(t):
    st = bump(t, 0.0, .35); fall = ease((t - .2) / .45); rest = ease((t - .6) / .4)
    hip = head_z('pelvis')
    # sprite 275: on his back, arms thrown out
    # (a goblin's boots slip forward from under him, so that he lies in the middle of his blood)
    move('pelvis', (0, (.05 if WHO.startswith('goblin') else .55) * fall + .05 * st, -(hip - .16) * fall)); sw('pelvis', 10 * st + 80 * fall)
    for b in SPN: sw(b, 2 * st + 1.5 * fall)
    sw('head', 14 * st - 6 * rest); yaw('head', 20 * rest)
    # the knight's halberd lies along his forearm and is tilted back to the ground; a goblin's weapon stands beside him at rest
    # (parallel to his body), so it comes to lie along the ground with him without the tilt (765 / 785 / 805: weapon beside the body)
    kn_carry(1 - fall, tilt=(0 if WHO.startswith('goblin') else -80) * fall); sw('upperarm_r', -20 * fall); roll('upperarm_r', 55 * fall); roll('upperarm_l', -70 * fall); sw('lowerarm_l', 20 * fall)
    kn_leg('l', 16 * rest, .25 * bump(t, .2, .7) + .2 * rest); kn_leg('r', -4 * fall, 0); yaw('thigh_l', 14 * fall); yaw('thigh_r', -8 * fall)
    if not WHO.startswith('goblin'): return
    # the goblins: heavy little bodies that go down flat on their backs; the head knocks last, the feet fall outwards
    down = ease((t - .24) / .36); sw('pelvis', 9 * fall)
    for b in SPN: sw(b, 2.2 * fall)
    land(down, LIMBS); late = ease((t - .46) / .30)
    for q, k in (('l', 1), ('r', -1)):
        for b, z in (('thigh', .13), ('calf', .09)): settle('%s_%s' % (b, q), z, late)
        yaw('foot_' + q, k * 34 * late)
        if q == 'r' or WHO != 'goblin_soldier':
            if q == 'l': spread('upperarm_l', 1, 128, late)                                                   # the free arm falls out to his side, not under him
            for b, z in (('upperarm', .11), ('lowerarm', .08), ('hand', .07)): settle('%s_%s' % (b, q), z, late)
            if q == 'l': spread('lowerarm_l', 1, 112, late); spread('hand_l', 1, 120, late)
        elif q == 'l':                                                                                      # the soldier's shield arm comes to rest on his belly
            settle('upperarm_l', .11, late); settle('lowerarm_l', .27, late)
    drop_weapon('hand_r', late, -1, z={'goblin_hammer': .34, 'goblin_horned': .13}.get(WHO, .07))
    for b, z, d in (('neck_01', .17, 0), ('head', .22, .04)): settle(b, z, ease((t - .42 - d) / .24))


CLIPS = {
    'slayer': (('Idle', sl_idle, 60, True), ('Walk', sl_walk, 24, True), ('Run', lambda t: sl_walk(t, 1.7), 12, True), ('Attack', sl_attack, 20, False), ('Hit', sl_hit, 10, False), ('Death', sl_death, 36, False)),
    'dragon': (('Idle', dr_idle, 60, True), ('Walk', dr_walk, 30, True), ('Run', lambda t: dr_walk(t, 1.7), 16, True), ('Attack', dr_attack, 24, False), ('Hit', dr_hit, 12, False), ('Death', dr_death, 60, False)),
    'giant': (('Idle', gi_idle, 60, True), ('Walk', gi_walk, 32, True), ('Run', lambda t: gi_walk(t, 1.9), 16, True), ('Attack', gi_attack, 26, False), ('Hit', gi_hit, 12, False), ('Death', gi_death, 40, False)),
    'knight': (('Idle', kn_idle, 60, True), ('Walk', kn_walk, 28, True), ('Run', lambda t: kn_walk(t, 1.45), 16, True), ('Attack', kn_attack, 22, False), ('Hit', kn_hit, 10, False), ('Death', kn_death, 36, False)),
}
# the goblins stand on the knight's bone names and carry a long weapon in the right hand: the same poses drive them
CLIPS = CLIPS['knight' if WHO.startswith('goblin') else WHO]


def stand():
    """Walk clips: the body is set down so that the lower foot stands at its rest height (no sinking, no floating)."""
    feet = [b for b in ('ball_l', 'ball_r') if b in ARM.pose.bones] or ['foot_l', 'foot_r']
    dz = min(ARM.pose.bones[b].tail.z - ARM.data.bones[b].tail_local.z for b in feet)
    move('pelvis', (0, 0, -dz))


THICK = {'slayer': .07, 'dragon': .14, 'giant': .2, 'knight': .08}.get(WHO, .09)


def lie():
    """Death clips: nothing goes through the ground. The body is raised until its lowest bone end clears it by a limb's half thickness."""
    low = min(min(pb.head.z, pb.tail.z) for pb in ARM.pose.bones if pb.name != 'root')
    if low < THICK: move('pelvis', (0, 0, THICK - low))


def plant(joint, end, target_z, lo=-70.0, hi=70.0):
    """Turn `joint` (swing) until the far end of `end` is at target_z: a hand set on the ground without an IK rig."""
    base = ARM.pose.bones[joint].matrix.copy(); best = (1e9, 0.0)
    for i in range(29):
        a = lo + (hi - lo) * i / 28
        ARM.pose.bones[joint].matrix = base; bpy.context.view_layer.update(); sw(joint, a)
        e = abs(ARM.pose.bones[end].tail.z - target_z)
        if e < best[0]: best = (e, a)
    ARM.pose.bones[joint].matrix = base; bpy.context.view_layer.update(); sw(joint, best[1])


def build():
    sc = bpy.context.scene; sc.render.fps = FPS
    ARM.animation_data_create(); ARM.data.pose_position = 'POSE'
    order = [b.name for b in ARM.data.bones]
    for clip, fn, n, loop in CLIPS:
        name = '%s_%s' % (NAME, clip)
        if name in bpy.data.actions: bpy.data.actions.remove(bpy.data.actions[name])
        act = bpy.data.actions.new(name); act.use_fake_user = True; ARM.animation_data.action = act
        for f in range(n + 1):
            sc.frame_set(f + 1)
            for pb in ARM.pose.bones: pb.rotation_mode = 'QUATERNION'; pb.matrix_basis = Matrix.Identity(4)
            bpy.context.view_layer.update()
            fn((f % n) / n if loop else f / n)
            if clip in ('Walk', 'Run'): stand()
            if clip == 'Death' and WHO not in ('slayer', 'giant', 'dragon') and not WHO.startswith('goblin'): lie()       # the dragon's clip lays itself down, wings, neck and tail each by hand
            for b in order:
                if b == 'root': continue
                pb = ARM.pose.bones[b]; pb.keyframe_insert('rotation_quaternion', frame=f + 1)
                if b == 'pelvis': pb.keyframe_insert('location', frame=f + 1)
        for layer in act.layers:
            for strip in layer.strips:
                for slot in act.slots:
                    bag = strip.channelbag(slot)
                    if bag:
                        for cu in bag.fcurves:
                            for k in cu.keyframe_points: k.interpolation = 'LINEAR'
        info = {'frames': n + 1, 'loop': loop, 'duration_s': round(n / FPS, 4)}
        if clip in ('Walk', 'Run'):
            foot = 'ball_l' if 'ball_l' in ARM.pose.bones else 'foot_l'; ys = []
            for f in range(n):
                sc.frame_set(f + 1); bpy.context.view_layer.update(); ys.append(ARM.pose.bones[foot].tail.y)
            info['stride_m'] = round(max(ys) - min(ys), 3); info['speed_cm_s'] = round(200 * info['stride_m'] / (n / FPS), 1)   # two steps a cycle
        META[clip] = info
        print('[CLIPS] made', name, info)
    import json
    with open(os.path.join(DIR, 'clips.json'), 'w') as fh: json.dump(META, fh, indent=1)
    ARM.animation_data.action = None
    for pb in ARM.pose.bones: pb.matrix_basis = Matrix.Identity(4)


def set_clip(name, frame):
    a = bpy.data.actions[name]; ARM.animation_data_create(); ARM.animation_data.action = a
    try:
        if ARM.animation_data.action_slot is None and a.slots: ARM.animation_data.action_slot = a.slots[0]
    except Exception: pass
    ARM.data.pose_position = 'POSE'; bpy.context.scene.frame_set(frame); bpy.context.view_layer.update()


def lod0():
    for o in bpy.data.objects:
        if o.type == 'MESH' and o.name.endswith('_LOD0'): return o
    return max((o for o in bpy.data.objects if o.type == 'MESH' and any(m.type == 'ARMATURE' for m in o.modifiers)), key=lambda o: len(o.data.vertices))


def review():
    from PIL import Image
    sc = bpy.context.scene
    sc.render.engine = 'BLENDER_EEVEE'; sc.render.resolution_x = 480; sc.render.resolution_y = 360; sc.render.film_transparent = False
    if os.environ.get('DINK_CPU'): sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 16; sc.cycles.use_denoising = True
    keep = lod0()
    for o in bpy.data.objects:
        if o.type == 'MESH': o.hide_render = o is not keep
    world = sc.world or bpy.data.worlds.new('W'); sc.world = world; world.use_nodes = True
    for l in list(world.node_tree.links):
        if l.to_node.name == 'Background': world.node_tree.links.remove(l)      # the sky of the build pictures burnt the sheets out
    for o in [o for o in bpy.data.objects if o.type == 'LIGHT']: o.hide_render = True
    world.node_tree.nodes['Background'].inputs[0].default_value = (.55, .62, .7, 1); world.node_tree.nodes['Background'].inputs[1].default_value = .6
    sun = bpy.data.objects.new('ReviewSun', bpy.data.lights.new('ReviewSun', 'SUN')); sun.data.energy = 3.0; sc.view_settings.view_transform = 'Standard'; sc.view_settings.exposure = 0.0; sc.view_settings.look = 'None'; sun.rotation_euler = (math.radians(52), 0, math.radians(115)); sc.collection.objects.link(sun)
    bpy.ops.mesh.primitive_plane_add(size=40); ground = bpy.context.active_object
    gm = bpy.data.materials.new('ReviewGround'); gm.diffuse_color = (.32, .36, .22, 1); ground.data.materials.append(gm)
    cam = bpy.data.objects.new('ReviewCam', bpy.data.cameras.new('ReviewCam')); cam.data.lens = 45; sc.collection.objects.link(cam); sc.camera = cam
    size = max(keep.dimensions); hgt = keep.dimensions.z; cam.location = (size * 1.5 + 1.2, -size * .5, hgt * .8); look = Vector((0, 0, hgt * .5)); cam.rotation_euler = (look - cam.location).to_track_quat('-Z', 'Y').to_euler()
    for clip, fn, n, loop in CLIPS:
        name = '%s_%s' % (NAME, clip); tiles = []
        for f in [1 + round(i * n / 8) for i in range(8)] if n >= 16 else [1 + round(i * n / 4) for i in range(4)]:
            set_clip(name, min(f, n + 1)); p = os.path.join(DIR, '_clip.png'); sc.render.filepath = p; bpy.ops.render.render(write_still=True); tiles.append(Image.open(p).convert('RGB'))
        cols = 4; rows = (len(tiles) + cols - 1) // cols; sheet = Image.new('RGB', (480 * cols, 360 * rows))
        for i, im in enumerate(tiles): sheet.paste(im, (480 * (i % cols), 360 * (i // cols)))
        sheet.save(os.path.join(DIR, 'clip_%s.jpg' % clip.lower()), quality=88); os.remove(os.path.join(DIR, '_clip.png'))
        print('[CLIPS] sheet', name)


FLESH_BOX = (0.1475, 0.9425, 0.0535)     # u, v of the lower left corner and side of the free square of the dragon's map where corpse_blood.py paints a cut through a limb: skin rim outside, muscle, the bone in the middle


def stump(bm, f, uv, tag, k, away, rnd):
    """the flat face that closed a tear becomes a wound: torn muscle sunk behind the skin's edge, lumps, a broken bone standing out of the middle"""
    P = [v.co.copy() for v in f.verts]; n = len(P); c = sum(P, Vector()) / n; R = sum((p - c).length for p in P) / n; nr = f.normal.copy()
    if nr.length < .5: nr = Vector((0, 0, 1))
    if nr.dot(c - away) < 0: nr = -nr
    bm.faces.remove(f); small = n < 7 or R < .025; prof = ((1.0, 0.0),) if small else ((1.0, 0.0), (.86, -.13), (.62, -.03), (.40, -.10), (.21, -.02), (.17, .20)); u0, v0, side = FLESH_BOX
    ax = nr.orthogonal().normalized(); ay = nr.cross(ax); an = [math.atan2((p - c).dot(ay), (p - c).dot(ax)) for p in P]
    rows = []
    for j, (s, h) in enumerate(prof):
        row = []
        for i, p in enumerate(P):
            w = s * (1 + (rnd.uniform(-.10, .10) if 0 < j < 4 else 0)); q = c.lerp(p, w) + nr * R * (h + (rnd.uniform(-.05, .05) if 0 < j < 4 else rnd.uniform(-.06, .05) if j == 5 else 0)); row.append((bm.verts.new(q), s))
        rows.append(row)
    mid = (bm.verts.new(c + nr * R * (0 if small else .13)), 0.0)
    def face(vs, ang):
        g = bm.faces.new([v for v, _ in vs]); g[tag] = k; g.smooth = True
        for l, (_, s), a in zip(g.loops, vs, ang): l[uv].uv = (u0 + side * (.5 + .48 * s * math.cos(a)), v0 + side * (.5 + .48 * s * math.sin(a)))
        g.normal_update(); return g
    new = []
    for i in range(n):
        i1 = (i + 1) % n
        for j in range(len(rows) - 1): new.append(face((rows[j][i], rows[j][i1], rows[j + 1][i1], rows[j + 1][i]), (an[i], an[i1], an[i1], an[i])))
        new.append(face((rows[-1][i], rows[-1][i1], mid), (an[i], an[i1], an[i])))
    if sum(g.normal.dot(nr) * g.calc_area() for g in new) < 0:
        for g in new: g.normal_flip()
    return new


def tear(ob, src):
    """Sprites 212 / 216: the dead dragon is torn apart, raw and red, not a sleeping animal. The body of the death pose is torn at the
    neck, at both wing roots, at one hip and half way down the tail; every tear is closed with a face that takes the raw-flesh colour
    of the corpse texture; the head and neck lie turned away from the trunk, the leg and the tail end are thrown clear and lie flat, the trunk lies
    on the ground, the wing under it is torn off and collapsed flat, and the upper wing still stands from the carcass as in 212."""
    import bmesh, random
    rnd = random.Random(212); names = {g.index: g.name for g in src.vertex_groups}; me = ob.data

    def piece(bone):
        if bone in ('neck_02', 'neck_03', 'head', 'jaw'): return 1
        if bone.startswith('wing_'): return 2 if bone.endswith('_l') else 3
        if bone in ('tail_04', 'tail_05', 'tail_06', 'tail_07'): return 4
        if bone in ('thigh_r', 'calf_r', 'foot_r', 'ball_r'): return 5
        return 0
    piece_v = []
    for v in me.vertices:
        acc = {}
        for g in v.groups:
            k = piece(names.get(g.group, '')); acc[k] = acc.get(k, 0.0) + g.weight
        piece_v.append(max(acc, key=acc.get) if acc else 0)
    # picture 212: ONE wing still stands up from the carcass (pale skin, bloodied from the root); the wing the body fell on is the one
    # that is torn off and lies flat. The upper wing of the death pose therefore stays part of the trunk.
    wz = {k: [me.vertices[i].co.z for i, q in enumerate(piece_v) if q == k] for k in (2, 3)}
    up = max((k for k in (2, 3) if wz[k]), key=lambda k: sum(wz[k]) / len(wz[k]), default=None)
    def core(v):                                              # spine, ribs and tail root: what the carcass rests on (not a leg, not the wing)
        acc = {}
        for g in v.groups: acc[names.get(g.group, '')] = g.weight
        b = max(acc, key=acc.get) if acc else ''
        return b.startswith(('pelvis', 'spine', 'chest', 'tail_0', 'neck_01'))
    trunk_i = {i for i, q in enumerate(piece_v) if q == 0 and core(me.vertices[i])}
    print('[CLIPS] bones', sorted(names.values()), 'core verts', len(trunk_i))
    wing_i = {i for i, q in enumerate(piece_v) if up and q == up}
    if up: piece_v = [0 if q == up else q for q in piece_v]
    bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); uv = bm.loops.layers.uv.active; tag = bm.faces.layers.int.new('piece'); vid = bm.verts.layers.int.new('src')
    for v in bm.verts: v[vid] = 1 if v.index in trunk_i else 0
    # the standing wing keeps its pale skin: blood runs out from the root and thins towards the tips (212). corpse_blood.py reads the
    # wing's UV triangles with their distance from the root (0 root .. 1 tip) and soaks the texture accordingly.
    if wing_i and uv:
        import json as _json
        core_c = sum((me.vertices[i].co for i in trunk_i), Vector()) / max(1, len(trunk_i)); wv = [bm.verts[i] for i in wing_i]
        root = min(wv, key=lambda v: (v.co - core_c).length).co.copy(); far = max((v.co - root).length for v in wv) or 1.0; tris = []
        for f in bm.faces:
            if all(v.index in wing_i for v in f.verts):
                ls = list(f.loops); t = (f.calc_center_median() - root).length / far
                for k in range(1, len(ls) - 1): tris.append([round(t, 3)] + [round(c, 5) for l in (ls[0], ls[k], ls[k + 1]) for c in l[uv].uv])
        with open(os.path.join(DIR, 'corpse_wing_uv.json'), 'w') as fh: _json.dump({'about': 'UV triangles of the wing that still stands on the dead dragon: [distance from the wing root 0..1, u0, v0, u1, v1, u2, v2]', 'triangles': tris}, fh)
        print('[CLIPS] standing wing: %d UV triangles' % len(tris))
    for f in bm.faces:
        cnt = {}
        for v in f.verts: cnt[piece_v[v.index]] = cnt.get(piece_v[v.index], 0) + 1
        f[tag] = max(cnt, key=cnt.get)
    rim = bm.edges.layers.int.new('rim')                      # the wing skins are single sheets: their own free edges are not tears and get no flesh
    for e in bm.edges: e[rim] = 1 if e.is_boundary else 0
    bmesh.ops.split_edges(bm, edges=[e for e in bm.edges if len(e.link_faces) == 2 and e.link_faces[0][tag] != e.link_faces[1][tag]])
    old = set(bm.faces); bmesh.ops.holes_fill(bm, edges=[e for e in bm.edges if e.is_boundary and not e[rim]], sides=0)
    caps = [f for f in bm.faces if f not in old]; mids = {}
    for f in old: mids.setdefault(f[tag], []).append(f.calc_center_median())
    mids = {k: sum(q, Vector()) / len(q) for k, q in mids.items()}
    for f in caps:
        nb = next((lf for e in f.edges for lf in e.link_faces if lf in old), None); k = nb[tag] if nb is not None else f[tag]
        stump(bm, f, uv, tag, k, mids.get(k, Vector()), rnd)
    print('[CLIPS] wounds', len(caps))
    # the trunk LIES on the ground: in the death pose it rests on the wing under it, and with that wing torn off and flattened the
    # carcass hung 0.9 m in the air (seen in the game on 16 Nov as a piece standing up)
    tv = list({v for f in bm.faces if f[tag] == 0 for v in f.verts}); zs = sorted(v.co.z for v in tv if v[vid]); z0 = zs[len(zs) // 25] if zs else 0.0      # the belly side sinks a little into the pool
    for v in tv: v.co.z = max(v.co.z - (z0 - 0.004), 0.004 + 0.02 * rnd.random())                       # a leg under the body is pressed flat
    centre = sum((v.co for v in bm.verts), Vector()) / max(1, len(bm.verts))
    for k in range(1, 6):
        vs = list({v for f in bm.faces if f[tag] == k for v in f.verts})
        if not vs: continue
        c = sum((v.co for v in vs), Vector()) / len(vs); out = Vector((c.x - centre.x, c.y - centre.y, 0)); out = out.normalized() if out.length > 1e-3 else Vector((1, 0, 0))
        if k in (2, 3):                                        # a wing: collapsed, flat on the ground, pulled a little off the trunk
            z0 = min(v.co.z for v in vs)
            for v in vs: v.co.z = 0.012 + (v.co.z - z0) * 0.07 + 0.02 * rnd.random(); v.co.x += out.x * 0.25; v.co.y += out.y * 0.25
            continue
        # a torn-off piece LIES: its thinnest principal axis is turned to the vertical first (the neck and the tail end of the death pose
        # rise from the trunk; a piece rotated only about Z stood up 2.7 m, seen in the game on 16 Nov), then it is swung round and thrown clear
        import numpy as np
        P = np.array([tuple(v.co - c) for v in vs]); thin = Vector(np.linalg.eigh(P.T @ P)[1][:, 0])
        if thin.z < 0: thin = -thin
        L = thin.rotation_difference(Vector((0, 0, 1))).to_matrix().to_4x4()
        R = Matrix.Rotation(math.radians(rnd.uniform(14, 28) * rnd.choice((-1, 1))), 4, 'Z') @ Matrix.Rotation(math.radians(rnd.uniform(-6, 6)), 4, 'X') @ L
        d = out * {1: 0.34, 4: 0.28, 5: 0.36}[k]                             # near where the fall left it: the corpse takes over from the clip in one frame
        for v in vs: v.co = c + (R @ (v.co - c)) + d
        z0 = min(v.co.z for v in vs)
        for v in vs: v.co.z -= z0 - 0.004
    for k in range(0, 6):
        zs = [v.co.z for f in bm.faces if f[tag] == k for v in f.verts]
        if zs: print('[CLIPS] torn piece', k, 'height', round(max(zs) - min(zs), 2), 'top', round(max(zs), 2))
    bm.normal_update(); bm.to_mesh(me); bm.free(); me.update()


def export():
    sc = bpy.context.scene
    for o in bpy.context.view_layer.objects: o.select_set(False)
    ARM.hide_set(False); ARM.select_set(True); bpy.context.view_layer.objects.active = ARM
    # the clips and the skeletal mesh go to Unreal through export_monster_ue.py (the creature importer's convention)
    # the body as it lies after the death clip: a static mesh for the corpse the kill leaves
    if WHO not in ('slayer', 'giant', 'dragon') and not WHO.startswith('goblin'): return                # the dragon and the knight leave their corpse kit assets (PhotorealPass/Corpses)
    n = next(c[2] for c in CLIPS if c[0] == 'Death'); set_clip('%s_Death' % NAME, n + 1)
    src = lod0(); dg = bpy.context.evaluated_depsgraph_get(); me = bpy.data.meshes.new_from_object(src.evaluated_get(dg), depsgraph=dg)
    ob = bpy.data.objects.new('SM_%s_Corpse_PR' % NAME, me); sc.collection.objects.link(ob); ob.matrix_world = src.matrix_world.copy()
    zmin = min((ob.matrix_world @ v.co).z for v in me.vertices)
    if WHO not in ('giant', 'dragon'):                                     # the clip lays the trunk on the ground: a claw or a spike that dips under it is pressed flat, it does not lift the body
        for v in me.vertices: v.co.z = max(v.co.z, .004)
        zmin = .004
    for v in me.vertices: v.co.z -= zmin - .004
    if WHO == 'giant':                                                     # sprite 825: a heap of its own stones, not a sleeping ape
        sys.path.insert(0, HERE); sys.dont_write_bytecode = True; import giant_heap
        me = giant_heap.heap(src, ARM); ob.data = me; zmin = .004          # already lies on the ground the clip ends on
    if WHO == 'dragon': tear(ob, src)
    cx = (max(v.co.x for v in me.vertices) + min(v.co.x for v in me.vertices)) / 2; cy = (max(v.co.y for v in me.vertices) + min(v.co.y for v in me.vertices)) / 2
    for v in me.vertices: v.co.x -= cx; v.co.y -= cy                      # the body lies in the middle of its pool (the ground decal is centred on the kill)
    import json as _json                                                   # for a death one-shot that hands over to this mesh: where it lies against the clip's last frame
    with open(os.path.join(DIR, 'corpse.json'), 'w') as fh: _json.dump({'mesh': 'SM_%s_Corpse_PR' % NAME, 'death_clip_last_frame_minus_corpse_m': [round(cx, 4), round(cy, 4), round(zmin - .004, 4)], 'axes': 'Blender: +X right, -Y forward, +Z up; root-relative', 'reshaped': WHO in ('giant', 'dragon')}, fh, indent=1)
    for o in bpy.context.view_layer.objects: o.select_set(False)
    ob.select_set(True); bpy.context.view_layer.objects.active = ob
    p = os.path.join(DIR, 'SM_%s_Corpse_PR.fbx' % NAME)
    bpy.ops.export_scene.fbx(filepath=p, use_selection=True, object_types={'MESH'}, apply_unit_scale=True, global_scale=1.0, apply_scale_options='FBX_SCALE_ALL',
                             axis_forward='Y', axis_up='Z', bake_space_transform=False, mesh_smooth_type='FACE', use_mesh_modifiers=False, bake_anim=False, path_mode='STRIP')
    xs = [v.co.x for v in me.vertices]; ys = [v.co.y for v in me.vertices]; zs = [v.co.z for v in me.vertices]
    print('[CLIPS] exported', os.path.basename(p), 'size', round(max(xs) - min(xs), 2), round(max(ys) - min(ys), 2), round(max(zs) - min(zs), 2))
    bpy.data.objects.remove(ob)


bpy.ops.wm.open_mainfile(filepath=BLEND)
ARM = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
if 'build' in A:
    build(); ARM.data.pose_position = 'REST'; bpy.ops.wm.save_mainfile(); ARM.data.pose_position = 'POSE'
if 'review' in A: review()
if 'review' in A:                       # the review sheets are EEVEE: say which GPU drew them (run with DRI_PRIME=pci-0000_03_00_0: the RX 6800)
    if not os.environ.get('DINK_CPU'): import gpu; print('[GPU] EEVEE renderer:', gpu.platform.renderer_get())
if 'export' in A:
    bpy.ops.wm.open_mainfile(filepath=BLEND); ARM = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); export()
