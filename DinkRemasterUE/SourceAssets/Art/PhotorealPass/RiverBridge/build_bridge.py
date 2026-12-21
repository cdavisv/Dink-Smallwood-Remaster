"""Windemere bridge. Each bank owns a ramp and its half of the span in story 10.
Before the repair, burnt boards and stringers end at the old map obstruction.
Blender X runs inland to midstream. Dimensions are in metres.
"""
import json
import math
from pathlib import Path
import random

import bpy
import bmesh
from mathutils import Vector

HERE = Path(__file__).resolve().parent
OAK, DARK = 'MI_Struct_OakWeathered', 'MI_Struct_OakDark'
CORD, BURN = 'MI_Struct_Rope', 'MI_Charred_Shoring'
BASE, RISE, RUN, HALF = .02, .5, 6., 3.03
# Bank to obstruction, or bank to the centre. The assembler adjusts X by
# the small difference in the two banks' actual map scale.
PIECES = [('Span',11.9,31),('North',6.98,53),('South',10.88,75)]


def top(x):
    return BASE + RISE*max(0.,min(x/RUN,1.))


class Joinery:
    def __init__(self, level, slots):
        self.level, self.slots = level, slots
        self.grain = []
        self.ordinal = 0
        self.xyz, self.faces, self.dirt, self.materials = [], [], [], []

    def section(self, rings, slot, shade):
        """Closed prism following the rings. Reuse vertices along the length."""
        base = len(self.xyz)
        n = len(rings[0])
        before = len(self.faces)
        # Seven horizontal boards occupy the source tile. Take a fresh
        # strip of uninterrupted grain along each beam, preserving scale.
        self.ordinal += 1
        u = (self.ordinal*.61803398875)%1
        centre = .09 + (self.ordinal*3 % 7)/7
        for j,ring in enumerate(rings):
            if j:
                u += sum((a-b).length for a,b in zip(ring,rings[j-1]))/(2*n)
                for k,a in enumerate(ring):
                    b = ring[(k+1)%n]
                    half = min(.056,(b-a).length*.25)
                    self.grain.append(((last,centre-half),(last,centre+half),
                                       (u,centre+half),(u,centre-half)))
            last = u
            self.xyz.extend(ring)
            self.dirt.extend([shade]*n)
            if j:
                b = base+j*n
                for k in range(n):
                    i = (k+1)%n
                    self.faces.append([b-n+k,b-n+i,b+i,b+k])
        self.grain.extend([None,None])
        self.faces.append(list(range(base,base+n))[::-1])
        self.faces.append(list(range(len(self.xyz)-n,len(self.xyz))))
        self.materials.extend([self.slots.index(slot)]*(len(self.faces)-before))

    def beam(self, p, q, width, height, slot=DARK, shade=.28, bevel=.01):
        a,b = Vector(p),Vector(q)
        axis = (b-a).normalized()
        up = Vector((0,0,1)) if abs(axis.z)<.94 else Vector((1,0,0))
        u = up.cross(axis).normalized()
        v = axis.cross(u)
        w,h = width*.5,height*.5
        c = min(bevel,w*.33,h*.33)
        profile = [(-w,-h),(w,-h),(w,h),(-w,h)]
        if self.level==0 and c:
            profile = [(-w+c,-h),(w-c,-h),(w,-h+c),(w,h-c),(w-c,h),(-w+c,h),(-w,h-c),(-w,-h+c)]
        self.section([[mid+u*x+v*y for x,y in profile] for mid in (a,b)],slot,shade)

    def round(self, path, radius, slot, shade, count):
        rings = []
        for j,centre in enumerate(path):
            direction = (path[min(j+1,len(path)-1)]-path[max(0,j-1)]).normalized()
            up = Vector((0,0,1)) if abs(direction.z)<.95 else Vector((1,0,0))
            u = up.cross(direction).normalized()
            v = direction.cross(u)
            rings.append([centre+radius*(u*math.cos(math.tau*i/count)+v*math.sin(math.tau*i/count))
                          for i in range(count)])
        self.section(rings,slot,shade)

    def mesh(self, name):
        m = bpy.data.meshes.new(name)
        m.from_pydata(self.xyz, [], self.faces)
        m.update()
        bm = bmesh.new()
        bm.from_mesh(m)
        assert bm.calc_volume(signed=True)>0
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
        assert min(f.calc_area() for f in bm.faces)>1e-8
        bm.free()
        for mat in self.slots:
            m.materials.append(bpy.data.materials[mat])
        uv = m.uv_layers.new(name='UVMap')
        col = m.color_attributes.new(name='Weathering', type='BYTE_COLOR', domain='CORNER')
        for face in m.polygons:
            face.material_index = self.materials[face.index]
            axis = max(range(3), key=lambda k:abs(face.normal[k]))
            grain = self.grain[face.index]
            for idx,i in enumerate(face.loop_indices):
                j = m.loops[i].vertex_index
                pt = self.xyz[j]
                uv.data[i].uv = grain[idx] if grain else (pt[(axis+1)%3]*.5, pt[(axis+2)%3]*.5)
                charred = self.slots[face.material_index] == BURN
                col.data[i].color = (self.dirt[j],0,0 if charred else .023,1)
        m.calc_loop_triangles()
        obj = bpy.data.objects.new(name+'_LOD'+str(self.level),m)
        bpy.context.collection.objects.link(obj)
        obj.select_set(True)
        return obj


def build(label, length, seed, level, slots):
    join = Joinery(level,slots)
    beam,rod = join.beam,join.round
    rng = random.Random(seed)
    broken = label!='Span'
    # A split seam follows one of the three main joists. Alternate it on
    # adjacent rows so that each plank bears on timber at both ends.
    n = round(length/.265)
    for j in range(n):
        x = (j+.5)*length/n
        w = length/n-.008
        z = top(x)-.055+rng.uniform(-.004,.004)
        end = HALF+rng.uniform(-.009,.009)
        split = (-1,0,1,0,1,-1,0)[j%7]
        parts = [(-end,split-.006),(split+.006,end)]
        if broken and j>=n-2:
            parts = [(-end,-1.1),(-.92,1.02),(1.12,end)]
            if j==n-1:
                del parts[2 if seed==53 else 0]
        for a,b in parts:
            soot = broken and j>=n-4
            tone = rng.uniform(.018,.89) if not soot else rng.uniform(.91,1.)
            mat = (BURN if j>=n-3 else DARK) if soot else OAK
            lean = rng.uniform(-.075,.086) if broken and j==n-1 else 0.
            beam((x,a,z),(x,b,z+lean),w,.109,mat,tone,.009)
            if level==0:
                # Oak pegs darken against the worn planks. Keep them at the
                # joist lines, away from the edge of the broken cross-board.
                for y in (a+.12,b-.12):
                    cap = z+.055+lean*(y-a)/(b-a)
                    rod([Vector((x,y,cap-.009)),Vector((x,y,cap+.004))],.023,DARK,.89,4)
    # Treated joists, transverse support and braces.
    for y in (-2.84,-1.,0.,1.,2.84):
        for a,b in ((0.,RUN),(RUN,length)):
            beam((a,y,top(a)-.22),(b,y,top(b)-.22),.21,.27)
    for x in [RUN-.31,length-.48]:
        z = top(x)
        beam((x,-HALF,z-.42),(x,HALF,z-.42),.32,.20)
        for side in (-1,1):
            y = side*2.56
            rod([Vector((x,y,-1.45)),Vector((x,y,z-.48))],.204,DARK,.83,(9,6,4)[level])
            beam((x,y,-.82),(x,y-side*1.32,z-.47),.168,.18,bevel=0.)
    # Rope eyes and square lashings. Each terminal ends on an actual post.
    spans = max(3,round(length/2.34))
    last_post = length - (.31 if broken else .204)
    xs = [.33+(last_post-.33)*i/spans for i in range(spans+1)]
    for side in (-1,1):
        y = side*2.946
        for i,x in enumerate(xs):
            z = top(x)
            end = broken and i==spans
            height = .86 if end else 1.16
            rod([Vector((x,y,z-.32)),Vector((x,y,z+height+.16))],.112,BURN if end else DARK,
                .49,(9,6,5)[level])
            if level<2:
                beam((x,y-side*.32,z+.011),(x,y,z+.43),.088,.094,DARK,.38,0.)
                steps = (18,8)[level]
                turns = (2.6,1.1)[level]
                loop = [Vector((x+.132*math.cos(math.tau*turns*k/steps),
                                y+.132*math.sin(math.tau*turns*k/steps),
                                z+height-.068+.136*k/steps)) for k in range(steps+1)]
                rod(loop,(.027,.043)[level],CORD,.25,(5,4)[level])
            if i:
                d = (12,7,4)[level]
                rope = [Vector((last+(x-last)*t,y,previous*(1-t)+(z+height)*t-.85*t*(1-t)))
                        for t in (k/d for k in range(d+1))]
                rod(rope,.035,CORD,.15,(6,5,4)[level])
            # Each bank supplies half of the short tie between the last
            # two posts. The rope wraps clear one another at every LOD.
            if i == spans and not broken:
                rod([Vector((x,y,z+height)),Vector((length-.001,y,z+height))],
                    .035,CORD,.15,(6,5,4)[level])
            previous,last = z+height,x
    if broken:
        # Uneven ends below the last cross-board, above the water.
        for j in range((23,16,10)[level]):
            y = rng.choice([-2.81,-1.,0.,1.,2.81])+rng.uniform(-.075,.075)
            reach = rng.uniform(.07,.74)
            beam((length-.33,y,.29),(length+reach,y+rng.uniform(-.061,.061),rng.uniform(.065,.41)),
                 rng.uniform(.034,.091),rng.uniform(.023,.075),BURN,.76,0.)
    return join.mesh('SM_WindemereBridge_'+label+'_PR')


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
material_data = json.loads((HERE.parent/'Structures/Misc/manifest.json').read_text())['integration']['materials']
materials = {name:material_data[name] for name in (OAK,DARK,CORD)}
materials[BURN] = json.loads((HERE.parent/'SecretPassage/manifest.json').read_text())['integration']['materials'][BURN]
for name,rgb in [(OAK,(.39,.24,.14)),(DARK,(.15,.076,.051)),(CORD,(.48,.33,.21)),(BURN,(.044,.032,.028))]:
    mat = bpy.data.materials.new(name)
    mat.diffuse_color = (*rgb,1)
modules = []
for k,(label,length,seed) in enumerate(PIECES):
    bpy.ops.object.select_all(action='DESELECT')
    name = 'SM_WindemereBridge_'+label+'_PR'
    slots = [OAK,DARK,CORD] + ([BURN] if label!='Span' else [])
    lods = [build(label,length,seed,i,slots) for i in range(3)]
    bpy.context.view_layer.objects.active = lods[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.fbx(filepath=str(HERE/(name+'.fbx')),use_selection=True,object_types={'MESH'},
                            apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
                            mesh_smooth_type='EDGE',use_triangles=True,use_tspace=True,bake_anim=False,path_mode='STRIP')
    row = dict(name=name,fbx=name+'.fbx',source_blend='Bridge.blend',materials=slots,
               dimensions_m=[round(d,4) for d in lods[0].dimensions],families=['bridge_wood_deck'],
               deck_cm=[round(v*100,3) for v in (length,HALF,BASE,RISE,RUN)],collision_hulls=0,open_edges=0,
               pivot='Centre of shore edge, pointing out over the river along X.')
    row['class']='kit_piece'
    for i,obj in enumerate(lods):
        row[f'lod{i}_triangles']=len(obj.data.loop_triangles)
        obj.location.y = k*8
        if i:
            obj.hide_render = True
            obj.hide_set(True)
    assert 10000 >= row["lod0_triangles"] > row["lod1_triangles"] > row["lod2_triangles"]
    if label=='Span':
        for obj in lods:
            assert max(v.co.x for v in obj.data.vertices) <= length + .00001
    modules.append(row)
    print(name,[len(obj.data.loop_triangles) for obj in lods])
bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Bridge.blend'),compress=True)
data = dict(schema='dink-structures/1',modules=modules,source_blend='Bridge.blend',
            source='Installed Structures/Misc and SecretPassage materials. See their manifests for source attribution.',
            lod_note='Individual oak planks, piles, bracing, lashings and ropes on a 6 m wide by 7 to 12 m long bridge section.',
            integration=dict(materials=materials))
(HERE/'manifest.json').write_text(json.dumps(data,indent=1)+'\n')
