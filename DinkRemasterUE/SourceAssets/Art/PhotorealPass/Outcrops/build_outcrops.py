"""Build jointed upland rocks and thin weathered slabs for closed map contours."""
import json
import math
from math import sin, cos, tau
from pathlib import Path

import bmesh
import bpy
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parent
NAMES = ('Tor','Spur','Crown','Shelf','Heel','Rubble')
GRANITE = 'MI_Outcrop_Granite'
LICHEN = 'MI_Outcrop_Lichen'
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
for mat in [GRANITE,LICHEN]:
    bpy.data.materials.new(mat)
# Consecutive beds share the same fracture plane. The upper values are
# exposed heights in metres. Local X intervals run left to right.
FORMS = [
    ([-3.,-.85,1.59,3.], [2.75,4.85,3.88], 4.8, .27, .19),
    ([-3.,.72,3.], [4.22,2.91], 4.4, -.39, -.26),
    ([-3.,-1.2,.15,3.],[3.24,2.32,3.98], 4.9, .21, -.22),
    ([-3.,-.42,3.], [2.4,1.84], 4.7, -.16, .18),
    ([-3.,1.44,3.], [2.62,2.9], 4., .22, -.16),
    ([-3.,-.91,1.3,3.], [1.1,1.83,1.42], 4., -.08, .19),
]


def build(index,level,name,mat):
    cuts,heights,width,lean,dip = FORMS[index]
    bm = bmesh.new()
    occlusion = bm.verts.layers.float.new('Joint')
    seed = 8.725*index+1.39
    n = (24,16,10)[level]
    layers = [(-.64,.79),(-.41,.96),(-.23,1.),(-.01,.994),(.15,.949),(.21,.917),(.235,.87),
              (.27,.935),(.41,.927),(.55,.818),(.624,.786),(.65,.819),(.767,.765),
              (.836,.741),(.89,.638),(.954,.475),(.981,.364),(.999,.196)]
    if level == 1:
        layers = [layers[i] for i in [0,1,2,4,6,7,9,11,12,13,14,16,17]]
    if level == 2:
        layers = [layers[i] for i in [0,2,5,8,11,13,15,17]]
    for k,peak in enumerate(heights):
        left,right=cuts[k:k+2]
        cx = (left+right)*.5
        seed += 3.37
        rings = []
        for t,scale in layers:
            ring = []
            for j in range(n):
                a = tau*j/n
                # Irregular polygonal shoulders with tilted bedding and staggered joints.
                x,y = cos(a),sin(a)
                d = max(abs(x),abs(y),.63*abs(x+y),.57*abs(x-y))
                x,y = x/d,y/d
                r = scale*(.924+.046*cos(3*a+.31*t+seed)+.024*sin(7*a+seed)+.019*sin(9*a-6*t))
                u = cx + (right-left)*.49*x*r
                v = width*(.49*y*r+.037*sin(seed)+.027*sin(5*a+seed)*r)
                z = (t*peak if t>=0 else t*4.3)
                z += (.12*cos(2.3*u+seed)+.08*sin(4.6*v+u)+dip*u+.14*v*cos(seed))*max(0.,min(1.,t+.65))
                # The shearing field is shared, so the two sides of a fault cannot swap order.
                p = bm.verts.new((u+lean*z+.24*v+.062*cos(4*z+v),v+.18*z*sin(index*2.),z))
                p[occlusion] = max(.63 if t==.235 else .0, max(0.,1.-min(u-left,right-u)*3.8))
                ring.append(p)
            rings.append(ring)
        for a,b in zip(rings,rings[1:]):
            for i in range(n):
                bm.faces.new([a[i-1],a[i],b[i],b[i-1]])
        for ring in (rings[0],rings[-1]):
            centre = bm.verts.new(sum((v.co for v in ring),ring[0].co*0)/n)
            for i in range(n):
                bm.faces.new([centre,ring[i],ring[i-1]])
    # Same rectangular bounds on every LOD. Sink the bases below the shoulder.
    for axis,size in enumerate((6.,width)):
        lo = min(v.co[axis] for v in bm.verts)
        hi = max(v.co[axis] for v in bm.verts)
        for v in bm.verts:
            v.co[axis] = ((v.co[axis]-lo)/(hi-lo)-.5)*size
    bmesh.ops.triangulate(bm,faces=list(bm.faces),quad_method='BEAUTY')
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
    assert min(f.calc_area() for f in bm.faces) > 1e-6 and bm.calc_volume(signed=True)>0
    bm.faces.ensure_lookup_table()
    tree=BVHTree.FromBMesh(bm)
    for a,b in tree.overlap(tree):
        if a<b:
            assert set(bm.faces[a].verts).intersection(bm.faces[b].verts),(name,level,a,b)
    uv = bm.loops.layers.uv.new('UVMap')
    tint = bm.loops.layers.color.new('Weathering')
    for e in bm.edges:
        e.smooth = e.calc_face_angle()<.67
    for f in bm.faces:
        f.smooth=True
        axis = max(range(3),key=lambda a:abs(f.normal[a]))
        for loop in f.loops:
            p=loop.vert.co
            x,y,z=p
            seam=loop.vert[occlusion]
            low=min(1.,max(0.,.75-z*.46+.21*cos(x*3+y)))
            moss=.2+.39*low+.21*sin(4*x+2*z)+.22*cos(3*y-z*5+seed)
            vein=(.5+.5*cos(12*z-3*x+.55*sin(5*y+3*x)))**12
            loop[tint]=(min(1.,.04+.78*seam+.42*low),max(0.,moss*(1.-seam)),.37*vein*(1.-low),1.)
            loop[uv].uv=(p[(axis+1)%3]*.41+index*.27,p[(axis+2)%3]*.41+.18*index)
    mesh=bpy.data.meshes.new(name+f'_LOD{level}')
    mesh.materials.append(bpy.data.materials[mat])
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    mesh.calc_loop_triangles()
    ob=bpy.data.objects.new(mesh.name,mesh)
    bpy.context.collection.objects.link(ob)
    ob.select_set(True)
    return ob


rows=[]
for i,label in enumerate(NAMES):
    name='SM_Outcrop_'+label+'_PR'
    mat=LICHEN if i in (1,3,5) else GRANITE
    bpy.ops.object.select_all(action='DESELECT')
    lods=[build(i,level,name,mat) for level in range(3)]
    bpy.context.view_layer.objects.active=lods[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.fbx(filepath=str(ROOT/(name+'.fbx')),use_selection=True,object_types={'MESH'},
                             apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
                             mesh_smooth_type='EDGE',use_triangles=True,use_tspace=True,bake_anim=False,path_mode='STRIP')
    item={'name':name,'fbx':name+'.fbx','source_blend':'Outcrops.blend','class':'kit_piece',
          'families':['rock_mass'],'materials':[mat],'open_edges':0,'collision_hulls':0,'camera_hull':True,
          'dimensions_m':[round(v,4) for v in lods[0].dimensions],
          'pivot':'Centre of footprint on landform. Only the camera queries the hull made during import.'}
    for level,ob in enumerate(lods):
        item[f'lod{level}_triangles']=len(ob.data.loop_triangles)
        if level:
            ob.hide_render=True
            ob.hide_set(True)
    rows.append(item)
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'Outcrops.blend'),compress=True)
files={role:'/Game/Dink/Photoreal/Structures/Textures/T_Terrain_FieldBoulder_'+role for role in ('BC','N','ORM','H','Macro')}
def stone(colour,lichen):
    return dict(files=files,tint=colour,dirt=(.047,.042,.037),dirt_amount=.98,macro=.44,
                moss=lichen,pale=(.59,.565,.51),pale_amount=.58)
integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface',materials={
    GRANITE:stone((.55,.57,.575),(.064,.079,.038)), LICHEN:stone((.68,.647,.566),(.116,.128,.047))})
manifest=dict(schema='dink-structures/1',modules=rows,integration=integration,source_blend='Outcrops.blend',
              source='Shared FieldBoulder set. See Structures/Sets/FieldBoulder/set.json for attribution.')
(ROOT/'manifest.json').write_text(json.dumps(manifest,indent=1)+'\n')
