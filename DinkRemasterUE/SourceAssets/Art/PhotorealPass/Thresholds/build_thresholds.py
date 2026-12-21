"""Recessed room exits. Origin on the wall at the centre of the opening.

blender -b --factory-startup -t 4 --python-exit-code 1 --python SourceAssets/Art/PhotorealPass/Thresholds/build_thresholds.py
DINK_KIT=Thresholds DINK_KIT_FOLDER=Structures DINK_KIT_MESH_ONLY=1 Scripts/import_town_exteriors.sh
"""
import json
from math import cos, sin, tau
from pathlib import Path
from random import Random

import bmesh
import bpy

HERE = Path(__file__).resolve().parent
OAK, STONE, DARK = 'MI_ShopSign_Oak', 'MI_Struct_CastleAshlar', 'MI_Shaft_Shadow'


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
        if (self.level == 0 and bevel >= .010) or (self.level == 1 and bevel >= .018):
            bmesh.ops.recalc_face_normals(bm, faces=faces)
            edges = [e for f in faces for e in f.edges if e.link_faces[0] == f]
            bmesh.ops.bevel(bm, geom=edges, affect='EDGES', offset=bevel, segments=1, clamp_overlap=True)

    def beam(self, x, y, z, w, d, h, soot, bevel=.014, iron=False, slot=OAK):
        self.section([[(x+a*w*.5, y+b*d*.5, z+c*h*.5) for a,b in [(-1,-1),(1,-1),(1,1),(-1,1)]]
                      for c in (-1,1)], slot, soot, (w,d,h).index(max(w,d,h)), iron, bevel)

    def pin(self, x, y, z, r=.029):
        n = (8, 6, 5)[self.level]
        self.section([[(x+r*cos(tau*i/n), t, z+r*sin(tau*i/n)) for i in range(n)]
                      for t in (y-.014, y+.015)], OAK, .2, iron=True, bevel=.006)

    def arch(self, stone, carved):
        # Work in Unreal coordinates until export. The jambs overlap the
        # existing wall stubs. The opening stays wide enough for the old warp.
        rng = Random(318)
        for side in (-1, 1):
            if stone:
                for j in range(6):
                    self.beam(side*1.63, .38, (j+.5)*.35, rng.uniform(.30,.34), 1.19,
                              .347, .79-.07*j, bevel=.019, slot=STONE)
            else:
                self.beam(side*1.65, -.007, 1.49, .226, .44, 2.98, .31, .019)
                self.beam(side*1.65, -.01, .158, .268, .50, .319, .75, .021)
                self.beam(side*1.65, -.009, 2.404, .286, .50, .19, .35, .016)
                if self.level < 2:
                    for z in (.34, 2.29):
                        self.beam(side*1.65, -.012, z, .257, .482, .065, .34, .007, True)
                        self.pin(side*1.65, -.26, z, .022)
                    self.beam(side*1.769, -.147, 1.338, .042, .176, 1.896, .21, .008)
            # Returns and recessed narrow ledged shutters at either side.
            self.beam(side*1.61, .634, 1.28, .118, .81, 2.56, .82)
            self.beam(side*1.51, .642, 1.25, .12, .69, 2.50, .45)
            if self.level < 2:
                for j in range(4):
                    self.beam(side*1.451, .39+j*.163, 1.243, .049, .155, 2.477, .49+.08*j, .007)
                for z in (.37, 1.96):
                    self.beam(side*1.411, .63, z, .047, .687, .115, .31, .007, True)
                    self.beam(side*1.432, .31, z, .102, .112, .198, .32, .008, True)
            if not stone:
                # Sawn knee brace with a curved underside.
                path = [(1.59,1.87),(1.47,1.939),(1.38,2.075),(1.23,2.221),
                        (1.04,2.307),(.888,2.338),(.815,2.489),(1.59,2.499)]
                self.section([[(side*x,y,z) for x,z in path] for y in (-.19,.13)], OAK,.25,bevel=.012)
                if self.level < 2:
                    self.pin(side*1.46,-.195,2.207)
                    self.pin(side*1.19,-.195,2.397)
        if stone:
            for j in range(13):
                def arc(t,b):
                    return (1.8*cos(t), 2.07+b+.51*sin(t))
                a, b = (j+.014)*tau/26,(j+.986)*tau/26
                self.section([[(x,y,z) for x,z in [arc(a,0),arc(a,.46),arc(b,.46),arc(b,0)]]
                              for y in (-.25-.05*(j==6),.66)],STONE,.29,bevel=.014)
            self.beam(0,.21,2.855,3.57,.645,.47,.66,slot=STONE)
        else:
            self.beam(0,0,2.666,3.75,.493,.361,.27,.019)
            self.beam(0,0,2.939,3.56,.407,.20,.54,.014)
            if self.level < 2:
                self.beam(0,-.238,2.788,3.77,.075,.047,.20,.007)
                self.beam(0,-.243,2.557,3.68,.076,.059,.50,.008)
                for side in (-1,1):
                    self.beam(side*1.643,-.243,2.673,.157,.096,.341,.235,.009,True)
                    for z in (2.575,2.754):
                        self.pin(side*1.643,-.302,z)
            if carved and self.level < 2:
                # Raised compass rose and oak sprigs on the lintel.
                self.pin(0, -.276, 2.67, .033)
                if self.level == 0:
                    def leaf(x, z, dx, dz, width):
                        l = (dx*dx + dz*dz)**.5
                        a, b = -dz*width/l, dx*width/l
                        outline = [(x,z),(x+dx*.46+a,z+dz*.46+b),
                                   (x+dx,z+dz),(x+dx*.46-a,z+dz*.46-b)]
                        self.section([[(u,y,v) for u,v in outline] for y in (-.268,-.243)], OAK, .66)
                    for i in range(8):
                        a = tau*i/8
                        leaf(.038*cos(a),2.67+.028*sin(a),.087*cos(a),.058*sin(a),.017)
                    for side in (-1,1):
                        self.beam(side*.739,-.254,2.67,1.136,.026,.014,.62,0)
                        for j in range(6):
                            for d in (-1,1):
                                leaf(side*(.187+j*.183),2.67+d*.007,side*.145,d*.061,.017)
                        self.pin(side*1.36,-.264,2.67,.038)
        # Threshold, board seams, shadowed back of the passage.
        self.beam(0,.487,-.031,3.24,1.177,.087,.365,.011)
        self.beam(0,-.121,-.023,3.21,.19,.086,.228,.015)
        self.beam(0,.612,2.56,3.25,.86,.167,.74,.011)
        self.beam(0,1.033,1.315,3.32,.058,2.71,1.,.0,slot=DARK)
        if carved:
            # The booth corridor wraps behind this recessed door. Give the
            # reverse a boarded screen and panel rails right up to the soffit.
            self.beam(0, 1.098, 1.496, 3.344, .069, 3.012, .45, .007)
            for side in (-1, 1):
                self.beam(side*1.612, .676, 2.773, .129, .897, .5, .5, .008)
                self.beam(side*1.591, 1.133, 1.497, .171, .137, 3.01, .27, .008)
            for z in (.119, 1.059, 2.921):
                self.beam(0, 1.16, z, 3.08, .107, .161, .24, .007)
            if not self.level:
                for j in range(10):
                    self.beam((j-4.5)*.304, 1.145, 1.497, .298, .05, 2.934,
                              rng.uniform(.24, .49), .006)
                for side in (-1, 1):
                    self.beam(side*.535, 1.177, 1.508, .115, .079, 2.74, .27, .007)
                for z in (.212, 1.155, 2.83):
                    self.beam(0, 1.187, z, 3.026, .092, .046, .33, .007)
        if not self.level:
            for i in range(3):
                self.beam(0,.12+.29*i,.016,3.11,.284,.019,.35+.21*i,.006)
            for x in (-1.34,1.34):
                for j in range(5):
                    self.beam(x,.138+.196*j,.015,.106,.181,.037,.38,.006,True)

    def save(self, name, slots):
        bm = self.bm
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
        assert min(f.calc_area() for f in bm.faces) > 1e-9
        uv = bm.loops.layers.uv.new('UVMap')
        tint = bm.loops.layers.color.new('Weathering')
        for face in bm.faces:
            slot, soot, axis, iron, centre = self.styles[face[self.finish]]
            face.material_index = slots.index(slot)
            surface = max(range(3), key=lambda j: abs(face.normal[j]))
            for corner in face.loops:
                p = corner.vert.co
                u = axis if surface != axis else (axis+1)%3
                v = 3-u-surface
                if slot == OAK:
                    corner[uv].uv = (p[u]*.54+.27, .374+(p[v]-centre[v])*.105)
                else:
                    corner[uv].uv = (p[u]*.4,p[v]*.4)
                depth = max(0., p.y) if centre[1] < 1.06 else 0.
                dirt = min(1.,soot+.29*depth+.12*sin(3*p.x+8*p.z)+.04*sin(18*p.y))
                corner[tint] = (dirt,0.,.055 if soot < .4 else 0.,.5 if iron else 1.)
        for vertex in bm.verts:
            vertex.co.y *= -1
        bmesh.ops.reverse_faces(bm,faces=list(bm.faces))
        bm.normal_update()
        mesh = bpy.data.meshes.new(name)
        for slot in slots:
            mesh.materials.append(bpy.data.materials[slot])
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        mesh.calc_loop_triangles()
        obj = bpy.data.objects.new(name+'_LOD%d'%self.level,mesh)
        bpy.context.collection.objects.link(obj)
        obj.select_set(True)
        return obj


def export(stone=False, carved=False):
    name = 'SM_Threshold_' + ('Abbey' if stone else 'Carved' if carved else 'Oak')
    slots = [OAK, DARK] + ([STONE] if stone else [])
    bpy.ops.object.select_all(action='DESELECT')
    lods = []
    for i in range(3):
        arch = Passage(i)
        arch.arch(stone, carved)
        lods.append(arch.save(name, slots))
    bpy.context.view_layer.objects.active = lods[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.fbx(filepath=str(HERE/(name+'.fbx')), use_selection=True, object_types={'MESH'},
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             mesh_smooth_type='EDGE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
    for obj in lods[1:]:
        obj.hide_set(True)
        obj.hide_render = True
    row = dict(name=name, fbx=name+'.fbx', source_blend='Thresholds.blend', materials=slots,
               families=['dungeon_wall_stone'] if stone else ['int_wall_plaster_doorjamb','int_wall_plaster_side'],
               collision_hulls=0, open_edges=0, dimensions_m=[round(v,4)for v in lods[0].dimensions],
               pivot='Centre of the room exit at the wall plane. Recess goes into positive Unreal Y.')
    row['class'] = 'kit_wall'
    for i, obj in enumerate(lods):
        row[f'lod{i}_triangles'] = len(obj.data.loop_triangles)
        obj.location.x = 4.4*(int(stone)-int(carved))
    return row


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
materials = {}
for slot, source in ((OAK, 'ShopSigns'), (DARK, 'SecretPassage'), (STONE, 'Structures')):
    bpy.data.materials.new(slot)
    materials[slot] = json.loads((HERE.parent/source/'manifest.json').read_text())['integration']['materials'][slot]
modules = [export(), export(carved=True), export(stone=True)]
bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Thresholds.blend'),compress=True)
out = dict(schema='dink-structures/1', source_blend='Thresholds.blend', modules=modules,
           source='Shared ShopSigns oak, SecretPassage shadow and Structures ashlar materials.',
           integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface', materials=materials))
(HERE/'manifest.json').write_text(json.dumps(out, indent=1)+'\n')
