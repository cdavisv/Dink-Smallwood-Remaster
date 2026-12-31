"""Forge the three lantern hangers in cm. Origin is the existing chain plate."""
import json
import os
from math import sin, cos, pi, tau
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ART = HERE.parents[2]
sys.path.insert(0,str(HERE.parents[4]/'Scripts'))
from scrub_private_paths import Rules, binary_fix

SPANS = {'Short':18.5, 'Hall':74.5, 'Vault':218.5}
MATERIAL = 'MI_S440_WornIron'
MATS = {MATERIAL:dict(reuse_existing=True,package='/Game/Dink/Materials/Stonebrook440/'+MATERIAL)}


class Hanger:
    def __init__(self,level):
        self.bm = bmesh.new()
        self.uv = self.bm.loops.layers.uv.new('UVMap')
        self.level = level
        self.n = (16,12,8)[level]

    def panel(self,verts):
        f = self.bm.faces.new(verts)
        f.normal_update()
        axis = max(range(3),key=lambda i:abs(f.normal[i]))
        a,b = [(1,2),(0,2),(0,1)][axis]
        # Project the hammered surface before applying the shared material UV scale.
        for corner in f.loops:
            v = corner.vert.co
            corner[self.uv].uv = (v[a]/.24,v[b]/.24)

    def lathe(self,profile,n=None,x=0,y=0,lobes=0):
        n = n or self.n
        prev = None
        for z,r in profile:
            ring = []
            for j in range(n):
                a = tau*j/n
                radius = r*(1+lobes*cos(4*a))
                p = Vector((x+radius*cos(a), y+radius*sin(a), z))
                ring.append(self.bm.verts.new(p*.01))
            if prev:
                for j in range(n):
                    self.panel([prev[j-1], prev[j], ring[j], ring[j-1]])
            else:
                self.panel(ring[::-1])
            prev = ring
        self.panel(prev)

    def scroll(self,angle):
        # A forged strap runs from the lower ferrule up into a curled leaf.
        side = Vector((-sin(angle),cos(angle),0))
        outward = Vector((cos(angle),sin(angle),0))
        pts = [(1,1.4),(2.3,2.6),(3.52,4.4),(4.1,6.3),(4.08,7.4),
               (3.56,8.33),(2.72,8.51),(2.1,7.98),(2.25,7.28),(2.82,7.16)]
        if self.level:
            pts = [pts[i] for i in (0,2,4,6,7,9)]
        path = [outward*x+Vector((0,0,z)) for x,z in pts]
        prev = None
        for j,p in enumerate(path):
            tangent = (path[min(j+1,len(path)-1)]-path[max(0,j-1)]).normalized()
            normal = side.cross(tangent)
            row = [self.bm.verts.new((p+side*a+normal*b)*.01)
                   for a,b in [(-.39,-.21),(.39,-.21),(.39,.21),(-.39,.21)]]
            if prev:
                for k in range(4):
                    self.panel([prev[k-1],prev[k],row[k],row[k-1]])
            else:
                self.panel(row)
            prev = row
        self.panel(prev)

    def form(self,h):
        fine = self.level == 0
        far = self.level == 2
        # Lower boss swallows the hook and the existing thin square of metal.
        base = [(-1.56,1.2),(-1.23,2),(-.77,2.1),(-.46,3.24),(.15,3.24),
                (.46,2.7),(.9,2.05),(1.8,1.85),(2.24,1.36),(2.64,1.36),
                (2.84,1.08),(3.07,1.08)]
        cap = [(-5.4,1.38),(-5.1,1.76),(-4.66,1.76),(-4.45,1.45),(-3.65,1.66),
               (-2.8,2.52),(-2.2,3.94),(-1.76,4.13),(-1.42,4.13),(-1.25,6.4),
               (-1,6.75),(-.43,6.75),(-.15,6.4),(.45,6.4)]
        if not fine:
            base = [base[i] for i in ([0,2,4,8,11] if far else [0,1,3,4,6,7,8,11])]
            cap = [cap[i] for i in ([0,4,6,9,13] if far else [0,1,4,6,8,9,10,13])]
        self.lathe(base)
        self.lathe([(h+dz,r) for dz,r in cap],lobes=.047)
        self.lathe([(2.3,1.03),(h-5.2,1.03)],8 if not far else 6)
        for j in range(4):
            a = j*pi/2
            if fine:
                self.lathe([(h-1.94,.37),(h-1.64,.54),(h-1.14,.54)],6,
                           5.32*cos(a),5.32*sin(a))
            if not far:
                self.scroll(a)
        for z in ([h*.5] if h>40 and h<120 else [h*.25,h*.5,h*.75] if h>=120 else []):
            profile = [(-3,1.15),(-2.7,1.69),(-2.3,1.69),(-1.9,1.28),
                       (0,2.32),(1.9,1.28),(2.3,1.69),(2.7,1.69),(3,1.15)]
            if not fine:
                profile = [profile[i] for i in (0,4,8)]
            self.lathe([(z+dz,r) for dz,r in profile],8)

    def finish(self,name,material):
        bm = self.bm
        bmesh.ops.triangulate(bm,faces=list(bm.faces))
        bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces))
        assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
        assert min(f.calc_area() for f in bm.faces)>1e-9
        mesh = bpy.data.meshes.new(name+f'_LOD{self.level}')
        bm.to_mesh(mesh)
        bm.free()
        mesh.materials.append(material)
        mesh.update()
        ob = bpy.data.objects.new(mesh.name,mesh)
        bpy.context.collection.objects.link(ob)
        return ob


def preview(name):
    smith = ART/'Stonebrook440'
    data = json.loads((smith/'art_manifest.json').read_text())['materials'][name]
    paths = {k:smith/p for k,p in data['textures'].items()}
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
    material = preview(MATERIAL)
    (HERE/'Export').mkdir(exist_ok=True)
    assets = {}
    for column,(label,span) in enumerate(SPANS.items()):
        name = 'SM_Lantern_Stem_'+label
        files, triangles = [], []
        for level in range(3):
            part = Hanger(level)
            part.form(span)
            ob = part.finish(name,material)
            if level==0:
                dimensions = list(ob.dimensions)
            triangles.append(len(ob.data.polygons))
            print('IRON',label,level,triangles[-1])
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
            ob.location.x = .28*level + column
        assert triangles[0] > triangles[1] > triangles[2]
        assert triangles[0] <= (1500 if span<60 else 6000)
        assets[name] = dict(content_path='/Game/Dink/Kits/LanternIron/'+name,
            dimensions_m=dimensions,fbx=files[0],lod_fbx=files,triangles=triangles[0],
            triangles_per_lod=triangles,materials=list(MATS),families=['hanging lantern (integrator light sources)'],
            collision_mode='visual',collision_hulls=0,import_normals=True,
            lod_screen_sizes=[1.,.13,.044],nanite=False,mount_cm=span)
        assets[name]['class'] = 'prop_small' if span<60 else 'prop'
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'LanternIron.blend'),relative_remap=False,compress=True)
    spec = dict(source='LanternIron.blend',assets=assets,materials=MATS)
    (HERE/'art_manifest.json').write_text(json.dumps(spec,indent=2)+'\n')


if __name__=='__main__':
    build()
