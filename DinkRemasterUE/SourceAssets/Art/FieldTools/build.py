"""Build the lying sequence 447 tools using the Stonebrook ash and iron trim sheet.

Dimensions and stations below are millimetres. Keep the previous family
footprints and base pivots so all placements can use the same transform.
"""
import json
from math import cos, sin, tau, pi
from pathlib import Path
import sys
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
KIT = ROOT.parent / 'Stonebrook440'
sys.path[:0] = [str(KIT), str(ROOT.parents[3] / 'tools/blender')]
from dinkasset import common, export_ue, fbxparse, validate
from hand_tools import MATERIAL, Tool, rounded
from lib440 import collision_hull, new_collection
from mat440 import image_material

ASH, IRON, BIND = 'ash', 'iron', 'binding'
KINDS = ("Pitchfork", "Rake", "Scythe")


class Implement(Tool):
    def __init__(self, level, kind):
        super().__init__(level)
        # Each member gets a separate island, even where several have
        # identical profiles. Coordinates use the trim sheet's 1024 grid.
        wood = [(12, 10, 1000, 73)]
        if kind == 'Rake':
            wood += [(12,92,440,63), (465,92,220,22), (697,92,220,22)]
            wood += [(463+79*(j%7), 121+20*(j//7), 70, 15) for j in range(14)]
        elif kind == 'Scythe':
            wood += [(50,94,234,58), (313,94,234,58)]
        iron = [(20+170*(j%5), 330+120*(j//5), 144, 108) for j in range(10)]
        if kind == 'Pitchfork':
            iron += [(120,677+102*j,843,86) for j in range(3)]
            iron = iron[:3] + iron[-3:]
        self.rects = {ASH:iter(wood), IRON:iter(iron), BIND:iter((310+51*j,181,38,110) for j in range(5))}
        self.ends = {ASH:iter((22+30*(j%9),191+29*(j//9),11,11) for j in range(36)),
                     IRON:iter((27+40*(j%20),580+38*(j//20),14,14) for j in range(40)),
                     BIND:iter((615+70*(j%5),207+59*(j//5),25,24) for j in range(10))}

    def pole(self, profile, strip=ASH, sides=None, power=1., vertical=False):
        """Sweep a rounded section perpendicular to the changing shaft tangent."""
        n = (sides or (16, 10, 8))[self.level]
        points = [Vector(p[:3]) for p in profile]
        up = Vector((0, 1, 0) if vertical else (0, 0, 1))
        rings = []
        for i, (p, data) in enumerate(zip(points, profile)):
            axis = (points[min(i+1, len(points)-1)] - points[max(i-1, 0)]).normalized()
            u = up.cross(axis).normalized() * data[3]
            v = axis.cross(u).normalized() * data[-1]
            rings.append([p + u*rounded(cos(tau*j/n), power) + v*rounded(sin(tau*j/n), power)
                          for j in range(n)])
        self.loft(rings, next(self.rects[strip]), [next(self.ends[strip]), next(self.ends[strip])])

    def ferrule(self, x, y, z, r, width, strip=IRON):
        profile = [(x-width/2, y, z, r-1), (x-width/2+1.4, y, z, r),
                   (x+width/2-1.4, y, z, r), (x+width/2, y, z, r-1)]
        self.pole(profile if not self.level else profile[1:3], strip)

    def bind(self, x, y, z, r):
        if self.level == 2:
            self.ferrule(x, y, z, r, 39, BIND)
        else:
            for i in range(-2, 3):
                self.ferrule(x+8*i, y, z, r+.35*cos(i*2), 7.95, BIND)

    def pin(self, x, y, z):
        if self.level < 2:
            self.pole([(x, y, z-2, 5), (x, y, z, 6.2), (x, y, z+1.6, 5),
                       (x, y, z+2.4, 2.2)], IRON, (12, 8, 6), vertical=True)

    def pitchfork(self):
        self.pole([(-864,0,17,12), (-861,0,17,15.4), (-854,0,17,16.7), (-815,0,17,16),
                   (-630,2,17,15.1), (-335,3,17,16), (20,-1,17,16.5), (221,-2,17,16.8),
                   (396,0,17,15.6), (472,0,17,15.6)])
        self.bind(419,0,17,17)
        self.pole([(438,0,17,17.4), (445,0,17,18), (464,0,17,17.2), (538,0,17,14.2),
                   (563,0,16,15,11), (579,0,15,18,8)], IRON, power=.78)
        self.ferrule(446,0,17,18.6,8)
        self.pin(472,0,33)
        for side in (-1, 0, 1):
            stations = [(567,10,15,7.2), (586,19,13,7), (604,39,11,6.7), (621,58,9,6.5),
                        (643,71,8,6.2), (678,76,7,6.1), (734,76,7,5.7), (794,75,11,5),
                        (844,73,20,4.2), (870,72,27,3.1), (881,72,31,1)]
            if self.level:
                stations = [s for i,s in enumerate(stations) if i not in ((1,4,8) if self.level==1 else (1,3,4,6,8,9))]
            self.pole([(x,side*y,z,r,.88*r) for x,y,z,r in stations],
                      IRON, (12,8,6), .67)

    def rake(self):
        self.pole([(-903,0,17,11), (-901,0,17,14), (-896,0,17,15.6), (-835,0,19,15.9),
                   (-494,1,34,14.4), (-200,-1,49,15.3), (144,0,66,15.8), (410,0,79,15),
                   (730,0,97,14.1), (828,0,104,12.8)])
        self.bind(371,0,77,17)
        for side in (-1,1):
            self.pole([(385,side*8,79,6.8), (492,side*48,83,6.3), (596,side*100,89,6),
                       (705,side*155,97,6), (823,side*203,104,7)], sides=(10,8,6))
        self.pole([(830,y,104,r,.82*r) for y,r in
                   [(-314,15),(-311,18),(-300,19),(-110,20),(110,20),(300,19),(311,18),(314,15)]],
                  power=.32)
        # Hand cut pegs, seated through the crossbar. Leave each tip on the ground.
        for j in range(14):
            y = -285 + 570*j/13
            x = 830 + 1.3*sin(j*13)
            r = 6.3 + .45*cos(j*5)
            tooth = [(x,y,122,4.8), (x,y,120.4,r), (x,y,91,r), (x+.6,y,52,r-.7),
                     (x+3,y+1.1*sin(j),5,4.6), (x+3.3,y+1.2*sin(j),0,3.5)]
            if self.level:
                tooth = [tooth[k] for k in ((0,1,2,5) if self.level==1 else (0,2,5))]
            self.pole(tooth, sides=(10,7,5), power=.84, vertical=True)

    def scythe(self):
        self.pole([(-800,20,18,12),(-797,20,18,16),(-788,19,18,17.8),(-727,10,18,16.6),
                   (-560,-17,18,16),(-416,-30,18,17),(-300,-23,18,17),(-96,12,18,17.4),
                   (58,30,18,17.5),(212,27,18,17.4),(365,14,18,17.7),(531,-4,18,17.1),
                   (652,-16,18,16.5),(720,-20,18,16)])
        for x,y,sign in [(-420,-30,1),(50,30,-1)]:
            self.ferrule(x,y,18,19.4,34)
            self.pin(x,y,37)
            self.pole([(x-d*.08, y+sign*d, z, r) for d,z,r in
                       [(4,18,11),(23,23,12.7),(36,27,13.6),(80,41,11.3),
                        (121,48,11.6),(138,49,13.6),(145,49,14.4),(149,49,11.7)]])
        self.bind(635,-14,18,18.3)
        self.pole([(659,-16,18,19.5),(663,-16,18,21),(709,-19,18,21),(721,-20,18,20)],IRON,power=.72)
        for x in (665,710):
            self.ferrule(x,-18,18,22,9)
            self.pin(x,-18,39)
        # Tang continues under the ferrule. A raised back runs to the tip,
        # with a hollow-ground face and a separate bright strip on the inside.
        self.pole([(657,-21,6,9,4),(690,-17,6,13,5),(707,4,6,15,5),(717,49,7,23,5)],IRON,power=.45)
        section = [(-1,0),(-.87,1.35),(-.34,2.3),(.69,3.1),(.82,8),(.96,8.2),
                   (1,5.3),(.99,-1.8),(.72,-2.2),(-.83,-1.3)]
        if self.level:
            section = [section[i] for i in ((0,1,3,4,6,7,9) if self.level==1 else (0,1,4,7,9))]
        rings = []
        steps = (32,19,12)[self.level]
        for i in range(steps+1):
            t = i/steps
            x = 710 + 142*t - 640*t*t
            y = 13 + 1005*t - 280*t*t
            tangent = Vector((142-1280*t,1005-560*t,0)).normalized()
            normal = Vector((tangent.y,-tangent.x,0))
            width = 17*(1-t) + 1.4 + 114*t*(1-t)
            rings.append([Vector((x,y,6+z*(1-.84*t)+7*t*t)) + normal*(a*width)
                          for a,z in section])
        verts = [[self.bm.verts.new(p) for p in ring] for ring in rings]
        for i, (a,b) in enumerate(zip(verts,verts[1:])):
            v, w = [668+338*j/steps for j in (i,i+1)]
            for j in range(len(section)):
                k = (j+1)%len(section)
                # The ground bevel wraps the edge at the UV seam.
                u1 = 949 - 920*j/len(section)
                u2 = 949 - 920*(j+1)/len(section)
                if j == len(section)-1:
                    u1, u2 = 1010, 972
                self.face([a[j],a[k],b[k],b[j]],[(u1,v),(u2,v),(u2,w),(u1,w)])
        for i,row in enumerate([verts[0],verts[-1]]):
            self.face(row, [(931+42*u,388+96*i-6*z) for u,z in section], False)


def source_shapes(path):
    _, nodes = fbxparse.parse(str(path))
    shapes = next(n for n in nodes if n.name == 'Objects').find('Geometry')
    def points(mesh):
        it = iter(mesh.first('Vertices').props[0])
        return list(zip(it, it, it))
    body, = [g for g in shapes if not g.props[1].startswith('UCX_')]
    hull, = [g for g in shapes if g.props[1].startswith('UCX_')]
    return [(min(axis),max(axis)) for axis in zip(*points(body))], points(hull)


def model(coll, kind, level, mat, bounds):
    tool = Implement(level,kind)
    getattr(tool, kind.lower())()
    bm = tool.bm
    for axis, (low,high) in enumerate(bounds):
        values = [v.co[axis] for v in bm.verts]
        left, right = min(values), max(values)
        for v in bm.verts:
            v.co[axis] = low + (v.co[axis]-left)*(high-low)/(right-left)
    bmesh.ops.triangulate(bm, faces=bm.faces[:])
    bmesh.ops.recalc_face_normals(bm, faces=bm.faces[:])
    for edge in bm.edges:
        if not edge.is_manifold:
            raise ValueError(f'Open edge in {kind} LOD{level}')
        if edge.calc_face_angle() > pi/3:
            edge.smooth = False
    name = f'{coll.name}_LOD{level}'
    me = bpy.data.meshes.new(name)
    bm.to_mesh(me)
    bm.free()
    me.materials.append(mat)
    me.update()
    obj = bpy.data.objects.new(name, me)
    coll.objects.link(obj)
    return obj


def write(file, data):
    (ROOT/file).write_text(json.dumps(data, indent=2)+'\n')


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'
    bpy.context.preferences.filepaths.save_version = 0
    maps = json.loads((KIT/'art_manifest.json').read_text())['materials'][MATERIAL]['textures']
    mat = image_material(MATERIAL, {k:KIT/v for k,v in maps.items()}, normal_strength=1.)
    for image in bpy.data.images:
        if image.filepath:
            image.name = Path(image.filepath).stem
            image.reload()
    blend = 'FieldTools.blend'
    manifest = dict(source=blend, materials={MATERIAL: dict(reuse_existing=True,
                    package='/Game/Dink/Materials/Stonebrook440/'+MATERIAL)},assets={})
    (ROOT/'Export').mkdir(exist_ok=True)
    for kind in KINDS:
        family = kind.lower()
        name = 'SM_'+kind+'_Field_01'
        original = ROOT.parent/'PhotorealPass/Unclaimed'/family/kind/f'SM_{kind}_PR.fbx'
        bounds,hull = source_shapes(original)
        coll = new_collection(name, 'prop', 'FieldTools', '447 items/tools, '+family)
        coll['dink_tex_px'] = 512
        coll['dink_nanite'] = 'no'
        models = [model(coll, kind, level, mat, bounds) for level in range(3)]
        collision_hull(coll, name+'_LOD0', 1, hull)
        lods = [f'Export/{o.name}.fbx' for o in models]
        manifest['assets'][name] = {
            'class':'prop', 'families':[family], 'content_path':'/Game/Dink/Kits/FieldTools/'+name,
            'materials':[MATERIAL], 'tex_px':512, 'expected_lods':3, 'nanite':False,
            'textures':{k:'../Stonebrook440/'+v for k,v in maps.items()},
            'dimensions_m':[round(b-a,7) for a,b in bounds], 'collision_mode':'complex',
            'triangles_per_lod':{o.name:common.tri_count(o) for o in models},'fbx':lods[0], 'lod_fbx':lods,
        }
    bpy.context.view_layer.update()
    result = validate.validate_scene()
    result['file'] = blend
    write('validation.json',result)
    if not result['passed']:
        raise ValueError(result['summary'])
    for asset in common.find_assets():
        row = manifest['assets'][asset.name]
        for level, obj in enumerate(asset.renders):
            assert obj.name == f'{asset.name}_LOD{level}'
            out = ROOT/row['lod_fbx'][level]
            proxy = SimpleNamespace(renders=[obj], collision=asset.collision if level==0 else [],
                                    armatures=[], sockets=[])
            export_ue.export_fbx(proxy,str(out),'all',None)
            if fbxparse.inspect(str(out))['unit_scale_factor'] != 100:
                raise ValueError(out)
            if level:
                obj.hide_set(True)
                obj.hide_render = True
        print(asset.name,row['triangles_per_lod'])
    for image in bpy.data.images:
        if image.filepath:
            image.filepath = '//../Stonebrook440/Textures/' + Path(image.filepath).name
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/blend),compress=True,relative_remap=False)
    write('art_manifest.json',manifest)


if __name__ == '__main__':
    build()
