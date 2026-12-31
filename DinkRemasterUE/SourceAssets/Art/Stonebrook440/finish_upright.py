"""Build four standing tools on the shared Stonebrook ash and iron sheet.

Dimensions are millimetres. X follows the shaft, Y goes across the blade,
Z points toward the viewer. Rotate to the kit frame at installation.
"""
from math import pi, sin, tau
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils.bvhtree import BVHTree

ROOT = Path(__file__).resolve().parent
sys.path[:0] = [str(ROOT), str(ROOT.parent)]
from finish_tools import common, publish, read, update_geometry
from FieldTools.build import ASH, IRON, MATERIAL, Implement

KINDS = ('Pitchfork', 'Scythe', 'Hoe', 'Shovel')


def check_contact(bm, name):
    """Reject detached pins, bindings or blades, including on reduced meshes."""
    # A tool contains separate closed surfaces. Split at disconnected vertices,
    # then check that every surface intersects the assembly, even indirectly.
    bm.verts.index_update()
    coords = [v.co[:] for v in bm.verts]
    unseen = set(bm.verts)
    parts = []
    while unseen:
        stack = [unseen.pop()]
        faces = set()
        while stack:
            vertex = stack.pop()
            faces.update(vertex.link_faces)
            for edge in vertex.link_edges:
                other = edge.other_vert(vertex)
                if other in unseen:
                    unseen.remove(other)
                    stack.append(other)
        triangles = [[v.index for v in f.verts] for f in faces]
        parts.append(BVHTree.FromPolygons(coords, triangles, all_triangles=True))

    connected = [parts.pop()]
    while connected:
        surface = connected.pop()
        for part in parts[:]:
            if surface.overlap(part):
                parts.remove(part)
                connected.append(part)
    if parts:
        raise ValueError(f'Detached components on {name}')


class Upright(Implement):
    def __init__(self, level, kind):
        super().__init__(level, kind)
        if kind == 'Pitchfork':
            self.rects[IRON] = iter([(20+170*i,330,144,108) for i in range(3 if level==2 else 5)]
                                    + [(18,668,985,115),(18,800,985,115)])
        if kind == 'Shovel':
            self.rects[ASH] = iter([(12,10,990,73),(12,92,285,62),
                                    (316,92,285,62),(624,92,370,62)])

    def pitchfork(self):
        self.pole([(0,0,0,13),(3,0,0,16),(11,0,0,17.1),(72,0,0,16),
                   (381,1,1,15.4),(690,-1,-2,16.3),(1015,0,1,15.7),(1193,0,0,15.1)])
        self.bind(1142,0,0,16.5)
        self.pole([(1159,0,0,17),(1164,0,0,18),(1200,0,0,17.1),(1280,0,0,15.2),
                   (1314,0,0,13),(1338,0,0,15,10)],IRON,power=.82)
        self.ferrule(1170,0,0,19,10)
        self.ferrule(1295,0,0,16.2,10)
        self.pin(1200,0,16)
        self.pin(1273,0,14)
        for sign in (-1,1):
            stations = [(1322,5,0,8.7),(1337,14,0,8.6),(1353,33,-1,8),
                        (1373,48,-1.5,7.6),(1402,61,-1,7.1),(1448,73,1,6.7),
                        (1500,82,7,6.2),(1554,87,17,5.3),(1603,90,33,4.4),
                        (1636,91,47,3.4),(1656,91,56,1.1)]
            if self.level:
                stations = [p for i,p in enumerate(stations)
                            if i not in ((1,4,7) if self.level==1 else (1,3,5,7,9))]
            self.pole([(x,y*sign,z,r,.88*r) for x,y,z,r in stations],IRON,(12,8,6),.69)

    def hoe(self):
        self.pole([(0,0,0,13),(3,0,0,16),(10,0,0,17.4),(76,0,0,16.3),
                   (410,0,-1,15.4),(686,0,1,16),(1030,-1,0,15.2),(1345,0,0,16)])
        self.bind(1282,0,0,17.4)
        self.pole([(1299,0,0,17),(1303,0,0,21),(1312,0,0,20.7),(1392,0,0,21),
                   (1415,0,0,20),(1428,0,0,17),(1431,0,0,12)],IRON)
        self.ferrule(1311,0,0,22.2,9)
        self.pin(1340,0,20)
        self.pole([(1391,0,11,12),(1398,0,27,11),(1409,0,61,9),
                   (1411,0,91,8),(1403,0,120,8),(1387,0,139,10),(1367,0,143,11,6)],
                  IRON,(14,9,6),.8,vertical=True)
        self.blade(False)

    def shovel(self):
        self.blade(True)
        self.pole([(304,0,-7,16),(432,0,-7,16.8),(621,2,-6,15.6),
                   (778,0,-7,16.4),(885,0,-7,16.9)])
        self.pole([(123,0,-1,9,4),(181,0,0,14,7),(265,0,-2,18,10),
                   (326,0,-5,21,18),(356,0,-7,20),(458,0,-7,18)],IRON,power=.82)
        self.ferrule(448,0,-7,19,12)
        self.pin(410,0,10)
        self.bind(481,0,-7,17.6)
        self.ferrule(866,0,-7,19,33)
        for sign in (-1,1):
            arm = [(869,6,12),(895,12,13),(914,22,12.4),(942,39,11.8),
                   (960,50,11.2),(982,57,10.8),(1015,61,11),(1054,61,12.8)]
            if self.level:
                arm = [p for i,p in enumerate(arm) if i not in ((1,4) if self.level==1 else (1,3,4,6))]
            self.pole([(x,y*sign,-7,r) for x,y,r in arm],sides=(12,9,6))
            self.pin(1053,sign*61,6)
        self.pole([(1055,y,-7,r) for y,r in [(-74,12),(-71,15),(-52,15.8),
                   (-38,14.2),(0,13.4),(38,14.2),(52,15.8),(71,15),(74,12)]],
                  sides=(16,10,8))

    def blade(self, spade):
        # Dished pressing. The last pair of rows spans the bright edge
        # strip on the sheet. Both the face and back turn around the rim.
        n = (14,9,6)[self.level]
        if spade:
            stations = [(0,131,5),(.016,136,5.5),(.044,137,3),(.18,137,2.5),
                        (.4,134,2.4),(.63,125,2.2),(.78,107,2),(.89,82,1.8),
                        (.94,60,1.6),(.982,32,1.1),(1,10,.5)]
        else:
            stations = [(0,67,3),(.04,74,4),(.11,80,3),(.25,82,2.8),
                        (.56,80,2.6),(.8,78,2),(.93,77,1.5),(1,76,.55)]
        if self.level:
            stations = [p for i,p in enumerate(stations) if i in (0,len(stations)-2,len(stations)-1)
                        or i%(2 if self.level==1 else 3)==0]
        rings = []
        for t,r,h in stations:
            row = []
            for sign in (-1,1):
                for j in range(n+1):
                    u = sign*(1-2*j/n)
                    if spade:
                        x = 321*(1-t) + 7*u*u*t*(1-t)
                        z = 22*u*u*(1-t*t)+8*t+17*t*t
                    else:
                        x = 1386-124*t+4*u*u
                        z = 142+17*t-5*u*u
                    row.append((x,u*r,z+sign*h))
            rings.append(row)
        self.loft(rings,(20,669,980,337),[(854,368,30,29),(854,493,30,29)],
                  [t*.895 if t<1 else 1. for t,_,_ in stations])

    def scythe(self):
        # The grips point toward the worker. Keep the blade above the
        # shaft and curling back in depth as on the original standing kit.
        def curve(x):
            return 26*sin(x*tau/1520)+.02*x
        xs = [0,3,12,69,225,347,480,628,807,960,1030,1163,1320,1438,1520]
        self.pole([(x,curve(x),0,13 if not x else 17.3-.0013*x) for x in xs])
        for x in (480,1030):
            y = curve(x)
            self.ferrule(x,y,0,19,40)
            self.pole([(x+a,y,depth,r) for a,depth,r in
                       [(0,9,11),(4,25,13),(9,37,14),(15,77,12),(20,111,11.7),
                        (24,135,14),(27,144,14.5),(29,149,12)]],
                      sides=(14,9,7),vertical=True)
        self.bind(1430,curve(1430),0,17)
        self.pole([(x,curve(x),0,r) for x,r in ((1448,17),(1453,20),(1508,20),(1522,18))],
                  IRON,power=.76)
        for x in (1458,1506):
            self.ferrule(x,curve(x),0,21.7,8)
            self.pin(x,curve(x),19)
        self.pole([(1499,22,0,14,9),(1511,41,0,16,7),(1527,73,0,13,5)],IRON,power=.56)
        # Raised spine and thin inside edge. Sweep separate UVs for the honed strip.
        section = [(-1,0),(-.78,1.8),(.52,3),(.80,7),(.97,7.4),(1,4),(.94,-2),(-.79,-1.7)]
        if self.level:
            section = [section[j] for j in ((0,1,3,4,6,7) if self.level==1 else (0,1,4,6,7))]
        steps = (28,18,11)[self.level]
        rings = []
        for i in range(steps+1):
            t = i/steps
            width = 17*(1-t)+1.4+73*t*(1-t)
            rings.append([self.bm.verts.new((1528+15*t-27*t*t+a*width,55+724*t,
                                            z*(1-.74*t)+24*t-115*t*t)) for a,z in section])
        for i,(a,b) in enumerate(zip(rings,rings[1:])):
            v,w = [672+335*j/steps for j in (i,i+1)]
            for j in range(len(section)):
                k = (j+1)%len(section)
                u1,u2 = [950-925*h/len(section) for h in (j,j+1)]
                if k==0:
                    u1,u2 = 1010,972
                self.face([a[j],a[k],b[k],b[j]],[(u1,v),(u2,v),(u2,w),(u1,w)])
        for i,row in enumerate([rings[0],rings[-1]]):
            self.face(row, [(925+42*u,390+95*i-6*z) for u,z in section], False)

    def install_upright(self, obj, kind, dimensions, mat):
        getattr(self,kind.lower())()
        bm = self.bm
        for v in bm.verts:
            x,y,z = v.co
            v.co = y,-z,x
        for axis,size in enumerate(dimensions):
            coords = [v.co[axis] for v in bm.verts]
            lo,hi = min(coords),max(coords)
            for v in bm.verts:
                v.co[axis] = size*((v.co[axis]-lo)/(hi-lo) - (0 if axis==2 else .5))
        bmesh.ops.triangulate(bm,faces=bm.faces[:])
        bmesh.ops.recalc_face_normals(bm,faces=bm.faces[:])
        for e in bm.edges:
            if not e.is_manifold or not e.is_contiguous:
                raise ValueError('Open or inverted surface on '+obj.name)
            if e.calc_face_angle()>pi/3:
                e.smooth = False
        check_contact(bm, obj.name)
        mesh = bpy.data.meshes.new(obj.name)
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(mat)
        mesh.update()
        old = obj.data
        obj.data = mesh
        if not old.users:
            bpy.data.meshes.remove(old)
        mesh.name = obj.name


def assemble():
    manifest = read('art_manifest.json')
    blend = ROOT/manifest['source']
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    names = {'SM_'+kind+'_Ash_01':kind for kind in KINDS}
    assets = [a for a in common.find_assets() if a.name in names]
    if len(assets)!=4:
        raise ValueError('Expected four upright tools')
    mat = bpy.data.materials[MATERIAL]
    for asset in assets:
        row = manifest['assets'][asset.name]
        kind = names[asset.name]
        if len(asset.renders)!=3:
            raise ValueError(asset.name)
        for level,obj in enumerate(asset.renders):
            if obj.name!=f'{asset.name}_LOD{level}':
                raise ValueError(obj.name)
            Upright(level,kind).install_upright(obj,kind,row['dimensions_m'],mat)
        asset.coll['dink_tex_px'] = row['tex_px'] = 512
        asset.coll['dink_nanite'] = 'no'
        asset.coll['dink_source'] = ('Standing '+kind.lower()+' from finish_upright.py and FieldTools/build.py. '
                                     'Uses the shared Stonebrook HandTools sheet.')
        row['nanite'] = False
        row['lod_screen_sizes'] = [1.0, .15, .075]
        row['materials'] = [MATERIAL]
        row.pop('bake',None)
        manifest['materials'].pop('MI_S440_'+asset.name[3:],None)
        update_geometry(manifest,asset)
        print(asset.name,row['triangles_per_lod'],flush=True)
    manifest['notes'] = [s.replace('The loose axes, tongs and embedded axe',
                        'The four upright tools, loose axes, tongs and embedded axe')
                        for s in manifest['notes']]
    publish(manifest,assets,blend,shared_maps=True)


if __name__=='__main__':
    assemble()
