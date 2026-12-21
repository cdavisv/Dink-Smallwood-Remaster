"""Dragon standards at Joppa's south gate. All distances below are centimetres.

blender -b -t 4 --factory-startup --python-exit-code 1 -P SourceAssets/Art/PhotorealPass/Standards/build_standards.py
DINK_KIT=Standards DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
"""
import json
import math
from pathlib import Path

import bmesh
import bpy
from mathutils import Vector
from mathutils.geometry import delaunay_2d_cdt

HERE = Path(__file__).resolve().parent
CLOTH = 'MI_Linen_Madder'
OAK = 'MI_ShopSign_Oak'
SIN, COS = math.sin, math.cos

# A horned sea dragon in profile. Follow the strokes clockwise from the
# upper jaw into the folded wing and the coil of the tail. The eye, wing
# ribs and belly are open ground in the pattern.
DRAGON = [
    '18 49 23 42 30 42 37 35 44 35 Q 55 32 60 23 Q 59 33 51 38 '
    'Q 62 37 67 32 L 60 42 54 44 62 46 55 49 63 54 56 54 '
    'Q 65 61 64 73 Q 69 57 73 44 Q 79 26 103 17 '
    'Q 95 25 94 33 Q 102 31 107 32 Q 99 42 98 53 '
    'Q 92 49 87 55 Q 81 61 83 71 Q 73 68 67 81 '
    'Q 83 72 98 82 Q 111 92 103 110 Q 98 121 81 127 '
    'L 84 132 67 126 77 114 77 120 Q 101 109 94 95 '
    'Q 89 85 72 91 Q 49 102 57 115 Q 63 125 62 135 '
    'L 57 147 50 134 54 136 Q 54 131 45 123 Q 35 113 40 101 '
    'L 37 105 37 115 33 121 23 120 18 124 20 117 16 118 12 123 13 114 21 111 28 112 29 98 '
    'L 41 92 Q 47 83 43 79 L 37 86 33 86 24 79 26 73 29 78 31 75 29 70 35 73 35 78 40 70 '
    'L 38 61 25 60 22 54 36 55 '
    'L 42 49 34 49 30 53 29 49 23 50 21 53',
    '34 44 44 39 40 44',
    '69 65 Q 76 38 90 31 Q 80 41 69 65',
    '75 62 Q 81 44 97 38 Q 83 49 75 62',
    '44 57 Q 59 76 43 107 Q 67 74 44 57',
]
FLAME = '22 60 Q 13 68 19 75 L 19 72 Q 26 82 14 91 Q 18 85 15 79 Q 8 69 22 60'
STAR = '24 17 26 23 31 25 26 27 24 34 22 27 17 25 22 23'


def stroke(path, steps):
    """Sample straight and quadratic stitch runs. Split long edges so
    the pattern and border share the same creases as the field."""
    parts = iter(path.split())
    points = []
    for token in parts:
        if token == 'L':
            continue
        if token == 'Q':
            a = points[-1]
            b = Vector((float(next(parts)), float(next(parts))))
            c = Vector((float(next(parts)), float(next(parts))))
            for i in range(1, steps+1):
                t = i / steps
                points.append(a*(1-t)**2 + b*(2*t*(1-t)) + c*t*t)
        else:
            points.append(Vector((float(token), float(next(parts)))))
    if points[-1] == points[0]:
        points.pop()
    return points


def hem(d):
    return [Vector(p) for p in [(d, d), (124-d, d), (124-d, 138-.6*d),
                                (62, 172-1.14*d), (d, 138-.6*d)]]


def inside(s, t, poly):
    odd = False
    for i, (x, y) in enumerate(poly):
        a, b = poly[i-1]
        if (b > t) != (y > t) and s < x + (a-x)*(t-y)/(b-y):
            odd = not odd
    return odd


def stitch(level):
    pitch = (5, 9, 16)[level]
    steps = (6, 4, 3)[level]
    paths = DRAGON + [FLAME, STAR]
    if level == 2:
        paths = [paths[i] for i in (0, 1, 4, 5, 6)]
    loops = [hem(d) for d in ((0, 2, 5.6, 8, 9.2) if level < 2 else (0, 2, 6))]
    loops.extend(stroke(path, steps) for path in paths)
    verts, edges = [], []
    for loop in loops:
        start = len(verts)
        for i, b in enumerate(loop):
            a = loop[i-1]
            n = math.ceil((b-a).length/pitch)
            for j in range(n):
                edges.append((len(verts), len(verts)+1))
                verts.append(a.lerp(b, j/n))
        edges[-1] = (len(verts)-1, start)
        if loop is loops[0]:
            outline = list(range(len(verts)))
    # Interior samples leave room for the needlework.
    for y in range(pitch, 171, pitch):
        for x in range(pitch, 124, pitch):
            p = Vector((x+.42*SIN(y), y+.31*COS(x)))
            if inside(*p, loops[0]) and all((p-q).length > pitch*.49 for q in verts):
                verts.append(p)
    xy, _, tris, *_ = delaunay_2d_cdt(verts, edges[len(outline):], [outline], 2, .001)
    field = []
    for tri in tris:
        a, b, c = (xy[i] for i in tri)
        s, t = (a+b+c)/3
        if inside(s, t, loops[0]):
            gold = sum(inside(s, t, p) for p in loops[1:]) % 2
            field.append((tri, gold))
    return xy, field


def fold(x, y, phase):
    fall = y/172
    dx = (x-62)*(1-.043*fall)+1.4*fall*SIN(.1*x+.05*y)
    depth = 4 + (1-math.exp(-y/14)) * (
        3.35*SIN(x*.186+.016*y+phase)+1.24*SIN(x*.341-.02*y)+1.18*COS(x*.115-.027*y))
    z = 163.4-y - 1.9*(1-math.exp(-y/16))*SIN(math.pi*x/124)**2 + fall*(.68*COS(.23*x+phase)+1.45*SIN(.07*x))
    return Vector((dx, depth, z))


def make(level, right, name):
    bm = bmesh.new()
    tint = bm.loops.layers.color.new('Weathering')
    uv = bm.loops.layers.uv.new('UVMap')
    xy, field = stitch(level)
    phase = 1.35 if right else 0.
    verts = []
    for side in (-.26, .26):
        layer = []
        for x, y in xy:
            p = fold(x, y, phase)
            p.x *= -1 if right else 1
            p.y += side
            layer.append(bm.verts.new(p*.01))
        verts.append(layer)
    boundary = {}
    for tri, gold in field:
        for i, j in zip(tri, tri[1:]+tri[:1]):
            key = tuple(sorted((i, j)))
            if key in boundary:
                del boundary[key]
            else:
                boundary[key] = (i, j)
        for layer in verts:
            face = bm.faces.new([layer[i] for i in tri])
            face.smooth = True
            for corner, i in zip(face.loops, tri):
                x, y = xy[i]
                # Turn the weft on the applied shapes. Keep oxidation at
                # the rod, dark water marks near the exposed edges.
                corner[uv].uv = ((x+y)/57, (x-y)/57) if gold else (x/40, -y/40)
                trough = max(0, (4-fold(x,y,phase).y)/5)
                patina = .09*SIN(.142*x-.039*y+phase)**2+.07*COS(.32*x-.021*y)**4
                dirt = min(1., patina+.38*trough+.43*math.exp(-y/6)+.48*(y/172)**4)
                corner[tint] = (dirt, 0., gold*(1-.42*dirt), 1.)
    for i, j in boundary.values():
        face = bm.faces.new([verts[k][v] for k, v in ((0,i),(0,j),(1,j),(1,i))])
        for loop, pair in zip(face.loops, [(0,0),(.1,0),(.1,.013),(0,.013)]):
            loop[tint] = (.72, 0., 0., 1.)
            loop[uv].uv = pair
    assert all(v.link_faces for v in bm.verts)
    assert all(e.is_manifold for e in bm.edges)

    def fitting(rings, finish, axis='x', at=0):
        """Turn a pole, collar or wall pin from an axial profile."""
        n = (10, 7, 5)[level]
        sets = []
        for d, r in rings:
            ring = []
            for i in range(n):
                a = i*math.tau/n
                x, y = (d, -4+r*SIN(a)) if axis == 'x' else (at+r*SIN(a), d)
                ring.append(bm.verts.new(Vector((x,-y,164+r*COS(a)))*.01))
            sets.append(ring)
        for k, ring in enumerate(sets):
            if k in (0, len(sets)-1):
                cap = bm.faces.new(ring)
                cap.material_index = 1
                for i, loop in enumerate(cap.loops):
                    loop[uv].uv = (.3+.02*SIN(i*math.tau/n), .4+.02*COS(i*math.tau/n))
                    loop[tint] = finish
            if k == 0:
                continue
            prev = sets[k-1]
            for i in range(n):
                side = bm.faces.new((ring[i-1], ring[i], prev[i], prev[i-1]))
                side.material_index = 1
                for loop, (u, v) in zip(side.loops, [(k,i-1),(k,i),(k-1,i),(k-1,i-1)]):
                    loop[uv].uv = (.45+rings[u][0]*.005, .38+.045*v/n)
                    loop[tint] = finish

    iron = (.31, 0, 0, .5)
    trim = (.12, 0, 1., 1.)
    fitting([(-76, 2.24), (76, 2.24)], (.32, 0, .035, 1.))
    for s in (-1, 1):
        fitting([(-5,2.6), (.1,2.6), (1,5.3), (17,5.3)], iron, 'y', s*68)
        fitting([(s*x,r) for x,r in [(64,3.1), (71,3.1)]], iron)
        if level < 2:
            fitting([(-7.9,1.), (-7.,1.72), (-6.,1.72)], trim, 'y', s*68)
            fitting([(s*64.5,3.28), (s*65.7,3.28)], trim)
        finial = [(72,3), (74,3), (76,4.1), (81,1)] if level else [
            (72,3), (73,3.6), (74,3.6), (75,2.5), (77,4.4), (79,3.4), (82,.64)]
        fitting([(s*x,r) for x,r in finial], trim)
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    assert all(e.is_contiguous for e in bm.edges)
    mesh = bpy.data.meshes.new(name)
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    for mat in (CLOTH, OAK):
        mesh.materials.append(bpy.data.materials[mat])
    obj = bpy.data.objects.new(name+'_LOD%d'%level, mesh)
    bpy.context.collection.objects.link(obj)
    obj.select_set(True)
    return obj


def export(right):
    name = 'SM_Standard_Dragon_' + ('R' if right else 'L')
    bpy.ops.object.select_all(action='DESELECT')
    lods = [make(level, right, name) for level in range(3)]
    bpy.context.view_layer.objects.active = lods[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.fbx(filepath=str(HERE / (name+'.fbx')), use_selection=True, object_types={'MESH'},
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             mesh_smooth_type='EDGE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
    counts = [len(ob.data.polygons) for ob in lods]
    assert 6000 >= counts[0] > counts[1] > counts[2]
    for lod in lods[1:]:
        lod.hide_set(True)
        lod.hide_render = True
    row = dict(name=name, fbx=name+'.fbx', source_blend='Standards.blend', materials=[CLOTH, OAK],
               families=['dungeon_wall_stone', 'dungeon_wall_stone_arch'], collision_hulls=0, open_edges=0,
               dimensions_m=[round(d, 4) for d in lods[0].dimensions],
               pivot='Wall face, 1.64 m below pole centre. Pins run into the masonry.')
    row['class'] = 'prop'
    for i, count in enumerate(counts):
        row['lod%d_triangles'%i] = count
    print(name, counts)
    return row


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
for mat, color in [(CLOTH, (.39,.02,.01,1)), (OAK, (.22,.14,.07,1))]:
    bpy.data.materials.new(mat).diffuse_color = color
files = {key: '/Game/Dink/Photoreal/Props/Textures/T_Terrain_Linen_' + key
         for key in ('BC', 'N', 'ORM', 'H', 'Macro')}
materials = {OAK: dict(existing=True),
             CLOTH: dict(files=files, tint=[.82,.039,.042], pale=[1.,.62,.145], pale_amount=1.,
                         macro=.24, dirt=[.18,.16,.135], dirt_amount=.94)}
modules = [export(right) for right in (False, True)]
for obj in bpy.context.scene.objects:
    obj.location.x = 1 if '_R_' in obj.name else -1
bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Standards.blend'), compress=True)
out = dict(schema='dink-structures/1', source_blend='Standards.blend', modules=modules,
           source='Joppa Isle, the Island of Dragons (s5-sign1.c). Shared Props Linen and ShopSigns OakWeathered.',
           integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface', materials=materials))
(HERE/'manifest.json').write_text(json.dumps(out, indent=1)+'\n')
