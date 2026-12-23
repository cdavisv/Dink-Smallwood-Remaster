"""Bedded sandstone ledges and talus on the solid trace beneath the main escarpment.

23 Dec 2026: the five rounded loaves of the first kit read as a row of sandbags. This kit is bedded rock: each ledge is a
stack of two to four flat beds with square, jointed plan outlines, stepped back bed by bed, with eroded partings between
them, vertical joints through the stack and a flat chipped top. Eight ledges in four native lengths (Scripts/escarpment.py
picks the length nearest its run, so no piece is stretched far) and three talus groups of broken slabs.
blender -b --factory-startup -t 4 --python-exit-code 1 --python build_escarpment.py
"""
import json
import random
from math import cos, sin, pi, copysign
from pathlib import Path
import bmesh
import bpy
from mathutils import Vector, Matrix
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parent
MATERIAL = 'MI_Escarpment_Sandstone'
SOURCE = 'Escarpment.blend'
bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
bpy.data.materials.new(MATERIAL).diffuse_color = (.32,.18,.1,1.)
# name suffix, native length (m), depth (m), beds, seed
LEDGES = [('01',1.68,.62,3,11), ('02',1.68,.70,2,23), ('03',1.68,.56,4,37), ('04',.95,.60,2,41), ('05',.95,.52,3,53),
          ('06',2.8,.74,3,67), ('07',2.8,.64,4,71), ('08',3.8,.78,3,83)]
TALUS = [('Talus_01',1.5,.8,6,101), ('Talus_02',1.2,.7,4,113), ('Talus_03',1.9,.9,8,127)]


def finish(bm, name, level, seed, check=True):
    bmesh.ops.triangulate(bm,faces=list(bm.faces),quad_method='FIXED')
    bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
    assert all(e.is_manifold and e.is_contiguous for e in bm.edges), name
    assert bm.calc_volume(signed=True)>0, name
    bm.faces.ensure_lookup_table()
    if check:
        bvh=BVHTree.FromBMesh(bm)
        for a,b in bvh.overlap(bvh):
            if a<b:
                assert set(bm.faces[a].verts).intersection(bm.faces[b].verts), (name, level, a, b)
    stain = bm.verts.layers.float['Seam']
    uv=bm.loops.layers.uv.new('UVMap')
    tint=bm.loops.layers.color.new('Weathering')
    top = max(v.co.z for v in bm.verts)
    for edge in bm.edges:
        edge.smooth = edge.calc_face_angle() < .62
    for face in bm.faces:
        face.smooth = True
        axis=max(range(3),key=lambda i:abs(face.normal[i]))
        for corner in face.loops:
            p=corner.vert.co
            x,y,z=p
            low=min(1.,max(0.,.34-z+.1*sin(13*x+seed)))
            stripe=.5+.5*cos(z*31+sin(x*5)*.5+seed)
            up=max(0.,face.normal.z)
            # R damp and dirt: the buried foot, the eroded partings and joints, runoff below each bed; G algae low on the
            # shaded side and in the partings; B bleached crowns and bench tops
            dirt=.06+.5*low+.12*stripe+.8*corner.vert[stain]
            corner[tint]=(min(1.,dirt),min(1.,.3*low+.35*corner.vert[stain]*(.5+.5*sin(7*x+seed))),
                          min(1.,.18+.55*up*(.6+.4*sin(9*x+4*y+seed))+.2*(z/top if top>0 else 0)*stripe),1.)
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


def ledge(name, length, depth, beds, seed, level):
    rng = random.Random(seed)
    bm = bmesh.new()
    stain = bm.verts.layers.float.new('Seam')
    n = [72,40,22][level]
    hx, hy = length/2, depth/2
    # joints: vertical cracks through the whole stack; chips: corners and faces broken off one bed
    joints = [(rng.uniform(0,2*pi), rng.uniform(.035,.07), rng.uniform(.05,.11)) for _ in range(2+int(length*1.6))]
    heights = [rng.uniform(.6,1.4) for _ in range(beds)]
    total = sum(heights)
    heights = [h/total for h in heights]
    z = 0.; rows = []
    # the foot bed is the largest; each bed above steps back by a few centimetres on one side or both, and shifts along
    sx, sy, ox, oy = 1., 1., 0., 0.
    for k,h in enumerate(heights):
        if k:
            sx *= rng.uniform(.80,.97); sy *= rng.uniform(.72,.95)
            ox += rng.uniform(-.06,.06)*length; oy += rng.uniform(-.25,.25)*hy*(1-sy)*2
        chips = [(rng.uniform(0,2*pi), rng.uniform(.1,.3), rng.uniform(.06,.2)) for _ in range(rng.randint(2,4+int(length)))]
        boxy = rng.uniform(.26,.42)
        tilt = (rng.uniform(-.02,.02), rng.uniform(-.03,.03))
        rows.append(dict(z0=z, z1=z+h, sx=sx, sy=sy, ox=ox, oy=oy, chips=chips, boxy=boxy, tilt=tilt, ph=rng.uniform(0,6.28)))
        z += h

    def outline(row, a, zrel):
        u, v = copysign(abs(cos(a))**row['boxy'],cos(a)), copysign(abs(sin(a))**row['boxy'],sin(a))
        r = 1.
        for ja,jw,jd in joints:
            d = abs((a-ja+pi)%(2*pi)-pi)
            if d < jw:
                r -= jd*(1-d/jw)
        for ca,cw,cd in row['chips']:
            d = abs((a-ca+pi)%(2*pi)-pi)
            if d < cw:
                r -= cd*(1-d/cw)**.7
        r += .018*sin(9*a+row['ph'])+.012*sin(17*a+2*row['ph']+zrel*5)+.02*zrel*sin(3*a+row['ph'])
        r += .05*sin(2*a+row['ph']*1.7)+.035*sin(4*a+row['ph']*2.9)+.03*(zrel-.5)*sin(5*a+row['ph'])   # no straight arris, a slight batter
        return Vector((row['ox']+hx*row['sx']*u*r, row['oy']+hy*row['sy']*v*r))

    def ring(row, zrel, shrink, shade, dz=0.):
        out = []
        zz = row['z0']+(row['z1']-row['z0'])*zrel
        for j in range(n):
            a = 2*pi*j/n
            p = outline(row,a,zrel)
            c = Vector((row['ox'],row['oy']))
            p = c+(p-c)*shrink
            h = zz+dz+row['tilt'][0]*p.x+row['tilt'][1]*p.y/max(hy,.1)*.3+.006*sin(11*a+row['ph']+zz*9)
            h += (.022*sin(2.3*p.x+row['ph'])+.013*sin(5.1*p.x+7*p.y+2*row['ph']))*min(1.,zz*6)      # beds are never quite level
            v_ = bm.verts.new((p.x,p.y,h))
            v_[stain] = shade
            out.append(v_)
        return out

    rings = []
    # buried root below the foot bed
    root = dict(rows[0]); root['z0'], root['z1'] = -.5, 0.
    rings.append(ring(root,0.,.9,0.)); rings.append(ring(root,1.,1.,.0))
    for k,row in enumerate(rows):
        t = row['z1']-row['z0']
        e = min(.2,.018/t)                               # a 1.8 cm worn arris whatever the bed's thickness
        if k:
            # the parting: a soft seam eroded 3-6 cm back under this bed
            rings.append(ring(row,0.,.93,.95,dz=-.012)); rings.append(ring(row,0.,.94,.8,dz=.006))
        rings.append(ring(row,e,1.,.25 if k else .1))
        if level < 2:
            rings.append(ring(row,.5,1.0+.012*sin(row['ph']),.05))
        rings.append(ring(row,1-e,1.,.0))
        rings.append(ring(row,1.,.975,.0))
    for left,right in zip(rings,rings[1:]):
        for i in range(n):
            bm.faces.new([left[i-1],left[i],right[i],right[i-1]])
    # flat top with a slight crown and one inner ring so the cap is not a fan of slivers
    last = rows[-1]
    inner = ring(last,1.,.55,.0,dz=.012)
    for i in range(n):
        bm.faces.new([rings[-1][i-1],rings[-1][i],inner[i],inner[i-1]])
    for r_,flip in ((rings[0],True),(inner,False)):
        centre = bm.verts.new(sum((v.co for v in r_),Vector())/n)
        centre[stain] = 0.
        for i in range(n):
            bm.faces.new((centre,r_[i],r_[i-1]) if flip else (centre,r_[i-1],r_[i]))
    return finish(bm,name,level,seed,check=False)


def talus(name, length, depth, count, seed, level):
    rng = random.Random(seed)
    bm = bmesh.new()
    stain = bm.verts.layers.float.new('Seam')
    spots = []
    for k in range(count if level < 2 else max(2,count//2)):
        # broken slabs: flat, angular, a few leaning on their neighbours; the largest first so the LOD keeps them
        size = .52*(.82**k)*rng.uniform(.8,1.2)
        for _ in range(60):
            c = Vector((rng.uniform(-.5,.5)*(length-size),rng.uniform(-.5,.5)*(depth-size*.6)))
            if all((c-o).length > .55*(size+s) for o,s in spots):
                break
        spots.append((c,size))
        pts = [Vector((rng.uniform(-.5,.5),rng.uniform(-.5,.5)*rng.uniform(.5,.8),rng.uniform(-.5,.5)*rng.uniform(.28,.5))) for _ in range(9 if level == 0 else 7)]
        for sgn in (-1,1):                                # two bedding planes: the slab's flat top and bottom
            for _ in range(3):
                pts.append(Vector((rng.uniform(-.45,.45),rng.uniform(-.3,.3),sgn*.17)))
        rot = Matrix.Rotation(rng.uniform(0,2*pi),4,'Z') @ Matrix.Rotation(rng.uniform(-.38,.38),4,'X') @ Matrix.Rotation(rng.uniform(-.2,.2),4,'Y')
        verts = []
        lift = size*rng.uniform(.02,.1)
        for p in pts:
            q = rot @ (p*size)
            verts.append(bm.verts.new((c.x+q.x,c.y+q.y,q.z+lift)))
        hull = bmesh.ops.convex_hull(bm,input=verts)
        for v_ in hull['geom_interior']+hull['geom_unused']:
            if isinstance(v_,bmesh.types.BMVert) and v_.is_valid:
                bm.verts.remove(v_)
    for v_ in bm.verts:
        v_[stain] = max(0.,.5-4*v_.co.z)
    return finish(bm,name,level,seed,check=False)


rows=[]
for kind,specs in ((ledge,LEDGES),(talus,TALUS)):
    for suffix,length,depth,count,seed in specs:
        name=f'SM_Escarpment_{suffix}_PR'
        bpy.ops.object.select_all(action='DESELECT')
        lods=[kind(name,length,depth,count,seed,l) for l in range(3)]
        bpy.context.view_layer.objects.active=lods[0]
        bpy.context.view_layer.update()
        bpy.ops.export_scene.fbx(filepath=str(ROOT/(name+'.fbx')),use_selection=True,object_types={'MESH'},
                                apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
                                mesh_smooth_type='EDGE',use_triangles=True,use_tspace=True,bake_anim=False,path_mode='STRIP')
        item={'name':name,'fbx':name+'.fbx','source_blend':SOURCE,'class':'kit_piece','materials':[MATERIAL],
              'families':['cliff_face'],'dimensions_m':[round(v,4) for v in lods[0].dimensions],'native_length_m':length,
              'pivot':'Centre of the footprint at ground level. Ledges: lower half metre buried, beds fill z 0-1 (scaled by the placement). Talus: slabs lie on the ground.',
              'collision_hulls':0,'open_edges':0}
        for level,ob in enumerate(lods):
            item[f'lod{level}_triangles']=len(ob.data.loop_triangles)
            if level:
                ob.hide_set(True)
                ob.hide_render=True
        rows.append(item)
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/SOURCE),compress=True)
files={role:'/Game/Dink/Photoreal/Structures/Textures/T_Terrain_FieldBoulder_'+role for role in ('BC','N','ORM','H','Macro')}
# world_grime / world_tone (Scripts/import_town_exteriors.py): runoff streaks and a slow change of tone along the ledge line
mat=dict(files=files,tint=(.93,.62,.41),dirt=(.036,.02,.012),dirt_amount=1.,macro=.32,
         moss=(.078,.081,.03),pale=(.56,.375,.21),pale_amount=.47,world_grime=.7,world_tone=.16)
integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface',materials={MATERIAL:mat})
manifest=dict(schema='dink-structures/1',modules=rows,integration=integration,source_blend=SOURCE,
              source='Shared FieldBoulder set. See Structures/Sets/FieldBoulder/set.json for attribution.')
(ROOT/'manifest.json').write_text(json.dumps(manifest,indent=1)+'\n')
