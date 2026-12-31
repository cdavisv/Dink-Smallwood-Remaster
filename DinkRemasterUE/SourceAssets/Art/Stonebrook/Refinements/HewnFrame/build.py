"""Build the three screen 1 limewash bays. Run in Blender with factory defaults."""
import json
from math import cos, sin, tau
from pathlib import Path
from random import Random

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
KIT = HERE.parents[1]
DST = '/Game/Dink/Kits/Stonebrook/Refinements/HewnFrame/'
NAMES = ['SM_Wall_Limewash_2m_01', 'SM_Window_Limewash_2m_01', 'SM_Doorway_Limewash_4m_01']
SLOTS = ['MI_Shared_LimePlaster2m', 'MI_Shared_OakLonggrain2m', 'MI_Shared_OakEndgrain2m']
Y = Vector((0, 1, 0))


class Frame:
    def __init__(self, seed):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.rand = Random(seed)
        self.hulls = []

    def panel(self, vertices, slot, project):
        face = self.bm.faces.new(vertices)
        face.material_index = slot
        for loop in face.loops:
            loop[self.uv].uv = project(loop.vert.co)

    def plaster(self, xs, zs, centre, opening=None):
        # One closed, continuous skin around the aperture. Internal cell edges
        # share vertices. A bevel across a cell boundary would score the plaster.
        lookup = {}
        cells = {(i,j) for i in range(len(xs)-1) for j in range(len(zs)-1)} - {opening}
        for i,j in sorted(cells):
            corners = [(i,j), (i+1,j), (i+1,j+1), (i,j+1)]
            for side in (-1,1):
                for x,z in corners:
                    if (x,z,side) not in lookup:
                        lookup[x,z,side] = self.bm.verts.new((xs[x],centre+.11*side,zs[z]))
                self.panel([lookup[x,z,side] for x,z in corners], 0, lambda v: (v.x/2,v.z/2))
            for k,other in enumerate(((i,j-1),(i+1,j),(i,j+1),(i-1,j))):
                if other not in cells:
                    a,b = corners[k],corners[(k+1)%4]
                    self.panel([lookup[x,z,s] for s in (-1,1) for x,z in ((a,b) if s<0 else (b,a))],
                               0, lambda v: (v[k%2*2]/2,v.y/2))

    def timber(self, start, end, width, depth, bevel=.009, stop=False, bow=0):
        # Octagonal sections along the cut. Leave a short square shoulder
        # at the mortises and stop the deeper chamfer before the joint.
        start = Vector(start)
        axis = Vector(end)-start
        length = axis.length
        axis.normalize()
        across = Y.cross(axis)
        u,v = self.rand.random(),self.rand.random()
        stations = [0.,1.]
        if stop:
            t = min(.22,.19/length)
            stations = [0., t, t+.043, .5, 1-t-.043, 1-t, 1.]
        elif bow:
            stations = [i/6 for i in range(7)]
        rings = []
        for t in stations:
            h,d = width/2, depth/2
            # Recess the brace ends into the rail, leaving its face unbroken.
            if bow and t in (0.,1.):
                d = .151
            b = bevel*(.24 if stop and (t<=stations[1] or t>=stations[-2]) else 1)
            b *= self.rand.uniform(.92,1.08)
            centre = start+axis*(length*t)+across*(bow*4*t*(1-t))
            rings.append([self.bm.verts.new(centre+across*x+Y*y)
                          for x,y in ((-h+b,-d),(h-b,-d),(h,-d+b),(h,d-b),
                                      (h-b,d),(-h+b,d),(-h,d-b),(-h,-d+b))])
        for ring in (rings[0],rings[-1]):
            self.panel(ring, 2, lambda p: (u+across.dot(p)/2,v+p.y/2))
        for r,s in zip(rings,rings[1:]):
            for i in range(8):
                j = (i+1)%8
                cross = (r[j].co-r[i].co).normalized()
                self.panel((r[i],r[j],s[j],s[i]), 1,
                           lambda p: (u+cross.dot(p-start)/2,v+axis.dot(p-start)/2))

    def pin(self, x, z, depth, radius=.022):
        # Oak drawbore pegs with an uneven octagonal end and a small lip.
        for sign in (-1,1):
            a = self.rand.random()*tau
            u,v = self.rand.random(),self.rand.random()
            rings = [[],[]]
            for i in range(8):
                angle = a+i*tau/8
                r = radius*self.rand.uniform(.94,1.06)
                for row,offset in enumerate((-.009,.006)):
                    scale = r*(1-.11*row)
                    rings[row].append(self.bm.verts.new((x+scale*cos(angle),sign*(depth+offset),z+scale*sin(angle))))
            base,tip = rings
            for ring in rings:
                self.panel(ring, 2, lambda p: (u+p.x,v+p.z))
            for i in range(8):
                edge = (tip[i].co-tip[i-1].co).normalized()
                self.panel((base[i-1],base[i],tip[i],tip[i-1]), 1, lambda p: (u+edge.dot(p),v+p.y))

    def wall(self):
        self.plaster([.10,1.90],[0,3.5],.04)
        self.hulls = [(0,2,-.11,.19,0,3.5)]
        for x in (.1,1.9):
            self.timber((x,0,0),(x,0,3.5),.20,.32,.021,stop=True)
            for z in (.13,2.20,3.38):
                self.pin(x,z,.16)
        for z in (.12,2.2,3.38):
            self.timber((.19,0,z),(1.81,0,z),.24,.346,.012)
        for sign in (-1,1):
            x = .25 if sign==1 else 1.75
            self.timber((x,0,2.24),(x+sign*.55,0,3.33),.135,.368,.009,bow=-sign*.079)
            for xx,z in ((x+sign*.057,2.48),(x+sign*.419,3.125)):
                self.pin(xx,z,.184,.017)

    def window(self):
        self.plaster([0,.5,1.5,2],[0,1.1,2.6,3.5],.02,(1,1))
        self.hulls = [(0,2,-.13,.17,0,1.1),(0,2,-.13,.17,2.6,3.5),
                      (0,.5,-.13,.17,1.1,2.6),(1.5,2,-.13,.17,1.1,2.6)]
        for x in (.1,1.9):
            self.timber((x,0,0),(x,0,3.5),.20,.32,.021,stop=True)
            for z in (.13,3.38):
                self.pin(x,z,.16)
        for z in (.12,3.38):
            self.timber((.19,0,z),(1.81,0,z),.24,.346,.012)
        for x in (.5,1.5):
            self.timber((x,0,1.14),(x,0,2.56),.12,.36,.015,stop=True)
        for z in (1.1,2.6):
            self.timber((.37,0,z),(1.63,0,z),.14,.408,.012)
            for x in (.5,1.5):
                self.pin(x,z,.204,.016)
        self.timber((.389,0,1.035),(1.611,0,1.035),.044,.42,.006)
        self.timber((1,0,1.15),(1,0,2.55),.055,.067,.008)
        self.timber((.525,0,1.85),(1.475,0,1.85),.055,.06,.008)

    def doorway(self):
        self.plaster([0,1.25,2.75,4],[0,2.5,3.5],0,(1,0))
        self.hulls = [(0,1.25,-.16,.16,0,3.5),(2.75,4,-.16,.16,0,3.5),
                      (1.25,2.75,-.16,.16,2.5,3.5)]
        for x in (.1,3.9):
            self.timber((x,0,0),(x,0,3.5),.18,.29,.018,stop=True)
            for z in (.12,2.51,3.38):
                self.pin(x,z,.145)
        for x in (1.25,2.75):
            self.timber((x,0,0),(x,0,2.42),.18,.32,.024,stop=True)
            for z in (2.45,2.55):
                self.pin(x,z,.154)
        for z in (2.50,3.38):
            self.timber((.18,0,z),(3.82,0,z),.24,.308,.013)
        for a,b in ((.18,1.174),(2.826,3.82)):
            self.timber((a,0,.12),(b,0,.12),.24,.304,.012)
        for x in (1.25,2.75):
            self.timber((x,0,2.61),(x,0,3.27),.18,.29,.014)

    def export(self, name, slots):
        bpy.ops.object.select_all(action='DESELECT')
        bmesh.ops.triangulate(self.bm, faces=list(self.bm.faces))
        bmesh.ops.recalc_face_normals(self.bm, faces=list(self.bm.faces))
        assert all(e.is_manifold and e.is_contiguous for e in self.bm.edges)
        mesh = bpy.data.meshes.new(name)
        self.bm.to_mesh(mesh)
        self.bm.free()
        for mat in slots:
            mesh.materials.append(mat)
        mesh.update()
        mesh.calc_tangents()
        assert all(loop.tangent.length>.99 for loop in mesh.loops)
        mesh.free_tangents()
        obj = bpy.data.objects.new(name,mesh)
        bpy.context.collection.objects.link(obj)
        objects = [obj]
        for i,(a,b,c,d,e,f) in enumerate(self.hulls,1):
            bpy.ops.mesh.primitive_cube_add(size=1,location=((a+b)/2,(c+d)/2,(e+f)/2))
            hull = bpy.context.object
            hull.dimensions = b-a,d-c,f-e
            bpy.ops.object.transform_apply(location=True,rotation=True,scale=True)
            hull.display_type = 'WIRE'
            hull.hide_render = True
            hull.name = 'UCX_'+name+f'_{i:02d}'
            objects.append(hull)
        for item in objects:
            item.select_set(True)
        bpy.context.view_layer.objects.active = obj
        bpy.ops.export_scene.fbx(filepath=str(HERE/(name+'.fbx')),use_selection=True,
            apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
            use_triangles=True,mesh_smooth_type='EDGE',use_tspace=True,bake_anim=False,
            path_mode='STRIP',object_types={'MESH'})
        return objects, len(mesh.polygons)


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    slots = [bpy.data.materials.new(n) for n in SLOTS]
    originals = json.loads((KIT/'art_manifest.json').read_text())['assets']
    family = json.loads((KIT/'family_manifest.json').read_text())['assets']
    textures = {}
    for mat in SLOTS:
        folder = '../../../SharedMaterials/OakLime2mV1/Textures/'
        for suffix in ('BC', 'N_GL', 'ORM'):
            tex = mat.replace('MI_', 'T_')+'_'+suffix
            textures[tex] = folder+tex+'.png'
            assert (HERE/textures[tex]).is_file()
    assets = {}
    for i,(name,builder) in enumerate(zip(NAMES,(Frame.wall,Frame.window,Frame.doorway))):
        bay = Frame(1931+i)
        builder(bay)
        objects,triangles = bay.export(name,slots)
        size = [round(v,4) for v in objects[0].dimensions]
        assert size==[round(v,4) for v in originals[name]['dimensions_m']],(name,size)
        assets[name] = dict(family[name],content_path=DST+name,nanite=False,materials=SLOTS,textures=textures,
                            triangles=triangles,dimensions_m=size,fbx=name+'.fbx',
                            **{'class':originals[name]['class']})
        print('FRAME',name,triangles,size)
        # The master shows the three bays side by side. Each export has its
        # own origin at the left foot on the centre line of the wall.
        for obj in objects:
            obj.location.x = 2.35*i
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'HewnFrame.blend'),compress=True)
    spec = {'source':'HewnFrame.blend','screen':1,'assets':assets}
    (HERE/'art_manifest.json').write_text(json.dumps(spec,indent=2)+'\n')


if __name__=='__main__':
    build()
