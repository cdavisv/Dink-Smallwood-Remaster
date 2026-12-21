"""Sequence 89/10 beneath the three burnable pines. Dimensions in metres.

blender -b --factory-startup -t 4 --python-exit-code 1 --python SourceAssets/Art/PhotorealPass/SecretPassage/build_passage.py
DINK_KIT=SecretPassage DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
"""
import json
from math import cos, sin, tau
from pathlib import Path
from random import Random

import bmesh
import bpy

HERE = Path(__file__).resolve().parent
NAME = 'SM_SecretPassage_PR'
OAK, SOIL, DARK = 'MI_Charred_Shoring', 'MI_Ash_Bank', 'MI_Shaft_Shadow'
FLIGHT = 'M_Passage_Descent'
SLOTS = (OAK, SOIL, DARK, FLIGHT)


def material(name, tint, **kwargs):
    base = '/Game/Dink/Photoreal/Structures/Textures/T_Terrain_' + name + '_'
    return dict(files={role: base + role for role in ('BC', 'N', 'ORM', 'H', 'Macro')},
                tint=tint, macro=.25, **kwargs)


MATERIALS = {
    OAK: material('OakWeathered', (.81, .56, .36), dirt_amount=1, dirt=(.032, .035, .044),
                  pale=(.45, .25, .105), pale_amount=.54, alpha_switch=True, alpha_lead=False),
    SOIL: material('FieldBoulder', (.57, .43, .35), dirt_amount=1, dirt=(.105, .113, .14)),
    DARK: material('FieldBoulder', (.005, .004, .003)),
    FLIGHT: dict(procedural='stairwell', size_m=[1.32,1.24], rise_m=.171, going_m=.354,
                 wood=[.13,.067,.038], glow=.68),
}


class Passage:
    def __init__(self, level):
        self.level = level
        self.bm = bmesh.new()
        self.finish = self.bm.faces.layers.int.new('finish')
        self.styles = []

    def section(self, rings, slot, soot=.35, axis=0, iron=False, bevel=0, loop=False):
        """Join closed transverse sections of timber, roots or rubble."""
        bm = self.bm
        n = len(rings[0])
        rows = [[bm.verts.new(v) for v in ring] for ring in rings]
        faces = []
        for a, b in zip(rows, rows[1:] + (rows[:1] if loop else [])):
            for i in range(n):
                faces.append(bm.faces.new([a[i-1], a[i], b[i], b[i-1]]))
        if not loop:
            faces += [bm.faces.new(rows[0][::-1]), bm.faces.new(rows[-1])]
        for f in faces:
            f[self.finish] = len(self.styles)
        centre = tuple(sum(v[j] for row in rings for v in row) / (n * len(rows)) for j in range(3))
        self.styles.append((slot, soot, axis, iron, centre))
        if bevel >= .006 and (self.level == 0 or (self.level == 1 and bevel >= .014)):
            bmesh.ops.recalc_face_normals(bm, faces=faces)
            edges = [e for f in faces for e in f.edges if e.link_faces[0] == f]
            bmesh.ops.bevel(bm, geom=edges, affect='EDGES', offset=bevel, segments=1, clamp_overlap=True)

    def beam(self, x, y, z, w, d, h, soot, bevel=.014, iron=False, slot=OAK):
        self.section([[(x+a*w*.5, y+b*d*.5, z+c*h*.5) for a,b in [(-1,-1),(1,-1),(1,1),(-1,1)]]
                      for c in (-1,1)], slot, soot, (w,d,h).index(max(w,d,h)), iron, bevel)

    def bank(self):
        # A rectangular throat flares out to an irregular ash mound. The skirt
        # extends below the terrain without cutting a hole under the live pine.
        count = (56, 36, 24)[self.level]
        rings = []
        for i in range(count):
            a = tau*i/count
            x, y = cos(a), sin(a)
            zone = max(abs(x), abs(y))
            dx = .16*sin(a*5) + .073*sin(a*11+.67)
            rise = .054*sin(a*9) + .07*cos(5*a)
            rings.append([(x*1.61/zone, y*.92/zone, -.24),
                          (x*1.61/zone, y*.92/zone, .40),
                          (x*1.87/zone, y*1.15/zone, .43+rise),
                          (x*(2.54+dx)/zone**.42, y*(1.74+dx)/zone**.42, .09+.62*rise),
                          (x*(2.86+dx)/zone**.35, y*(2.06+dx)/zone**.35, -.19)])
        self.section(rings, SOIL, .78, loop=True)
        # The black stop lies above the uncut ground, behind the last step.
        self.beam(0,0,.025,3.39,2.,.09,1.,0,slot=DARK)
        # Continue from the last tread into the earth. Only the horizontal
        # upper face uses the view ray, with U running down the flight.
        self.beam(-.857,0,.069,1.32,1.24,.058,1.,0,slot=FLIGHT)
        for side in (-1,1):
            self.beam(-.857,side*.676,.065,1.31,.112,.106,.99,.005)
        rng = Random(24)
        for i in range((28, 17, 9)[self.level]):
            a = 2.4*i + .3
            x, y = cos(a), sin(a)
            k = max(abs(x), abs(y))**.64
            r = rng.uniform(.064,.187)
            x, y = x*2.24/k, y*1.52/k
            z = .194 + rng.uniform(-.06,.06)
            self.section([[(x+r*w*cos(tau*j/6+a), y+.77*r*w*sin(tau*j/6+a), z+r*(v+.17*cos(tau*j/6+2*a)))
                           for j in range(6)] for v,w in ((-1.12,.71),(.1,1.),(.73,.49))], SOIL, rng.uniform(.18,.91))

    def lining(self):
        # Horizontal courses darken on descent. Boards at each end project
        # past the mortises and iron dogs bridge the joints.
        for i in range(3):
            z = .14+.15*i
            for side in (-1,1):
                self.beam(0,side*.89,z,3.41,.155,.147,.99-.22*i,.007)
                self.beam(side*1.58,0,z,.16,1.654,.147,.99-.22*i,.007)
        for side in (-1,1):
            self.beam(0,side*.99,.528,3.86,.229,.19,.46)
            self.beam(side*1.738,0,.53,.218,1.79,.18,.61)
            for end in (-1,1):
                self.beam(side*1.465,end*.75,.33,.145,.142,.532,.64)
                self.beam(side*1.717,end*.992,.555,.089,.244,.162,.24,.006,True)
                if self.level < 2:
                    for d in (-.068,.068):
                        self.beam(side*1.717,end*.992+d,.64,.034,.034,.023,.22,.005,True)
        # Uneven treads die away into shadow under the east sill.
        for i in range(5):
            x = 1.376 - i*.354
            self.beam(x,0,.534-i*.107,.35,1.25+.016*cos(i*3),.132,min(1,.19+i*.224))
            if self.level < 2:
                for end in (-1,1):
                    self.beam(x+.077,end*.497,.602-i*.107,.024,.024,.016,.14,.003,True)

    def stump(self):
        # Remnant of the blasted pine on the back edge, with a jagged heart
        # and roots leading from the collar into the bank.
        cx, cy = -.82, 1.52
        n = (27, 21, 15)[self.level]
        rings = []
        for r,z,broken in ((.567,.042,0),(.478,.48,0),(.39,.67,0),(.335,.96,1),(.223,.947,1),(.154,.66,0)):
            row = []
            for i in range(n):
                a = tau*i/n
                radius = r*(1+.081*sin(7*a)+.047*sin(3*a))
                row.append((cx+radius*cos(a)+z*.083,cy+radius*sin(a),
                            z+broken*(.168*sin(4*a)+.08*sin(10*a)+.16*cos(a))))
            rings.append(row)
        self.section(rings,OAK,.88,2)
        for i, a in enumerate((.05,.62,1.73,2.67,3.35,5.97)):
            rows = []
            for t, r, z in ((.15,.19,.62),(.44,.17,.44),(.71,.117,.315),(.93,.078,.195),(1.36,.026,-.09)):
                length = t*(1.32 if i in (0,3) else .9)
                x = cx+cos(a)*length
                y = cy+sin(a)*length*.59+.084*sin(t*8+i)
                n = (8,6,5)[self.level]
                rows.append([(x-sin(a)*r*cos(tau*j/n), y+cos(a)*r*cos(tau*j/n), z+r*sin(tau*j/n))
                             for j in range(n)])
            self.section(rows, OAK, .88, 0 if abs(cos(a))>.65 else 1)

    def save(self):
        self.bank()
        self.lining()
        previous = set(self.bm.verts)
        self.stump()
        # The lining ends at y=.8125. Leave wood between the broken
        # root collar and the opening, even on the coarsest ring.
        for vertex in set(self.bm.verts) - previous:
            if abs(vertex.co.x) < 1.69 and vertex.co.z > .06:
                assert vertex.co.y > .845, tuple(vertex.co)
        bm = self.bm
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
        assert min(f.calc_area() for f in bm.faces) > 1e-8
        for edge in bm.edges:
            edge.smooth = edge.calc_face_angle() < .94
        uv = bm.loops.layers.uv.new('UVMap')
        tint = bm.loops.layers.color.new('Weathering')
        for face in bm.faces:
            slot, soot, axis, iron, centre = self.styles[face[self.finish]]
            if slot == FLIGHT and face.normal.z < .99:
                slot = DARK
            face.material_index = SLOTS.index(slot)
            if slot == SOIL or (slot == OAK and soot >= .88 and centre[1] > 1.12):
                face.smooth = True
            normal = face.normal
            surface = max(range(3), key=lambda j: abs(normal[j]))
            for corner in face.loops:
                p = corner.vert.co
                if slot == FLIGHT:
                    corner[uv].uv = ((-.197-p.x)/1.32, .5+p.y/1.24)
                elif slot == OAK:
                    u = axis if surface != axis else (axis+1)%3
                    v = 3-u-surface
                    corner[uv].uv = (p[u]*.54+.27, .374+(p[v]-centre[v])*.105)
                else:
                    corner[uv].uv = (p[(surface+1)%3]*.63,p[(surface+2)%3]*.63)
                dirt = min(1.,soot+.12*sin(4*p.x+8*p.z)+.042*sin(18*p.y))
                corner[tint] = (dirt,0.,.054 if soot < .51 else 0.,.5 if iron else 1.)
        mesh = bpy.data.meshes.new(NAME)
        for slot in SLOTS:
            mesh.materials.append(bpy.data.materials[slot])
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        mesh.calc_loop_triangles()
        ob = bpy.data.objects.new(NAME+'_LOD%d'%self.level, mesh)
        bpy.context.collection.objects.link(ob)
        ob.select_set(True)
        return ob


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
for mat in SLOTS:
    bpy.data.materials.new(mat)
lods = [Passage(i).save() for i in range(3)]
bpy.context.view_layer.objects.active = lods[0]
bpy.context.view_layer.update()
bpy.ops.export_scene.fbx(filepath=str(HERE/(NAME+'.fbx')), use_selection=True, object_types={'MESH'},
                         apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                         mesh_smooth_type='EDGE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
for ob in lods[1:]:
    ob.hide_set(True)
    ob.hide_render = True
bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'SecretPassage.blend'), compress=True)
module = dict(name=NAME, fbx=NAME+'.fbx', source_blend='SecretPassage.blend', materials=SLOTS,
              families=['tree_pine_large', 'cave_hole_warp'], collision_hulls=0, open_edges=0,
              dimensions_m=[round(d,4) for d in lods[0].dimensions],
              pivot='Centre of 89/10 touch box at ground level.')
module['class'] = 'kit_floor'
for i, ob in enumerate(lods):
    module[f'lod{i}_triangles'] = len(ob.data.loop_triangles)
print(module)
out = dict(schema='dink-structures/1', source_blend=module['source_blend'], modules=[module],
           source='Structures/Sets/OakWeathered and Structures/Sets/FieldBoulder. See their set.json files.',
           integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface', materials=MATERIALS))
(HERE/'manifest.json').write_text(json.dumps(out, indent=1)+'\n')
