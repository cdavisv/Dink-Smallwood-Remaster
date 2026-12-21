"""Measure body detail and the crest on each assembled Seth mesh in Blender."""

from collections import Counter

import bpy
from mathutils.bvhtree import BVHTree

SLOTS = ('Skin', 'Eyes', 'Hair', 'Outfit', 'Gear')


def surface(mesh, slot):
    return [tri for tri in mesh.loop_triangles if tri.material_index == slot]


def errors_mm(mesh, slot, samples):
    # Use same-material nearest points. A lock of hair cannot stand in
    # for a missing part of an ear, and a sleeve cannot replace a hand.
    faces = [tri.vertices[:] for tri in surface(mesh, slot)]
    tree = BVHTree.FromPolygons([v.co for v in mesh.vertices], faces, all_triangles=True)
    return sorted(tree.find_nearest(point)[3] * 1000 for point in samples)


def layers(mesh):
    layer = mesh.attributes['hl'].data
    return Counter(round(layer[t.vertices[0]].value) for t in surface(mesh, SLOTS.index('Hair')))


def check():
    meshes = [bpy.data.objects[f'SK_Seth_Photoreal_LOD{n}'].data for n in range(4)]
    groom = layers(meshes[0])
    for level, mesh in enumerate(meshes):
        if [m.name for m in mesh.materials] != ['MI_Seth_PR_' + k for k in SLOTS]:
            raise ValueError(f'LOD{level} material layout')
        hair = layers(mesh)
        if any(not hair[k] or hair[k] != groom[k] for k in (1, 4)):
            raise ValueError(f'LOD{level} lost scalp, eyebrows or eyelashes')
        if level >= 2 and (hair[2] or hair[5] or hair[3] < groom[3] * 0.45):
            raise ValueError(f'LOD{level} unexpected crest layers')
    for slot, part in enumerate(SLOTS):
        if part == 'Hair':
            continue
        samples = [t.center.copy() for t in surface(meshes[0], slot)]
        for level, mesh in enumerate(meshes[1:], 1):
            errors = errors_mm(mesh, slot, samples)
            high = errors[int(0.95 * len(errors))]
            print(f'[PR] {part} LOD{level} samples {len(errors)} p95 {high:.2f} max {errors[-1]:.2f} mm')
            if high > 4 or errors[-1] > 10:
                raise ValueError(f'LOD{level} lost {part} detail')


if __name__ == '__main__':
    check()
