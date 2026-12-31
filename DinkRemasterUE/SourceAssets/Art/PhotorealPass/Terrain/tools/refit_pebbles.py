"""Rebuild the two stone LODs from their original, atlas-mapped Blender meshes."""
import json
import os
from pathlib import Path

import bmesh
import bpy
from mathutils.bvhtree import BVHTree
from mathutils import Vector

TERRAIN = Path(__file__).resolve().parents[1]
OUT = TERRAIN / 'Scatter'
# Reserve more of the budget for the large, round stone in beach D.
BUDGET = {'BeachPebbles': (1150, 1360, 1440, 1150), 'Pebbles': (960, 1310, 1440)}


def stones(bm):
    todo = set(bm.verts)
    groups = []
    while todo:
        stack = [min(todo, key=lambda v: v.index)]
        group = []
        while stack:
            v = stack.pop()
            if v in todo:
                todo.remove(v)
                group.append(v)
                stack.extend(e.other_vert(v) for e in v.link_edges)
        groups.append(group)
    return groups


def bounds(group):
    return tuple(Vector(fn(v.co[k] for v in group) for k in range(3)) for fn in (min, max))


def prepare(source, beach):
    bm = bmesh.new()
    bm.from_mesh(source)
    boxes = [bounds(group) for group in stones(bm)]
    # Weld the slivers left where the sand plane clipped the original stones.
    bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=.00019)
    bmesh.ops.dissolve_degenerate(bm, edges=list(bm.edges), dist=.00005)
    rim = [e for e in bm.edges if e.is_boundary]
    if rim:
        bmesh.ops.holes_fill(bm, edges=rim)
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    if beach:
        # Relax the ridges but keep the cut edge on the sand.
        for _ in range(2):
            upper = [v for v in bm.verts if v.co.z > .0002]
            bmesh.ops.smooth_vert(bm, verts=upper, factor=.48, use_axis_x=True, use_axis_y=True, use_axis_z=True)
    data = bpy.data.meshes.new('Stone blank')
    bm.to_mesh(data)
    bm.free()
    data.materials.append(source.materials[0])
    return data, boxes


def finish(mesh, boxes):
    bm = bmesh.new()
    bm.from_mesh(mesh)
    # Both levels use the same individual stone footprints and crown heights.
    remaining = list(boxes)
    for group in stones(bm):
        low, high = bounds(group)
        box = min(remaining, key=lambda pair: (pair[0]+pair[1]-low-high).length_squared)
        remaining.remove(box)
        for v in group:
            for k in range(3):
                t = (v.co[k]-low[k]) / (high[k]-low[k])
                v.co[k] = box[0][k] + t*(box[1][k]-box[0][k])
            if v.co.z < .00045:
                v.co.z = 0
    if remaining:
        raise ValueError('Lost stone')
    for face in bm.faces:
        face.smooth = any(v.co.z for v in face.verts)
    for edge in bm.edges:
        if not edge.is_contiguous:
            raise ValueError('Open or twisted stone')
        edge.smooth = all(face.smooth for face in edge.link_faces)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    triangles = [tuple(face.vertices) for face in mesh.polygons]
    tree = BVHTree.FromPolygons([v.co for v in mesh.vertices], triangles, all_triangles=True)
    for a, b in tree.overlap(tree):
        if a < b and set(triangles[a]).isdisjoint(triangles[b]):
            raise ValueError(f'{mesh.name} overlapping faces {a}, {b}')


def portable_paths(path):
    # Blender's STRIP mode still writes absolute source and media paths.
    # Keep binary FBX string lengths and record offsets intact. Extra current
    # directory components resolve to the same file on Windows and Linux.
    prefix = (str(path.parent) + os.sep).encode()
    data = path.read_bytes()
    for name in (path.parent.glob('Scatter_*.blend'), (path.parent/'Textures').glob('T_Scatter_*.png')):
        for item in name:
            original = prefix + item.name.encode()
            if original not in data:
                continue
            relative = item.relative_to(path.parent).as_posix().encode()
            padding = len(original) - len(relative)
            if padding < 2:
                raise ValueError('FBX directory path too short')
            replacement = b'./'*(padding//2) + b'/'*(padding%2) + relative
            data = data.replace(original, replacement)
    if prefix in data:
        raise ValueError('Unexpected source path in export')
    path.write_bytes(data)


def rebuild(name, target, beach):
    lo, far = [bpy.data.objects[name+'_LOD'+str(i)] for i in range(2)]
    backup = 'Baked_'+lo.name
    source = bpy.data.meshes.get(backup)
    if source is None:
        source = lo.data.copy()
        source.name = backup
        source.use_fake_user = True
    blank, boxes = prepare(source, beach)
    bpy.ops.object.select_all(action='DESELECT')
    for obj, count in ((lo, target), (far, round(target*.42))):
        old = obj.data
        obj.data = blank.copy()
        if not old.users:
            bpy.data.meshes.remove(old)
        obj.data.name = obj.name
        obj.select_set(True)
        bpy.context.view_layer.objects.active = obj
        if beach:
            sub = obj.modifiers.new('Water worn surfaces', 'SUBSURF')
            sub.levels = 1
            sub.uv_smooth = 'NONE'
            bpy.ops.object.modifier_apply(modifier=sub.name)
        obj.data.calc_loop_triangles()
        mod = obj.modifiers.new('Surface detail', 'DECIMATE')
        mod.ratio = min(1, count/len(obj.data.loop_triangles))
        mod.use_collapse_triangulate = True
        bpy.ops.object.modifier_apply(modifier=mod.name)
        finish(obj.data, boxes)
        obj.select_set(False)
    bpy.data.meshes.remove(blank)
    lo.select_set(True)
    far.select_set(True)
    bpy.context.view_layer.objects.active = lo
    bpy.ops.export_scene.fbx(filepath=str(OUT/(name+'.fbx')), use_selection=True, apply_unit_scale=True,
                             global_scale=1.0, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             bake_space_transform=False, use_triangles=True, mesh_smooth_type='FACE', use_tspace=False,
                             add_leaf_bones=False, bake_anim=False, path_mode='STRIP', object_types={'MESH'})
    portable_paths(OUT/(name+'.fbx'))
    uv = [x for loop in lo.data.uv_layers.active.data for x in loop.uv]
    return dict(lod0_triangles=len(lo.data.polygons), lod1_triangles=len(far.data.polygons),
                checks=dict(non_manifold_edges=0, uv_min=round(min(uv),4), uv_max=round(max(uv),4)))


def update(path, changes):
    rows = json.loads(path.read_text())
    manifest = isinstance(rows, dict)
    notes = json.loads((TERRAIN/'tools/scatter_notes.json').read_text())
    for row in rows['scatter_meshes'] if manifest else rows:
        if row['name'] in changes:
            row.update(changes[row['name']])
            if manifest:
                family = row['name'].split('_')[1]
                for key in ('review', 'known_weaknesses'):
                    row[key] = notes[family][key]
    path.write_text(json.dumps(rows, indent=1, ensure_ascii=False) + ('\n' if path.read_text().endswith('\n') else ''))


if __name__ == '__main__':
    changes = {}
    for family, budgets in BUDGET.items():
        scene = OUT/f'Scatter_{family}.blend'
        bpy.ops.wm.open_mainfile(filepath=str(scene))
        for letter, budget in zip('ABCD', budgets):
            name = f'SM_{family}_{letter}'
            changes[name] = rebuild(name, budget, family == 'BeachPebbles')
        bpy.ops.wm.save_as_mainfile(filepath=str(scene), compress=True)
        update(OUT/f'scatter_{family}.json', changes)
    update(TERRAIN/'manifest.json', changes)
