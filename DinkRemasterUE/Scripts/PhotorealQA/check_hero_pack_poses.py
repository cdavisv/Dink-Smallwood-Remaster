"""Test the pack and waist on the assembled Dink in Blender."""

import sys
from itertools import product
from pathlib import Path

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

ART = Path(__file__).resolve().parents[2] / 'SourceAssets/Art'
sys.path.insert(0, str(ART / 'PhotorealPass/Characters/Tools'))
sys.path.insert(0, str(ART / 'Characters/Animations/AnimationPassV1/Tools'))
from clips_locomotion import makers
from garment_fit import pieces
from rig import Rig


def sections(mesh):
    labels = {}
    for slot, vs in pieces(mesh):
        low = min(v.co.z for v in vs)
        top = max(v.co.z for v in vs)
        if slot == 'Outfit':
            if low < 0.4 and top > 0.92:
                key = 'trousers'
            elif top > 1.48:
                key = 'shirt' if low > 1 else 'coat'
            else:
                continue
        elif slot == 'Gear' and 0.97 < low < 0.98 and 1.02 < top < 1.04:
            key = 'belt'
        elif slot == 'Gear' and 0.8 < low < 0.9 and 1 < top < 1.03:
            key = 'tail'
        elif slot == 'Gear' and top > 1.16 and min(abs(v.co.x) for v in vs) < 0.26:
            if top > 1.5:
                key = 'strap'
            elif low < 1.18 and top > 1.4:
                key = 'bag'
            elif low < 1.28 and top > 1.4:
                key = 'flap'
            elif low < 1.2 and 1.32 < top < 1.36:
                key = 'clasp'
            else:
                continue
        else:
            continue
        labels.update({v.index: key for v in vs})
    faces = {k: [] for k in ('strap', 'bag', 'flap', 'clasp', 'coat', 'shirt', 'trousers', 'belt', 'tail')}
    for tri in mesh.loop_triangles:
        key = labels.get(tri.vertices[0])
        if key:
            faces[key].append(tri.vertices[:])
    if not all(faces.values()):
        raise ValueError('Missing garment, harness or pack component')
    return labels, faces


def tree(points, faces):
    return BVHTree.FromPolygons(points, faces, all_triangles=True)


def check_grain(mesh, labels):
    # The outer flap has its own rectangle in the Gear atlas. Check
    # the leather on the exposed side. The hinge and lining compress
    # into the hidden return. Allow for the tapered corners on the lip.
    uv = mesh.uv_layers.active.data
    density = []
    for tri in mesh.loop_triangles:
        if labels.get(tri.vertices[0]) != 'flap':
            continue
        chart = [uv[i].uv * 1024 for i in tri.loops]
        if not all(650 <= p.x <= 816 and 720 <= p.y <= 905 for p in chart):
            continue
        points = [mesh.vertices[i].co * 1000 for i in tri.vertices]
        for j in range(3):
            delta = chart[j] - chart[j - 1]
            if abs(delta.x) < 0.01 and min(points[j].y, points[j - 1].y) > 160:
                density.append(delta.length / (points[j] - points[j - 1]).length)
    if not density or min(density) < 0.3 or max(density) > 1.6:
        raise ValueError(f'{mesh.name} stretched pack leather or missing flap UVs')


def check(obj, rig, clips):
    mesh = obj.data
    labels, faces = sections(mesh)
    check_grain(mesh, labels)
    builds = ('Basis', 'Physique_Scrawny', 'Physique_Brawny')
    for name in builds:
        base = [v.co.copy() for v in mesh.shape_keys.key_blocks[name].data]
        trees = {k: tree(base, fs) for k, fs in faces.items()}
        # The hinge tucks inside the bag at the back. The outer face
        # and turned edges must clear the sack, including at the crest.
        for a, b in trees['flap'].overlap(trees['bag']):
            if min(mesh.vertices[i].co.y for i in faces['flap'][a]) > 0.16:
                raise ValueError(f'{obj.name} {name} flap split')
        for x, y in [
            ('flap', 'clasp'),
            ('strap', 'coat'),
            ('trousers', 'coat'),
            ('belt', 'coat'),
            ('tail', 'coat'),
        ]:
            if trees[x].overlap(trees[y]):
                raise ValueError(f'{obj.name} {name} {x} intersects {y}')
        for sign in (-1, 1):
            for label in ('clasp', 'strap'):
                contact = trees[label].overlap(trees['bag'])
                if not any(base[faces[label][i][0]].x * sign > 0 for i, j in contact):
                    raise ValueError(f'{obj.name} detached {label}')
    # Under the arm the sleeve can rest against the harness. Check
    # the exposed leather above that zone separately against the shirt.
    exposed = [face for face in faces['strap'] if min(mesh.vertices[i].co.z for i in face) > 1.34]
    if not exposed:
        raise ValueError('Missing upper harness')
    links = {
        i: [(obj.vertex_groups[g.group].name, g.weight) for g in mesh.vertices[i].groups]
        for i, key in labels.items()
        if key in ('strap', 'coat', 'shirt', 'trousers', 'belt', 'tail')
    }
    count = 0
    errors = {}
    # Also stress the opposite combinations. The runtime blends the
    # locomotion sets as the hero grows, independently of the morphs.
    for spec, shape in product(('Timid', 'Confident'), builds):
        base = [v.co.copy() for v in mesh.shape_keys.key_blocks[shape].data]
        pts = base.copy()
        for action in ['Idle', 'Walk', 'Run']:
            name = f'{action}_{spec}'
            poses = clips[name]
            for frame, pose in enumerate(poses):
                tr = {k: pose.W(k) @ v.inverted() for k, v in rig.rest.items()}
                for i, groups in links.items():
                    pts[i] = sum((w * (tr[k] @ base[i]) for k, w in groups), Vector())
                coat = tree(pts, faces['coat'])
                for part, a, b in [
                    ('coat', coat, tree(pts, faces['strap'])),
                    ('shirt', tree(pts, exposed), tree(pts, faces['shirt'])),
                    ('hem', coat, tree(pts, faces['trousers'])),
                    ('belt', coat, tree(pts, faces['belt'])),
                    ('tail', coat, tree(pts, faces['tail'])),
                ]:
                    hits = a.overlap(b)
                    if hits:
                        errors.setdefault((shape, name, part), []).append((frame, len(hits)))
                count += 1
    print(obj.name, count, 'motion samples', errors, flush=True)
    return errors


if __name__ == '__main__':
    arm = bpy.data.objects['Armature'].data
    rig = Rig((b.name, b.parent.name if b.parent else None, b.matrix_local) for b in arm.bones)
    bank = makers(rig)
    clips = {
        k: bank[k]()['poses']
        for k in bank
        if k.startswith(('Idle_', 'Walk_', 'Run_')) and k.endswith(('Timid', 'Confident'))
    }
    if len(clips) != 6 or not all(clips.values()):
        raise ValueError('Expected both sets of three Dink clips')
    failures = [check(bpy.data.objects[f'SK_Dink_Photoreal_LOD{level}'], rig, clips) for level in range(4)]
    if any(failures):
        raise ValueError('Pack or hem intersects clothing in motion')
