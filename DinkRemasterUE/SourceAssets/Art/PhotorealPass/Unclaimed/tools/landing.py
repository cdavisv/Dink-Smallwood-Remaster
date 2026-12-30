"""How a dying creature comes to lie on the ground (clips_monsters.py, clips_bonca.py): the lowest point of the posed skin, and gravity on single limbs."""
import bpy, math
from mathutils import Matrix, Vector


def lowest(arm, skip=()):
    """height of the lowest point of the posed skin, without the limbs named in skip"""
    ob = min((o for o in bpy.data.objects if o.type == 'MESH' and any(m.type == 'ARMATURE' for m in o.modifiers)), key=lambda o: len(o.data.vertices)); key = (ob.name, tuple(skip))
    if key not in lowest.pts:
        nm = {g.index: g.name for g in ob.vertex_groups}; pts = lowest.pts[key] = []
        for v in ob.data.vertices:
            w = [(nm[g.group], g.weight) for g in v.groups if g.weight > .01 and nm[g.group] in arm.pose.bones]
            if w and not max(w, key=lambda q: q[1])[0].startswith(tuple(skip)): pts.append((v.co.copy(), w))
    M = {pb.name: pb.matrix @ pb.bone.matrix_local.inverted() for pb in arm.pose.bones}; low = 9.0
    for co, w in lowest.pts[key]: low = min(low, sum(k * (M[b][2][0] * co.x + M[b][2][1] * co.y + M[b][2][2] * co.z + M[b][2][3]) for b, k in w) / sum(k for _, k in w))
    return low


lowest.pts = {}


def settle(arm, bone, z, k, most=75.0):
    """Gravity on one link of a chain: it swings in its own upright plane until its far end is at height z. k 0..1: how far it has come down;
    what would be under the ground always comes up to it."""
    pb = arm.pose.bones[bone]; d = pb.tail - pb.head; ln = d.length; flat = Vector((d.x, d.y, 0)); up = Vector((0, 0, 1))
    if ln < 1e-4: return
    if flat.length < 1e-3: flat = Vector((0, 1, 0))
    now = math.asin(max(-1, min(1, d.z / ln))); to = math.asin(max(-1, min(1, (z - pb.head.z) / ln))); a = to - now
    a = max(a, -math.radians(most)) if a > 0 else max(a * k, -math.radians(most) * k)
    ax = flat.normalized().cross(up); h = pb.head.copy(); pb.matrix = Matrix.Translation(h) @ Matrix.Rotation(a, 4, ax) @ Matrix.Translation(-h) @ pb.matrix; bpy.context.view_layer.update()
