"""The two packing crates after the blow (443/7 and 444/7): their own boards, some snapped across, fallen in a heap.

The Props crates are made of whole closed boards on one unique bake, so the smashed crate is cut from them: every board is
rebuilt from its eight corners and its six UV faces, long boards break with a ragged end that follows the grain, and the
pieces are dropped from a burst crate by Blender's rigid bodies. It keeps the crate's material, no new textures.

    blender -b --factory-startup -t 4 --python Props/tools/build_crate_smashed.py -- [--review <folder>]
"""
import json
import math
import sys
from pathlib import Path
from random import Random

import bpy
import numpy as np
from mathutils import Euler, Matrix, Vector

PROPS = Path(__file__).resolve().parents[1]
COLUMNS = 9
STRAY = .27                                            # metres beyond the crate's own sides
CRATES = {'Large': dict(seed=74307, sequence=443), 'Small': dict(seed=48407, sequence=444)}


def boards(name):
    """The boards of LOD0 as (corners[l][w][t], uv[face][a][b], axes), l along the grain."""
    bpy.ops.import_scene.fbx(filepath=str(PROPS / f'Crate_{name}/SM_Crate_{name}_PR.fbx'))
    ob = bpy.data.objects[f'SM_Crate_{name}_PR_LOD0']
    me = ob.data
    keys = {}
    ids = [keys.setdefault(tuple(round(c, 5) for c in (ob.matrix_world @ v.co)), len(keys)) for v in me.vertices]
    points = np.array(list(keys))
    parent = list(range(len(points)))

    def root(i):
        while parent[i] != i:
            i = parent[i]
        return i
    for p in me.polygons:
        a, *rest = [root(ids[v]) for v in p.vertices]
        for b in rest:
            parent[root(b)] = a
    uv = me.uv_layers[0].data
    found = {}
    for p in me.polygons:
        found.setdefault(root(ids[p.vertices[0]]), []).append([(ids[v], tuple(uv[i].uv)) for v, i in zip(p.vertices, p.loop_indices)])
    result = []
    for faces in found.values():
        used = sorted({i for f in faces for i, _ in f})
        assert len(used) == 8, len(used)
        p = points[used]
        size = np.ptp(p, axis=0)
        axes = np.argsort(-size)                       # length, width, thickness
        side = (p[:, axes] > (p[:, axes].max(0) + p[:, axes].min(0)) / 2).astype(int)
        where = {u: tuple(s) for u, s in zip(used, side)}
        assert len(set(where.values())) == 8
        corners = np.zeros((2, 2, 2, 3))
        for u, q in zip(used, p):
            corners[where[u]] = q
        maps = {}
        for f in faces:
            s = np.array([where[i] for i, _ in f])
            axis = next(a for a in range(3) if (s[:, a] == s[0, a]).all())
            rest = [a for a in range(3) if a != axis]
            grid = maps.setdefault((axis, int(s[0, axis])), np.zeros((2, 2, 2)))
            for q, (_, t) in zip(s, f):
                grid[q[rest[0]], q[rest[1]]] = t
        assert len(maps) == 6
        result.append((corners, maps))
    for o in list(bpy.data.objects):
        bpy.data.objects.remove(o)
    return result


def blend(grid, a, b):
    return (grid[0, 0] * (1 - a) + grid[1, 0] * a) * (1 - b) + (grid[0, 1] * (1 - a) + grid[1, 1] * a) * b


def piece(board, start, stop, w0=0., w1=1.):
    """One closed length of a board; start and stop are its ends (0..1 along the grain) at every column across."""
    corners, maps = board
    n = len(start) - 1
    at = lambda l, w, t: blend(corners[:, :, 0], l, w) * (1 - t) + blend(corners[:, :, 1], l, w) * t
    w = np.linspace(w0, w1, n + 1)
    ends = (start, stop)
    verts = [at(ends[e][j], w[j], t) for j in range(n + 1) for e in (0, 1) for t in (0, 1)]
    vid = lambda j, e, t: j * 4 + e * 2 + t
    faces, uvs = [], []

    def add(ids, coords):
        faces.append(ids)
        uvs.append(coords)
    for j in range(n):
        for t in (0, 1):                               # the two broad faces
            add([vid(j, 0, t), vid(j, 1, t), vid(j + 1, 1, t), vid(j + 1, 0, t)],
                [blend(maps[2, t], l, x) for l, x in ((start[j], w[j]), (stop[j], w[j]), (stop[j + 1], w[j + 1]), (start[j + 1], w[j + 1]))])
        for e in (0, 1):                               # the ends, sawn or torn
            add([vid(j, e, 0), vid(j, e, 1), vid(j + 1, e, 1), vid(j + 1, e, 0)],
                [blend(maps[0, e], x, t) for x, t in ((w[j], 0), (w[j], 1), (w[j + 1], 1), (w[j + 1], 0))])
    for j, s in ((0, 0), (n, 1)):                      # the two edges
        add([vid(j, 0, 0), vid(j, 1, 0), vid(j, 1, 1), vid(j, 0, 1)],
            [blend(maps[1, s], l, t) for l, t in ((start[j], 0), (stop[j], 0), (stop[j], 1), (start[j], 1))])
    return np.array(verts), faces, uvs


def tear(rng, at, depth):
    """Where a break crosses each column: long splinters along the grain, not a saw cut."""
    drift = rng.uniform(-.5, .5) * depth
    return np.array([at + drift * (j / COLUMNS - .5) + rng.choice((-1, 1)) * depth * rng.random() ** 2 * .9 for j in range(COLUMNS + 1)])


def snap(board, rng):
    """Two pieces, and now and then a splinter torn out between them."""
    length = np.linalg.norm(board[0][1, 0, 0] - board[0][0, 0, 0])
    at, depth = rng.uniform(.3, .7), min(.12, .055 / length)
    zero, one = np.zeros(COLUMNS + 1), np.ones(COLUMNS + 1)
    gap = .012 / length
    edge = tear(rng, at, depth)
    out = [piece(board, zero, edge - gap), piece(board, edge + gap, one)]
    if rng.random() < .55:
        w = rng.uniform(.05, .7)
        mid = np.linspace(0, 1, 4)
        out.append(piece(board, at - .11 + .05 * abs(mid - .4), at + .1 - .07 * abs(mid - .6), w, w + rng.uniform(.13, .22)))
    return out


def settle(bodies, frames):
    """Runs the rigid bodies and leaves every board where it came to rest."""
    scene = bpy.context.scene
    cache = scene.rigidbody_world.point_cache
    cache.frame_end = frames
    graph = bpy.context.evaluated_depsgraph_get()
    for frame in range(1, frames + 1):
        scene.frame_set(frame)
        if frame == frames - 20:
            before = [ob.evaluated_get(graph).matrix_world.copy() for ob in bodies]
    places = [ob.evaluated_get(graph).matrix_world.copy() for ob in bodies]
    drift = max((a.translation - b.translation).length for a, b in zip(before, places))
    assert drift < .02, drift                       # a splinter may still creep; the picture is a still one
    scene.frame_set(1)
    for ob, m in zip(bodies, places):
        ob.matrix_world = m
    bpy.context.view_layer.update()
    return places


def build(name, seed, sequence, review):
    bpy.ops.wm.read_factory_settings(use_empty=True)
    rng = Random(seed)
    stock = boards(name)
    material = bpy.data.materials.new(f'MI_Crate_{name}')
    scene = bpy.context.scene
    everything = np.concatenate([b[0].reshape(-1, 3) for b in stock])
    middle, top = everything.mean(0), everything[:, 2].max()
    bodies = []
    for board in stock:
        centre = board[0].reshape(-1, 3).mean(0)
        length = np.linalg.norm(board[0][1, 0, 0] - board[0][0, 0, 0])
        lid = centre[2] > top * .9
        whole = [piece(board, np.zeros(2), np.ones(2))]
        for verts, faces, uvs in (snap(board, rng) if length > .5 * .9 and rng.random() < (.75 if lid else .5) else whole):
            own = verts.mean(0)
            me = bpy.data.meshes.new('Board')
            me.from_pydata([tuple(v) for v in verts - own], [], faces)
            layer = me.uv_layers.new(name='UVMap')
            layer.data.foreach_set('uv', np.array(uvs, dtype=np.float32).reshape(-1))
            me.materials.append(material)
            ob = bpy.data.objects.new('Board', me)
            scene.collection.objects.link(ob)
            out = own - middle
            out[2] = 0
            # the burst crate: walls a little apart and folding inwards, the lid on top of them, everything a little turned
            reach = 1.1
            ob.location = Vector((out[0] * reach, out[1] * reach, .03 + own[2] * 1.45 + rng.uniform(0, .02)))
            lean = 0 if lid else -.55
            n = Vector(out).normalized() if Vector(out).length > .05 else Vector((0, 0, 0))
            turn = Matrix.Rotation(lean * n.length, 3, Vector((-n.y, n.x, 0))) if n.length else Matrix.Identity(3)
            ob.rotation_euler = (Euler([rng.uniform(-.13, .13) for _ in range(2)] + [rng.uniform(-.28, .28)]).to_matrix() @ turn).to_euler()
            bodies.append(ob)
    floor = bpy.data.objects.new('Floor', bpy.data.meshes.new('Floor'))
    floor.data.from_pydata([(x, y, z) for x in (-4, 4) for y in (-4, 4) for z in (-1, 1)], [], [(0, 1, 3, 2), (4, 6, 7, 5), (0, 4, 5, 1), (2, 3, 7, 6), (0, 2, 6, 4), (1, 5, 7, 3)])
    floor.location.z = -1                              # a BOX shape is centred on the origin
    scene.collection.objects.link(floor)
    bpy.ops.rigidbody.world_add()
    world = scene.rigidbody_world
    world.substeps_per_frame, world.solver_iterations = 30, 60
    for ob in bodies + [floor]:
        bpy.context.view_layer.objects.active = ob
        bpy.ops.rigidbody.object_add(type='PASSIVE' if ob is floor else 'ACTIVE')
        body = ob.rigid_body
        body.collision_shape = 'BOX' if ob is floor else 'CONVEX_HULL'
        body.friction, body.restitution = .75, .02
        body.use_margin, body.collision_margin = True, .0008
        if ob is not floor:
            x, y, z = ob.dimensions
            body.mass = max(.05, 480 * x * y * z)
            body.linear_damping, body.angular_damping = .3, .5
    settle(bodies, 700)
    # a crate often stands at a wall or beside another: what flew farther than that is swept away, and the rest settles again
    limit = np.ptp(everything, axis=0)[:2] / 2 + STRAY
    strays = [ob for ob in bodies if (abs(np.array([(ob.matrix_world @ v.co)[:2] for v in ob.data.vertices])) > limit).any()]
    swept = len(strays)
    for ob in strays:
        bodies.remove(ob)
        bpy.data.objects.remove(ob)
    places = settle(bodies, 300)
    verts, faces, uvs, names = [], [], [], []
    for ob, m in zip(bodies, places):
        base = len(verts)
        verts.extend(m @ v.co for v in ob.data.vertices)
        faces.extend([base + i for i in p.vertices] for p in ob.data.polygons)
        uvs.extend(tuple(d.uv) for d in ob.data.uv_layers[0].data)
    low = min(v.z for v in verts)
    assert -.006 < low < .004, low
    for ob in bodies + [floor]:
        bpy.data.objects.remove(ob)
    final = f'SM_Crate_{name}_Smashed_PR'
    me = bpy.data.meshes.new(final)
    me.from_pydata([(v.x, v.y, v.z - low) for v in verts], [], faces)
    me.uv_layers.new(name='UVMap').data.foreach_set('uv', np.array(uvs, dtype=np.float32).reshape(-1))
    me.materials.append(material)
    import bmesh
    bm = bmesh.new()
    bm.from_mesh(me)
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    assert all(e.is_manifold for e in bm.edges)
    bm.to_mesh(me)
    bm.free()
    ob = bpy.data.objects.new(final, me)
    scene.collection.objects.link(ob)
    bpy.context.view_layer.update()
    for o in bpy.data.objects:
        o.select_set(o is ob)
    bpy.context.view_layer.objects.active = ob
    folder = PROPS / 'Crate_Smashed'
    # the same settings as props_merge.py, so the heap lies exactly where the crate stood
    bpy.ops.export_scene.fbx(filepath=str(folder / (final + '.fbx')), use_selection=True, apply_unit_scale=True, global_scale=1.0,
                             apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z', bake_space_transform=False, use_triangles=True,
                             mesh_smooth_type='EDGE', use_tspace=False, add_leaf_bones=False, bake_anim=False, path_mode='STRIP',
                             object_types={'MESH'}, colors_type='NONE')
    p = np.array([v.co for v in me.vertices])
    record = dict(name=final, **{'class': 'prop'}, fbx=f'Crate_Smashed/{final}.fbx', material=f'/Game/Dink/Photoreal/Props/MI_Crate_{name}',
                  source=f'Crate_{name}/SM_Crate_{name}_PR.fbx', pieces=len(bodies), swept_away=swept, triangles=len(me.polygons), collision_hulls=0,
                  bounds_min_m=[round(float(x), 3) for x in p.min(0)], bounds_max_m=[round(float(x), 3) for x in p.max(0)],
                  families=[f'{sequence} items/boxes frame 7'])
    print('CRATE', record)
    if review:
        shot(ob, name, Path(review))
    return record


def shot(ob, name, folder):
    scene = bpy.context.scene
    mat = ob.data.materials[0]
    mat.use_nodes = True
    tree = mat.node_tree
    shader = tree.nodes['Principled BSDF']
    image = lambda role, space: (lambda n: (setattr(n, 'image', bpy.data.images.load(str(PROPS / f'Crate_{name}/T_Crate_{name}_PR_{role}.png'))), setattr(n.image.colorspace_settings, 'name', space), n)[-1])(tree.nodes.new('ShaderNodeTexImage'))
    tree.links.new(image('BC', 'sRGB').outputs[0], shader.inputs['Base Color'])
    shader.inputs['Roughness'].default_value = .7
    bpy.ops.mesh.primitive_plane_add(size=8)
    scene.render.engine = 'CYCLES'
    scene.cycles.device, scene.cycles.samples = 'CPU', 48
    sun = bpy.data.objects.new('Sun', bpy.data.lights.new('Sun', 'SUN'))
    sun.data.energy, sun.data.angle, sun.rotation_euler = 4, .03, (.8, 0, -.6)
    scene.collection.objects.link(sun)
    scene.world = bpy.data.worlds.new('Sky')
    scene.world.use_nodes = True
    scene.world.node_tree.nodes['Background'].inputs[0].default_value = (.5, .62, .8, 1)
    cam = bpy.data.objects.new('Cam', bpy.data.cameras.new('Cam'))
    cam.location = (.4, -3.1, 2.1)
    cam.rotation_euler = (Vector((0, 0, .1)) - cam.location).to_track_quat('-Z', 'Y').to_euler()
    cam.data.lens = 50
    scene.collection.objects.link(cam)
    scene.camera = cam
    scene.render.resolution_x, scene.render.resolution_y = 1000, 620
    scene.view_settings.view_transform = 'AgX'
    scene.render.filepath = str(folder / f'crate_{name}.png')
    bpy.ops.render.render(write_still=True)


args = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
where = args[args.index('--review') + 1] if '--review' in args else None
records = [build(name, review=where, **spec) for name, spec in CRATES.items()]
(PROPS / 'Crate_Smashed/manifest.json').write_text(json.dumps(dict(source='Props/tools/build_crate_smashed.py', assets=records), indent=1) + '\n')
print('CRATES OK', len(records))
