"""Non-destructive body-space pose checks in Blender."""
import math

import bpy
from mathutils import Matrix

ARMATURE = bpy.data.objects['Armature'].data
# Body-space degrees. Combine both signs of a nod with a look to either side.
POSES = [(0, 0, 0), (30, 0, 0), (-30, 0, 0), (40, 0, 0), (-40, 0, 0),
         (0, 15, 0), (0, -15, 0), (0, 0, 15), (0, 0, -15),
         (22, 12, 8), (-22, -12, -8), (22, -12, 8), (-22, 12, -8)]


def rotate(pivot, axis, degrees):
    origin = Matrix.Translation(ARMATURE.bones[pivot].head_local)
    return origin @ Matrix.Rotation(math.radians(degrees), 4, axis) @ origin.inverted()


def pose_points(base, weights, yaw, pitch, twist):
    # Apply skinning directly to rest positions. This works even when
    # the coarser meshes are hidden in the scene's current view layer.
    transforms = {}
    for name in ('spine_01', 'spine_02', 'spine_03', 'neck_01', 'head'):
        if name.startswith('spine'):
            mat = rotate(name, 'Z', twist/3)
        else:
            mat = rotate(name, 'Z', yaw/2) @ rotate(name, 'X', pitch/2)
        bone = ARMATURE.bones[name]
        for child in [bone, *bone.children_recursive]:
            transforms[child.name] = transforms.get(child.name, Matrix.Identity(4)) @ mat
    points = [v.copy() for v in base]
    for i, groups in enumerate(weights):
        for name, weight in groups:
            if name in transforms:
                points[i] += ((transforms[name] @ base[i])-base[i])*weight
    return points
