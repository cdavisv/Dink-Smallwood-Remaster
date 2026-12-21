"""Raised, two-sided versions of the four hanging boards placed on the 1997 map.

blender -b --factory-startup -t 4 --python-exit-code 1 --python SourceAssets/Art/PhotorealPass/ShopSigns/build_signs.py
DINK_KIT=ShopSigns DINK_KIT_FOLDER=Structures Scripts/import_town_exteriors.sh
"""
import json
import math
from pathlib import Path
import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
OAK = 'MI_ShopSign_Oak'
# Frame numbers are the left and right views of the same double-sided sign.
BOARDS = {
    'Trade': ((2, 7), (.62, .305, .094)),
    'Ale': ((1, 6), (1., .46, .028)),
    'Healer': ((4, 9), (.68, .014, .008)),
    'Fish': ((5, 10), (.035, .46, .9)),
}
# Colour drives the existing Town master. R is dirt, B is sun-bleached grain.
WOOD = (0, (.31, 0, .025, 1))
SHADE = (0, (.98, 0, 0, 1))
IRON = (0, (.16, 0, 0, .5))
GILT = (0, (.03, 0, 1, 1))
PAINT = (1, (.05, 0, .85, 1))
INK = (1, (.8, 0, .15, 1))
C = math.cos
S = math.sin
TAU = math.tau


class Sign:
    def __init__(self, level):
        self.level = level
        self.bm = bmesh.new()
        self.tag = self.bm.faces.layers.int.new('finish')
        self.palette = []

    def piece(self, vertices, faces, surface, bevel=0):
        bm = self.bm
        vs = [bm.verts.new(p) for p in vertices]
        shells = [bm.faces.new([vs[i] for i in face]) for face in faces]
        if surface not in self.palette:
            self.palette.append(surface)
        for f in shells:
            f[self.tag] = self.palette.index(surface)
        if bevel and self.level < 2:
            bm.normal_update()
            bmesh.ops.bevel(bm, geom=[e for f in shells for e in f.edges if e.link_faces[0] == f],
                            offset=bevel, segments=2 if self.level == 0 and bevel >= .008 else 1, affect='EDGES',
                            clamp_overlap=True)

    def prism(self, coords, front, rear, surface, bevel=.004):
        n = len(coords)
        self.piece([(-x, -y, z) for y in (front, rear) for x, z in coords],
                   [tuple(range(n)), tuple(reversed(range(n, n*2)))] +
                   [(i, i+n, (i+1)%n+n, (i+1)%n) for i in range(n)], surface, bevel)

    def box(self, x, y, z, w, d, h, surface, bevel=.004):
        self.prism([(x-w/2, z-h/2), (x+w/2, z-h/2), (x+w/2, z+h/2), (x-w/2, z+h/2)],
                   y-d/2, y+d/2, surface, bevel)

    def bolt(self, x, y, z, r, surface):
        n = (8, 6, 5)[self.level]
        self.prism([(x+r*C(i*TAU/n), z+r*S(i*TAU/n)) for i in range(n)],
                   y-.009, y+.009, surface, .002)

    def link(self, x, y, z, twist):
        # Interlocking oval iron links between eyelets and the board.
        n, sides = [(12, 6), (9, 4), (6, 3)][self.level]
        pts, faces = [], []
        for i in range(n):
            for j in range(sides):
                a, b = TAU*i/n, TAU*j/sides
                u, v = (.025+.007*C(b))*C(a), .007*S(b)
                if twist:
                    u, v = v, u
                pts.append((-(x+u), -(y+v), z+(.041+.007*C(b))*S(a)))
                k, m = i*sides, (i+1)%n*sides
                t = (j+1)%sides
                faces.append((k+j, m+j, m+t, k+t))
        self.piece(pts, faces, IRON)

    def build(self, kind):
        # Work along +X from the fixing plate. Turn the finished bracket
        # along Blender -Y (out of the facade) when writing mesh positions.
        self.box(.02, 0, -.11, .13, .19, .57, IRON, .012)
        self.box(.864, 0, 0, 1.76, .115, .122, WOOD, .012)
        self.prism([(.07, -.386), (.65, -.057), (.51, -.057), (.07, -.292)], -.042, .042, WOOD, .008)
        for x in (.127, .628, 1.428, 1.652):
            self.box(x, 0, .001, .052, .128, .138, IRON)
        self.box(1.753, 0, .001, .048, .144, .155, GILT, .011)
        if self.level == 0:
            for x in (.127, .628, 1.428, 1.652):
                for side in (-1, 1):
                    self.bolt(x, side*.066, .002, .016, GILT)
        for x in (.628, 1.428):
            for i in range(3):
                self.link(x, 0, -.095-i*.061, i == 1)
            self.box(x, 0, -.27, .046, .058, .11, IRON)
        # Clipped corners, a dark reveal, three courses of oak and a
        # fine border. The hinge straps cover the ends of the planks.
        face = [(-.554,-.261),(-.468,-.35),(.468,-.35),(.554,-.261),
                (.554,.261),(.468,.35),(-.468,.35),(-.554,.261)]
        def shape(points, scale=1):
            return [(1.028+x*scale, -.622+z*scale) for x,z in points]
        self.prism(shape(face), -.042, .042, SHADE, .012)
        for side in (-1, 1):
            def layer(poly, z, thick, surface, bevel=.003):
                self.prism(shape(poly), z if side == 1 else -z-thick,
                           z+thick if side == 1 else -z, surface, bevel)

            def detail(poly, color=PAINT):
                layer(poly, .061, .027, color, .004)

            layer([(x*.932,z*.89) for x,z in face], .039, .012, GILT)
            layer([(x*.895,z*.836) for x,z in face], .050, .013, WOOD)
            if self.level < 2:
                for z in (-.097,.097):
                    self.box(1.028, side*.064, -.622+z, .98, .004, .005, SHADE, .0008)
            for x in (.628,1.428):
                self.box(x, side*.062, -.622, .047, .017, .682, IRON, .003)
                for z in (-.876,-.368):
                    self.bolt(x, side*.076, z, .018, GILT)
            if kind == 'Healer':
                detail([(-.072,-.252),(.072,-.252),(.072,-.073),(.24,-.073),(.24,.073),
                        (.072,.073),(.072,.252),(-.072,.252),(-.072,.073),(-.24,.073),(-.24,-.073),(-.072,-.073)])
            elif kind == 'Fish':
                detail([(-.35,-.153),(-.192,-.081),(-.093,-.139),(.068,-.153),(.212,-.119),(.343,-.006),
                        (.217,.087),(.074,.133),(-.061,.211),(-.04,.134),(-.148,.097),(-.21,.061),(-.35,.16),(-.315,0)])
                self.bolt(1.248,side*.094,-.627,.033,GILT)
                self.bolt(1.248,side*.109,-.627,.015,IRON)
                layer([(-.109,.027),(.103,-.008),(-.048,-.107)],.087,.014,INK)
            elif kind == 'Ale':
                detail([(-.223,-.226),(.085,-.226),(.109,.145),(-.24,.145)])
                detail([(.094,-.121),(.203,-.119),(.29,-.037),(.294,.062),(.22,.13),(.105,.13),
                        (.105,.074),(.204,.074),(.23,.044),(.223,-.027),(.186,-.062),(.094,-.065)])
                layer([(-.25,.131),(.119,.131),(.119,.21),(.033,.222),(-.02,.196),(-.118,.247),(-.232,.215)],.087,.015,GILT)
                for z in (-.174,.083):
                    self.box(.96, side*.092, -.622+z,.344,.014,.029,IRON)
            else:
                detail([(-.272,.228),(.272,.228),(.209,.152),(.184,.019),(.232,-.112),(.081,-.134),
                        (.019,-.245),(-.036,-.245),(-.083,-.134),(-.232,-.112),(-.184,.019),(-.209,.152)])
                layer([(-.244,.16),(.244,.16),(.264,.209),(-.264,.209)],.087,.013,GILT)
                layer([(-.016,.066),(.016,.066),(.016,-.133),(0,-.197),(-.016,-.133)],.087,.011,INK)
                self.bolt(1.028,side*.098,-.599,.04,GILT)

    def save(self, name, mats):
        bm = self.bm
        bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
        assert min(f.calc_area() for f in bm.faces) > 1e-9
        for v in bm.verts:
            x, y, z = v.co
            v.co = (-y, x, z)
        bm.normal_update()
        uv = bm.loops.layers.uv.new('UVMap')
        tint = bm.loops.layers.color.new('Weathering')
        for f in bm.faces:
            slot, color = self.palette[f[self.tag]]
            f.material_index = slot
            surface = self.palette[f[self.tag]]
            for loop in f.loops:
                x, y, z = loop.vert.co
                # Use lengthwise grain on beams and sign.
                u, v = (y, z) if abs(f.normal.x) > .48 else ((y, x) if abs(f.normal.z) > .48 else (x, z))
                # Keep each plank groove on the carved board only. The
                # continuous grain between two seams also supplies the
                # paint relief. A full-sheet UV put a slot across the
                # raised emblems and even the iron straps.
                if surface == IRON:
                    u, v = v, u
                    tv = .376 + v*.022
                elif abs(f.normal.x) > .48 and surface == SHADE and z < -.23:
                    tv = .51 + (z+.622)*.47
                else:
                    tv = .372 + (v+.43)*.076
                loop[uv].uv = (u*.5+.38, tv)
                loop[tint] = color
        mesh = bpy.data.meshes.new(name)
        for m in mats:
            mesh.materials.append(bpy.data.materials[m])
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()
        mesh.calc_loop_triangles()
        ob = bpy.data.objects.new(name+'_LOD%d'%self.level, mesh)
        bpy.context.collection.objects.link(ob)
        ob.select_set(True)
        return ob


def module(kind, frames):
    name = 'SM_ShopSign_' + kind
    mats = [OAK, 'MI_ShopSign_' + kind]
    bpy.ops.object.select_all(action='DESELECT')
    lods = []
    for i in range(3):
        ob = Sign(i)
        ob.build(kind)
        lods.append(ob.save(name, mats))
    bpy.context.view_layer.objects.active = lods[0]
    bpy.context.view_layer.update()
    bpy.ops.export_scene.fbx(filepath=str(HERE / (name+'.fbx')), use_selection=True, object_types={'MESH'},
                             apply_unit_scale=True, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             mesh_smooth_type='EDGE', use_triangles=True, use_tspace=True, bake_anim=False, path_mode='STRIP')
    for lod in lods[1:]:
        lod.hide_set(True)
        lod.hide_render = True
    result = dict(name=name, fbx=name+'.fbx', source_blend='ShopSigns.blend', materials=mats,
                  families=['shop_sign'], sprite_frames=list(frames), collision_hulls=0, open_edges=0,
                  dimensions_m=[round(d, 4) for d in lods[0].dimensions],
                  pivot='Centre of the bracket at its wall fixing. Arm faces -Y.')
    result['class'] = 'prop'
    for i, ob in enumerate(lods):
        result['lod%d_triangles'%i] = len(ob.data.loop_triangles)
    return result


bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
files = {role: '/Game/Dink/Photoreal/Structures/Textures/T_Terrain_OakWeathered_' + role
         for role in ('BC', 'N', 'ORM', 'H', 'Macro')}
materials = {}
for kind, (_, color) in [('Oak', ((), (.93,.6,.21))), *BOARDS.items()]:
    name = 'MI_ShopSign_' + kind
    base = (.61,.4,.24) if kind == 'Oak' else color
    materials[name] = dict(files=files, tint=base, pale=color, pale_amount=1, macro=.12, dirt=[.22,.2,.18],
                           dirt_amount=.97, alpha_switch=True, alpha_lead=False)
    bpy.data.materials.new(name).diffuse_color = (*base,1.)
modules = [module(key, frames) for key, (frames, _) in BOARDS.items()]
for obj in bpy.context.scene.objects:
    obj.location.x = list(BOARDS).index(obj.name.split('_')[2])*1.25
bpy.ops.wm.save_as_mainfile(filepath=str(HERE / 'ShopSigns.blend'), compress=True)
out = dict(schema='dink-structures/1', source_blend='ShopSigns.blend', modules=modules,
           source='Shared OakWeathered set from Structures/Sets/OakWeathered/set.json.',
           integration=dict(surface_parent='/Game/Dink/Photoreal/Structures/M_Town_Surface', materials=materials))
(HERE / 'manifest.json').write_text(json.dumps(out, indent=1)+'\n')
