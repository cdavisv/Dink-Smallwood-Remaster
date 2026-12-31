"""Pictures of the seventeen things Dink can carry, for the pack page and the armed slots (Content/Dink/Data/Presentation/items.csv).
Each keeps the composition of its 1997 picture (graphics/inter/menu/item-w, item-m) and shows the remaster's own model. Blades, limbs and
hafts are shortened so that they read at 40 pixels. item_icons_finish.py adds the fire and writes the final T_Item_*.png.
  blender -b --python item_icons_render.py -- [name ...]        writes _raw/<name>.png"""
import math
import sys
from pathlib import Path

import bmesh
import bpy
from mathutils import Matrix, Vector

HERE = Path(__file__).resolve().parent
PASS = HERE.parent
RAW = HERE / '_raw'
SIZE = 512
FACING = -45     # the bow's grip and the arrow's head to the upper right


def begin():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    s = bpy.context.scene
    s.render.engine = 'CYCLES'
    s.cycles.device = 'CPU'
    s.cycles.samples = 96
    s.cycles.use_denoising = True
    s.render.threads_mode, s.render.threads = 'FIXED', 8
    s.render.film_transparent = True
    s.render.resolution_x = s.render.resolution_y = SIZE
    s.render.image_settings.color_mode = 'RGBA'
    s.view_settings.view_transform = 'Standard'
    w = s.world = bpy.data.worlds.new('w')
    w.use_nodes = True
    n, l = w.node_tree.nodes, w.node_tree.links
    # A soft box above and a dark floor: metal has something to show.
    ramp, sep, geo = n.new('ShaderNodeValToRGB'), n.new('ShaderNodeSeparateXYZ'), n.new('ShaderNodeTexCoord')
    l.new(geo.outputs['Generated'], sep.inputs[0])
    l.new(sep.outputs['Y'], ramp.inputs[0])
    ramp.color_ramp.elements[0].color = (.10, .10, .12, 1)
    ramp.color_ramp.elements[1].color = (.95, .97, 1, 1)
    ramp.color_ramp.elements[1].position = .85
    l.new(ramp.outputs[0], n['Background'].inputs[0])
    n['Background'].inputs[1].default_value = .75


def take(blend, name):
    with bpy.data.libraries.load(str(PASS / blend)) as (src, dst):
        dst.objects = [name]
    o = dst.objects[0]
    bpy.context.scene.collection.objects.link(o)
    o.hide_render = False
    o.parent = None
    for m in list(o.modifiers):
        if m.type == 'ARMATURE':
            continue
    bpy.context.view_layer.update()
    return o


def warp(o, fn):
    m = o.matrix_world.copy()
    o.data = o.data.copy()
    for v in o.data.vertices:
        v.co = fn(m @ v.co)
    o.matrix_world = Matrix()


def material(name, colour, rough=.5, metal=0., glow=0.):
    m = bpy.data.materials.new(name)
    m.use_nodes = True
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Base Color'].default_value = (*colour, 1)
    b.inputs['Roughness'].default_value = rough
    b.inputs['Metallic'].default_value = metal
    if glow:
        b.inputs['Emission Color'].default_value = (*colour, 1)
        b.inputs['Emission Strength'].default_value = glow
    return m


def shoot(name, objects, look=(0, 0, -1), up=(0, 1, 0), margin=1.06, key=1.):
    """Orthographic, fitted to the objects, lit from the upper left with a rim from the right."""
    look, up = Vector(look).normalized(), Vector(up)
    right = look.cross(up).normalized()
    up = right.cross(look).normalized()
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    pts = []
    for o in objects:
        e = o.evaluated_get(deps)
        mesh = e.to_mesh()
        pts += [o.matrix_world @ v.co for v in mesh.vertices]
        e.to_mesh_clear()
    xs, ys, zs = ([p.dot(a) for p in pts] for a in (right, up, look))
    span = max(max(xs) - min(xs), max(ys) - min(ys)) * margin
    mid = right * (max(xs) + min(xs)) / 2 + up * (max(ys) + min(ys)) / 2 + look * (max(zs) + min(zs)) / 2
    frame = Matrix((right, up, -look)).transposed().to_4x4()
    cam = bpy.data.objects.new('cam', bpy.data.cameras.new('cam'))
    cam.data.type, cam.data.ortho_scale = 'ORTHO', span
    cam.data.clip_start, cam.data.clip_end = span * .01, span * 20
    cam.matrix_world = Matrix.Translation(mid - look * span * 5) @ frame
    s = bpy.context.scene
    s.collection.objects.link(cam)
    s.camera = cam
    for at, size, power in (((-1.1, 1.3, 1.6), 1.1, 62), ((1.7, .2, .5), .8, 34), ((.2, -1.5, 1.2), 1.5, 9)):
        lamp = bpy.data.objects.new('lamp', bpy.data.lights.new('lamp', 'AREA'))
        lamp.data.size, lamp.data.energy = size * span, power * span * span * key
        spot = mid + (right * at[0] + up * at[1] - look * at[2]) * span
        lamp.matrix_world = Matrix.Translation(spot) @ (spot - mid).to_track_quat('Z', 'Y').to_matrix().to_4x4()
        s.collection.objects.link(lamp)
    RAW.mkdir(exist_ok=True)
    s.render.filepath = str(RAW / (name + '.png'))
    bpy.ops.render.render(write_still=True)
    print('ICON', name, 'span', round(span, 3))
    return right, up, mid, span


def turned(o, degrees, tilt=0.):
    o.matrix_world = Matrix.Rotation(math.radians(degrees), 4, 'Z') @ Matrix.Rotation(math.radians(tilt), 4, 'X') @ o.matrix_world


def blade(name, folder, guard=.115, keep=.52, wide=1.22):
    o = take(f'HeroWeapons/{folder}/SM_Hero_{folder}_PR.blend', f'SM_Hero_{folder}_PR')
    warp(o, lambda p: Vector((guard + (p.x - guard) * keep if p.x > guard else p.x, p.y * wide, p.z * wide)))
    turned(o, 45, 16)
    shoot(name, [o])


def axe():
    o = take('HeroWeapons/Axe/SM_Hero_Axe_PR.blend', 'SM_Hero_Axe_PR')
    warp(o, lambda p: p)
    xs = [v.co.x for v in o.data.vertices]
    head = max(xs) - .2
    warp(o, lambda p: Vector((p.x if p.x > head else head + (p.x - head) * .55, p.y * 1.12, p.z * 1.3)))
    turned(o, 50, 14)
    shoot('axe', [o])


def bow(name, folder):
    o = take(f'HeroWeapons/{folder}/SM_Hero_{folder}_PR.blend', f'SM_Hero_{folder}_PR')
    warp(o, lambda p: Vector((p.x * .62, p.y * 1.75, p.z * 1.6)))
    a = take('HeroWeapons/Arrow/SM_Hero_Arrow_PR.blend', 'SM_Hero_Arrow_PR')
    warp(a, lambda p: p)
    xs, ys = [v.co.x for v in a.data.vertices], [v.co.y for v in a.data.vertices]
    long = max(xs) - min(xs)
    string, stave = min(v.co.y for v in o.data.vertices), max(v.co.y for v in o.data.vertices)
    # The arrow lies across the bow: nock at the string, head past the grip.
    scale = (stave - string) * 2.1 / long
    warp(a, lambda p: Vector(((p.x - min(xs)) * scale, p.y * 1.7, p.z * 1.7 + .05)))
    a.matrix_world = Matrix.Translation((0, string - .06, 0)) @ Matrix.Rotation(math.pi / 2, 4, 'Z')
    bpy.context.view_layer.update()
    turned(o, FACING)
    turned(a, FACING)
    shoot(name, [o, a])


def bomb():
    o = take('Unclaimed/bomb_item/Bomb/SM_Bomb_PR.blend', 'SM_Bomb_PR')
    shoot('bom', [o], look=(.25, 1, -.35), up=(0, 0, 1), margin=1.12, key=1.5)


def nut():
    o = take('Unclaimed/tree_fruit/Acorn_Hanging/SM_Acorn_Hanging_PR.blend', 'SM_Acorn_Hanging_PR')
    shoot('nut', [o], look=(.2, 1, -.12), up=(.12, 0, 1), margin=1.1)


def flask():
    o = take('Props/Potion_Flask/Flask.blend', 'SM_Potion_Flask_PR_LOD0')
    for m in {s.material for s in o.material_slots}:
        for n in m.node_tree.nodes:
            if n.type == 'BSDF_PRINCIPLED':
                sock = n.inputs['Base Color']
                hue = m.node_tree.nodes.new('ShaderNodeHueSaturation')     # the red of the glass to violet; cork and string keep their brown
                hue.inputs['Hue'].default_value, hue.inputs['Value'].default_value = .5 - .24, 2.4
                sep, red = m.node_tree.nodes.new('ShaderNodeSeparateColor'), m.node_tree.nodes.new('ShaderNodeMapRange')
                sep.mode = 'HSV'
                red.inputs['From Min'].default_value, red.inputs['From Max'].default_value = .78, .9
                if sock.links:
                    src = sock.links[0].from_socket
                    m.node_tree.links.new(src, hue.inputs['Color'])
                    m.node_tree.links.new(src, sep.inputs[0])
                    m.node_tree.links.new(sep.outputs[1], red.inputs[0])
                    m.node_tree.links.new(red.outputs[0], hue.inputs['Fac'])
                m.node_tree.links.new(hue.outputs[0], sock)
    shoot('eli', [o], look=(0, 1, -.22), up=(0, 0, 1), margin=1.08, key=1.2)


def sack():
    bpy.ops.import_scene.fbx(filepath=str(PASS / 'Props/FeedSack_Jute/SM_FeedSack_Jute_PR.fbx'))
    keep = [o for o in bpy.data.objects if o.type == 'MESH' and 'UCX' not in o.name and (o.name.endswith('LOD0') or 'LOD' not in o.name)][:1]
    for o in list(bpy.data.objects):
        o.hide_render = o not in keep
    o = keep[0]
    m = bpy.data.materials.new('sack')
    m.use_nodes = True
    n, l = m.node_tree.nodes, m.node_tree.links
    b = n['Principled BSDF']
    for role, sock, space in (('BC', 'Base Color', 'sRGB'), ('ORM', None, 'Non-Color'), ('N', None, 'Non-Color')):
        t = n.new('ShaderNodeTexImage')
        t.image = bpy.data.images.load(str(PASS / f'Props/FeedSack_Jute/T_FeedSack_Jute_PR_{role}.png'))
        t.image.colorspace_settings.name = space
        if role == 'BC':
            l.new(t.outputs[0], b.inputs[sock])
        elif role == 'ORM':
            sep = n.new('ShaderNodeSeparateColor')
            l.new(t.outputs[0], sep.inputs[0])
            l.new(sep.outputs[1], b.inputs['Roughness'])
        else:
            nm = n.new('ShaderNodeNormalMap')
            l.new(t.outputs[0], nm.inputs['Color'])
            l.new(nm.outputs[0], b.inputs['Normal'])
    o.data.materials.clear()
    o.data.materials.append(m)
    shoot('pig', [o], look=(.35, 1, -.4), up=(.15, 0, 1), key=2.1)


def dink(pose):
    """Dink's evaluated body as a plain mesh, with the dominant bone of every vertex."""
    with bpy.data.libraries.load(str(PASS / 'Characters/Dink/SK_Dink_Photoreal.blend')) as (src, dst):
        dst.objects = ['Armature', 'SK_Dink_Photoreal_LOD0']
    for o in dst.objects:
        bpy.context.scene.collection.objects.link(o)
        o.hide_render = False
    rig, body = dst.objects
    rig.data.pose_position = 'POSE'
    print('BODY', [(m.type, m.object and m.object.name) for m in body.modifiers], body.parent, rig.animation_data)
    pose(rig)
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    mesh = bpy.data.meshes.new_from_object(body.evaluated_get(deps), preserve_all_data_layers=True, depsgraph=deps)
    names = {g.index: g.name for g in body.vertex_groups}
    bones = [names.get(max(v.groups, key=lambda g: g.weight).group) if v.groups else None for v in mesh.vertices]
    o = bpy.data.objects.new('part', mesh)
    o.matrix_world = body.matrix_world.copy()
    bpy.context.scene.collection.objects.link(o)
    heads = {b.name: rig.matrix_world @ b.head for b in rig.pose.bones}
    rig.hide_render = body.hide_render = True
    return o, bones, heads


def cut(o, drop):
    bm = bmesh.new()
    bm.from_mesh(o.data)
    bm.verts.ensure_lookup_table()
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if drop(v.index, o.matrix_world @ v.co)], context='VERTS')
    bm.to_mesh(o.data)
    bm.free()


def fist():
    def pose(rig):
        rest = {b.name: rig.matrix_world.to_3x3() @ b.head for b in rig.pose.bones}
        across = (rest['index_01_r'] - rest['pinky_01_r']).normalized()
        for finger in ('index', 'middle', 'ring', 'pinky'):
            for joint, angle in ((1, 78), (2, 92), (3, 62)):
                turn(rig, f'{finger}_0{joint}_r', across, angle)
        along = (rest['index_01_r'] - rest['hand_r']).normalized()
        turn(rig, 'thumb_01_r', along, -18)
        turn(rig, 'thumb_02_r', across.cross(along), 30)
        turn(rig, 'thumb_03_r', across.cross(along), 42)

    def turn(rig, name, axis, degrees):
        bpy.context.view_layer.update()
        b = rig.pose.bones[name]
        local = rig.matrix_world.to_3x3().inverted() @ axis
        m = b.matrix.copy()
        r = Matrix.Rotation(math.radians(degrees), 4, local)
        b.matrix = Matrix.Translation(m.translation) @ r @ m.to_3x3().to_4x4()

    o, bones, heads = dink(pose)
    wrist, knuckle, elbow = heads['hand_r'], heads['middle_01_r'], heads['lowerarm_r']
    fore = (wrist - elbow).normalized()
    cut(o, lambda i, p: not (bones[i] and bones[i].endswith('_r') and any(k in bones[i] for k in ('hand', 'index', 'middle', 'ring', 'pinky', 'thumb', 'lowerarm'))) or (p - wrist).dot(fore) < -.11)
    across = (heads['index_01_r'] - heads['pinky_01_r']).normalized()
    back = fore.cross(across).normalized()
    if ARGS.get('flip'):
        back = -back
    look = -(back * .75 + across * .75 + fore * .15)
    shoot('fst', [o], look=look, up=fore + across * .2 - back * .0, margin=1.06, key=1.1)


def boots():
    o, bones, heads = dink(lambda rig: None)
    floor = min((o.matrix_world @ v.co).z for v in o.data.vertices)
    top = floor + .33
    cut(o, lambda i, p: p.z > top)
    blue = (.012, .06, .19)
    for slot in o.material_slots:
        m = slot.material = slot.material.copy()
        n, l = m.node_tree.nodes, m.node_tree.links
        b = next((x for x in n if x.type == 'BSDF_PRINCIPLED'), None)
        if b is None:
            continue
        sock = b.inputs['Base Color']
        bw, mul = n.new('ShaderNodeRGBToBW'), n.new('ShaderNodeVectorMath')
        mul.operation = 'SCALE'
        mul.inputs[0].default_value = blue
        gain = n.new('ShaderNodeMath')
        gain.operation = 'MULTIPLY_ADD'
        gain.inputs[1].default_value, gain.inputs[2].default_value = 5., .35
        if sock.links:
            l.new(sock.links[0].from_socket, bw.inputs[0])
            l.new(bw.outputs[0], gain.inputs[0])
            l.new(gain.outputs[0], mul.inputs['Scale'])
        else:
            mul.inputs['Scale'].default_value = 1
        l.new(mul.outputs[0], sock)
        b.inputs['Roughness'].default_value = .42
    # Side by side, as a pair is set down.
    step = (heads['foot_l'] - heads['foot_r'])
    near = Vector((.62, .15, 0))
    m = o.matrix_world.copy()
    shift = {s: Vector((-heads['foot_' + s].x * near.x, -(heads['foot_' + s].y - (heads['foot_l'].y + heads['foot_r'].y) / 2) * (1 - near.y), 0)) for s in 'lr'}
    left = heads['foot_l'].x > 0
    for v in o.data.vertices:
        p = m @ v.co
        p += shift['l' if (p.x > 0) == left else 'r']
        v.co = Vector((p.x * 1.0, p.y, p.z))
    o.matrix_world = Matrix()
    for key_ in list(heads):
        if key_.endswith(('_l', '_r')):
            heads[key_] = heads[key_] + shift[key_[-1]]
    # A cuff closes each shaft: the sole of the opening is dark, a rolled rim around it.
    extra = []
    for side in ('l', 'r'):
        ring = [o.matrix_world @ v.co for v in o.data.vertices if (o.matrix_world @ v.co).z > top - .03 and ((o.matrix_world @ v.co).x > 0) == (heads['foot_' + side].x > 0)]
        c = sum(ring, Vector()) / len(ring)
        rx, ry = (max(abs((p - c)[k]) for p in ring) for k in (0, 1))
        bpy.ops.mesh.primitive_torus_add(location=(c.x, c.y, top - .012), major_radius=1, minor_radius=.11)
        cuff = bpy.context.object
        cuff.scale = (rx, ry, .11)
        cuff.data.materials.append(material('cuff', (.02, .085, .25), .6))
        bpy.ops.object.shade_smooth()
        bpy.ops.mesh.primitive_circle_add(vertices=48, radius=.95, fill_type='NGON', location=(c.x, c.y, top - .016))
        hole = bpy.context.object
        hole.scale = (rx, ry, 1)
        hole.data.materials.append(material('hole', (.006, .008, .015), .9))
        extra += [cuff, hole]
    look = Vector((.55, 1, -.62))
    front = heads['ball_l'] - heads['foot_l']
    if front.y > 0:
        look.y = -1
    bolts = []
    bpy.context.view_layer.update()
    deps = bpy.context.evaluated_depsgraph_get()
    look.normalize()
    right = look.cross(Vector((0, 0, 1))).normalized()
    up = right.cross(look)
    shape = [(.1, 1), (-.45, -.05), (-.05, -.05), (-.3, -1), (.5, .2), (.08, .2), (.42, 1)]
    for side in ('l', 'r'):
        at = heads['foot_' + side].lerp(heads['calf_' + side], .34)
        hit, spot, normal, *_ = bpy.context.scene.ray_cast(deps, at - look * 1.5, look)
        if not hit:
            continue
        me = bpy.data.meshes.new('bolt')
        bm = bmesh.new()
        flat = normal.normalized()
        rx = Vector((0, 0, 1)).cross(flat).normalized()
        ry = flat.cross(rx)
        f = bm.faces.new([bm.verts.new(spot + (rx * x + ry * y) * .045 + flat * .004) for x, y in shape])
        ex = bmesh.ops.extrude_face_region(bm, geom=[f])
        for v in ex['geom']:
            if isinstance(v, bmesh.types.BMVert):
                v.co += flat * .006
        bmesh.ops.recalc_face_normals(bm, faces=bm.faces)
        bm.to_mesh(me)
        me.materials.append(material('gold', (1., .62, .12), .3, .6, .25))
        b = bpy.data.objects.new('bolt', me)
        bpy.context.scene.collection.objects.link(b)
        bolts.append(b)
    shoot('bt', [o] + extra + bolts, look=look, up=(0, 0, 1), key=1.3)


def scroll():
    paper = material('parchment', (.70, .52, .29), .8)
    n, l = paper.node_tree.nodes, paper.node_tree.links
    noise, ramp = n.new('ShaderNodeTexNoise'), n.new('ShaderNodeValToRGB')
    noise.inputs['Scale'].default_value, noise.inputs['Detail'].default_value = 6, 9
    ramp.color_ramp.elements[0].position, ramp.color_ramp.elements[1].position = .32, .7
    ramp.color_ramp.elements[0].color, ramp.color_ramp.elements[1].color = (.42, .25, .10, 1), (.80, .64, .40, 1)
    l.new(noise.outputs[0], ramp.inputs[0])
    l.new(ramp.outputs[0], n['Principled BSDF'].inputs['Base Color'])
    bump = n.new('ShaderNodeBump')
    bump.inputs['Strength'].default_value, bump.inputs['Distance'].default_value = .5, .03
    l.new(noise.outputs[0], bump.inputs['Height'])
    l.new(bump.outputs[0], n['Principled BSDF'].inputs['Normal'])
    bm = bmesh.new()
    rows, turns, steps = 60, 2.6, 180
    grid = []
    for i in range(rows + 1):
        x = -1 + 2 * i / rows
        flare = 1 + .75 * abs(x) ** 2.4
        ragged = .012 * math.sin(i * 1.7) + .01 * math.sin(i * .61)
        row = []
        for j in range(steps + 1):
            t = j / steps
            a = t * turns * 2 * math.pi - 2.2
            r = (.14 + .16 * t) * flare
            end = ragged if j == steps else 0
            edge = .012 * math.sin(a * 3 + 1) * abs(x) ** 8
            row.append(bm.verts.new((x * 1.02 + edge, r * math.cos(a), r * math.sin(a) + end)))
        grid.append(row)
    for i in range(rows):
        for j in range(steps):
            bm.faces.new((grid[i][j], grid[i + 1][j], grid[i + 1][j + 1], grid[i][j + 1]))
    me = bpy.data.meshes.new('scroll')
    bm.to_mesh(me)
    me.materials.append(paper)
    for p in me.polygons:
        p.use_smooth = True
    o = bpy.data.objects.new('scroll', me)
    bpy.context.scene.collection.objects.link(o)
    sol = o.modifiers.new('s', 'SOLIDIFY')
    sol.thickness = .012
    red = material('ribbon', (.55, .012, .02), .35)
    parts = [o]

    def ribbon(points, width, closed=False):
        c = bpy.data.curves.new('ribbon', 'CURVE')
        c.dimensions = '3D'
        s = c.splines.new('NURBS')
        s.points.add(len(points) - 1)
        for p, q in zip(s.points, points):
            p.co = (*q, 1)
        s.use_cyclic_u, s.use_endpoint_u, s.order_u = closed, True, 4
        c.extrude, c.bevel_depth, c.resolution_u = width, .006, 12
        c.materials.append(red)
        k = bpy.data.objects.new('ribbon', c)
        bpy.context.scene.collection.objects.link(k)
        parts.append(k)
        return k
    R = .318
    ring = ribbon([(0, 0, 0)] * 12, .06, True)
    for i, p in enumerate(ring.data.splines[0].points):
        a = i / 12 * 2 * math.pi
        p.co = (0, R * 1.06 * math.cos(a), R * 1.06 * math.sin(a), 1)
    # The flat of the ribbon follows the roll: the ring is built around X, so its extrusion (the curve's local Z) is laid along X.
    for q in ring.data.splines[0].points:
        x, y, z, w = q.co
        q.co = (y, z, 0, w)
    ring.rotation_euler = (math.pi / 2, 0, math.pi / 2)
    for sgn in (-1, 1):
        loop = ribbon([(0, 0, 0), (.16 * sgn, .10, 0), (.40 * sgn, .16, 0), (.46 * sgn, .02, 0), (.30 * sgn, -.03, 0), (0, 0, 0)], .042)
        loop.location = (0, -.36, .1)
        loop.rotation_euler = (math.radians(68), 0, 0)
        tail = ribbon([(0, 0, 0), (.10 * sgn, -.10, .02), (.15 * sgn, -.26, 0), (.27 * sgn, -.38, .03)], .034)
        tail.location = (0, -.37, .09)
        tail.rotation_euler = (math.radians(80), 0, 0)
    bpy.ops.mesh.primitive_uv_sphere_add(radius=.062, location=(0, -.385, .1))
    knot = bpy.context.object
    knot.scale = (1.1, .8, 1)
    knot.data.materials.append(red)
    bpy.ops.object.shade_smooth()
    parts.append(knot)
    shoot('p1', parts, look=(.42, 1, -.42), up=(-.16, 0, 1), key=1.0)


def acid():
    m = material('acid', (.16, .36, .01), .06)
    b = m.node_tree.nodes['Principled BSDF']
    b.inputs['Emission Color'].default_value = (.20, .50, .02, 1)
    b.inputs['Emission Strength'].default_value = .35
    b.inputs['Coat Weight'].default_value = 1
    parts = []
    spots = [(-.62, .66, .9), (-.12, .78, .7), (.40, .70, 1.), (.86, .78, .65), (-.86, .20, .7), (-.36, .24, 1.05), (.12, .30, .75), (.62, .22, 1.1),
             (-.66, -.30, 1.), (-.12, -.24, .8), (.34, -.30, 1.05), (.88, -.26, .75), (-.38, -.76, .75), (.08, -.78, 1.), (.62, -.76, .8)]
    for x, y, s in spots:
        bpy.ops.mesh.primitive_uv_sphere_add(segments=40, ring_count=24, radius=1)
        o = bpy.context.object
        for v in o.data.vertices:
            t = min(1, max(0, (v.co.y + 1) / 2))     # 0 the round end, 1 the tail
            w = 1.18 * max(0, 1 - t) ** .62
            r = math.sqrt(max(1e-9, v.co.x ** 2 + v.co.z ** 2))
            full = math.sqrt(max(0, 1 - v.co.y ** 2))
            k = w * full / r * (r / max(full, 1e-6)) if full else 0
            v.co.x, v.co.z, v.co.y = v.co.x * k / max(full, 1e-6) * full, v.co.z * k / max(full, 1e-6) * full, -1 + 3.1 * t ** 1.15
        o.scale = (.125 * s,) * 3
        o.rotation_euler = (0, 0, -.42)
        o.location = (x, y, 0)
        o.data.materials.append(m)
        bpy.ops.object.shade_smooth()
        parts.append(o)
    shoot('ice', parts, margin=1.04, key=1.2)


MADE = dict(fst=fist, sw1=lambda: blade('sw1', 'Sword_Long'), sw2=lambda: blade('sw2', 'Sword_Claw'), sw3=lambda: blade('sw3', 'Sword_Light'),
            b1=lambda: bow('b1', 'Bow_Wood'), b2=lambda: bow('b2', 'Bow_Blue'), axe=axe, bom=bomb, eli=flask, nut=nut, pig=sack, bt=boots, p1=scroll, ice=acid)
ARGS = {}
if __name__ == '__main__':
    asked = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
    for name in asked or MADE:
        begin()
        MADE[name]()
