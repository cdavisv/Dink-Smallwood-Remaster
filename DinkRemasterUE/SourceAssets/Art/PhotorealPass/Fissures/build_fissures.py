"""Broken oak floor and four fault profiles for the first four frames of 89."""
from math import sin, cos, pi, exp
from pathlib import Path
import json
import random

import bpy
import bmesh

HERE = Path(__file__).resolve().parent
OAK, ROCK, GAP = 'MI_Fissure_Oak', 'MI_Fissure_Shale', 'M_Fissure_Depth'
# Name, width, mouth half width, displacement from one end to the other,
# shoulder breadth, seed. Dimensions in metres in the local ground plane.
SHAPES = [
    ('SplitFloor', 3.96, .235, -.54, .126, 5),
    ('FissureShort', 3.98, .44, .46, .39, 11),
    ('FissureFork', 6.42, .56, .89, .51, 34),
    ('FissureDeep', 7.90, .53, -1.12, .54, 7),
    ('FissureRift', 9.80, .46, 4.14, .49, 27),
]


def material(texture, tint, pale):
    root = '/Game/Dink/Photoreal/Structures/Textures/T_Terrain_' + texture + '_'
    return dict(files={suffix: root + suffix for suffix in ('BC','N','ORM','H','Macro')},
                tint=tint, dirt=(.025,.012,.009), dirt_amount=.99, macro=.26,
                pale=pale, pale_amount=.44)


def make(shape, level):
    label, width, gap, slope, bank, seed = shape
    wood = label == 'SplitFloor'
    name = 'SM_' + label + '_PR'
    count = (96, 48, 24)[level]
    rng = random.Random(seed)
    vertices, uvs, tones, faces, slots = [], [], [], [], []

    def vertex(x, y, z, dark, pale=0):
        vertices.append((x,y,z))
        tones.append((dark,0,pale,1))
        return len(vertices) - 1

    def face(indices, mat=0, uv=None):
        faces.append(indices)
        slots.append(mat)
        uvs.append(uv)

    def line(t):
        wave = sin(pi*t)
        c = slope*(t-.5) + gap*wave*(.42*sin(5*pi*t+seed) + .21*cos(13*pi*t) +
                                       .13*sin(25*pi*t+1) + .072*cos(46*pi*t+seed))
        w = .009 + gap*wave**.78*(.77 + .17*cos(7*pi*t+seed) + .1*sin(27*pi*t))
        return width*(t-.5), c, w

    # One closed cross section. Traverse the top from south to north.
    # The floor of the mouth carries across-gap UVs for the view ray.
    rows = ((0,1,2,3,4,5), (0,1,2,4,5), (0,2,4,5))[level]
    skirt = -.084 if wood else -.25
    ends = []
    for i in range(count+1):
        t = i/count
        x, c, w = line(t)
        slices = []
        for side in (-1,1):
            j = sin(41*t+seed*side) + .63*cos(97*t+side) + .42*sin(161*t)
            power = (.11 + .89*sin(pi*t)**.6)
            radius = bank*power*(1+.31*j) * (1 if wood else 1.12)
            h = ((.045 if wood else .092) + (.011 if wood else .041)*j)*power
            z = (.012 if wood else .036) + (.0 if wood else .012*sin(18*t+seed))
            profile = [(0,z,1.,0),(.115,z+.55*h,.87,0),(.27,z+h,.41,.12),
                       (.54,z+.45*h,.43,.08),(1.,-.019,.54,0),(1.,skirt,.92,0)]
            rim = [vertex(x, c+side*(w+radius*a), zz, dirt, pale)
                   for k,(a,zz,dirt,pale) in enumerate(profile) if k in rows]
            slices.append(rim)
        ring = slices[0][::-1] + slices[1]
        if i in (0,count):
            ends.append(ring)
        if i:
            for k in range(len(ring)):
                a = (k+1) % len(ring)
                mouth = k == len(rows)-1
                uv = [((i-1)/count,0),(t,0),(t,1),((i-1)/count,1)] if mouth else None
                face([prev[k],ring[k],ring[a],prev[a]],int(mouth),uv)
        prev = ring
    for i, ring in enumerate(ends):
        # Stitch matching pairs into quads to keep the end caps concave.
        for k in range(len(rows)-1):
            f = [ring[k],ring[k+1],ring[-2-k],ring[-1-k]]
            face(f[::-1] if i else f)

    # Broken board ends stand above the torn grain. In earth replace them
    # with small spalls, aligned in bands alongside both shoulders.
    for index in range((62, 32, 12)[level]):
        side = 1 if index%2 else -1
        t = rng.uniform(.06,.94)
        x,c,w = line(t)
        y = c + side*(w + bank*rng.uniform(.26,1.24))
        a = rng.uniform(.052,.215) if wood else rng.uniform(.035,.154)
        b = rng.uniform(.009,.044) if wood else a*rng.uniform(.56,1.)
        height = rng.uniform(.018,.084) if wood else rng.uniform(.019,.109)
        theta = rng.uniform(-.13,.13) if wood else rng.uniform(-pi,pi)
        tilt = rng.uniform(-.55,.55)
        n = (5,4,3)[level]
        lower,upper = [],[]
        radius = [rng.uniform(.72,1.19) for _ in range(n)]
        for i in range(n):
            v = 2*pi*i/n
            u = radius[i]*cos(v)
            dx = a*u
            dy = b*radius[i]*sin(v)
            p = dx*cos(theta)-dy*sin(theta)
            q = dx*sin(theta)+dy*cos(theta)
            lower.append(vertex(x+p,y+q,skirt*.78,.83))
            upper.append(vertex(x+.85*p,y+.85*q,height*(1+tilt*u),.3, .28))
        for i in range(n):
            j = (i+1)%n
            face([lower[i],lower[j],upper[j],upper[i]])
        face(lower[::-1])
        face(upper)
    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    assert bm.calc_volume(signed=True)>0
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert min(p.calc_area() for p in bm.faces)>1e-9
    bm.free()
    obj = bpy.data.objects.new(name+'_LOD'+str(level),mesh)
    bpy.context.collection.objects.link(obj)
    for mat in (OAK if wood else ROCK,GAP):
        mesh.materials.append(bpy.data.materials[mat])
    uv = mesh.uv_layers.new(name='UVMap')
    col = mesh.color_attributes.new(name='Wear', type='BYTE_COLOR',domain='CORNER')
    for f in mesh.polygons:
        f.material_index = slots[f.index]
        axis = max(range(3),key=lambda k:abs(f.normal[k]))
        for j,k in enumerate(f.loop_indices):
            v = mesh.loops[k].vertex_index
            p = vertices[v]
            uv.data[k].uv = uvs[f.index][j] if slots[f.index] else (p[(axis+1)%3]*.5,p[(axis+2)%3]*.5)
            col.data[k].color = tones[v]
    mesh.calc_loop_triangles()
    obj.select_set(True)
    return obj


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
materials = {OAK:material('OakWeathered',[.8,.43,.23],[.72,.46,.24]),
             ROCK:material('FieldBoulder',[.345,.306,.27],[.28,.251,.214]),
             GAP:dict(procedural='fissure')}
for label in materials:
    mat = bpy.data.materials.new(label)
    mat.diffuse_color = (.002,.001,.001,1) if label==GAP else (*materials[label]['tint'],1)
modules = []
for j,shape in enumerate(SHAPES):
    bpy.ops.object.select_all(action='DESELECT')
    lods = [make(shape,i) for i in range(3)]
    name = 'SM_'+shape[0]+'_PR'
    bpy.context.view_layer.objects.active = lods[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.fbx(filepath=str(HERE/(name+'.fbx')),use_selection=True,object_types={'MESH'},
                            apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
                            mesh_smooth_type='EDGE',use_triangles=True,use_tspace=True,bake_anim=False,path_mode='STRIP')
    module = dict(name=name,fbx=name+'.fbx',source_blend='Fissures.blend',
                  materials=[m.name for m in lods[0].data.materials], families=['ground_crack'],
                  dimensions_m=[round(d,4) for d in lods[0].dimensions],
                  collision_hulls=0,open_edges=0,pivot='Centre of the gap at ground height.')
    module['class']='kit_floor'
    for i,obj in enumerate(lods):
        module[f'lod{i}_triangles']=len(obj.data.loop_triangles)
        if i:
            obj.hide_render=True
            obj.hide_set(True)
        obj.location.y = j*6
    modules.append(module)
bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Fissures.blend'),compress=True)
data = dict(schema='dink-structures/1',modules=modules,source_blend='Fissures.blend',
            source='Shared FieldBoulder and OakWeathered textures. See Structures/Sets for attribution.',
            lod_note='Keep the broken edges, shoulder and the depth UVs in the same section at every distance.',
            integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface',materials=materials))
(HERE/'manifest.json').write_text(json.dumps(data,indent=1)+'\n')
