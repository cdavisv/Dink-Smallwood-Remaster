"""Open either fitted Merchant or Peasant in Blender and check all four levels."""
from collections import Counter
from pathlib import Path
import sys

import bpy
from mathutils.bvhtree import BVHTree

QA = Path(__file__).resolve().parent
sys.path.insert(0, str(QA))
sys.path.insert(0, str(QA.parents[1]/'SourceAssets/Art/PhotorealPass/Characters/Tools'))
from character_poses import POSES, pose_points
from townsfolk_fit import sections, pieces


def check_roll(obj, triangles):
    edges = Counter(edge for f in triangles for edge in f.edge_keys)
    if not edges or set(edges.values()) != {2}:
        raise ValueError(obj.name+' open collar')
    # Divergence theorem. The original scarf was wound inside out.
    volume = sum(t.center.dot(t.normal)*t.area for t in triangles)/3
    if volume <= 0 or min(t.area for t in triangles) <= 1e-10:
        raise ValueError(obj.name+' inverted or collapsed collar')


def measure(obj, name):
    mesh = obj.data
    parts = sections(obj, name)
    parts['skin'] = next(vs for slot, vs in pieces(mesh) if slot == 'Skin' and max(v.co.z for v in vs) > 1.60)
    owner = {v.index: k for k, vs in parts.items() for v in vs}
    faces = {k: [] for k in parts}
    roll = []
    for tri in mesh.loop_triangles:
        key = owner.get(tri.vertices[0])
        if key and tri.center.z > 1.24:
            faces[key].append(tri.vertices[:])
            if key == 'collar':
                roll.append(tri)
    assert all(faces.values())
    check_roll(obj, roll)
    base = [v.co.copy() for v in mesh.vertices]
    weights = [[(obj.vertex_groups[g.group].name, g.weight) for g in v.groups] for v in mesh.vertices]
    separate = [('collar', 'skin'), ('outer', 'skin'), ('shirt', 'skin')]
    joined = [('collar', 'outer')]
    if name == 'Peasant':
        separate.extend([('long', 'outer'), ('short', 'outer'), ('long', 'shirt'),
                         ('short', 'shirt'), ('long', 'short')])
        joined = [('collar', 'long'), ('collar', 'short')]
    for pose in POSES:
        pts = pose_points(base, weights, *pose)
        tree = {k: BVHTree.FromPolygons(pts, fs, all_triangles=True) for k, fs in faces.items()}
        for a, b in separate + joined:
            touching = bool(tree[a].overlap(tree[b]))
            if touching != ((a, b) in joined):
                issue = 'intersection' if touching else 'detached'
                raise ValueError(f'{obj.name} {pose} {a} / {b} {issue}')
        for key in ('collar', 'outer'):
            # Check the new fold only on the vest. The centre-back
            # tailoring includes overlapping panels away from the armholes.
            for i, j in tree[key].overlap(tree[key]):
                if i >= j:
                    continue
                a, b = faces[key][i], faces[key][j]
                if set(a).intersection(b):
                    continue
                if name == 'Peasant' and key == 'outer' and all(abs(base[k].x) < .155 for k in a+b):
                    continue
                raise ValueError(f'{obj.name} {pose} {key} crosses itself at {a}, {b}')
    print(f'[PR] {obj.name} passed {len(POSES)} poses and closed roll check')


if __name__ == '__main__':
    name, = [k for k in ('Merchant', 'Peasant') if f'SK_{k}_Photoreal_LOD0' in bpy.data.objects]
    for lod in range(4):
        measure(bpy.data.objects[f'SK_{name}_Photoreal_LOD{lod}'], name)
