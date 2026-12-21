"""Model the forked thorn on screen 192 with enough silhouette to signal contact damage."""
from math import cos, sin, pi, tau
import json
from pathlib import Path
import random

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
NAME = 'SM_Darklands_Briar_PR'
BARK, TIP = 'MI_Briar_Bark', 'MI_Briar_Thorn'
# World metres. The dark buried fork splits into opposing climbing canes.
STEMS = [
    ((-.12,.08,-.11),(.13,-.24,.05),(.33,-.34,.33),(.74,-.22,.45),.087),
    ((-.055,.014,-.009),(-.18,.01,.17),(-.62,.13,.12),(-.77,.07,.49),.076),
    ((.13,-.115,.081),(.13,.15,.18),(.52,.31,.13),(.46,.38,.57),.048),
    ((-.21,.05,.102),(-.38,-.08,.12),(-.28,-.36,.38),(-.53,-.38,.43),.046),
    ((.305,-.202,.234),(.27,-.204,.41),(.21,-.17,.50),(.249,-.123,.64),.034),
    ((-.436,.062,.19),(-.435,.211,.218),(-.375,.31,.27),(-.563,.38,.39),.037),
]


def curve(points,t):
    a,b,c,d = points
    return (1-t)**3*a + 3*t*(1-t)**2*b + 3*(1-t)*t*t*c + t**3*d


def build(level):
    xyz, colours, faces, materials, tex = [],[],[],[],[]
    def shoot(pts, radii, count, slot, seed):
        length = 0.
        u = Vector((0.,1.,0.))
        start = len(xyz)
        for j,pt in enumerate(pts):
            direction = (pts[min(j+1,len(pts)-1)]-pts[max(0,j-1)]).normalized()
            v = direction.cross(u).normalized()
            u = v.cross(direction).normalized()
            rad = radii[j]
            if j:
                old = length
                length += (pt-pts[j-1]).length
            for i in range(count):
                angle = tau*i/count
                fluting = 1+.063*sin(angle*4+seed+j*.13)+.039*cos(angle*3-1.2+seed+j*.8)
                xyz.append(pt+rad*fluting*(u*cos(angle)+v*sin(angle)))
                t = j/(len(pts)-1)
                dark = .26+.52*(1-t)**2+.105*sin(angle*4+seed)
                colours.append((dark,0,.12*t if not slot else .62*t*t,1))
                if j:
                    k = start+j*count+i
                    l = start+j*count+(i+1)%count
                    faces.append((k-count,l-count,l,k))
                    materials.append(slot)
                    tex.append([(.31*seed+dist*.62, .09+(seed%7)/7+(a/count-.5)*.117)
                                for a,dist in ((i,old),(i+1,old),(i+1,length),(i,length))])
        for base,step in ((start,-1),(len(xyz)-count,1)):
            faces.append([base+i for i in range(count)][::step])
            materials.append(slot)
            tex.append([(.5+.013*cos(tau*i/count),.5+.013*sin(tau*i/count)) for i in range(count)][::step])

    for seed,stem in enumerate(STEMS):
        points = list(map(Vector,stem[:4]))
        radius = stem[4]
        count = (18,12,7)[level]
        path = [curve(points,i/count) for i in range(count+1)]
        widths = [radius*((1-i/count)**.82*.99+.014)*(1+.065*cos(i/count*9*pi)) for i in range(count+1)]
        shoot(path,widths,(10,7,5)[level],0,seed)
        rng = random.Random(171+seed)
        number = 12 if seed<2 else 7
        for i in range(number):
            t = .12+(.765*i+rng.uniform(-.023,.023))/(number-1)
            if level==2 and i%3==1:
                continue
            root = curve(points,t)
            axis = (curve(points,t+.004)-curve(points,t-.004)).normalized()
            tilt = (Vector((0,0,1)) if i%2 else Vector((0,1 if i%4 else -1,.57)))
            outward = (tilt-axis*axis.dot(tilt)).normalized()
            if outward.z<-.22:
                outward = -outward
            r = radius*(1-t)**.82
            size = (.175 if seed<2 else .122)*(1-t*.46)*rng.uniform(.79,1.22)
            thorn = [root+outward*r*.58,root+outward*(r+size*.27),
                     root+outward*(r+size*.72)-axis*(.086*size),
                     root+outward*(r+size)-axis*(.43*size)]
            if level==0:
                shoot(thorn,[min(.038,r*.87),.158*size,.069*size,.001],7,1,i+seed)
            else:
                shoot([thorn[0],thorn[2],thorn[3]],[min(.037,r*.9),.081*size,.001],
                      5 if level==1 else 3,1,i+seed)
    mesh=bpy.data.meshes.new(NAME)
    mesh.from_pydata(xyz,[],faces)
    mesh.update()
    bm=bmesh.new()
    bm.from_mesh(mesh)
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert min(f.calc_area() for f in bm.faces)>1.e-9
    assert bm.calc_volume(signed=True)>0.
    bm.free()
    obj=bpy.data.objects.new(NAME+'_LOD'+str(level),mesh)
    bpy.context.collection.objects.link(obj)
    for label in (BARK,TIP):
        mesh.materials.append(bpy.data.materials[label])
    uv=mesh.uv_layers.new(name='UVMap')
    colours_attr=mesh.color_attributes.new(name='Weathering',type='BYTE_COLOR',domain='CORNER')
    for f in mesh.polygons:
        f.material_index=materials[f.index]
        f.use_smooth=len(f.vertices)==4
        for j,k in enumerate(f.loop_indices):
            uv.data[k].uv=tex[f.index][j]
            colours_attr.data[k].color=colours[mesh.loops[k].vertex_index]
    mesh.calc_loop_triangles()
    obj.select_set(True)
    return obj


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version=0
files={r:'/Game/Dink/Photoreal/Structures/Textures/T_Terrain_OakWeathered_'+r for r in ('BC','N','ORM','H','Macro')}
materials={
    BARK:dict(files=files,tint=(.35,.20,.135),dirt=(.055,.029,.021),dirt_amount=.86,macro=.28,
              pale=(.34,.17,.073),pale_amount=.49),
    TIP:dict(files=files,tint=(1.3,.46,.19),dirt=(.21,.036,.009),dirt_amount=.84,macro=.15,
             pale=(.95,.65,.37),pale_amount=.71)
}
for label,r in materials.items():
    bpy.data.materials.new(label).diffuse_color=(*r['tint'],1)
lods=[build(level) for level in range(3)]
bpy.context.view_layer.objects.active=lods[0]
bpy.context.view_layer.update()
bpy.ops.export_scene.fbx(filepath=str(ROOT/(NAME+'.fbx')),use_selection=True,object_types={'MESH'},
                        apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
                        mesh_smooth_type='EDGE',use_triangles=True,use_tspace=True,bake_anim=False,path_mode='STRIP')
row=dict(name=NAME,fbx=NAME+'.fbx',source_blend='Briar.blend',materials=list(materials),families=['thorn_branch'],
         dimensions_m=[round(x,4) for x in lods[0].dimensions],open_edges=0,collision_hulls=0,
         pivot='Buried base of the fork. Place the root 11 cm below ground.')
row['class']='prop'
for i,obj in enumerate(lods):
    row[f'lod{i}_triangles']=len(obj.data.loop_triangles)
    if i:
        obj.hide_render=True
        obj.hide_set(True)
assert 6000>=row['lod0_triangles']>row['lod1_triangles']>row['lod2_triangles']
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'Briar.blend'),compress=True)
data=dict(schema='dink-structures/1',modules=[row],source_blend='Briar.blend',
          source='OakWeathered shared set. Attribution in Structures/Sets/OakWeathered/set.json.',
          integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface',materials=materials))
print(row)
(ROOT/'manifest.json').write_text(json.dumps(data,indent=1)+'\n')
