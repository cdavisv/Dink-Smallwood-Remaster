"""Blender source for the screen 1 oak floor. Run in background with factory defaults."""
from math import cos, sin, pi
from pathlib import Path
import json
import random

import bmesh
import bpy

DIR = Path(__file__).resolve().parent
NAME = 'SM_Floor_Oak_2m_01'
MATS = ['MI_Stonebrook_FloorOakV1', 'MI_Stonebrook_WroughtIron']
# Each board crosses the grid edge without a bevel or a UV break. Cut the
# real joints inside the module at eight different distances from that edge.
SIDES = (0., .26, .474, .76, 1.008, 1.237, 1.52, 1.774, 2.)
ENDS = (.32, 1.49, .88, 1.79, .55, 1.19, .21, 1.02)
# The V1 oak bake packs 56.8 by 240 thousandths of UV space per face.
# Pick eight actual top-face islands from the original FBX. Leave the
# padding between islands clear, including at board ends and bevels.
GRAIN = ((.0719,.255),(.3393,.255),(.4730,.255),(.2056,.005),
         (.3393,.505),(.4730,.505),(.6067,.005),(.2056,.505))
START = -.004
rng = random.Random(1001)
bpy.ops.wm.read_factory_settings(use_empty=True)
bm = bmesh.new()
uv = bm.loops.layers.uv.new('UVMap')


def panel(verts, tex, slot=0):
    face = bm.faces.new(verts)
    face.material_index = slot
    for loop in face.loops:
        loop[uv].uv = tex(*loop.vert.co)


def board(left, right, end, edge, base, bevel):
    # Both halves of a plank share the same cross section at the outer edge.
    # At a sawn end the high face stops short of the end grain.
    cap = end + (.0028 if edge > end else -.0028)
    shoulder = cap + (.004 if edge > end else -.004)
    def cross(y):
        return [bm.verts.new((x,y,z)) for x,z in
                ((left,-.11),(right,-.11),(right,-.0035),(right-bevel,-.0009),
                 (left+bevel,-.0009),(left,-.0035))]
    a = cross(edge)
    b = cross(cap)
    b[3].co.y = b[4].co.y = shoulder
    u,v = base
    def along(y):
        return v+.003+.117*(y+(2 if edge<end else 0)-end)
    def oak(x,y,z):
        return (u+.002+.0528*(x-left)/(right-left), along(y))
    def side(x,y,z):
        return (u+.002+.21*abs(z), along(y))
    def grain(x,y,z):
        return (u+.002+.0528*(x-left)/(right-left), v+.003+.22*abs(z))
    for j in range(6):
        i = (j-1)%6
        panel((a[i],a[j],b[j],b[i]), side if j in (2,0) else oak)
    panel(a,grain)
    panel((b[0],b[1],b[2],b[5]),grain)
    panel((b[2],b[3],b[4],b[5]),grain)


def fastener(x,y):
    # Keep the top at floor datum. The boards sit 0.9 mm below the crown.
    # A low, irregular five-sided head. The shallow crown catches window light.
    twist = rng.uniform(0,2*pi)
    r = rng.uniform(.0058,.0075)
    rings = [[],[]]
    for i in range(5):
        theta = twist+i*.4*pi
        radius = r*rng.uniform(.88,1.10)
        for row,z in enumerate((-.004,-.00058)):
            rings[row].append(bm.verts.new((x+radius*cos(theta),y+radius*sin(theta),z)))
    low, high = rings
    tip = bm.verts.new((x+.0004,y,0.))
    def iron(a,b,c):
        return (a/2,b/2)
    panel(low,iron,1)
    for i in range(5):
        panel((high[i-1],high[i],tip),iron,1)
        panel((low[i-1],low[i],high[i],high[i-1]),
              lambda a,b,c: ((a+b)/2,c/2),1)


for i, (end,base) in enumerate(zip(ENDS,GRAIN)):
    left,right = SIDES[i],SIDES[i+1]-.006
    bevel = rng.uniform(.0026,.0043)
    for edge,sign in ((START,-1),(START+2,1)):
        board(left,right,end,edge,base,bevel)
        for x in (left+.045,right-.045):
            fastener(x+rng.uniform(-.005,.005),end+sign*rng.uniform(.041,.069))

bmesh.ops.triangulate(bm,faces=list(bm.faces))
bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
assert len(bm.faces)==896 and all(e.is_manifold and e.is_contiguous for e in bm.edges)
mesh = bpy.data.meshes.new(NAME)
bm.to_mesh(mesh)
bm.free()
for mat in MATS:
    mesh.materials.append(bpy.data.materials.new(mat))
mesh.update()
mesh.calc_tangents()
assert all(k.tangent.length>.99 for k in mesh.loops)
mesh.free_tangents()
obj = bpy.data.objects.new(NAME,mesh)
bpy.context.collection.objects.link(obj)
# Preserve the original simple hull, including the small offset from the grid.
bpy.ops.mesh.primitive_cube_add(size=1,location=(.997,.996,-.07))
hull = bpy.context.object
hull.name = 'UCX_'+NAME+'_01'
hull.dimensions = (2,2,.14)
bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
hull.hide_render = True
hull.display_type = 'WIRE'
bpy.context.view_layer.objects.active = obj
obj.select_set(True)
bpy.context.preferences.filepaths.save_version = 0
bpy.ops.wm.save_as_mainfile(filepath=str(DIR/'LaidOak.blend'),compress=True)
bpy.ops.export_scene.fbx(filepath=str(DIR/(NAME+'.fbx')),apply_unit_scale=True,
    apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',use_triangles=True,
    mesh_smooth_type='EDGE',use_tspace=True,bake_anim=False,path_mode='STRIP',object_types={'MESH'})
spec = {'name':NAME,'class':'kit_floor','content_path':'/Game/Dink/Kits/Stonebrook/Refinements/LaidOak/'+NAME,
        'triangles':len(mesh.polygons),'dimensions_m':[round(v,4) for v in obj.dimensions],
        'textures':{name+'_'+channel:where+name+'_'+channel+'.png'
                    for name,where in (('T_Stonebrook_FloorOakV1','../FloorOakV1/Textures/'),
                                       ('T_Stonebrook_WroughtIron','../../Textures/'))
                    for channel in ('BC','N','ORM')},
        'materials':MATS,'fbx':NAME+'.fbx','source_blend':'LaidOak.blend','screen':1,
        'construction':'Eight oak courses, staggered joints and 32 low iron heads over the original 2 m collision box.'}
(DIR/'art_manifest.json').write_text(json.dumps(spec,indent=2)+'\n')
print('LAID OAK',spec)
