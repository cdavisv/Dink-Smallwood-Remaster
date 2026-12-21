"""Wind-exposed slate above a drift at the eaves. The roof pitch comes from snow_roof in build_buildings."""
from math import sin, cos, pi, exp
from pathlib import Path
import json

import bpy
import bmesh
from mathutils import noise, Vector

KIT = Path(__file__).resolve().parent
NAME = 'SM_LedgeRoof_Snow_PR'
MAT = 'MI_Ledge_Snow'
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.data.materials.new(MAT).diffuse_color = (.83,.88,.94,1)


def point(x,y,edge):
    r = max(abs(x),abs(y))
    # Break through to slate where the wind scours the southern face.
    drift = .08 + .055*cos(1.3*x+.53*y) + .034*sin(2.64*x-.92*y)
    drift += .09*noise.fractal(Vector((x*.84,y*.84,.3)),1.,2.,3)
    drift -= .23*exp(-((x+1.9)**2/8+(y+3.56-.21*sin(x*1.7))**2/.66))
    drift -= .17*exp(-((x-3.6)**2/1.65+(y+4.4)**2/.49))
    drift -= .14*exp(-((x-3.4)**2/1.2+(y-.2)**2/5))
    drift += .08*exp(-((r-5.64)**2/.09))
    return (x,y,4.30 - r*(4.14/5.9) + drift - edge)


def build(level, steps):
    verts, faces = [(0,0,4.38)], []
    for n in range(1,steps+1):
        # Concentric squares put a vertex exactly on each hip at every level.
        size = 5.92*n/steps
        start = len(verts)
        for side in range(4):
            a = side*pi/2
            for j in range(2*n):
                u = (j-n)*size/n
                v = -size
                x,y = u*cos(a)-v*sin(a), v*cos(a)+u*sin(a)
                verts.append(point(x,y,.06 if n == steps else 0))
        for s in range(4):
            for j in range(2*n):
                outer = start+s*2*n+j
                after = start+(s*2*n+j+1)%(8*n)
                if n == 1:
                    faces.append((0,outer,after))
                    continue
                inner = start-8*(n-1)
                a = inner+(s*(2*n-2)+max(0,j-1))%(8*(n-1))
                b = inner+(s*(2*n-2)+min(2*n-2,j))%(8*(n-1))
                faces.append((a,outer,after) if a==b else (a,outer,after,b))
    bottom = len(verts)
    verts.append((0,0,3.77))
    for i in range(8*steps):
        x,y,z = verts[start+i]
        verts.append((x*.992,y*.992,min(-.025,z-.06)))
        j = (i+1)%(8*steps)
        faces.extend(((start+j,start+i,bottom+1+i,bottom+1+j),(bottom,bottom+1+j,bottom+1+i)))
    mesh = bpy.data.meshes.new(NAME+f'_LOD{level}')
    mesh.from_pydata(verts,[],faces)
    mesh.materials.append(bpy.data.materials[MAT])
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges) and bm.calc_volume(signed=True)>0
    bm.free()
    uv = mesh.uv_layers.new(name='UVMap')
    for f in mesh.polygons:
        f.use_smooth = True
        for k in f.loop_indices:
            x,y,z = verts[mesh.loops[k].vertex_index]
            uv.data[k].uv = (x/2.7+.5,y/2.7+.5)
    mesh.calc_loop_triangles()
    ob = bpy.data.objects.new(mesh.name,mesh)
    bpy.context.collection.objects.link(ob)
    ob.select_set(True)
    return ob


lods = [build(i,n) for i,n in enumerate((17,12,9))]
bpy.context.view_layer.objects.active = lods[0]
bpy.context.view_layer.update()
bpy.ops.export_scene.fbx(filepath=str(KIT/(NAME+'.fbx')), use_selection=True, object_types={'MESH'},
                         apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                         mesh_smooth_type='EDGE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
row = {'name': NAME, 'fbx': NAME+'.fbx', 'source_blend':'RoofSnow.blend', 'class':'kit_piece',
       'materials':[MAT], 'families':['snow_house_roof'], 'dimensions_m':[round(v,4) for v in lods[0].dimensions],
       'open_edges':0, 'collision_hulls':0, 'material_exception':'Reuses the terrain SnowFresh colour, normal and ORM maps.'}
for i, ob in enumerate(lods):
    row[f'lod{i}_triangles'] = len(ob.data.loop_triangles)
    if i:
        ob.hide_set(True)
        ob.hide_render = True
bpy.ops.wm.save_as_mainfile(filepath=str(KIT/'RoofSnow.blend'),compress=True)
(KIT/'snow.json').write_text(json.dumps(row,indent=1)+'\n')
