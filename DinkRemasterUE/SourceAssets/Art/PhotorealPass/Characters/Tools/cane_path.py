"""Where a cane sits in the closed hand (hand_grip.py), so that it stands on the ground beside him in the stance he keeps in the game
(AN_Stoop_Stand: bent over it, the thumb side of the fist up): points of its axis on the rig at rest, for robe_build.py.
    blender -b --python cane_path.py -- <head with grip.blend> <cane.json>
It is rigid on the hand; when he walks the arm is held as in the stance (bind_people_classes.py WALK_POSTURE `hold`)."""
import bpy, sys, os, json
import numpy as np
from mathutils import Vector
T = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, T); os.chdir(T)
from prlib import *
from clip_pose import clip_pose, STOOP
a = sys.argv[sys.argv.index('--') + 1:]; bpy.ops.wm.open_mainfile(filepath=a[0]); arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); s = bpy.data.objects['Skin']; g, ax = Vector(s['grip']), Vector(s['grip_axis']); poses = [clip_pose(STOOP, t) for t in (0, .3, .5, .7)]; arm.data.pose_position = 'POSE'
def M(p): apply_world_pose(arm, p); bpy.context.view_layer.update(); pb = arm.pose.bones['hand_r']; return arm.matrix_world @ pb.matrix @ pb.bone.matrix_local.inverted()
I = M(poses[0]); G = I @ g; X = (I.to_3x3() @ ax).normalized(); up = X if X.z > 0 else -X; print('[CANE] grip in the stance', np.round(G, 3), 'axis', np.round(up, 2))
# a gnarled stick: a knob over the fist, straight through it, then down to a foot a little ahead of him and outwards
foot = Vector((G.x - .035, G.y - .075, .004)); P = [G + up * t for t in (.098, .085, .062, .035, 0, -.035, -.06)]; q = P[-1]
way = [q.lerp(foot, t) for t in np.linspace(.08, 1, 14)]; lead = -up * (q - foot).length      # leaves the hand along its axis, then swings into the line to the foot
for i, t in enumerate(np.linspace(.08, 1, 14)): c = (1 - t) ** 3; way[i] = way[i] + (q + lead * t * .5 - q.lerp(foot, t * .5)) * c * min(1, t * 6) + Vector((.006 * np.sin(6 * t + .5), .006 * np.sin(8 * t), 0)) * (t < 1) * min(1, t * 3)
P += way; inv = I.inverted(); json.dump([list(inv @ p) for p in P], open(a[1], 'w')); print('[CANE] length', round(sum((P[i + 1] - P[i]).length for i in range(len(P) - 1)), 3))
for i, p in enumerate(poses): print('[CANE] foot in the stance at', i, np.round((M(p) @ inv) @ P[-1], 3))
