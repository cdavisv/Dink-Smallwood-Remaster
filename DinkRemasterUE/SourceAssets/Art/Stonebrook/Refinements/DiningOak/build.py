"""Screen 1 oak furniture. Millimetres, +Y toward the chair back."""
import json
from math import atan2, cos, sin, tau, pi
from pathlib import Path
from random import Random
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

HERE = Path(__file__).resolve().parent
ART = HERE.parents[2]
sys.path[:0] = [str(ART/'ShopShelves'), str(ART/'Stonebrook440'), str(ART.parents[1]/'Scripts')]
import barrel_fbxparse as fbx
import joinery as atlas
from mat440 import image_material

MATERIAL = 'MI_Joinery_Oak'
OLD = HERE.parent/'PhotorealPropsV1/Export/Game/Dink/Props/Stonebrook/PhotorealPropsV1'
FOLDER = '/Game/Dink/Props/Stonebrook/DiningOak/'


class Piece:
    def __init__(self, seed):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.rng = Random(seed)
        self.parts = []

    def add(self, part, axis, turned=False):
        """Lay long fibres down each timber. Wrap them all the way around turned stock."""
        bmesh.ops.triangulate(part, faces=list(part.faces))
        bmesh.ops.recalc_face_normals(part, faces=list(part.faces))
        part.normal_update()
        if any(f.calc_area() < .05 for f in part.faces):
            raise ValueError("Collapsed bevel on dining oak")
        part.verts.index_update()
        for e in part.edges:
            if not e.is_manifold or not e.is_contiguous:
                raise ValueError('Open joint')
        coords = [v.co.copy() for v in part.verts]
        faces = [[v.index for v in f.verts] for f in part.faces]
        self.parts.append(BVHTree.FromPolygons(coords, faces, all_triangles=True))
        verts = [self.bm.verts.new(v/1000) for v in coords]
        lo, hi = [Vector(op(d) for d in zip(*coords)) for op in (min, max)]
        mid = (lo+hi)*.5
        b,c = (axis+1)%3, (axis+2)%3
        # Select a different cut of the same board for each member.
        density = min(.79, 1960/(hi[axis]-lo[axis]))
        run = (hi[axis]-lo[axis])*density/2
        offset = self.rng.uniform(16+run, atlas.SIZE-16-run)
        band = self.rng.uniform(342, atlas.WOOD-342)
        cut = self.rng.uniform(210,atlas.SIZE-210)
        end_scale = min(1.2, (atlas.END-atlas.WOOD-18)/max(hi[b]-lo[b], hi[c]-lo[c]))
        for f, ids in zip(part.faces, faces):
            face = self.bm.faces.new([verts[j] for j in ids])
            end = abs(f.normal[axis]) > .78
            face.smooth = turned and not end
            side = c if abs(f.normal[b]) > abs(f.normal[c]) else b
            for loop,i in zip(face.loops, ids):
                v = coords[i]-mid
                if end:
                    u = cut + v[b]*end_scale
                    t = (atlas.WOOD+atlas.END)*.5 + v[c]*end_scale
                else:
                    u = offset + v[axis]*density
                    if turned:
                        # Cylindrical projection, unwrapped within each triangle.
                        angle = atan2(v[c],v[b])
                        ref = atan2(f.normal[c],f.normal[b])
                        t = band + (ref + (angle-ref+pi)%tau - pi)*.4*(hi[b]-lo[b])
                    else:
                        t = band + v[side]*density
                loop[self.uv].uv = (u/atlas.SIZE, t/atlas.SIZE)
        part.free()

    def prism(self, outline, normal, low, high, grain, bevel):
        """Bevel the long edges and the sawn ends, including the corner cuts."""
        bm = bmesh.new()
        sections = []
        for h in (low, high):
            ring = []
            for u,v in outline:
                p = [0.,0.,0.]
                p[normal] = h
                p[(normal+1)%3] = u
                p[(normal+2)%3] = v
                ring.append(bm.verts.new(p))
            sections.append(ring)
        a,b = sections
        bm.faces.new(a[::-1])
        bm.faces.new(b)
        for j in range(len(a)):
            bm.faces.new([a[j-1],a[j],b[j],b[j-1]])
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        bm.normal_update()
        bmesh.ops.bevel(bm,geom=list(bm.edges),offset=bevel,segments=2,profile=.5,affect='EDGES',clamp_overlap=True)
        self.add(bm,grain)

    def block(self, centre, dims, bevel=4, grain=None):
        x,y,z = centre
        w,d,h = (v*.5 for v in dims)
        outline = [(x-w,y-d),(x+w,y-d),(x+w,y+d),(x-w,y+d)]
        self.prism(outline,2,z-h,z+h,grain if grain is not None else dims.index(max(dims)),bevel)

    def spindle(self, centre, stations, axis=2, n=16):
        bm = bmesh.new()
        rings = []
        for z,r in stations:
            ring = []
            for i in range(n):
                a = tau*i/n
                p = list(centre)
                p[axis] += z
                p[(axis+1)%3] += r*cos(a)
                p[(axis+2)%3] += r*sin(a)
                ring.append(bm.verts.new(p))
            if rings:
                prev = rings[-1]
                for j in range(n):
                    bm.faces.new([prev[j-1],prev[j],ring[j],ring[j-1]])
            rings.append(ring)
        bm.faces.new(rings[0][::-1])
        bm.faces.new(rings[-1])
        self.add(bm,axis,True)

    def peg(self, at, axis, outward, radius=11):
        stations = [(-11,radius),(-.4,radius),(1,radius-1),(1.8,radius-3)]
        self.spindle(at, [(z*outward,r) for z,r in stations],axis,12)

    def board(self, x0, x1, y0, y1, z, thickness, grain):
        # Clip the assembled top along |x| + |y| = 1854 mm before rounding.
        pts = [(x0,y0),(x1,y0),(x1,y1),(x0,y1)]
        for sx in (-1,1):
            for sy in (-1,1):
                new = []
                for p,q in zip(pts[-1:]+pts[:-1],pts):
                    d,e = [sx*x+sy*y-1854 for x,y in (p,q)]
                    if (d>0)!=(e>0):
                        new.append(tuple(a+(b-a)*d/(d-e) for a,b in zip(p,q)))
                    if e<=0:
                        new.append(q)
                pts = new
        self.prism(pts,2,z-thickness,z,grain,4)

    def table(self):
        # Seven planks, two breadboard ends and six drawbore pins.
        seams = [-749,-536,-335,-104,112,327,547,749]
        for i,(a,b) in enumerate(zip(seams,seams[1:])):
            self.board(-1208,1208,a+(2 if i else 0),b-(2 if i<6 else 0),
                       [897,898,897,898,897,899,897][i],96,0)
        for s in (-1,1):
            self.board(*sorted([1206*s,1325*s]),-665,665,898.2,96,1)
            for y in (-460,0,460):
                self.peg((1267*s,y,898.2),2,1,12)
            # Framed ends connect both the top and the central foot rail.
            self.block((1080*s,0,699),(114,970,214),6)
            self.block((1080*s,0,236),(84,968,100))
            self.block((1080*s,0,606),(123,865,24),5)
            self.peg((1122*s,0,236),0,s,15)
            for y in (-480,480):
                x = 1080*s
                self.block((x,y,684),(140,140,244),6)
                self.block((x,y,236),(133,133,120),5)
                self.spindle((x,y,0),[(0,53),(6,62),(34,62),(43,55),(49,48),
                         (69,45),(101,49),(144,58),(151,63),(163,63),(168,57),(186,57)])
                self.spindle((x,y,0),[(289,57),(306,57),(311,64),(323,64),(328,57),
                         (337,52),(361,48),(394,45),(420,46),(454,54),(478,62),(501,64),
                         (517,60),(526,51),(535,51),(540,65),(553,65),(560,57),(573,57)])
                for h in (639,740):
                    self.peg((x,y+70*(y/480),h),1,y/480)
                self.peg((x+s*70,y,688),0,s)
        self.block((0,0,236),(2120,96,107),5)
        # Shallow ogee at each end of the apron and a narrow raised bead.
        edge = [(-1025,577),(-902,577),(-875,583),(-851,605),(-819,616),(-761,616),
                (-730,623),(-696,649),(-659,657)]
        edge += [(-x,z) for x,z in reversed(edge)]
        for s in (-1,1):
            y=480*s
            self.prism([(z,x) for x,z in edge+[(1025,806),(-1025,806)]],1,y-59,y+59,0,4)
            self.block((0,y+s*59,770),(2028,18,26),5)
            self.block((0,y+s*59,682),(1450,15,19),4)

    def chair(self):
        for x in (-240,240):
            for y in (-233.75,226.25):
                self.block((x,y,410),(70,70,102),4)
                self.block((x,y,193),(64,64,76),3)
                self.spindle((x,y,0),[(0,24),(4,29),(16,29),(23,24),(54,22),
                         (112,25),(140,28),(145,31),(153,31),(161,27)])
                self.spindle((x,y,0),[(224,28),(234,31),(242,31),(250,24),(268,21),
                         (293,23),(325,29),(340,29),(346,23),(351,31),(359,31),(365,27)])
            self.block((x,-4,193),(43,447,48),3)
            self.block((x,-4,407),(46,447,69),4)
            self.block((x,226.25,710),(65,65,590),5)
            for z in (194,412,564,909):
                self.peg((x,258.75,z),1,1,8)
        for y in (-233.75,226.25):
            self.block((0,y,406),(454,43,68),3)
        self.block((0,226.25,194),(450,48,54),3)
        for y in (-179.75,-3.75,172.25):
            self.block((0,y,471.5),(650,173,62),5)
        self.block((0,226.25,563),(454,52,62),4)
        # A shaped crest and two turned spindles flank a shouldered central splat.
        crown = [(841,-223),(841,223),(952,223),(951,158),(956,117),(977,55),
                 (982,0),(977,-55),(956,-117),(951,-158),(952,-223)]
        self.prism(crown,1,195,257,0,4)
        self.block((0,259.75,869),(420,18,16),3)
        for x in (-128,128):
            self.spindle((x,226.25,0),[(585,21),(602,21),(609,24),(617,24),(622,17),
                         (644,15),(713,18),(784,15),(803,17),(808,24),(817,24),(823,20),(850,20)])
        side = [(582,41),(623,41),(650,33),(690,26),(722,26),(757,32),(803,49),(850,49)]
        self.prism(side+[(z,-x) for z,x in reversed(side)],1,207,245,2,3)
        for z in (564,912):
            self.peg((0,252.25 if z==564 else 257,z),1,1,9)

    def finish(self, name, material):
        # Check contact even where a peg passes through a rail into a leg.
        stack = [self.parts.pop()]
        while stack:
            surface = stack.pop()
            for part in self.parts[:]:
                if surface.overlap(part):
                    stack.append(part)
                    self.parts.remove(part)
        if self.parts:
            raise ValueError(f'{name} has {len(self.parts)} unconnected pieces')
        mesh = bpy.data.meshes.new(name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        mesh.materials.append(material)
        mesh.update()
        mesh.calc_tangents()
        assert all(loop.tangent.length>.99 for loop in mesh.loops)
        mesh.free_tangents()
        obj = bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(obj)
        return obj


def hulls(name, donor):
    _, nodes = fbx.parse(donor)
    objects = next(n for n in nodes if n.name=='Objects')
    connections = next(n for n in nodes if n.name=='Connections')
    models = {m.props[0]:m.props[1].split(chr(0))[0] for m in objects.find('Model')}
    linked = {c.props[1]:models[c.props[2]] for c in connections.find('C')
              if c.props[0]=='OO' and c.props[2] in models}
    for geo in objects.find('Geometry'):
        key = linked[geo.props[0]]
        if not key.startswith('UCX_'+name):
            continue
        coords = iter(geo.first('Vertices').props[0])
        faces,face = [],[]
        for i in geo.first('PolygonVertexIndex').props[0]:
            face.append(i if i>=0 else ~i)
            if i<0:
                faces.append(face)
                face=[]
        mesh = bpy.data.meshes.new(key)
        mesh.from_pydata(list(zip(coords,coords,coords)),[],faces)
        obj = bpy.data.objects.new(key,mesh)
        bpy.context.collection.objects.link(obj)
        obj.display_type = 'WIRE'
        obj.hide_render = True
        yield obj


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    material = bpy.data.materials.new(MATERIAL)
    spec = dict(source='DiningOak.blend',screen=1,assets={})
    for kind,family,n in [('Table','87 inside/details/table-',18),('Chair','461 inner/chair-',16)]:
        name = f'SM_{kind}_Oak_01'
        donor = OLD/(name+'.fbx')
        piece = Piece(2019+n)
        getattr(piece,kind.lower())()
        obj = piece.finish(name,material)
        collision = list(hulls(name,donor))
        assert len(collision)==n
        bpy.ops.object.select_all(action='DESELECT')
        for part in [obj,*collision]:
            part.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.export_scene.fbx(filepath=str(HERE/(name+'.fbx')),use_selection=True,
            apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
            use_triangles=True,mesh_smooth_type='EDGE',use_tspace=True,bake_anim=False,
            path_mode='STRIP',object_types={'MESH'})
        current = fbx.inspect(HERE/(name+'.fbx'))['models']
        old = fbx.inspect(donor)['models']
        print(name,current[name]['size_cm'],len(obj.data.polygons),flush=True)
        for key in old:
            for k in ('min_cm','max_cm'):
                assert all(abs(a-b)<.001 for a,b in zip(current[key][k],old[key][k])),(key,k,current[key][k],old[key][k])
        assert len(obj.data.polygons)<20000
        spec['assets'][name] = dict(content_path=FOLDER+name,families=[family],
            fbx=name+'.fbx',nanite=False,triangles=len(obj.data.polygons),dimensions_m=list(obj.dimensions),
            materials=[MATERIAL],collision_hulls=n,
            textures={Path(rel).stem: '../../../ShopShelves/'+rel for rel in atlas.MAPS.values()},
            reference_frames=[9] if kind=='Table' else [1],
            **{'class':'prop'})
        if kind=='Chair':
            for part in [obj,*collision]:
                part.location.y=1.4
    # The FBX uses the installed Unreal material by slot name. Give the
    # editable master its preview afterwards so FBX carries no local paths.
    material.name = 'ExportSlot'
    paths = {key:ART/'ShopShelves'/rel for key,rel in atlas.MAPS.items()}
    preview = image_material(MATERIAL, paths, normal_strength=.83)
    material.user_remap(preview)
    bpy.data.materials.remove(material)
    for node in preview.node_tree.nodes:
        if node.type=='TEX_IMAGE':
            node.image.filepath = '//../../../ShopShelves/'+atlas.MAPS[node.label]
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/spec['source']),compress=True)
    (HERE/'art_manifest.json').write_text(json.dumps(spec,indent=2)+'\n')


if __name__=='__main__':
    build()
