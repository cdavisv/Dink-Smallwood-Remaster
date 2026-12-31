"""The three backed firebricks, coal bed and bark fitted to S001_P19. Centimetres."""
import json
from math import cos, sin, tau, copysign
from pathlib import Path
from random import Random
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
sys.path.insert(0,str(HERE))
sys.path.insert(0,str(HERE.parents[4]/'Scripts'))
from scrub_private_paths import Rules, binary_fix
import banked

NAME = 'SM_Firebox_01'
MATERIAL = 'MI_Embers_BankedFire'


class Bank:
    def __init__(self,level):
        self.level = level
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')

    def points(self,coords):
        return [self.bm.verts.new(Vector(v)*.01) for v in coords]

    def panel(self,verts,uv,smooth=False):
        f = self.bm.faces.new(verts)
        f.smooth = smooth
        for p,t in zip(f.loops,uv):
            p[self.uv].uv = t

    def line(self,start,span,into,u):
        # Each strip returns into the mortar at its outer edges. Use one bond
        # around both corners, tucked below the sill and above the lintel.
        def at(i,j,k):
            return (start[0]+span[0]*i+into[0]*j,start[1]+span[1]*i+into[1]*j,17+108*k)
        p = self.points(at(i,j,k) for k in range(2) for j in range(2) for i in range(2))
        du = Vector(span).length/228
        for ids,dx,dy in [((0,1,5,4),du,.48),((2,3,7,6),du,.48),
                          ((0,2,6,4),.009,.48),((1,3,7,5),.009,.48),
                          ((0,1,3,2),du,.01),((4,5,7,6),du,.01)]:
            self.panel([p[i] for i in ids],[(u,.01),(u+dx,.01),(u+dx,.01+dy),(u,.01+dy)])

    def lintel(self):
        # Return the lining along the underside without closing the flue.
        for x0,x1,y0,y1 in [(-58.2,58.2,-42.45,.9),(-58.2,58.2,24.3,29.7),
                               (-58.2,-31,.9,24.3),(31,58.2,.9,24.3)]:
            p = self.points((x,y,z) for z in (122.9,124.5) for y in (y0,y1) for x in (x0,x1))
            for ids in [(0,1,3,2),(4,5,7,6),(0,1,5,4),(2,3,7,6),(0,2,6,4),(1,3,7,5)]:
                q = [p[i] for i in ids]
                def uv(v):
                    x,y,z = v.co
                    return .53+.43*x+.15*(z-1.23),.304+.405*y+.3*(z-1.23)
                self.panel(q,list(map(uv,q)))

    def log(self,n,center,direction,half,radius):
        # Axes follow the longgrain islands of the V4 logs, including the
        # canted upper billet. The outer hull wraps the largest split edge.
        along = Vector(direction).normalized()
        front = along.cross(Vector((0,0,1))).normalized()
        up = front.cross(along)
        count,length = [(22,8),(16,5),(11,3)][self.level]
        def ring(i):
            t = i/length
            pts = []
            for j in range(count):
                a = tau*j/count
                split = .32*sin(7*a+.6*t+n) + .27*cos(5*a+2*t+n) + .24*cos(a*3-4*t)
                r = radius + split + .26*self.level
                offset = (half+.37*cos(5*a+n))*(2*t-1)
                pts.append(Vector(center) + offset*along + r*(front*cos(a)+up*sin(a)))
            return self.points(pts)
        def uv(i,j):
            return .026+.082*n+half*.008*i/length,.52+.28*j/count
        prev = None
        for i in range(length+1):
            row = ring(i)
            if prev:
                for j in range(count):
                    k = (j+1)%count
                    self.panel([prev[j],row[j],row[k],prev[k]],
                               [uv(i-1,j),uv(i,j),uv(i,j+1),uv(i-1,j+1)],True)
            if i in (0,length):
                self.panel(row,[(.86+.046*cos(tau*j/count),.652+.053*sin(tau*j/count))
                                for j in range(count)])
            prev = row

    def ash(self):
        # The mound passes through the grating. A shallow, uneven apron
        # catches fallen ash in front of the lower bar.
        rng = Random(1920)
        count = [36,24,16][self.level]
        def cross(radius,z):
            def edge(v):
                return copysign(abs(v)**.23,v)
            for j in range(count):
                a = tau*j/count
                point = radius*(1+rng.uniform(-.026,.026))
                # Recede behind the grate. Leave a few fingers of loose ash
                # and a gently sloping spill over the old flat bed.
                apron = max(0,-sin(a))**.32 * (7.4*(z-17)/9 + 1.4*sin(13*a))
                yield (55.2*point*edge(cos(a)),36*point*edge(sin(a))-6 + 3.5*(1-radius**5) + apron,
                       z + rng.uniform(-.78,.78) + (.85*sin(13*a) if z==25.4 else 0))
        def ash_uv(p):
            x,y,z = p.co
            return .5+.73*x,.921+.132*y+.32*(z-.2)
        prev = None
        for radius,z in [(.99,16.9),(1,18.12),(.963,21.65),(.84,25.4),(.46,27.2)]:
            row = self.points(cross(radius,z))
            if prev:
                for j in range(count):
                    q = [prev[j-1],prev[j],row[j],row[j-1]]
                    self.panel(q,list(map(ash_uv,q)),True)
            else:
                self.panel(row,list(map(ash_uv,row)))
            prev = row
        center, = self.points([(0,0,27.9)])
        for j in range(count):
            q = [prev[j-1],prev[j],center]
            self.panel(q,list(map(ash_uv,q)),True)
        # Reuse the same scatter at every distance, dropping the last
        # pieces first. Each fragment has a broken, sloping crown.
        rng = Random(1914)
        for i in range([85,44,20][self.level]):
            x = rng.uniform(-49,49)
            y = rng.uniform(-46,-24) if i%7 else rng.uniform(-26,19)
            z = min(26.,18.15+.5*max(0,y+40)) + rng.uniform(-.36,1.02)
            radius = rng.uniform(1.65,4.35) * (.58 if y < -39 else 1.)
            u = rng.uniform(.12,.88)
            v = rng.uniform(.53,.75) if y>-39 and rng.random()<.66 else .85
            angle = rng.uniform(0,tau)
            def point(a,b,c):
                return (x+radius*(1.48*a*cos(angle)-b*sin(angle)),
                        y+radius*(b*cos(angle)+1.48*a*sin(angle)),z+radius*c)
            lower,upper = [],[]
            for j in range(5):
                theta = j*tau/5+rng.uniform(-.24,.24)
                a,b = cos(theta),sin(theta)
                lower.append(point(a,b,-1.62))
                w = rng.uniform(.41,.93)
                upper.append(point(a*w+.06,b*w,rng.uniform(.05,.94)))
            lo,hi = self.points(lower),self.points(upper)
            for row in (lo,hi):
                self.panel(row,[(u+.016*cos(j*tau/5),v+.017*sin(j*tau/5)) for j in range(5)])
            for j in range(5):
                self.panel([lo[j-1],lo[j],hi[j],hi[j-1]],
                           [(u,v),(u+.021,v),(u+.019,v+.031),(u,v+.026)],True)

    def finish(self,material):
        self.line((-57.8,-42.6),(0,72.6),(-2.6,0),.015)
        self.line((-58.7,29.2),(117.4,0),(0,2.7),.33)
        self.line((57.8,30),(0,-72.6),(2.6,0),.13)
        self.lintel()
        self.log(0,(-3,-8,33.59),(.994,.108,0),47,10.2)
        self.log(1,(0,15.5,36.59),(1,-.0116,0),43.8,11.1)
        self.log(2,(-.51,4.5,45.59),(.957,.289,-.0304),33.7,9.1)
        self.ash()
        bm = self.bm
        bmesh.ops.triangulate(bm,faces=list(bm.faces))
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
        mesh = bpy.data.meshes.new(NAME+f'_LOD{self.level}')
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(material)
        mesh.update()
        ob = bpy.data.objects.new(mesh.name,mesh)
        bpy.context.collection.objects.link(ob)
        return ob


def preview():
    material = bpy.data.materials.new(MATERIAL)
    material.use_nodes = True
    tree = material.node_tree
    bsdf = tree.nodes.get('Principled BSDF')
    link = tree.links.new
    for i,(key,path) in enumerate(banked.MAPS.items()):
        node = tree.nodes.new('ShaderNodeTexImage')
        node.location = (-890,400-i*400)
        node.image = bpy.data.images.load(str(HERE/path))
        node.image.filepath = '//'+path
        if key != 'BC':
            node.image.colorspace_settings.name = 'Non-Color'
        if key=='BC':
            link(node.outputs[0],bsdf.inputs['Base Color'])
        if key=='N':
            normal = tree.nodes.new('ShaderNodeNormalMap')
            normal.location = (-420,0)
            normal.inputs['Strength'].default_value = .78
            link(node.outputs[0],normal.inputs[1])
            link(normal.outputs[0],bsdf.inputs['Normal'])
        if key=='ORM':
            node.image.alpha_mode = 'CHANNEL_PACKED'
            split = tree.nodes.new('ShaderNodeSeparateColor')
            split.location = (-420,-400)
            link(node.outputs[0],split.inputs[0])
            link(split.outputs[1],bsdf.inputs['Roughness'])
            link(node.outputs[1],bsdf.inputs['Emission Strength'])
            bsdf.inputs['Emission Color'].default_value = (*banked.HEAT,1.)
    return material


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    banked.bake(HERE)
    mat = preview()
    (HERE/'Export').mkdir(exist_ok=True)
    files, triangles = [], []
    for level in range(3):
        ob = Bank(level).finish(mat)
        triangles.append(len(ob.data.polygons))
        print('EMBERS',level,triangles[-1])
        bpy.ops.object.select_all(action='DESELECT')
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        files.append(f'Export/{ob.name}.fbx')
        path = HERE/files[-1]
        bpy.ops.export_scene.fbx(filepath=str(path),use_selection=True,apply_unit_scale=True,
            apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',use_triangles=True,
            mesh_smooth_type='EDGE',use_tspace=True,bake_anim=False,path_mode='STRIP',object_types={'MESH'})
        data = path.read_bytes()
        rules = Rules()
        rules.harvest(data)
        clean = binary_fix(data,rules)
        assert len(clean)==len(data) and not rules.findings(clean)
        path.write_bytes(clean)
        ob.location.x = 1.4*level
    assert 3000 >= triangles[0] > triangles[1] > triangles[2]
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Embers.blend'),relative_remap=False,compress=True)
    record = dict(content_path='/Game/Dink/Kits/Embers/'+NAME,
                  dimensions_m=[round(v,5) for v in bpy.data.objects[NAME+'_LOD0'].dimensions],
                  fbx=files[0],lod_fbx=files,triangles=triangles[0],triangles_per_lod=triangles,
                  materials=[MATERIAL],families=['fireplace_brick'],origin='S001_P19',
                  collision_mode='visual',collision_hulls=0,import_normals=True,
                  lod_screen_sizes=[1.,.16,.065],nanite=False)
    record['class'] = 'kit_piece'
    spec = dict(source='Embers.blend',assets={NAME:record},materials={
        MATERIAL:dict(textures=banked.MAPS,normal_strength=.78,specular=.26,
                      emission_from_orm_alpha=banked.HEAT)})
    (HERE/'art_manifest.json').write_text(json.dumps(spec,indent=2)+'\n')


if __name__=='__main__':
    build()
