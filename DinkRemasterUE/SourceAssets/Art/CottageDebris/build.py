"""Low, fractured remnants of the cottage roof. Dimensions in centimetres."""
import json
from math import cos, pi, sin
from pathlib import Path
from random import Random
import sys
from types import SimpleNamespace

import bmesh
import bpy
from mathutils import Vector

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT.parent/'Stonebrook440'), str(ROOT.parents[3]/'tools/blender')]
from dinkasset import common, export_ue, validate
from lib440 import collision_hull, new_collection
from mat440 import image_material

MAT = 'MI_Ruin_Timber'
FAMILY = 'burn_hole_decal'
# Centre, direction, length, width, thickness, lift at either end, scorched oak.
# The first timber in each group sits directly on the boards. Shorter
# fragments overlap it and taper down onto the floor.
PIECES = {
    'Rafter': [
        (0, 0, 7, 147, 11.4, 8.3, 0, 0, False),
        (-18, 11, -61, 49, 5.4, 2.7, 0, 11.2, True),
        (28, -14, -6, 67, 4.3, 3.4, 0, 0, False),
        (18, 19, 21, 55, 5.8, 2.4, 0, 0, True),
        (-36, 13, 10, 37, 3.5, 2.6, 0, 0, False),
    ],
    'Laths': [
        (-6, 4, -15, 97, 7.1, 3.6, 0, 0, True),
        (-18, -8, 12, 77, 5.8, 3.4, 0, 5.1, False),
        (7, 4, -56, 48, 4.2, 2.7, 12, 0, False),
        (24, 12, -19, 54, 4.4, 2.6, 0, 0, False),
        (-24, -21, 31, 30, 3.7, 1.8, 0, 0, True),
    ],
    'Cinders': [
        (-4, 1, 21, 38, 4.3, 3.2, 0, 0, False),
        (12, -3, -4, 23, 3.1, 2.8, 0, 0, True),
        (1, 9, 34, 22, 2.3, 1.8, 0, 0, False),
    ],
}


class Remnants:
    def __init__(self, level):
        self.level = level
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')

    def face(self, points, coords):
        face = self.bm.faces.new(points)
        for loop, xy in zip(face.loops, coords):
            loop[self.uv].uv = xy

    def splinter(self, seed, x, y, angle, length, width, depth, rise0, rise1, scorched, chip=False):
        rng = Random(seed)
        a = angle*pi/180
        along, across = Vector((cos(a), sin(a), 0)), Vector((-sin(a), cos(a), 0))
        origin = Vector((x, y, 0))
        prof = [(-.32,0),(.28,0),(.48,.15),(.5,.74),(.32,1),(-.31,.95),(-.48,.76),(-.49,.19)]
        if chip or self.level == 2:
            prof = [(-.4,0),(.4,0),(.33,.79),(-.26,.98)]
        n = len(prof)
        u = (.53 if scorched else .03) + rng.uniform(0,.18)
        v = rng.uniform(.015,.16)
        sections = [0,.17,.38,.56,.80,1] if self.level == 0 else [0,.24,.76,1]
        if chip or self.level == 2:
            sections = [0,1]
        # Keep the major split in the same place when the LOD changes.
        ends = [[rng.uniform(.006,.108) for _ in range(n)] for side in range(2)]
        rings = []
        for i,t in enumerate(sections):
            ring = []
            end = i in (0,len(sections)-1)
            for j,(b,h) in enumerate(prof):
                at = t
                if end:
                    at = ends[0][j] if not i else 1-ends[1][j]
                w = (.77 if end else 1.)*b*width*rng.uniform(.92,1.04)
                z = rise0*(1-at)+rise1*at + depth*h*rng.uniform(.87,1.04)*(.82 if end else 1.)
                p = origin + along*((at-.5)*length) + across*w + Vector((0,0,z))
                ring.append(self.bm.verts.new(p*.01))
            rings.append(ring)
        # U stays within the selected half of the shared atlas. V runs
        # along the grain even on the narrow, eroded sides.
        for i in range(len(rings)-1):
            for k in range(n):
                j = (k+1)%n
                pts = [rings[i][k], rings[i][j], rings[i+1][j], rings[i+1][k]]
                self.face(pts, [(u+f*(width+depth)*.009/n, v+(.5*length+(p.co*100-origin).dot(along))*.005)
                                for p,f in zip(pts,(k,k+1,k+1,k))])
        for side, ring in enumerate((rings[0],rings[-1])):
            centre = sum((vtx.co for vtx in ring), Vector())/n
            tip = self.bm.verts.new(centre + along*(.00015*length*(1 if side else -1)))
            for k in range(n):
                p, q = ring[k], ring[(k+1)%n]
                tri = [tip,p,q] if side else [tip,q,p]
                self.face(tri, [(.20+(pt.co-centre).dot(across)*.62, .45+(pt.co.z-centre.z)*.62) for pt in tri])

    def build(self, coll, kind, material):
        seed = 614 + list(PIECES).index(kind)*119
        for index, spec in enumerate(PIECES[kind]):
            self.splinter(seed+index, *spec)
        rng = Random(seed+50)
        radius = {'Rafter':79, 'Laths':51, 'Cinders':29}[kind]
        for k in range((40,19,11)[self.level]):
            x = rng.uniform(-.93,.93)*radius
            y = rng.choice((-1,1))*rng.uniform(10, radius*.33+10)
            length = rng.uniform(3.2,16)*(1 if k<6 else .6)
            self.splinter(seed+21+k, x,y,rng.uniform(-120,125),length,
                          rng.uniform(1.1,3.2),rng.uniform(.5,2.3),0,0,k%5==0,True)
        bm = self.bm
        bmesh.ops.triangulate(bm, faces=bm.faces[:])
        assert all(e.is_manifold for e in bm.edges)
        name = f'{coll.name}_LOD{self.level}'
        me = bpy.data.meshes.new(name)
        bm.to_mesh(me)
        bm.free()
        me.materials.append(material)
        me.update()
        ob = bpy.data.objects.new(name,me)
        coll.objects.link(ob)
        return ob


def write(name, data):
    (ROOT/name).write_text(json.dumps(data,indent=2)+'\n')


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.scene.unit_settings.system = 'METRIC'
    bpy.context.preferences.filepaths.save_version = 0
    blend = 'CottageDebris.blend'
    materials = {MAT: {'reuse_existing': True, 'package': '/Game/Dink/Materials/StonebrookRuins/'+MAT}}
    spec = {'source': blend, 'materials': materials, 'assets': {}}
    textures = {k: ROOT.parent/'StonebrookRuins/Textures'/f'T_Ruin_Timber_{k}.png' for k in ('BC','ORM','N')}
    mat = image_material(MAT,textures,normal_strength=.38)
    for image in bpy.data.images:
        if image.filepath:
            image.name = Path(image.filepath).stem
    (ROOT/'Export').mkdir(exist_ok=True)
    for kind in PIECES:
        name = f'SM_Cottage_{kind}_01'
        coll = new_collection(name,'kit_piece','CottageDebris',FAMILY)
        coll['dink_tex_px'] = 2048
        coll['dink_nanite'] = 'no'
        models = [Remnants(lod).build(coll,kind,mat) for lod in range(3)]
        bpy.context.view_layer.update()
        collision_hull(coll,models[0].name,0,models[0].bound_box)
        lods = [f'Export/{ob.name}.fbx' for ob in models]
        spec['assets'][name] = {
            'class':'kit_piece', 'families':[FAMILY], 'content_path':'/Game/Dink/Kits/CottageDebris/'+name,
            'materials':[MAT], 'lod_screen_sizes':[1.,.12,.045], 'tex_px':2048,
            'expected_lods':3, 'nanite':False, 'import_normals':True,
            'dimensions_m':[round(x,7) for x in models[0].dimensions], 'collision_mode':'simple',
            'triangles_per_lod':{ob.name:common.tri_count(ob) for ob in models},
            'fbx':lods[0], 'lod_fbx':lods,
        }
    result = validate.validate_scene()
    result['file'] = blend
    write('validation.json',result)
    print(result['summary'])
    if not result['passed']:
        raise ValueError(result['summary'])
    for asset in common.find_assets():
        row = spec['assets'][asset.name]
        for level,ob in enumerate(asset.renders):
            assert ob.name == f'{asset.name}_LOD{level}'
            proxy = SimpleNamespace(renders=[ob],collision=asset.collision if not level else [],armatures=[],sockets=[])
            export_ue.export_fbx(proxy,str(ROOT/row['lod_fbx'][level]),'all',None)
            if level:
                ob.hide_set(True)
                ob.hide_render = True
    for image in bpy.data.images:
        if image.filepath:
            image.filepath = '//../StonebrookRuins/Textures/'+Path(image.filepath).name
    bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/blend),compress=True,relative_remap=False)
    write('art_manifest.json',spec)


if __name__ == '__main__':
    build()
