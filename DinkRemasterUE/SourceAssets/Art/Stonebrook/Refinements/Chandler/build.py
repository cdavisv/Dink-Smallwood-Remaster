"""Blender build of the cottage pricket candlestick in millimetres."""
import json
import os
from math import sin, cos, tau
from pathlib import Path
import sys

import bpy
import bmesh

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[4]/'Scripts'))
import tallow
from scrub_private_paths import Rules, binary_fix

NAME = 'SM_Candle_Iron_PR'
IRON = 'MI_S440_WornIron'
WAX = 'MI_Chandler_Tallow'
HEIGHT = 450.254
FOLDER = '/Game/Dink/Kits/Chandler'


class Candlestick:
    def __init__(self, level):
        self.level = level
        self.mesh = bmesh.new()
        self.uv = self.mesh.loops.layers.uv.new('UVMap')

    def point(self, x, y, z):
        return self.mesh.verts.new((x*.001, y*.001, z*.001))

    def panel(self, points, coords, slot=1, smooth=True):
        f = self.mesh.faces.new(points)
        f.smooth = smooth
        f.material_index = slot
        for corner, uv in zip(f.loops, coords):
            corner[self.uv].uv = uv

    def turn(self, profile, sides, slot=1, shape=None):
        last = None
        for radius, height, v in profile:
            ring = []
            for j in range(sides if radius else 1):
                angle = tau*j/sides
                xyz = (radius*cos(angle),radius*sin(angle),height)
                ring.append(self.point(*(shape(*xyz,angle) if shape else xyz)))
            if last:
                for j in range(sides):
                    k = (j+1)%sides
                    u, t = j/sides, (j+1)/sides
                    if len(last)==1:
                        self.panel([last[0],ring[k],ring[j]], [((u+t)/2,prev),(t,v),(u,v)],slot)
                    elif len(ring)==1:
                        self.panel([last[j],last[k],ring[0]], [(u,prev),(t,prev),((u+t)/2,v)],slot)
                    else:
                        self.panel([last[j],last[k],ring[k],ring[j]], [(u,prev),(t,prev),(t,v),(u,v)],slot)
            last,prev = ring,v

    def forge(self):
        # One continuous profile. The rolled edges catch the light, even at room scale.
        def hammer(x,y,z,a):
            beat = .006*sin(5*a+z*.03) + .004*cos(9*a-z*.02)
            return x*(1+beat),y*(1+beat),z
        # Radius, height, last detail level keeping this ring.
        profile = [(0,3,2),(92,0,2),(100,2,2),(100,6,1),
                   (98,9,2),(88,9,1),
                   (78,14,2),(41,21,2),(32,25,1),
                   (33,30,1),(33,34,1),(30,37,2),
                   (13,51,2),(10,87,2),(12,93,1),
                   (18,97,1),(20,104,1),(24,111,2),(25,117,1),
                   (17,127,2),(13,132,1),(10,136,2),
                   (10,171,2),(16,192,2),(21,197,1),
                   (27,205,2),(59,218,2),
                   (65,231,2),(69,235,1),(67,238,2),(63,238,1),
                   (60,229,2),(55,224,1),(42,220,2),(0,220,2)]
        self.turn([(r,z,(z+r*.33)/300) for r,z,l in profile if l>=self.level],
                  [12,10,8][self.level],0,hammer)
        # Match the two existing prickets' slightly off-centre foot in UE (Y reversed).
        for axis,lo,hi in [(0,-100.77819,100.00376),(1,-99.65219,98.23991)]:
            foot = [p.co for p in self.mesh.verts if p.co.z<.022]
            a,b = min(p[axis] for p in foot),max(p[axis] for p in foot)
            for p in foot:
                p[axis] = .001*(lo+(hi-lo)*(p[axis]-a)/(b-a))

    @staticmethod
    def lean(z):
        return .021*(z-220)

    def pour(self):
        def puddle(x,y,z,a):
            edge = 1 + .098*sin(3*a) + .067*cos(5*a+.4) + .05*sin(7*a)
            return x*edge,y*edge,z
        def taper(x,y,z,a):
            warp = 1 + .021*sin(3*a+.011*z) + .008*sin(6*a+z*.035)
            fold = min(1,max(0,(z-419)/11)) * (4*sin(a+.3) + 2*sin(3*a) + 1.3*cos(5*a))
            return self.lean(z)+x*warp,y*warp,z+fold
        self.turn([(0,219,.035),(41,219,.06),(46,221,.1),(45,224,.155),
                   (24,228,.2),(0,228,.22)], [12,9,7][self.level],shape=puddle)
        profile = [(0,222,.02,2),(23,222,.036,2),(23.6,234,.062,1),
                   (22.4,394,.5,2),
                   (22.8,416,.56,1),(23.5,425,.59,2),(22.5,431,.607,1),
                   (20,433,.625,2),(17,432,.647,0),(14,427,.68,1),
                   (11,421,.716,2),(9,420,.76,1),(0,420,.816,2)]
        self.turn([(r,z,v) for r,z,v,l in profile if l>=self.level],
                  [14,10,8][self.level],shape=taper)
        def yarn(x,y,z,a):
            bend = max(0,z-438)/12
            return x+4.2+4*bend,y+.9*bend,z
        self.turn([(0,416,.875),(1.9,419,.889),(1.65,438,.928),
                   (1.7,445,.954),(1.36,449,.97),(0,HEIGHT,.98)], [5,4,4][self.level],shape=yarn)

    def run(self, angle, length, width):
        # Keep the entire inner half buried. A thread gathers into a rounded drop.
        top = 428 + 4*sin(angle+.3) + 2*sin(3*angle) + 1.3*cos(5*angle)
        low = top-length
        def path(x,y,z,a):
            t = (z-low)/length
            theta = angle + .046*sin(7*t+angle) + .08*(1-t)
            radial = 22.65 + .77*x - 2.5*t**22
            return (self.lean(z)+radial*cos(theta)-y*sin(theta),
                    radial*sin(theta)+y*cos(theta),z)
        rings = [(0,low,2),(.82,low+width*.4,1),(1,low+width,2),
                 (.65,low+.39*length,1),
                 (1.22,top-6,2),(1.08,top-2.3,0),(0,top,2)]
        self.turn([(width*r,z,.12+.39*(z-220)/210) for r,z,l in rings if l>=self.level],
                  [5,4,4][self.level],shape=path)

    def finish(self, materials):
        self.forge()
        self.pour()
        for a,h,w in [(0,74,4.6),(1.12,34,4.9),(2.7,118,5.4),
                      (3.62,44,4.5),(4.45,89,4.1)][:5-2*self.level]:
            self.run(a,h,w)
        bm = self.mesh
        bmesh.ops.triangulate(bm,faces=list(bm.faces))
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
        assert min(f.calc_area() for f in bm.faces) > 1e-9
        mesh = bpy.data.meshes.new(NAME+f'_LOD{self.level}')
        bm.to_mesh(mesh)
        bm.free()
        for mat in materials:
            mesh.materials.append(mat)
        mesh.update()
        ob = bpy.data.objects.new(mesh.name,mesh)
        bpy.context.collection.objects.link(ob)
        return ob


def preview(name, folder, files, tint=None, scale=1., strength=.46):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes.get('Principled BSDF')
    def link(output, target):
        tree.links.new(output,target)
    uv = tree.nodes.new('ShaderNodeTexCoord')
    uv.location = (-1380,90)
    mapping = tree.nodes.new('ShaderNodeVectorMath')
    mapping.operation = 'SCALE'
    mapping.location = (-1100,90)
    mapping.inputs['Scale'].default_value = scale
    link(uv.outputs['UV'],mapping.inputs[0])
    for i,(channel, path) in enumerate(files.items()):
        node = tree.nodes.new('ShaderNodeTexImage')
        node.location = (-840,350-i*400)
        link(mapping.outputs[0],node.inputs[0])
        node.image = bpy.data.images.load(str(folder/path))
        node.image.filepath = '//' + Path(os.path.relpath((folder/path).resolve(),HERE)).as_posix()
        source = node.outputs['Color']
        if channel == 'BC':
            if tint:
                mix = tree.nodes.new('ShaderNodeMixRGB')
                mix.location = (-470,350)
                mix.blend_type = 'MULTIPLY'
                mix.inputs[0].default_value = 1.
                mix.inputs[2].default_value = (*tint,1.)
                link(source,mix.inputs[1])
                source = mix.outputs[0]
            link(source,bsdf.inputs['Base Color'])
        else:
            node.image.colorspace_settings.name = 'Non-Color'
            if channel == 'N':
                convert = tree.nodes.new('ShaderNodeNormalMap')
                convert.inputs['Strength'].default_value = strength
                convert.location = (-430,-70)
                link(source,convert.inputs['Color'])
                link(convert.outputs['Normal'],bsdf.inputs['Normal'])
            if channel == 'ORM':
                split = tree.nodes.new('ShaderNodeSeparateColor')
                split.location = (-420,-450)
                link(source,split.inputs[0])
                link(split.outputs[1],bsdf.inputs['Roughness'])
                link(split.outputs[2],bsdf.inputs["Metallic"])
    return mat


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    smith = HERE.parents[2]/'Stonebrook440'
    iron = json.loads((smith/'art_manifest.json').read_text())['materials'][IRON]
    tallow.bake(HERE)
    mats = [preview(IRON,smith,iron['textures'],iron['base_tint'],
                    iron['uv_scale'],iron['normal_strength']),
            preview(WAX,HERE,tallow.MAPS)]
    (HERE/'Export').mkdir(exist_ok=True)
    files, triangles = [], []
    for level in range(3):
        ob = Candlestick(level).finish(mats)
        triangles.append(len(ob.data.polygons))
        print('TALLOW',level,triangles[-1])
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
        ob.location.x = .60*level
    assert 5000 >= triangles[0] > triangles[1] > triangles[2]
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Chandler.blend'),relative_remap=False,compress=True)
    record = dict(content_path=FOLDER+'/'+NAME, dimensions_m=[.200782,.197892,HEIGHT*.001],
                  fbx=files[0],lod_fbx=files,triangles=triangles[0],triangles_per_lod=triangles,
                  materials=[IRON,WAX],families=["opening cottage candles","candle"],
                  collision_mode='visual',collision_hulls=0,pivot='base_center',import_normals=True,
                  lod_screen_sizes=[1.,.0435,.0218], nanite=False)
    record['class'] = 'prop_small'
    spec = dict(source='Chandler.blend',assets={NAME:record},materials={
        IRON:dict(reuse_existing=True,package='/Game/Dink/Materials/Stonebrook440/'+IRON),
        WAX:dict(textures=tallow.MAPS,normal_strength=.46,specular=.29)})
    (HERE/'art_manifest.json').write_text(json.dumps(spec,indent=2)+'\n')


if __name__=='__main__':
    build()
