"""Windemere boulders. The gate's two faults pass through the stone at all three distances.

blender -b --factory-startup -t 4 --python-exit-code 1 --python SourceAssets/Art/PhotorealPass/Windemere/build_stones.py
DINK_KIT=Windemere DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
"""
import json
from math import copysign, cos, sin, tau
from pathlib import Path
from mathutils.bvhtree import BVHTree

import bmesh
import bpy

HERE = Path(__file__).resolve().parent
RUST = 'MI_Windemere_Ochre'
GREY = 'MI_Windemere_Granite'
BED = 'MI_Windemere_Siltstone'


def weather(tint, pale, moss):
    root = '/Game/Dink/Photoreal/Structures/Textures/T_Terrain_FieldBoulder_'
    return dict(files={role: root+role for role in ('BC', 'N', 'ORM', 'H', 'Macro')},
                tint=tint, dirt=(.028, .019, .013), dirt_amount=1., macro=.34,
                moss=moss, pale=pale, pale_amount=.39)


MATERIALS = {
    RUST: weather((1.12, .547, .312), (.65, .415, .258), (.095, .091, .035)),
    BED: weather((.875, .71, .53), (.61, .48, .285), (.123, .112, .067)),
    GREY: weather((.73, .77, .715), (.52, .59, .543), (.069, .091, .035)),
}


def power(x, exponent):
    return copysign(abs(x)**exponent, x)


def fault(n, y, z):
    # These planes are corrugated along the height of the outcrop. The same
    # function on both faces keeps a narrow, crooked fissure right to the core.
    t = z+.32*y
    if n == 1:
        return -.346+.21*t+.059*sin(t*6.5)+.022*cos(12*t)-.094*y
    return .252-.137*t+.045*sin(t*8+2)+.021*sin(t*13)+.113*y


def make(name, dims, slot, seed, joints, level):
    bm = bmesh.new()
    weathering = bm.verts.layers.float.new('Stain')
    n = (40, 28, 16)[level]
    sections = (48, 32, 20)[level] if joints else (38, 24, 14)[level]
    block = slot == BED
    w, d, h = dims
    # Cross sections along the bedding, from left to right. Concentrate extra
    # rings on both sides of each freshly broken arris.
    for part in range(joints+1):
        rings = []
        left, right = part > 0, part < joints
        count = sections//(joints+1)
        samples = [(i/count, 1., 0.) for i in range(1, count)]
        end = [(.032, .988, .02), (.009, .945, .24), (0., .881, .79),
               (0., .70, 1.), (0., .55, 1.), (0., .29, 1.)]
        if level == 2:
            end = [end[i] for i in (0, 2, 4, 5)]
        samples = (end[::-1] if left else [(0., 1., .32)]) + samples
        samples += [(1-u, r, v) for u,r,v in end] if right else [(1., 1., .32)]
        for u, radius, stain in samples:
            ring = []
            for j in range(n):
                a = tau*j/n
                y = -power(cos(a), .69 if not block else .58)
                z = power(sin(a), .79 if slot == GREY else .6)
                # The outer silhouette is continuous through the fractures.
                x = ((-.994 if not left else (-.27 if part == 1 else .34))*(1-u)
                     + (.994 if not right else (-.27 if part == 0 else .34))*u)
                slope = (1-abs(x)**(3.55 if block else 2.85))**.395
                ridge = .046*sin(5*a+seed+2*x)+.026*cos(9*a-5*x)+.024*sin(11*x+4*a+seed)
                edge = .009*sin(17*a+seed+29*x) if level < 2 else 0.
                r = radius*slope*(1+ridge+edge+.067*cos(seed+4*x-1.5*z))
                yy = r*y+.069*sin(5*x+seed)+.08*z*radius*slope
                zz = r*z+.111*sin(3*x+seed)-.065*x
                if block:
                    yy += .056*sin(zz*16+x*3)*r*y
                if slot == GREY:
                    zz += .14*x
                # At a joint calculate the fracture from the final coordinates.
                # Each side stays set back, including where it turns under the lip.
                gap = .007+.055*stain**2+.006*(1+sin(7*zz+yy*4))
                lo = fault(part, yy, zz)+gap if left else -.994+.026*sin(zz*6+yy*4)
                hi = fault(part+1, yy, zz)-gap if right else .994-.033*cos(zz*3-5*yy)
                assert lo < hi
                xx = lo*(1-u)+hi*u
                # Cant the bedding, break the skyline and clip the shoulders.
                # The fault and the adjacent intact bank have different dips.
                if slot == RUST and joints:
                    yy += .178*xx+.056*sin(6*xx+zz*1.7)
                    zz += .072*yy-.124*xx+.084*sin(9*xx+2*yy)
                    zz = min(zz, 1.16-.31*xx+.035*sin(13*xx+yy*11))
                elif slot == RUST:
                    zz += .22*xx+.16*yy-.15*sin(4*xx)+.076*cos(12*xx+yy)
                    yy += .15*xx-.16*zz+.09*sin(9*xx)
                elif slot == GREY:
                    xx += .068*zz+.03*cos(7*zz+5*yy)
                    zz += .16*yy+.10*sin(4*xx-2*yy)
                else:
                    zz += .157*xx-.06*sin(5*xx)+.08*yy
                p = (xx*w*.5, yy*d*.5, (zz+1)*h*.5)
                v = bm.verts.new(p)
                v[weathering] = stain
                ring.append(v)
            rings.append(ring)
        for l,r in zip(rings, rings[1:]):
            for i in range(n):
                bm.faces.new([l[i-1], r[i-1], r[i], l[i]])
        for ring in (rings[0], rings[-1]):
            mid = bm.verts.new(sum((v.co for v in ring), ring[0].co*0)/n)
            mid[weathering] = ring[0][weathering]
            for i in range(n):
                bm.faces.new([mid, ring[i], ring[i-1]])
    bmesh.ops.triangulate(bm, faces=list(bm.faces), quad_method='BEAUTY')
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert min(f.calc_area() for f in bm.faces) > .000001 and bm.calc_volume(signed=True)>0
    assert len(bm.faces) <= 6000
    bm.faces.ensure_lookup_table()
    tree = BVHTree.FromBMesh(bm)
    for a,b in tree.overlap(tree):
        if a < b:
            assert set(bm.faces[a].verts).intersection(bm.faces[b].verts), (name, level, a, b)
    uv = bm.loops.layers.uv.new('UVMap')
    tint = bm.loops.layers.color.new('Weathering')
    for e in bm.edges:
        e.smooth = e.calc_face_angle() < 0.93
    for face in bm.faces:
        face.smooth = True
        axis = max(range(3), key=lambda j: abs(face.normal[j]))
        for corner in face.loops:
            p = corner.vert.co
            x,y,z = p
            crack = corner.vert[weathering]
            low = min(1., max(0., (1.25+.23*sin(3*x+y)+.08*cos(10*y)-z)*1.2))
            band = .5+.5*sin(z*(18 if block else 9)+x*1.7+.36*sin(x*4+y*3))
            dirt = .08+.13*band+.57*low+.87*crack
            moss = (.67*low+.15*sin(x*4-z*3)+.13*cos(9*y+x*6))*(1-crack)
            pale = (.32*band**5 if block else .11*band)*(1-low)*(1-crack)
            corner[tint] = (min(1.,dirt), max(0.,moss), pale, 1.)
            corner[uv].uv = (p[(axis+1)%3]*.5+seed*.27, p[(axis+2)%3]*.5+.21)
    mesh = bpy.data.meshes.new(name)
    mesh.materials.append(bpy.data.materials[slot])
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.calc_loop_triangles()
    ob = bpy.data.objects.new(name+'_LOD%d'%level, mesh)
    bpy.context.collection.objects.link(ob)
    ob.select_set(True)
    return ob


def export(label, family, dims, slot, seed, joints=0):
    name = 'SM_'+label+'_PR'
    bpy.ops.object.select_all(action='DESELECT')
    lods = [make(name, dims, slot, seed, joints, level) for level in range(3)]
    bpy.context.view_layer.objects.active = lods[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.fbx(filepath=str(HERE/(name+'.fbx')), use_selection=True, object_types={'MESH'},
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             mesh_smooth_type='EDGE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
    for ob in lods[1:]:
        ob.hide_set(True)
        ob.hide_render = True
    item = dict(name=name, fbx=name+'.fbx', source_blend='Windemere.blend', materials=[slot],
                families=[family], collision_hulls=0, open_edges=0,
                dimensions_m=[round(d,4) for d in lods[0].dimensions], pivot='Base, front -Y. Inset in families.json.')
    item['class'] = 'prop'
    for i, ob in enumerate(lods):
        item[f'lod{i}_triangles'] = len(ob.data.loop_triangles)
    print(item)
    return item


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
for mat in MATERIALS:
    bpy.data.materials.new(mat)
rows = [export('OchreFault', 'boulder_red', (8.16, 3.94, 2.94), RUST, 2, 2),
        export('OchreBank', 'boulder_red', (8.83, 3.52, 2.61), RUST, 4),
        export('HeartSlab', 'boulder_flat', (6.54, 3.41, 1.91), BED, 5),
        export('MarshStone', 'boulder_grey_tall', (4.15, 3.56, 3.23), GREY, 6)]
for i, row in enumerate(rows):
    for j in range(3):
        bpy.data.objects[row['name']+'_LOD%d'%j].location.y = 6*i
bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Windemere.blend'), compress=True)
out = dict(schema='dink-structures/1', source_blend='Windemere.blend', modules=rows,
           source='Structures/Sets/FieldBoulder. See its set.json for attribution.',
           integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface', materials=MATERIALS))
(HERE/'manifest.json').write_text(json.dumps(out, indent=1)+'\n')
