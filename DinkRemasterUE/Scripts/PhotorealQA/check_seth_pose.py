"""Check the animated shoulder straps and glove in Seth's crossed-arm pose."""

import sys
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ART = Path(__file__).resolve().parents[2] / 'SourceAssets/Art'
sys.path.insert(0, str(ART / 'Characters/Animations/AnimationPassV1/Tools'))
sys.path.insert(0, str(ART / 'PhotorealPass/Characters/Tools'))
from clips_people import seth_pose
from garment_fit import pieces
from rig import Rig


def sections(mesh):
    parts = {}
    for slot, vertices in pieces(mesh):
        if slot not in ('Outfit', 'Gear', 'Skin'):
            continue
        top = max(v.co.z for v in vertices)
        if slot == 'Gear' and top > 1.48:
            key = 'strap'
        elif slot == 'Outfit' and top > 1.48:
            key = 'coat' if min(v.co.z for v in vertices) < 1.0 else 'shirt'
        elif slot == 'Skin' and min(abs(v.co.x) for v in vertices) > 0.35:
            key = 'glove'
        else:
            continue
        parts.update({v.index: key for v in vertices})
    faces = {k: [] for k in ('strap', 'shirt', 'coat', 'glove')}
    for tri in mesh.loop_triangles:
        key = parts.get(tri.vertices[0])
        if key:
            # Below this point the straps sit under the moving upper arms
            # and pass through the coat where they connect to the pack.
            if key == 'strap' and tri.center.z < 1.36:
                continue
            faces[key].append(tri.vertices[:])
    if not all(faces.values()):
        raise ValueError('Missing hand, shirt, coat or shoulder straps')
    return parts, faces


def check():
    arm = bpy.data.objects['Armature'].data
    rig = Rig((b.name, b.parent.name if b.parent else None, b.matrix_local) for b in arm.bones)
    obj = bpy.data.objects['SK_Seth_Photoreal_LOD0']
    mesh = obj.data
    parts, faces = sections(mesh)
    weights = {
        i: [(g.weight, obj.vertex_groups[g.group].name) for g in mesh.vertices[i].groups] for i in parts
    }
    base = [v.co.copy() for v in mesh.vertices]
    pts = base.copy()
    poses = seth_pose(rig)['poses']
    # Include the outside of the rolled leather edge in the gap measurement.
    # A strap can miss the shirt completely and still float over the collar.
    shoulder = [i for i, key in parts.items() if key == 'strap' and base[i].z > 1.39 and base[i].y < 0.09]
    if not shoulder:
        raise ValueError('No shoulder samples')
    largest = 0
    for frame, pose in enumerate(poses):
        transforms = {k: pose.W(k) @ rest.inverted() for k, rest in rig.rest.items()}
        for i, groups in weights.items():
            pts[i] = sum((w * (transforms[k] @ base[i]) for w, k in groups), Vector())
        trees = {k: BVHTree.FromPolygons(pts, fs, all_triangles=True) for k, fs in faces.items()}
        for outside in ('glove', 'strap'):
            for layer in ('coat', 'shirt'):
                if trees[outside].overlap(trees[layer]):
                    raise ValueError(f'Frame {frame} {outside} intersects {layer}')
        gap = max(min(trees[k].find_nearest(pts[i])[3] for k in ('coat', 'shirt')) for i in shoulder)
        largest = max(largest, gap)
        if gap > 0.016:
            raise ValueError(f'Frame {frame} strap floats {gap * 1000:.2f} mm above shoulder')
    print(f'[PR] Maximum gap including leather thickness {largest * 1000:.2f} mm')
    print(f'[PR] Seth passed {len(poses)} crossed-arm samples')


if __name__ == '__main__':
    check()
