"""A hand closed round a stick for good: the fingers of one hand are bent in the skin mesh and all follow the hand bone.
    blender -b --python hand_grip.py -- <head.blend in> <head.blend out> <r|l>"""
import bpy, sys, math
import numpy as np
from mathutils import Matrix, Vector
a = sys.argv[sys.argv.index('--') + 1:]; src, dst, sd = a[:3]; bpy.ops.wm.open_mainfile(filepath=src); D = bpy.data.objects; arm = next(o for o in D if o.type == 'ARMATURE'); skin = D['Skin']; B = arm.data.bones; h = lambda n: np.array(B[f'{n}_{sd}'].head_local)
for m in list(skin.modifiers): skin.modifiers.remove(m)
F = ('index', 'middle', 'ring', 'pinky'); unit = lambda v: v / np.linalg.norm(v)
ax = unit(sum(unit(np.cross(h(f + '_02') - h(f + '_01'), h(f + '_03') - h(f + '_02'))) for f in F))      # the way the fingers bend already
across = unit(h('pinky_01') - h('index_01')); ax = unit(across * np.sign(across @ ax) * .7 + ax * .3)
CURL = {'index': (62, 74, 48), 'middle': (66, 76, 50), 'ring': (68, 78, 50), 'pinky': (70, 78, 48)}
def rot(p, n, d): return Matrix.Translation(Vector(p)) @ Matrix.Rotation(math.radians(d), 4, Vector(n)) @ Matrix.Translation(-Vector(p))
X = {}
for f in F:
    M = Matrix.Identity(4)
    for i, d in enumerate(CURL[f]): M = M @ rot(h(f'{f}_0{i + 1}'), ax, d); X[f'{f}_0{i + 1}_{sd}'] = M
palm = unit(np.cross(h('middle_01') - h('hand'), ax)); palm = palm if (h('thumb_02') - h('hand')) @ palm > 0 else -palm; t1, t2, t3 = h('thumb_01'), h('thumb_02'), h('thumb_03'); tip = np.array(B[f'thumb_03_{sd}'].head_local) + unit(t3 - t2) * .03
goal = (h('index_02') + h('middle_02')) / 2 + palm * .020; n1 = unit(np.cross(t3 - t1, goal - t1)); M = rot(t1, n1, 24); X[f'thumb_01_{sd}'] = M; n2 = unit(np.cross(t2 - t1, t3 - t2)); n2 = n2 if n2 @ n1 > 0 else -n2; M = M @ rot(t2, n1, 14); X[f'thumb_02_{sd}'] = M; X[f'thumb_03_{sd}'] = M @ rot(t3, n1, 30)
me = skin.data; names = {g.index: g.name for g in skin.vertex_groups}; hb = skin.vertex_groups[f'hand_{sd}']; n = 0; fing = [g for g in skin.vertex_groups if g.name.endswith('_' + sd) and g.name.startswith(F + ('thumb',))]; fi = {g.index for g in fing}
for v in me.vertices:
    fw = [(names[g.group], g.weight) for g in v.groups if g.group in fi]
    if not fw: continue
    p = v.co.copy(); q = Vector((0, 0, 0)); t = sum(g.weight for g in v.groups)
    for nm, w in fw: q += (X[nm] @ p if nm in X else p) * (w / t)
    s = sum(w for _, w in fw); v.co = q + p * (1 - s / t); n += 1; old = next((g.weight for g in v.groups if g.group == hb.index), 0)
    for g in fing: g.remove([v.index])
    hb.add([v.index], old + s, 'REPLACE')
me.update(); f1, f2 = h('middle_01'), h('hand'); mc = (h('index_01') + h('pinky_01')) / 2
grip = np.array(X[f'middle_02_{sd}'] @ Vector(h('middle_02'))) * .5 + h('middle_01') * .5 + palm * 0; grip = np.mean([np.array(X[f'{f}_02_{sd}'] @ Vector(h(f + '_03'))) for f in F[:3]] + [h(f + '_01') for f in F[:3]], 0)
skin['grip'] = [float(x) for x in grip]; skin['grip_axis'] = [float(x) for x in across]; print('[FIST]', n, 'points; grip', np.round(grip, 3), 'axis', np.round(across, 2), 'palm', np.round(palm, 2)); bpy.ops.wm.save_as_mainfile(filepath=dst)
