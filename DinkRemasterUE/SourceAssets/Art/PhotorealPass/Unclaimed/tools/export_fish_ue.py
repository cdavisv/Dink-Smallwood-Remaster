"""Pose the supplied trout rig for the scripted breach and the two Koka beach pictures.

blender -b --factory-startup -t 3 --python-exit-code 1 --python SourceAssets/Art/PhotorealPass/Unclaimed/tools/export_fish_ue.py
DINK_PHOTOREAL_ONLY=fish Scripts/import_photoreal_art.sh
"""
from math import sin, cos, tau, radians, atan2, copysign
from pathlib import Path
import json
import sys

import bpy
import bmesh
from mathutils import Matrix, Quaternion, Vector

UNC = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(UNC.parent / 'Creatures' / 'Tools'))
import crlib

SRC = UNC / 'fish/Fish'
OUT = SRC / 'Export'
OUT.mkdir(exist_ok=True)
bpy.ops.wm.open_mainfile(filepath=str(SRC/'SK_Fish_PR.blend'))
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
arm.data.pose_position = 'POSE'
arm.animation_data_clear()
scene = bpy.context.scene
scene.render.fps = 30
scene.frame_start, scene.frame_end = 1, 22
chain = ['head', 'spine_01', 'spine_02', 'spine_03', 'spine_04', 'tail_01']
def reskin(obj):
    # At every x, the flank and its fins must bend together. Automatic heat
    # weights gave both pelvic fins to the stationary export root.
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    deform = bm.verts.layers.deform.active
    groups = [obj.vertex_groups[n].index for n in chain]
    stations = (-.184, -.094, -.001, .075, .149, .239)
    parts = []
    unseen = set(bm.verts)
    while unseen:
        part = {min(unseen, key=lambda v: v.index)}
        queue = list(part)
        while queue:
            v = queue.pop()
            for e in v.link_edges:
                other = e.other_vert(v)
                if other not in part:
                    queue.append(other)
                    part.add(other)
        unseen -= part
        parts.append(part)
    parts.sort(key=len, reverse=True)
    assert len(parts) == 12
    for index, part in enumerate(parts):
        mid = sum((v.co for v in part), Vector()) / len(part)
        for v in part:
            # Seat fin roots beneath the surface even on the four-vertex fins
            # of the far mesh. Preserve the fork at the tips of the tail.
            if index and mid.x > .20:
                v.co.x -= .009
            elif index and mid.x > -.16:
                v.co.y *= .90
                v.co.z = .075 + (v.co.z-.075)*.90
            x = min(stations[-1],max(stations[0],v.co.x))
            j = next(j for j in range(5) if x <= stations[j+1])
            a = (x-stations[j]) / (stations[j+1]-stations[j])
            a = a*a*(3-2*a)
            weights = v[deform]
            weights.clear()
            if a < 1:
                weights[groups[j]] = 1-a
            if a > 0:
                weights[groups[j+1]] = a
    islands = {v.index:i for i, part in enumerate(parts) for v in part}
    bm.to_mesh(obj.data)
    bm.free()
    return islands


def check_contact(lods):
    # Every detached surface in the source must enter the body throughout
    # the turn. Check evaluated skinning, including each reduction.
    from mathutils.bvhtree import BVHTree
    for frame in range(1,23):
        scene.frame_set(frame)
        dg = bpy.context.evaluated_depsgraph_get()
        for obj,parts in lods:
            data = obj.evaluated_get(dg).data
            pts = [v.co[:] for v in data.vertices]
            faces = [list(f.vertices) for f in data.polygons]
            tree = BVHTree.FromPolygons(pts, faces)
            touching = {parts[faces[j][0]] for i,j in tree.overlap(tree) if parts[faces[i][0]] == 0}
            missing = set(range(1,12))-touching
            if missing:
                raise ValueError(f'{obj.name} at frame {frame}: loose surface {missing}')
    print('FISH contact passed for 11 parts at every frame on three LODs')


lods = [(o, reskin(o)) for o in bpy.data.collections['SK_Fish_PR'].objects if o.type == 'MESH']

# Centre the three bodies on their common base without disturbing the rest weights.
base = bpy.data.objects['SK_Fish_PR_LOD0']
shift = Vector((-.5*(min(v.co.x for v in base.data.vertices)+max(v.co.x for v in base.data.vertices)),
                0., -min(v.co.z for v in base.data.vertices)))
for i in range(3):
    bpy.data.objects[f'SK_Fish_PR_LOD{i}'].data.transform(Matrix.Translation(shift))
crlib.activate(arm)
bpy.ops.object.mode_set(mode='EDIT')
for bone in arm.data.edit_bones:
    if bone.name != 'root':
        bone.translate(shift)
bpy.ops.object.mode_set(mode='OBJECT')
assert (arm.pose.bones['spine_01'].bone.head_local-arm.pose.bones['spine_02'].bone.head_local).length < .0001


def bend(turns, pitch=0., bank=0., curl=0., on_sand=False):
    # Work in the source fish's axes. The two half spines run in opposite
    # directions from the same root. Keep the bases joined as the trunk flexes.
    rot = Quaternion((0,1,0),pitch) @ Quaternion((1,0,0),bank)
    for i,name in enumerate(chain):
        b = arm.pose.bones[name]
        basis = b.bone.matrix_local.to_quaternion()
        yaw = Quaternion((0,1,0) if on_sand else (0,0,1), radians(turns[i]))
        arch = Quaternion((0,1,0), radians(curl * (-1 if i < 2 else 1)))
        b.rotation_mode = 'QUATERNION'
        # Keep the export root fixed. Both half spines start at the same
        # joint. They pitch and roll together while retaining the tail wave.
        swing = rot if b.parent.name == 'root' else Quaternion()
        b.rotation_quaternion = basis.inverted() @ swing @ yaw @ arch @ basis
    bpy.context.view_layer.update()


def beach(name, material, side, turns, family):
    bend(turns, bank=radians(side), on_sand=True)
    files, tris = [], []
    for i in range(3):
        o = bpy.data.objects[f'SK_Fish_PR_LOD{i}']
        o.hide_set(False)
        o.hide_viewport = False
        dg = bpy.context.evaluated_depsgraph_get()
        data = bpy.data.meshes.new_from_object(o.evaluated_get(dg), depsgraph=dg)
        data.materials.clear()
        data.materials.append(bpy.data.materials.get(material) or bpy.data.materials.new(material))
        # All detail levels use one bed plane. The ventral fin lies in
        # the sand, leaving the near eye and the lateral band exposed.
        # Fold the paired pectorals against the flank. A broad area of
        # the body bears weight rather than balancing on one fin tip.
        for v in data.vertices:
            z = v.co.z-.085
            v.co.z = .042 + (z if abs(z) <= .033 else copysign(.033 + .32*(abs(z)-.033),z))
        b = bmesh.new()
        b.from_mesh(data)
        assert all(e.is_manifold for e in b.edges)
        assert len(b.loops.layers.uv) and min(f.calc_area() for f in b.faces)>1.e-11
        tris.append(len(b.calc_loop_triangles()))
        b.free()
        ob = bpy.data.objects.new(name, data)
        scene.collection.objects.link(ob)
        crlib.activate(ob)
        file = f'{name}_LOD{i}.fbx'
        bpy.ops.export_scene.fbx(filepath=str(OUT/file), use_selection=True, object_types={'MESH'},
            apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
            mesh_smooth_type='FACE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
        files.append(file)
        if i == 0:
            dims = [round(x,5) for x in ob.dimensions]
        bpy.data.objects.remove(ob, do_unlink=True)
    return dict(name=name, **{'class':'prop'}, lod0_triangles=tris[0], triangles_per_lod=tris,
                materials=[material], families=[family], dimensions_m=dims, lod_fbx=files,
                source_blend='../SK_Fish_PR.blend', open_edges=0)


def splash(frame):
    """Pose the same spray at the middle of each of the three 75 ms pictures."""
    from random import Random
    rng = Random(433)
    t = (.5+frame-1)*.075
    bm = bmesh.new()
    colour = bm.verts.layers.float.new('foam')
    # Broken annular ripples. Pale crests run out from the impact,
    # carrying less foam as the radius increases.
    for k in range(2):
        radius = (.09, .023)[k]+(2.57, 1.93)[k]*t
        for arc in range(6):
            start = (arc+.12*rng.random())*tau/6
            rows = []
            for step in range(11):
                a = start+.098*step
                w = .014*(1.7-.32*frame)*(.66+.4*sin(step*.31)+.17*sin(a*23))
                r = radius+.017*sin(a*6)+.012*cos(a*11)
                row = []
                for j in range(4):
                    b = tau*j/4
                    height = 0. if j == 3 else .036+w*.42*sin(b)
                    v = bm.verts.new(((r+w*cos(b))*cos(a),(r+w*cos(b))*sin(a),height))
                    v[colour] = .18+.26*sin(a*3)**2
                    row.append(v)
                rows.append(row)
            for l,r in zip(rows,rows[1:]):
                for j in range(4):
                    bm.faces.new((l[j-1],l[j],r[j],r[j-1]))
            bm.faces.new(rows[0])
            bm.faces.new(rows[-1])
    # Elongated water beads. Angle each along its instantaneous velocity.
    for i in range(61):
        a = rng.random()*tau
        speed = rng.uniform(.4,3.52)
        vz = rng.uniform(.85,3.47)
        v = Vector((cos(a)*speed,sin(a)*speed,vz))
        point = v*t + Vector((.043*cos(a),.043*sin(a),.038-4.905*t*t))
        length = rng.uniform(.014,.031)
        if point.z < .045:
            continue
        v.z -= 9.81*t
        rot = v.to_track_quat('Z','Y').to_matrix().to_4x4()
        mat = Matrix.Translation(point) @ rot @ Matrix.Diagonal((length*.54,length*.54,length*(1.9-3*t),1.))
        verts = bmesh.ops.create_icosphere(bm, subdivisions=1, radius=1., matrix=mat)['verts']
        for vtx in verts:
            vtx[colour] = .42+.57*rng.random()
    bmesh.ops.triangulate(bm, faces=list(bm.faces))
    bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    tint = bm.loops.layers.color.new('Tint')
    for face in bm.faces:
        face.smooth = True
        for corner in face.loops:
            a = corner.vert[colour]
            corner[tint] = (a*.62, .29+.57*a, .42+.51*a, 1.)
    name = f'SM_TroutSplash_{frame}_PR'
    data = bpy.data.meshes.new(name)
    bm.to_mesh(data)
    bm.free()
    data.update()
    mat = 'M_TroutFoam_PR'
    data.materials.append(bpy.data.materials.get(mat) or bpy.data.materials.new(mat))
    ob = bpy.data.objects.new(name, data)
    scene.collection.objects.link(ob)
    crlib.activate(ob)
    # MeshTransform puts the foot at ground and centres the bounds. Keep the
    # rings at the waterline in spite of the varying heights of the drops.
    file = name+'.fbx'
    bpy.ops.export_scene.fbx(filepath=str(OUT/file), use_selection=True, object_types={'MESH'},
        apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
        mesh_smooth_type='FACE', use_triangles=True, bake_anim=False, path_mode='STRIP')
    bpy.data.objects.remove(ob, do_unlink=True)
    return dict(name=name, **{'class':'prop'}, lod0_triangles=len(data.polygons), materials=[mat],
                families=['433 effects/splash'], fbx=file, source='export_fish_ue.py', open_edges=0)


spray = [splash(i) for i in (1,2,3)]
rows = [beach('SM_Trout_Silver_PR','MI_Fish_PR',87,[-4,2,-4,-10,-6,8],'fish_flopping'),
        beach('SM_Trout_Gold_PR','MI_Fish_Gold_PR',-86,[8,-4,3,14,12,11],'fish_flopping')]
arm.animation_data_create()
act = bpy.data.actions.new('Fish_Breach')
arm.animation_data.action = act
for frame in range(1,23):
    scene.frame_set(frame)
    u = (frame-1)/21
    # fish1.c allows 700 ms. Aim along the tangent of the ballistic arc.
    # The initial tail kick passes down the spine. At the apex the body
    # banks outwards, then straightens as the snout enters the water.
    phase = tau*(2.1*u+.12)
    gain = .43+.57*cos(u*3.14159)**2
    turns = [a*gain*sin(phase-lag) for a,lag in zip(
        (-3.,-6.,7.,12.,17.,25.), (-.45,0.,.34,1.21,1.92,2.56))]
    pitch = atan2(3.433*(1-2*u),4.35) + radians(19*cos(u*tau*.5))
    bend(turns, pitch, radians(24*sin(u*tau*.5)-7*sin(phase)), 6+4*sin(phase))
    for b in arm.pose.bones:
        b.keyframe_insert('rotation_quaternion', frame=frame)

check_contact(lods)
files,_ = crlib.export_skeletal('SK_Fish_PR', arm, OUT, {'Breach':'Fish_Breach'}, 'A_Fish', 30)
manifest = dict(schema='dink-fish/1', source_blend='../SK_Fish_PR.blend',
                export='Unclaimed/tools/export_fish_ue.py', files=files, props=rows, spray=spray,
                clip=dict(name='Breach', frames=22, fps=30, duration_s=.7, loop=False))
(OUT/'manifest.json').write_text(json.dumps(manifest, indent=1)+'\n')
print('FISH', rows, files)
