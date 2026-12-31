"""One frame of a clip of the shared skeleton as armature-space bone matrices in metres (as extract_walk.py takes them)."""
import bpy, os
STOOP = os.path.join(os.path.dirname(os.path.abspath(__file__)), '../../../Characters/Animations/AnimationPassV1/Export/A_Stoop_Stand.fbx')      # the old man's stance

STAND = STOOP.replace('A_Stoop_Stand', 'A_NpcM_Idle')
WALK = {'NpcM': STOOP.replace('A_Stoop_Stand', 'A_NpcM_Walk'), 'NpcF': STOOP.replace('A_Stoop_Stand', 'A_NpcF_Walk')}      # the walks the game plays


def clip_poses(path, shares):
    """[bone -> matrix] at the `shares` of the clip"""
    old = set(bpy.data.objects); bpy.ops.import_scene.fbx(filepath=path, automatic_bone_orientation=False, use_anim=True); new = [o for o in bpy.data.objects if o not in old]
    ref = next(o for o in new if o.type == 'ARMATURE'); s, e = ref.animation_data.action.frame_range; all_ = []
    for share in shares:
        bpy.context.scene.frame_set(round(s + (e - s) * share)); bpy.context.view_layer.update(); root = ref.matrix_world.translation.copy(); out = {}
        for b in ref.pose.bones:
            m = ref.matrix_world @ b.matrix; q = m.to_quaternion().to_matrix().to_4x4(); q.translation = m.translation - root; out[b.name] = [list(r) for r in q]
        all_.append(out)
    for o in new: bpy.data.objects.remove(o, do_unlink=True)
    return all_
def clip_pose(path, share=0.0): return clip_poses(path, [share])[0]


def walk_steps():
    """twelve steps of the walk the game plays (pose_cache/walk_steps.json: extract_walk.py, from the engine's own clip, not in the repository); without it our own walk"""
    import json
    f = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'pose_cache/walk_steps.json')
    if os.path.exists(f): J = json.load(open(f)); return [J[k] for k in sorted(J)]
    print('[PACK] no pose_cache/walk_steps.json: the skirt is fitted to our own walk'); return clip_poses(WALK['NpcM'], [i / 12 for i in range(12)])
def game_mix(arm, walk, stand, share, posture=True):
    """what the game shows between the stance and a full step (FDinkCreatureAnimProxy): bone rotations mixed in their parents' space, and in the walk's
    share the bend of the stance's spine on top"""
    from mathutils import Matrix, Quaternion
    L = lambda p, b: ((Matrix(p[b.parent.name]).inverted() if b.parent and b.parent.name in p else Matrix()) @ Matrix(p[b.name])).decompose(); out = {}
    rest = {b.name: b.matrix_local for b in arm.data.bones}
    for b in arm.data.bones:      # parents come first
        if b.name not in walk or b.name not in stand: out[b.name] = (Matrix(out[b.parent.name]) @ b.parent.matrix_local.inverted() if b.parent else Matrix()) @ b.matrix_local; continue
        (tw, qw, _), (ts, qs, _) = L(walk, b), L(stand, b); q = qs.slerp(qw, share); t = ts.lerp(tw, share)
        if posture and b.name.startswith(('spine', 'neck', 'head')): q0 = L(rest, b)[1]; q = q @ Quaternion().slerp(q0.inverted() @ qs, share)
        out[b.name] = (out[b.parent.name] if b.parent and b.parent.name in walk else Matrix()) @ Matrix.LocRotScale(t, q, None)
    return {k: [list(r) for r in m] for k, m in out.items()}
