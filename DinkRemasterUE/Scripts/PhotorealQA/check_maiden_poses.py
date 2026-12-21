"""Run inside Blender with the assembled Maiden .blend open. No pose is saved."""
import math

from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from character_poses import POSES, pose_points


def measure(obj):
    mesh = obj.data
    faces = dict(Hair=[], Outfit=[], Gear=[])
    slots = [m.name.split('_PR_')[-1].split('.')[0] for m in mesh.materials]
    for f in mesh.polygons:
        tag = slots[f.material_index]
        if tag in faces and f.center.z > .9:  # exclude boots and lower skirt
            assert len(f.vertices) == 3
            faces[tag].append(f.vertices[:])
    assert all(faces.values())
    # The waist sits at the low-V edge of the skirt island. Only the
    # pleats occupy this part of the atlas at belt height. Include
    # both ends of every island seam in the check.
    uv = mesh.uv_layers.active.data
    band = [uv[i].uv.y for f in mesh.polygons if slots[f.material_index] == 'Outfit'
            for i in f.loop_indices if 1.01 < mesh.vertices[mesh.loops[i].vertex_index].co.z < 1.08
            and uv[i].uv.y < .06]
    if not band or min(band) < .020:
        raise ValueError(f'{obj.name}, waist samples the old baked belt shadow')
    weights = [[(obj.vertex_groups[g.group].name, g.weight) for g in v.groups] for v in mesh.vertices]
    base = [v.co.copy() for v in mesh.vertices]
    for pose in POSES:
        points = pose_points(base, weights, *pose)
        tree = {key: BVHTree.FromPolygons(points, fs, all_triangles=True) for key, fs in faces.items()}
        for target in ('Hair', 'Gear'):
            crossing = tree['Outfit'].overlap(tree[target])
            if crossing:
                raise ValueError(f'{obj.name}, {pose}, {len(crossing)} {target} / outfit triangle crossings')
        if pose == (0, 0, 0):
            # A separated bodice and skirt can expose the background
            # even when neither piece crosses the leather.
            for degree in range(360):
                theta = math.radians(degree)
                ray = Vector((math.cos(theta), math.sin(theta), 0))
                for mm in range(1010, 1091, 2):
                    origin = Vector((0, -.048, mm/1000))
                    if all(tree[tag].ray_cast(origin, ray, .30)[0] is None for tag in ('Outfit', 'Gear')):
                        raise ValueError(f'{obj.name}, open waist at {degree} degrees and {mm} mm')
    print(f'[PR] {obj.name} passed {len(POSES)} poses and the waist sweep')


for lod in range(4):
    measure(bpy.data.objects[f'SK_Maiden_Photoreal_LOD{lod}'])
