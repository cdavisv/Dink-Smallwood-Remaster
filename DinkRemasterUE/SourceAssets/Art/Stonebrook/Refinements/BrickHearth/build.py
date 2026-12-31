"""Stepped brick fireplace, sequence 64 frame 5. Centimetres, front towards -Y."""
import json
import os
from math import sin, cos, tau
from pathlib import Path
from random import Random
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ART = HERE.parents[2]
sys.path.insert(0,str(HERE.parents[4]/'Scripts'))
from scrub_private_paths import Rules, binary_fix

NAME = 'SM_Hearth_Common_01'
CLAY, LIME, CHAR, IRON = range(4)
SHARED = '/Game/Dink/Refinements/FireplaceFiredClayV4/Textures'
SIZES = [1.,.5288,.2644]
LEFT, RIGHT, FRONT, BACK, TOP = -199.652893,200.121384,-77.230057,80.241737,414.856445


def library(folder,name,package,strength):
    return dict(library_textures=package,wear_uv1=True,normal_strength=strength,
                specular=.28,textures={k:folder+'/'+name+'_'+suffix+'.png' for k,suffix in
                [('BC','BC'),('N','N_GL' if package==SHARED else 'N'),('ORM','ORM')]})


MATS = {
    'MI_Hearth_Russet':library('../../../SharedMaterials/FiredClay2mV1/Textures',
                                'T_Shared_FiredClay2m',SHARED,.83),
    'MI_Hearth_Lime':library('../../../SharedMaterials/MineralMasonry2mV1/Textures',
                              'T_Shared_LimeMortar2m',SHARED,.76),
    'MI_Hearth_Coal':library('../Embers/Textures','T_Embers_BankedFire','/Game/Dink/Textures/Embers',.7),
    'MI_S440_WornIron':dict(reuse_existing=True,package='/Game/Dink/Materials/Stonebrook440/MI_S440_WornIron')
}


class Hearth:
    def __init__(self,level):
        self.level = level
        self.rng = Random(6405)
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.wear = self.bm.loops.layers.uv.new('Wear')

    def points(self,xyz):
        return [self.bm.verts.new(Vector(p)*.01) for p in xyz]

    def panel(self,p,mat,value,uv=None,smooth=False):
        face = self.bm.faces.new(p)
        face.material_index = mat
        face.smooth = smooth
        face.normal_update()
        axis = max(range(3),key=lambda i:abs(face.normal[i]))
        a,b = [(1,2),(0,2),(0,1)][axis]
        for j,corner in enumerate(face.loops):
            xyz = corner.vert.co
            coord = uv[j] if uv else (xyz[a]*.5,xyz[b]*.5)
            corner[self.uv].uv = coord
            weight = value(*[x*100 for x in xyz]) if callable(value) else value
            corner[self.wear].uv = (weight,.5)

    def block(self,x0,x1,y0,y1,z0,z1,mat=CLAY,tone=1.,lip=0.,turn=0,splay=None):
        # Local X follows a course, including on the two returns. The front
        # surface is inset at the edges to pick up light on the fired arris.
        def ring(y,edge):
            pts = []
            for x,z in [(x0+edge,z0+edge),(x1-edge,z0+edge),
                        (x1-edge,z1-edge),(x0+edge,z1-edge)]:
                if splay:
                    x,z = splay(x,z)
                pts.append((turn*y,x,z) if turn else (x,y,z))
            return self.points(pts)
        lip = min(lip,(z1-z0)*.25,(x1-x0)*.25)
        a = ring(y0,lip)
        self.panel(a,mat,tone)
        for depth in ([y0+lip,y1] if lip else [y1]):
            b = ring(depth,0.)
            for i in range(4):
                self.panel([a[i-1],a[i],b[i],b[i-1]],mat,tone)
            a = b
        self.panel(a,mat,tone)

    def course(self,x0,x1,y,z,h,row,turn=0,weight=1.,length=25.,depth=8.):
        # Keep half-bricks on alternate courses and avoid slivers at corners.
        start = x0
        while start < x1-.05:
            size = length*(.5 if start==x0 and row%2 else 1.)
            stop = min(x1,start+size+self.rng.uniform(-1.,1.))
            if x1-stop<7.:
                stop=x1
            tint = self.rng.uniform(.56,1.32)
            def colour(x,y,z):
                return tint*(weight(x,y,z) if callable(weight) else weight)
            face = y+self.rng.uniform(-.34,.3)
            lip = self.rng.uniform(.33,.65)
            gap = self.rng.uniform(.36,.55)
            if self.level==2:
                lip=0
            elif self.level==1 and (turn or z>189):
                lip=0
            self.block(start+gap,stop-gap,face,y+depth,z+.43,z+h-.43,CLAY,colour,lip,turn)
            start=stop

    @staticmethod
    def soot(x,y,z):
        inside = max(0,min(1,(y+34)/48))
        smoke = max(0,1-abs(x)/98) * min(1,(z+40)/100)
        return max(.068,.86-.43*inside-.62*smoke)

    def patina(self,x,y,z):
        # Smoke curls around the key, with a separate band of ash at floor level.
        plume = max(0,1-abs(x+7)/106)*max(0,1-abs(z-130)/95)
        foot = max(0,1-z/48)
        return 1.09-.69*plume-.38*foot

    def masonry(self):
        # Each jamb has its own mortar core. The rear runs between them.
        for side in (-1,1):
            lo,hi = sorted((side*85,side*170))
            self.block(lo,hi,-36.7,BACK,0,124,LIME,.54)
            for i in range(12):
                z = 10+i*9.5
                self.course(lo-1.6,hi+1.6,-38,z,9.5,i,weight=self.patina)
                self.course(-36.9,79.8,-171.4,z,9.5,i+1,turn=-side,weight=.8)
                self.course(-36.9,51,83.6,z,9.5,i,turn=-side,weight=self.soot)
        self.block(-85,85,52,BACK,0,131,LIME,.12)
        for i in range(12):
            self.course(-85,85,50.6,10+i*9.5,9.5,i+1,weight=self.soot)
        # Shallow jack arch and a tapered centre key. Maintain room for the
        # ceiling beams even in the larger interior on screen 163.
        def arch(x,z):
            t = (z-124)/25
            return x*(1+.22*t),z+5.2*(1-t)*(1-(x/85)**2)
        self.block(-170,170,-36.6,BACK,130,150,LIME,.42)
        # The underside follows the spring of the arch all the way to the
        # back. Divide the mortar bed too, so no straight chord shows below it.
        for j in range(-8,9):
            self.block(j*10-5,j*10+5,-36.4,54,124.08,145,LIME,.093,splay=arch)
        for sign in (-1,1):
            a,b = sorted((85*sign,170*sign))
            self.block(a,b,-36.6,79.9,124,131,LIME,.52)
            for j in range(3):
                def shoulder(x,z):
                    shift = max(0,1-(abs(x)-85)/85)
                    return x+sign*shift*(z-124)*.748,z
                for k in (0,1,2):
                    p,q = sorted((sign*(85+28.33*k),sign*(85+28.33*(k+1))))
                    self.block(p+.47,q-.47,-38,-29,124.4+8.33*j,131.93+8.33*j,
                               CLAY,self.rng.uniform(.66,1.17),.46 if self.level<2 else 0,splay=shoulder)
                self.course(-36.9,79.9,-171.4,124+8.33*j,8.33,j,turn=-sign)
        for j in range(-8,9):
            tint = self.rng.uniform(.75,1.26) if j else 1.63
            self.block(j*10-4.58,j*10+4.58,-39.5 if j else -41.1,-29,
                       124.45 if j else 122.8,148.78,CLAY,
                       lambda x,y,z: tint*self.patina(x,y,z),.58,splay=arch)
        # Three projecting courses and a recessed, stepped chimney breast.
        for width,y,z,h,run in [(176,-42,149,5,24),(180,-48,154,6,28),
                                (174,-44,160,6,24),(161,-34,166,38,25),
                                (149,-30,204,10,25),(132,-24,214,10,26)]:
            self.block(-width,width,y+1.25,BACK,z-.2,z+h,LIME,.53)
            n = max(1,round(h/9.5))
            for j in range(n):
                self.course(-width,width,y,z+h*j/n,h/n,j,weight=self.patina,length=run)
                for s in (-1,1):
                    self.course(y+1.4,79.8,-width-1.3,z+h*j/n,h/n,j,turn=s,weight=.91)
        self.block(-96,96,-14.6,BACK,224,304,LIME,.5)
        for j in range(8):
            self.course(-96,96,-16,224+j*10,10,j,weight=.83)
        # Hidden stack still defines the same projection bounds.
        self.block(-96,96,-16,BACK,304,TOP,CLAY,.68)

    def hearth(self):
        # Projecting hearth tiles, including their exposed top surfaces.
        self.block(LEFT,RIGHT,FRONT,BACK,0,7.8,LIME,.58)
        for row in range(3):
            span = 9 if row%2 else 8
            x = LEFT+.45
            for j in range(span):
                end = RIGHT-.5 if j==span-1 else x+(RIGHT-LEFT)/span
                self.block(x,end-.75,FRONT+.6+row*41,FRONT+40.7+row*41,6.7,10,
                           CLAY,self.rng.uniform(.52,1.),.55)
                x=end
        rng = Random(638)
        # Mound of cold ash at the foot of the dogs.
        n = [21,15,10][self.level]
        def ash(v):
            return .5+.53*v.co.x,.908+.23*v.co.y
        prev = None
        for r,z in [(1.,8.8),(1.,11.3),(.68,13.8),(.43,14.5)]:
            row = self.points((63*r*cos(tau*j/n),34*r*sin(tau*j/n)+3,z+rng.uniform(-.7,.7))
                              for j in range(n))
            if prev:
                for j in range(n):
                    p = [prev[j-1],prev[j],row[j],row[j-1]]
                    self.panel(p,CHAR,.62,list(map(ash,p)),True)
            else:
                self.panel(row,CHAR,.8,list(map(ash,row)))
            prev=row
        self.panel(row,CHAR,.6,list(map(ash,row)))
        for side in (-1,1):
            x = side*36
            self.block(x-2,x+2,-21,33,20,24.8,IRON)
            self.block(x-2.2,x+2.2,-22,-18,9,43,IRON,lip=.44)
            self.block(x-2,x+2,28,32,9,29,IRON,lip=.4)
            self.block(x-3,x+3,-23,-17,40.3,44.5,IRON,lip=.68)
            self.block(x-4,x+4,-25,-15,9,12,IRON,lip=.6)
        for i,(x0,x1,y,z,dy,rad) in enumerate([(-60,53,-8,29,3,7.7),(-51,59,12,30,-4,8.8),
                                               (-42,49,2,39.4,12,8.1)]):
            n = [14,10,8][self.level]
            steps = [6,4,2][self.level]
            def uv(t,j):
                return .09+i*.121+.52*t,.526+.27*j/n
            for k in range(steps+1):
                t = k/steps
                row=[]
                for j in range(n):
                    a=tau*j/n
                    r=rad*(1+.085*sin(a*4+i)+.049*sin(t*15+a))
                    row.extend(self.points([(x0+(x1-x0)*t+.85*cos(3*a+i),
                                          y+dy*(t-.5)+r*cos(a),z+2*t+r*sin(a))]))
                if k:
                    for j in range(n):
                        h=(j+1)%n
                        self.panel([prev[j],row[j],row[h],prev[h]],CHAR,.54,
                                   [uv((k-1)/steps,j),uv(t,j),uv(t,j+1),uv((k-1)/steps,j+1)],True)
                if k in (0,steps):
                    self.panel(row,CHAR,.84,[(.81+.06*cos(tau*j/n),.68+.05*sin(tau*j/n)) for j in range(n)])
                prev=row

    def finish(self,materials):
        self.masonry()
        self.hearth()
        bm = self.bm
        bmesh.ops.triangulate(bm,faces=list(bm.faces))
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
        assert min(f.calc_area() for f in bm.faces)>1e-9
        mesh = bpy.data.meshes.new(NAME+f'_LOD{self.level}')
        bm.to_mesh(mesh)
        bm.free()
        for mat in materials:
            mesh.materials.append(mat)
        mesh.update()
        ob = bpy.data.objects.new(mesh.name,mesh)
        bpy.context.collection.objects.link(ob)
        return ob


def preview(name,data):
    if data.get('reuse_existing'):
        smith = ART/'Stonebrook440'
        data = json.loads((smith/'art_manifest.json').read_text())['materials'][name]
        paths = {k:smith/p for k,p in data['textures'].items()}
    else:
        paths = {k:HERE/p for k,p in data['textures'].items()}
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes.get('Principled BSDF')
    link = tree.links.new
    tex = tree.nodes.new('ShaderNodeUVMap')
    tex.uv_map='UVMap'
    tex.location=(-1460,160)
    size = tree.nodes.new('ShaderNodeVectorMath')
    size.operation='SCALE'
    size.location=(-1190,180)
    size.inputs['Scale'].default_value = data.get('uv_scale',1.)
    link(tex.outputs[0],size.inputs[0])
    for i,(channel,path) in enumerate(paths.items()):
        node=tree.nodes.new('ShaderNodeTexImage')
        node.location=(-930,340-i*395)
        node.image=bpy.data.images.load(str(path))
        node.image.filepath='//'+os.path.relpath(path.resolve(),HERE)
        link(size.outputs[0],node.inputs[0])
        src=node.outputs['Color']
        if channel=='BC':
            mix=tree.nodes.new('ShaderNodeMixRGB')
            mix.location=(-380,360)
            mix.blend_type='MULTIPLY'
            mix.inputs[0].default_value=1.
            link(src,mix.inputs[1])
            if data.get('wear_uv1'):
                wear=tree.nodes.new('ShaderNodeUVMap')
                wear.uv_map='Wear'
                wear.location=(-920,690)
                split=tree.nodes.new('ShaderNodeSeparateXYZ')
                split.location=(-620,650)
                link(wear.outputs[0],split.inputs[0])
                link(split.outputs[0],mix.inputs[2])
            else:
                mix.inputs[2].default_value=(*data['base_tint'],1.)
            link(mix.outputs[0],bsdf.inputs['Base Color'])
        else:
            node.image.colorspace_settings.name='Non-Color'
            if channel=='N':
                conv=tree.nodes.new('ShaderNodeNormalMap')
                conv.inputs['Strength'].default_value=data['normal_strength']
                conv.location=(-420,-40)
                link(src,conv.inputs['Color'])
                link(conv.outputs[0],bsdf.inputs['Normal'])
            if channel=='ORM':
                node.image.alpha_mode='CHANNEL_PACKED'
                split=tree.nodes.new('ShaderNodeSeparateColor')
                split.location=(-420,-410)
                link(src,split.inputs[0])
                link(split.outputs[1],bsdf.inputs['Roughness'])
                link(split.outputs[2],bsdf.inputs['Metallic'])
    return mat


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version=0
    mats=[preview(k,data) for k,data in MATS.items()]
    (HERE/'Export').mkdir(exist_ok=True)
    files, triangles = [], []
    for level in range(3):
        ob = Hearth(level).finish(mats)
        triangles.append(len(ob.data.polygons))
        print('BRICKS',level,triangles[-1])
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
        ob.location.x = 4.5*level
    assert 20000 >= triangles[0] > triangles[1] > triangles[2]
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'BrickHearth.blend'),relative_remap=False,compress=True)
    record = dict(content_path='/Game/Dink/Kits/BrickHearth/'+NAME,
                  dimensions_m=[(RIGHT-LEFT)/100,(BACK-FRONT)/100,TOP/100],
                  fbx=files[0],lod_fbx=files,triangles=triangles[0],triangles_per_lod=triangles,
                  materials=list(MATS),families=['fireplace_brick'],reference_frames=[5],
                  collision_mode='visual',collision_hulls=0,import_normals=True,
                  lod_screen_sizes=SIZES,nanite=False)
    record['class']='prop_large'
    spec=dict(source='BrickHearth.blend',assets={NAME:record},materials=MATS)
    (HERE/'art_manifest.json').write_text(json.dumps(spec,indent=2)+'\n')


if __name__=='__main__':
    build()
