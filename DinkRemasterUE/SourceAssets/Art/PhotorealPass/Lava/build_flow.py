"""Surface relief for the two connected Hellfire rooms. Run from Blender in background mode."""
import json
from pathlib import Path

import bpy
import bmesh
from mathutils import Vector, noise

HERE = Path(__file__).resolve().parent
MAT = 'M_Hellfire_Flow'
STEP = .0675


def point(x, y):
    # Signed distance to the two strips of turf in the painted ground. x is
    # continuous through the room join at 600. Distances are in map pixels.
    u, v = x*STEP, y*STEP
    def n(f, seed):
        return noise.noise(Vector((u*f,v*f,seed)), noise_basis='PERLIN_NEW')
    path = max(35-x, x-1162, 300-y, y-369)
    arena = max(635-x,x-1164,100-y,y-369)
    edge = min(path,arena)+n(.59,7)*4.6+n(1.54,15)*2.4
    # Do not raise the reachable strips, even where the original paint
    # extends a short way across a line of hardness.
    dist = min(edge-2, max(74-x, x-1125,302-y,y-369)-5, max(676-x,x-1125,102-y,y-369)-5)
    mix = min(1.,max(0.,(dist+11)/11))
    rim = min(1.,max(0.,(dist+2)/14))
    folds = n(.16,4.7)+.55*n(.49,27)+.28*n(1.04,10)
    ridge = max(0.,min(1.,.49+.87*folds))
    h = .027+(.45+.55*rim)*(.156*ridge**1.6+.069*(.5+.5*n(1.63,24)))
    heat = min(1.,max(0.,1-ridge+.15*n(1.03,53)))
    return (u,-v,-.064+mix*(h+.064)),(heat,rim,ridge,1.)


def section(screen, level, mat):
    name = f'SM_Lava_Flow_{screen}_LOD{level}'
    # Keep the Y sampling identical on every LOD so that any combination
    # of near and far surfaces agrees along the entire crossing.
    nx,ny = (120,72,40)[level],64
    base = 600*(screen-85)
    pts,faces,tints = [],[],[]
    for j in range(ny+1):
        for i in range(nx+1):
            x,y = base+600*i/nx,400*j/ny
            (u,v,z),tint = point(x,y)
            pts.append((u-STEP*(base+300),v+STEP*200,z))
            tints.append(tint)
            if i and j:
                d = len(pts)-1
                a,b,c = d-nx-2,d-nx-1,d-1
                faces.extend(((a,c,b),(b,c,d)) if abs(pts[b][2]-pts[c][2])<abs(pts[a][2]-pts[d][2])
                             else ((a,c,d),(a,d,b)))
    top = len(faces)
    # Wind the rim in the same order as seen from above.
    step = nx+1
    rim = [j*step for j in range(ny)]+[ny*step+i for i in range(nx)]
    rim += [j*step+nx for j in range(ny,0,-1)]+list(range(nx,0,-1))
    start = len(pts)
    for i,a in enumerate(rim):
        k = (i+1)%len(rim)
        b = rim[k]
        pts.append((*pts[a][:2],-.19))
        tints.append((0,0,1,1))
        faces.extend(((b,a,start+i),(start+i,start+k,b)))
    centre = len(pts)
    pts.append((0,0,-.19))
    tints.append((0,0,1,1))
    for i in range(len(rim)):
        faces.append((start+(i+1)%len(rim),start+i,centre))

    mesh = bpy.data.meshes.new(name)
    mesh.from_pydata(pts,[],faces)
    mesh.update()
    bm = bmesh.new()
    bm.from_mesh(mesh)
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert min(f.calc_area() for f in bm.faces)>1e-8 and bm.calc_volume(signed=True)>0
    bm.free()
    obj = bpy.data.objects.new(name,mesh)
    bpy.context.collection.objects.link(obj)
    mesh.materials.append(mat)
    uv = mesh.uv_layers.new(name='UVMap')
    color = mesh.color_attributes.new(name='Crust',type='BYTE_COLOR',domain='CORNER')
    for f in mesh.polygons:
        f.use_smooth = f.index<top
        for i in f.loop_indices:
            a = mesh.loops[i].vertex_index
            x,y,z = pts[a]
            u,v = x+STEP*base,y
            if abs(f.normal.z)<.1:
                u,v = (x if abs(f.normal.y)>.5 else y),z
            uv.data[i].uv = u/3.6,v/3.6
            color.data[i].color = tints[a]
    return obj


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    mat = bpy.data.materials.new(MAT)
    modules = []
    for screen in (85,86):
        name = f'SM_Lava_Flow_{screen}'
        bpy.ops.object.select_all(action='DESELECT')
        obs = [section(screen,i,mat) for i in range(3)]
        for ob in obs:
            ob.select_set(True)
        bpy.context.view_layer.objects.active = obs[0]
        tris = [len(o.data.polygons) for o in obs]
        print(name,tris,flush=True)
        assert 20000>=tris[0]>tris[1]>tris[2]
        bpy.ops.export_scene.fbx(filepath=str(HERE/(name+'.fbx')),use_selection=True,object_types={'MESH'},
            apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
            mesh_smooth_type='FACE',use_tspace=True,use_triangles=True,bake_anim=False,path_mode='STRIP')
        for i,o in enumerate(obs):
            o.location.x = (screen-85)*40.5
            if i:
                o.hide_render = True
                o.hide_set(True)
        modules.append(dict(name=name,fbx=name+'.fbx',source_blend='Lava.blend',materials=[MAT],
            dimensions_m=[round(v,5) for v in obs[0].dimensions],families=['lava'],collision_hulls=0,open_edges=0,
            lod0_triangles=tris[0],lod1_triangles=tris[1],lod2_triangles=tris[2],pivot='Screen centre on the original floor.',
            **{'class':'prop_large'}))
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Lava.blend'),compress=True)
    row = dict(procedural='lava',files={k:'/Game/Dink/Textures/Environment/T_Env_LavaCrust_'+k
                                      for k in ('BC','N','ORM','Macro','E')})
    kit = dict(schema='dink-structures/1',modules=modules,source_blend='Lava.blend',
               source='Original geometry and material using the shared Terrain/LavaCrust set. See its set.json for credits.',
               integration=dict(materials={MAT:row}))
    (HERE/'manifest.json').write_text(json.dumps(kit,indent=1)+'\n')


if __name__=='__main__':
    build()
