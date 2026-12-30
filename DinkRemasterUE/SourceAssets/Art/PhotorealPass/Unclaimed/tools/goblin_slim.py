"""goblin_slim.py -- <Kind> [look]: brings a finished goblin under the class cap of 35,000 triangles without a new bake.

The bake is done on a richer mesh (48,000), whose thin plates are drawn, not thinned; this step takes the surplus out evenly, keeps the
UVs (so the textures stay) and makes the LODs again from the rich mesh. Then: weights of goblin_weights.py, FBX per LOD, manifest, .blend.
A second run finds the mesh already slim and only makes the pictures and exports again."""
import json
import os
import sys

import bpy
import numpy as np

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import creature as C
import pplib as L
from goblin_weights import reweight

CAP = 34900
a = sys.argv[sys.argv.index('--') + 1:]; kind = a[0]; A = 'SK_Goblin_%s_PR' % kind; d = os.path.join(L.UNC, 'goblin_' + kind.lower(), 'Goblin_' + kind)
bpy.ops.wm.open_mainfile(filepath=os.path.join(d, A + '.blend')); D = bpy.data.objects; ar = D[A + '_Armature']; lods = [D[A + '_LOD%d' % i] for i in range(4)]; n = L.tri_count(lods[0])
if n > CAP:
    for i, share in enumerate((1.0, 0.5, 0.25, 0.12)):
        new = C.lod_keep_weights(lods[0], CAP * share / n, 'slim%d' % i); old = lods[i] if i else None
        if i: me = lods[i].data; lods[i].data = new.data; D.remove(new); bpy.data.meshes.remove(me); lods[i].data.name = lods[i].name
        else: first = new
    me = lods[0].data; lods[0].data = first.data; D.remove(first); bpy.data.meshes.remove(me); lods[0].data.name = lods[0].name


def tuck(o):
    """the skin under the helmet band stays inside it: thinned out, a wrinkle of the brow came through the steel"""
    me = o.data; co = np.array([v.co for v in me.vertices]); p = list(range(len(co)))
    def f(a):
        while p[a] != a: p[a] = p[p[a]]; a = p[a]
        return a
    for e in me.edges: p[f(e.vertices[0])] = f(e.vertices[1])
    r = np.array([f(i) for i in range(len(co))]); P = {q: co[r == q] for q in np.unique(r)}; box = {q: (v.min(0), v.max(0)) for q, v in P.items()}
    rim = [b for b in box.values() if b[0][0] < -.135 and b[1][0] > .135 and b[0][2] > 1.22 and b[1][2] < 1.34 and b[1][2] - b[0][2] < .07]; skin = max((q for q, b in box.items() if b[0][2] < 1.1 and b[1][2] > 1.3), key=lambda q: len(P[q]), default=None)
    if not rim or skin is None: return print('TUCK', o.name, 'no band', len(rim), skin)
    a, b = rim[0]; m = (a + b) / 2; h = (b - a) / 2 - .0065; n = 0
    for i in np.flatnonzero(r == skin):
        x, y, z = co[i]
        if z < a[2] - .022 or abs(x) > .118: continue      # the ears stand out on both sides
        k = np.hypot((x - m[0]) / h[0], (y - m[1]) / h[1]); t = np.clip((z - a[2] + .022) / .020, 0, 1); most = 1.12 - .17 * t * t * (3 - 2 * t)
        if k > most: me.vertices[i].co.x = m[0] + (x - m[0]) * most / k; me.vertices[i].co.y = m[1] + (y - m[1]) * most / k; n += 1
    print('TUCK', o.name, n, 'points')


def lay_under(o):
    """the shoulders of the cuirass lie under the gorget: thinned out, they came up through it"""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    me = o.data; co = np.array([v.co for v in me.vertices]); p = list(range(len(co)))
    def f(a):
        while p[a] != a: p[a] = p[p[a]]; a = p[a]
        return a
    for e in me.edges: p[f(e.vertices[0])] = f(e.vertices[1])
    r = np.array([f(i) for i in range(len(co))]); box = {q: (co[r == q].min(0), co[r == q].max(0)) for q in np.unique(r)}; wide = [(q, b) for q, b in box.items() if b[0][0] < -.19 and b[1][0] > .19]
    ring = [q for q, b in wide if b[0][2] > .97 and b[1][2] < 1.26]; coat = [q for q, b in wide if b[0][2] < .75 and b[1][2] > 1.08]
    if len(ring) != 1 or not coat: return print('UNDER', o.name, 'not found', len(ring), len(coat))
    me.calc_loop_triangles(); T_ = np.array([t.vertices[:] for t in me.loop_triangles]); tr = r[T_[:, 0]]; Tg = T_[tr == ring[0]]; Tc = T_[np.isin(tr, coat)]; up = Vector((0, 0, 1)); g = BVHTree.FromPolygons(co.tolist(), Tg.tolist()); moved = set()
    def cap(i, z):      # a point goes down to z, never deeper than 6 cm
        if co[i, 2] > z: co[i, 2] = max(z, z0[i] - .06); moved.add(int(i))
    z0 = co[:, 2].copy(); cv = [i for i in np.unique(Tc) if co[i, 2] > .97]; W = np.array([(a, b, 3 - a - b) for a in range(4) for b in range(4 - a)]) / 3.0
    for turn in range(8):
        n = 0
        for i in cv:
            h = g.ray_cast(Vector((co[i, 0], co[i, 1], .90)), up, .4)
            if h[0] is not None and co[i, 2] > h[0].z - .007: cap(i, h[0].z - .0075); n += 1
        c = BVHTree.FromPolygons(co.tolist(), Tc.tolist())
        for t in Tg:
            for w in W:
                q = w @ co[t]; h = c.ray_cast(Vector((q[0], q[1], 1.40)), -up, .5)
                if h[0] is None or h[0].z < q[2] - .003: continue
                if g.ray_cast(Vector((q[0], q[1], .90)), up, .4)[0] is None or h[0].z - q[2] > .08: continue
                k = h[0].z - q[2] + .005; n += 1
                for i in Tc[h[2]]: cap(i, co[i, 2] - k)
        if not n: break
    for i in moved: me.vertices[i].co.z = co[i, 2]
    print('UNDER', o.name, len(moved), 'points, most', round(float((z0 - co[:, 2]).max()), 4), 'turns', turn + 1)


for o in lods: tuck(o); lay_under(o); reweight(o)
T = [L.tri_count(o) for o in lods]; print('SLIM', kind, n, '->', T)
for o in D:
    if o.type == 'MESH' and o is not lods[0]: o.hide_render = True
if 'review_ground' in D: D.remove(D['review_ground'])
ar.data.pose_position = 'POSE'
R = L.review_setup(ground='forrest_ground_01', ground_scale=0.5, exposure=-5.0)
POSE = {'upperarm_l': (0, 0, -30), 'lowerarm_l': (-35, 0, 0), 'thigh_l': (-28, 0, 0), 'calf_l': (30, 0, 0), 'thigh_r': (14, 0, 0), 'head': (0, 0, 22), 'spine_03': (0, 0, 8)}
out = d if 'look' not in a else os.path.expanduser('~/Work/ArtDec23Notes/tmp')
for i in (0, 1, 2) if 'look' in a else ():
    for o in lods: o.hide_render = o is not lods[i]
    C.pose(ar, POSE); L.shot(R, os.path.join(out, 'slim%d_a.png' % i), center=(0, -0.05, 1.12), radius=0.3, az=30, el=10, fill=0.9, lens=85, res=(800, 700), spp=32)
    L.shot(R, os.path.join(out, 'slim%d_b.png' % i), center=(0, -0.05, 0.5), radius=0.38, az=30, el=10, fill=0.9, lens=85, res=(800, 700), spp=32)
if 'look' in a: sys.exit(0)
for i, o in enumerate(lods): C.export_skeletal(os.path.join(d, '%s_LOD%d.fbx' % (A, i)), ar, o)
C.pose(ar, {}); L.shot(R, os.path.join(d, 'render_beauty.png'), [lods[0]], az=30, el=8, fill=1.15, lens=70, spp=96, res=(900, 1200), dz=0.05)
L.shot(R, os.path.join(d, 'render_close.png'), center=(0, -0.08, 1.15), radius=0.3, az=26, el=4, fill=0.9, lens=85, res=(1000, 800), spp=96, fstop=8)
C.pose(ar, POSE); L.shot(R, os.path.join(d, 'render_pose.png'), [lods[0]], az=30, el=8, fill=1.15, lens=70, res=(750, 1000), spp=64, dz=0.05); C.pose(ar, {}); L.save_blend()
p = os.path.join(d, 'manifest.json'); m = json.load(open(p)); m.update({'lod%d_triangles' % i: t for i, t in enumerate(T)}); m['triangle_budget'] = {'soft': 20000, 'hard': 35000, 'within_soft': T[0] <= 20000}
if 'goblin_slim' not in m['build']: m['build'] += '; goblin_slim.py ' + kind
json.dump(m, open(p, 'w'), indent=1)
