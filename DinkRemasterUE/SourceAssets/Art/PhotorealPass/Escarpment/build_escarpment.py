"""Weathered sandstone beds on the solid trace beneath the main escarpment."""
import json
from math import cos, sin, pi, copysign
from pathlib import Path
import bmesh
import bpy
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parent
MATERIAL = 'MI_Escarpment_Sandstone'
SOURCE = 'Escarpment.blend'
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.data.materials.new(MATERIAL).diffuse_color = (.32,.18,.1,1.)


def shape(name, seed, level):
    # A thick root, lips at the harder beds and a chipped cap with a fluted face.
    bm = bmesh.new()
    stain = bm.verts.layers.float.new('Seam')
    n = [32,20,12][level]
    profile = [(-.50,.88,0),(-.20,1.,0),(-.05,.97,.08),(.10,1.,.1),(.18,.89,.6),
               (.21,.88,.88),(.23,.97,.2),(.37,.96,.17),(.48,.88,.6),(.53,.865,.74),
               (.55,.98,.11),(.69,.93,.18),(.8,.89,.1),(.86,.91,.03),(.915,.82,0),
               (.95,.71,0),(.98,.52,0),(.988,.29,0)]
    if level == 1:
        profile = [profile[i] for i in (0,1,3,5,6,7,9,10,12,13,14,15,17)]
    if level == 2:
        profile = [profile[i] for i in (0,1,3,5,7,9,10,13,15,17)]
    rings = []
    def sign_power(t):
        return copysign(abs(t)**.56,t)
    for z,r,shade in profile:
        ring=[]
        for j in range(n):
            a = 2*pi*j/n
            u,v = sign_power(cos(a)),sign_power(sin(a))
            fracture = .032*sin(5*a+seed)+.025*sin(9*a+seed*6+z*.53)+.018*sin(7*a+z*3)
            x = r*u*(1+fracture)+.11*(z-.3)*cos(seed)-.05*sin(z*3+seed)
            y = r*v*(1.0+fracture+(.079*sin(u*10+seed+z)+.05*cos(5*u-seed))*(1-z*.42))
            y += .14*(z-.1)+.07*sin(x*4+seed)
            h = z + .115*x*sin(seed*13)+.037*sin(x*6+seed*1.7)+.03*sin(5*y+3*x)
            h -= max(z,0)*(.15*abs(sin(3*x+seed))+max(0,x-.28)*.28*(.5+.5*cos(seed)))
            vtx = bm.verts.new((x*.84,y*.29,h))
            vtx[stain] = shade
            ring.append(vtx)
        rings.append(ring)
    for left,right in zip(rings,rings[1:]):
        for i in range(n):
            bm.faces.new([left[i-1],left[i],right[i],right[i-1]])
    for ring in (rings[0],rings[-1]):
        centre = bm.verts.new(sum((v.co for v in ring),ring[0].co*0)/n)
        for i in range(n):
            bm.faces.new((centre,ring[i],ring[i-1]))
    bmesh.ops.triangulate(bm,faces=list(bm.faces),quad_method='FIXED')
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert min(f.calc_area() for f in bm.faces) > .000001 and bm.calc_volume(signed=True)>0
    bm.faces.ensure_lookup_table()
    bvh=BVHTree.FromBMesh(bm)
    for a,b in bvh.overlap(bvh):
        if a<b:
            assert set(bm.faces[a].verts).intersection(bm.faces[b].verts), (name, level, a, b)
    uv=bm.loops.layers.uv.new('UVMap')
    tint=bm.loops.layers.color.new('Weathering')
    for edge in bm.edges:
        edge.smooth = edge.calc_face_angle() < .68
    for face in bm.faces:
        face.smooth = True
        axis=max(range(3),key=lambda i:abs(face.normal[i]))
        for corner in face.loops:
            p=corner.vert.co
            x,y,z=p
            low=min(1.,max(0.,.76-z+.12*sin(13*x+seed)))
            stripe=.5+.5*cos(z*26+sin(x*6)*.59+seed)
            dirt=.08+.41*low+.16*stripe+.78*corner.vert[stain]
            corner[tint]=(min(1.,dirt),.26*low,.3*(1.-low)*stripe**3,1.)
            corner[uv].uv=(p[(axis+1)%3]*.74+seed*.28,p[(axis+2)%3]*.74+.12*seed)
    mesh=bpy.data.meshes.new(name+f'_LOD{level}')
    mesh.materials.append(bpy.data.materials[MATERIAL])
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.calc_loop_triangles()
    ob=bpy.data.objects.new(mesh.name,mesh)
    bpy.context.collection.objects.link(ob)
    ob.select_set(True)
    return ob


rows=[]
for i,seed in enumerate([1.2,2.73,4.9,7.15,10.8]):
    name=f'SM_Escarpment_{i+1:02d}_PR'
    bpy.ops.object.select_all(action='DESELECT')
    lods=[shape(name,seed,l) for l in range(3)]
    bpy.context.view_layer.objects.active=lods[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.fbx(filepath=str(ROOT/(name+'.fbx')),use_selection=True,object_types={'MESH'},
                            apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
                            mesh_smooth_type='EDGE',use_triangles=True,use_tspace=True,bake_anim=False,path_mode='STRIP')
    item={'name':name,'fbx':name+'.fbx','source_blend':SOURCE,'class':'kit_piece','materials':[MATERIAL],
          'families':['cliff_face'],'dimensions_m':[round(v,4) for v in lods[0].dimensions],
          'pivot':'Centre of the exposed face at ground level. Lower half metre buried.',
          'collision_hulls':0,'open_edges':0}
    for level,ob in enumerate(lods):
        item[f'lod{level}_triangles']=len(ob.data.loop_triangles)
        if level:
            ob.hide_set(True)
            ob.hide_render=True
    rows.append(item)
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/SOURCE),compress=True)
files={role:'/Game/Dink/Photoreal/Structures/Textures/T_Terrain_FieldBoulder_'+role for role in ('BC','N','ORM','H','Macro')}
mat=dict(files=files,tint=(.93,.62,.41),dirt=(.036,.02,.012),dirt_amount=1.,macro=.32,
         moss=(.078,.081,.03),pale=(.56,.375,.21),pale_amount=.47)
integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface',materials={MATERIAL:mat})
manifest=dict(schema='dink-structures/1',modules=rows,integration=integration,source_blend=SOURCE,
              source='Shared FieldBoulder set. See Structures/Sets/FieldBoulder/set.json for attribution.')
(ROOT/'manifest.json').write_text(json.dumps(manifest,indent=1)+'\n')
