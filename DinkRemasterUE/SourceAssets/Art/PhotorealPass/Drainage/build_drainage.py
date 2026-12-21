"""Cut granite rain channels. Local +X runs along the wall. Blender +Y is
towards the street (Unreal -Y). Distances are in centimetres.

blender -b -t 4 --factory-startup --python-exit-code 1 -P SourceAssets/Art/PhotorealPass/Drainage/build_drainage.py
DINK_KIT=Drainage DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
"""
import json
import math
from pathlib import Path
import random

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ROCK = 'MI_Outcrop_Granite'
IRON = 'MI_ShopSign_Oak'


class Course:
    def __init__(self, style, level):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.tint = self.bm.loops.layers.color.new('Weathering')
        self.level = level
        self.style = style
        self.variants = random.Random(8109 + style)
        self.chips = random.Random(119 + style)

    def piece(self, profiles, dirt, moss=0, metal=False, grit=False):
        # Closed transverse sections. A separate crest ring records the
        # battered rim of the stone, including where it meets its neighbour.
        rings = [[self.bm.verts.new(Vector(p)*.01) for p in ring] for ring in profiles]
        u0, v0 = self.chips.random(), self.chips.random()
        faces = [self.bm.faces.new(rings[0]), self.bm.faces.new(rings[-1])]
        for prev, cur in zip(rings, rings[1:]):
            for i in range(len(cur)):
                faces.append(self.bm.faces.new((prev[i-1], prev[i], cur[i], cur[i-1])))
        for f in faces:
            f.normal_update()
            f.material_index = int(metal)
            axis = max(range(3), key=lambda a:abs(f.normal[a]))
            for loop in f.loops:
                x, y, z = loop.vert.co
                u,v = [(y,z), (x,z), (x,y)][axis]
                loop[self.uv].uv = (u0+u*.5, v0+v*.5) if not metal else (u*.5,.38+v*.04)
                if metal:
                    loop[self.tint] = (dirt,0,0,.5)
                else:
                    # A tide line along the bottom of the shallow channel.
                    soaked = 0 if grit else max(0.,1-abs(y-.76)*5)
                    weather = min(1., dirt+.17*soaked+max(0,.045-z)*4)
                    loop[self.tint] = (weather, moss, 0 if soaked else .045, 1.)

    def slab(self, x, end, y, back, high, dirt, moss=0, metal=False, bottom=-6):
        # Both cut ends chamfer into an uneven octagonal top face.
        rnd = self.chips.uniform
        b = min(1.4, (back-y)*.16, (end-x)*.19)
        if self.level == 2 or metal:
            footprint = [(x,y),(end,y),(end,back),(x,back)]
        else:
            footprint = [(x+b,y),(end-b,y),(end,y+b),(end,back-b),
                         (end-b,back),(x+b,back),(x,back-b),(x,y+b)]
        centre = Vector(((x+end)*.5,(back+y)*.5))
        lower, rim, top = [], [], []
        for p in footprint:
            point = Vector(p)
            if not metal and self.level < 2:
                point += Vector((rnd(-.23,.23),rnd(-.28,.28)))
            height = high if metal else high+rnd(-.42,.42)
            lower.append((*point, bottom))
            rim.append((*point, height-b))
            inset = (centre-point).normalized()*b if self.level == 0 and not metal else Vector((0,0))
            top.append((*(point+inset), height))
        self.piece([lower,rim,top] if self.level == 0 and not metal else [lower,top], dirt, moss, metal)

    def trough(self, x, end):
        rnd = self.variants.uniform
        cut = [(56,-5),(56,6.2),(60,5.8),(68,3.7),(75,2.9),(83,3.4),(91,4.4),(93,4.3),(93,-5)]
        if self.level:
            cut = [cut[i] for i in (0,1,4,7,8)]
        profiles = []
        for p, lip in [(x,0),(x+1.,1),(end-1.,1),(end,0)]:
            if not lip and self.level:
                continue
            h = rnd(-.24,.24)
            profiles.append([(p,y,z+h+(lip-1)*.76) for y,z in cut])
        self.piece(profiles, rnd(.18,.47))

    def grate(self):
        self.slab(174,226,56,93,1.1,1.)
        for x in (174,221):
            self.slab(x,x+5,56,93,5.3,.5,metal=True)
        for y in (56,88):
            self.slab(179,221,y,y+5,5.3,.64,metal=True)
        # Thin black water slots across the run. Bar tops sit beneath
        # the rails so they never fight for the same depth.
        for x in range(181,220,6):
            self.slab(x,x+3,60,89,4.8,.38,metal=True,bottom=2)
        if self.level == 0:
            for x in (175,222):
                for y in (59,87):
                    self.slab(x,x+2.7,y,y+2.7,6.1,.93,metal=True,bottom=5)

    def cobbles(self):
        rand = self.variants
        # The footing enters the wall. The outer kerb rises only about
        # 4 cm out of the surrounding paving.
        for y,back,count in [(31,57,7),(92,107,10)]:
            joints = [0]+[400*i/count+rand.uniform(-8,8) for i in range(1,count)]+[400]
            for a,b in zip(joints, joints[1:]):
                shade = rand.uniform(.02,.37)
                moss = rand.uniform(.30,.77) if y == 31 else rand.uniform(.04,.54)
                z = rand.uniform(13,19) if y == 31 else rand.uniform(3.6,5.4)
                self.slab(a+.36,b-.36,y,back+rand.uniform(-.8,1.1),z,shade,moss)
        self.slab(.15,399.85,38,105,.64,.97)
        if self.style == 2:
            self.grate()
            runs = [(0,174,3),(226,400,3)]
        else:
            runs = [(0,400,7+self.style)]
        for lo,hi,n in runs:
            cuts = [lo]+[lo+(hi-lo)*i/n+rand.uniform(-6,6) for i in range(1,n)]+[hi]
            for a,b in zip(cuts,cuts[1:]):
                self.trough(a+.29,b-.29)

    def gravel(self):
        # Shingle and broken chips collect along joints, including the
        # shallow lip of the watercourse. Keep the same larger stones at LOD1.
        rand = random.Random(201+71*self.style)
        for _ in range(7):
            centre = rand.uniform(22,378)
            if self.style == 2 and abs(centre-200)<45:
                continue
            outside = rand.random() < .6
            for j in range(8):
                x = centre+rand.uniform(-17,17)
                y = 106+rand.uniform(0,13) if outside else rand.uniform(63,72)
                r = rand.uniform(1.1,3.7)*(1-j*.08)
                h = .1 if outside else 4.4
                shade = rand.uniform(.06,.69)
                if self.level == 2 or (self.level and j>1):
                    continue
                rings = []
                for radius,z in [(1,h-r),(.83,h+r*.28),(.38,h+r*.65)]:
                    ring = []
                    for i in range(5):
                        a = i*math.tau/5+x
                        ring.append((x+radius*math.sin(a)*r, y+radius*math.cos(a)*r*.72,z))
                    rings.append(ring)
                self.piece(rings, shade, grit=True)

    def build(self, name, mats):
        self.cobbles()
        self.gravel()
        bm = self.bm
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        bmesh.ops.triangulate(bm,faces=list(bm.faces))
        assert all(e.is_contiguous for e in bm.edges)
        mesh = bpy.data.meshes.new(name)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        for m in mats:
            mesh.materials.append(bpy.data.materials[m])
        ob = bpy.data.objects.new(name+'_LOD%d'%self.level, mesh)
        bpy.context.collection.objects.link(ob)
        ob.select_set(True)
        return ob


def module(style, suffix):
    name = 'SM_Drainage_'+suffix
    mats = [ROCK,IRON] if style == 2 else [ROCK]
    bpy.ops.object.select_all(action='DESELECT')
    lods = [Course(style, level).build(name, mats) for level in range(3)]
    bpy.context.view_layer.objects.active = lods[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.fbx(filepath=str(HERE / (name+'.fbx')), use_selection=True, object_types={'MESH'},
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             mesh_smooth_type='EDGE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
    counts = [len(obj.data.polygons) for obj in lods]
    print(name, counts)
    assert 6000 >= counts[0] > counts[1] > counts[2]
    for lod in lods[1:]:
        lod.hide_set(True)
        lod.hide_render = True
    row = dict(name=name, fbx=name+'.fbx', source_blend='Drainage.blend', materials=mats,
               families=['dungeon_wall_stone', 'dungeon_wall_stone_side'], collision_hulls=0, open_edges=0,
               dimensions_m=[round(d, 4) for d in lods[0].dimensions],
               pivot='Start at the wall centreline, run 4 m along +X. Kerb faces the paved street.')
    row['class'] = 'prop'
    for level, count in enumerate(counts):
        row['lod%d_triangles'%level] = count
    return row


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
for mat,color in [(ROCK,(.3,.29,.28,1)),(IRON,(.04,.038,.035,1))]:
    bpy.data.materials.new(mat).diffuse_color = color
styles = ['Channel_A', 'Channel_B', 'Grate']
modules = [module(i, kind) for i, kind in enumerate(styles)]
for obj in bpy.context.scene.objects:
    obj.location.y = 1.25*next(i for i, style in enumerate(styles) if style in obj.name)
bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Drainage.blend'), compress=True)
out = dict(schema='dink-structures/1', source_blend='Drainage.blend', modules=modules,
           source='Joppa town-side seawall footings. Shared Outcrops granite and ShopSigns ironwork.',
           integration=dict(materials={ROCK:dict(existing=True), IRON:dict(existing=True)}))
(HERE/'manifest.json').write_text(json.dumps(out, indent=1)+'\n')
