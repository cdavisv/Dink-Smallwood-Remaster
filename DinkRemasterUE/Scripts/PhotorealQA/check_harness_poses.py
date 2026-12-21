"""Measure the fitted Milder and Soldier harness on the shared Blender body."""

import sys
from math import cos, sin
from pathlib import Path

import bpy
from mathutils import Matrix, Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from character_poses import ARMATURE, POSES, pose_points, rotate

SKIN, VEST, COLLAR, STRAP, DOME, UPPER, LOWER, BAND, LINING = range(9)
ARMS = ('upperarm_l', 'upperarm_r')


def transforms(pose):
    if isinstance(pose, int):
        # Rotate both arms toward the body, then swing in opposition.
        return {
            name: rotate(name, 'X', sign * pose) @ rotate(name, 'Y', sign * 22)
            for name, sign in zip(ARMS, (1, -1))
        }
    mat = Matrix.Identity(4)
    for bone in ('spine_01', 'spine_02', 'spine_03'):
        mat @= rotate(bone, 'Z', pose[2] / 3)
    return dict.fromkeys(ARMS, mat)


def swing(base, weights, motion):
    bones = {
        child.name: mat
        for name, mat in motion.items()
        for child in [ARMATURE.bones[name], *ARMATURE.bones[name].children_recursive]
    }
    points = [p.copy() for p in base]
    for i, groups in enumerate(weights):
        for name, weight in groups:
            if name in bones:
                points[i] += ((bones[name] @ base[i]) - base[i]) * weight
    return points


def clearance(trees, motion):
    # The turned edges intentionally seat inside the arm. Cast along
    # the visible arc of steel, including both transitions between plates.
    margins = []
    for name, matrix in motion.items():
        start = matrix @ ARMATURE.bones[name].head_local
        end = matrix @ ARMATURE.bones[name.replace('upper', 'lower')].head_local
        axis = (end - start).normalized()
        up = matrix.to_3x3() @ Vector((0, 0, 1))
        up = (up - axis * up.dot(axis)).normalized()
        forward = axis.cross(up)
        for s in range(10, 152, 7):
            for i in range(-6, 7):
                ray = up * cos(i * 0.24) + forward * sin(i * 0.24)
                origin = start + axis * (s * 0.001) + ray * 0.155
                skin, *metal = [trees[k].ray_cast(origin, -ray, 0.145)[3] for k in (SKIN, DOME, UPPER, LOWER)]
                depth = min((hit for hit in metal if hit is not None), default=0.155)
                margins.append((0.155 if skin is None else skin) - depth)
    return min(margins)


def check(obj):
    mesh = obj.data
    faces = {i: [] for i in range(9)}
    attr = mesh.attributes['harness_piece'].data
    for tri in mesh.loop_triangles:
        tag = attr[tri.polygon_index].value
        if tag or (tri.material_index == 0 and 1.10 < tri.center.z < 1.65):
            faces[tag].append(tri.vertices[:])
    if not all(faces.values()):
        raise ValueError(obj.name + ' missing harness panel or arm')
    base = [v.co.copy() for v in mesh.vertices]
    weights = [[(obj.vertex_groups[g.group].name, g.weight) for g in v.groups] for v in mesh.vertices]
    poses = [*POSES, -45, -28, 28, 45]
    closest = 1.0
    for pose in poses:
        motion = transforms(pose)
        pts = swing(base, weights, motion) if isinstance(pose, int) else pose_points(base, weights, *pose)
        trees = {k: BVHTree.FromPolygons(pts, fs, all_triangles=True) for k, fs in faces.items()}
        for a, b in ((STRAP, SKIN), (DOME, UPPER), (UPPER, LOWER)):
            if trees[a].overlap(trees[b]):
                raise ValueError(f'{obj.name} {pose} panels {a} and {b} intersect')
        for key in (VEST, COLLAR, STRAP, DOME, UPPER, LOWER, BAND, LINING):
            for i, j in trees[key].overlap(trees[key]):
                if i < j and set(faces[key][i]).isdisjoint(faces[key][j]):
                    raise ValueError(f'{obj.name} {pose} panel {key} crosses itself')
        margin = clearance(trees, motion)
        if margin < 0.003:
            raise ValueError(
                f'{obj.name} {pose} missing steel or exposed skin, clearance {margin * 1000:.1f} mm'
            )
        closest = min(closest, margin)
    print(f'[PR] {obj.name} passed {len(poses)} poses, minimum sampled clearance {1000 * closest:.1f} mm')


if __name__ == '__main__':
    for level in range(4):
        check(bpy.data.objects[f'SK_Milder_Photoreal_LOD{level}'])
