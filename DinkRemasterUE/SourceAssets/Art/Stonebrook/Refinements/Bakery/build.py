"""Blender build for the pie on the cottage table and castle counters. Millimetres."""
import json
import os
from math import sin, cos, pi, tau, sqrt
from pathlib import Path
import sys

import bpy
import bmesh

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parents[4]/'Scripts'))
import pastry
from scrub_private_paths import Rules, binary_fix

NAME = 'SM_Pie_Rustic_PR'
DISH = 'MI_Kiln_Cobalt'
FOOD = 'MI_Bakery_Pastry'
R = 251.125
HEIGHT = 123.5792
FOLDER = '/Game/Dink/Kits/Bakery'


class Pie:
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

    def turn(self, profile, sides, slot=1, shape=None, centre=(0,0)):
        last = None
        for radius, height, v in profile:
            ring = []
            for j in range(sides if radius else 1):
                angle = tau*j/sides
                r, z = shape(radius,height,angle) if shape and radius else (radius,height)
                ring.append(self.point(centre[0]+r*cos(angle),centre[1]+r*sin(angle),z))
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

    def plate(self):
        # Reuse the foot, cream slip, cobalt bead and bowl rows of the pottery kit.
        profile = [(0,6,.012),(140,5,.024),(145,0,.042),(157,0,.053),
                   (162,6,.066),(207,10,.235),(242,26,.405),
                   (R,32,.442),(R-1,38,.46),(244,40,.467),(235,38,.48),
                   (205,18,.572),(151,15,.696),(0,15,.742)]
        pick = [(0,1,2,3,4,5,6,7,8,9,10,11,13), (0,2,3,5,7,8,9,11,13), (0,3,5,7,9,11,13)][self.level]
        self.turn([profile[i] for i in pick],(36,24,20)[self.level],slot=0)

    def shell(self):
        def pleat(r,z,a):
            f = max(0,min(1,(z-48)/41))
            wave = 16*a + .63*sin(5*a) + .32*cos(9*a)
            return (r + f*(3.3*cos(wave)+1.6*cos(7*a)) + .86*sin(3*a),
                    z + f*(4*sin(wave)+2.3*sin(5*a)-1.3*cos(11*a)))

        rings = [(0,16,.488),(176,16,.497),(188,23,.51),(208,64,.582),
                 (222,80,.607),(224,89,.622),(216,99,.645),
                 (207,101,.662),(198,95,.68),(190,82,.706),(0,64,.728)]
        pick = [(0,1,3,4,5,6,7,8,9,10), (0,1,3,4,6,7,8,9,10), (0,1,4,6,8,9,10)][self.level]
        self.turn([rings[i] for i in pick],(64,48,32)[self.level], shape=pleat)

    @staticmethod
    def dome(x,y):
        return 104 - 19*(x*x+y*y)/40000

    def preserve(self):
        def bubbles(r,z,a):
            return r,z+2.6*sin(5*a+r*.075)+1.8*cos(10*a-r*.12)
        profile = [(0,66,.77),(194,72,.79)]
        for r in ((193,160,112,56),(193,141,74),(193,105))[self.level]:
            profile.append((r,self.dome(r,0),.976-r*.00083))
        profile.append((0,self.dome(0,0),.978))
        self.turn(profile,(32,20,12)[self.level],shape=bubbles)
        if self.level:
            return
        for x,y,rad in ((26,26,12),(-26,78,10),(80,75,12),(-75,-79,11),
                        (-28,-27,13),(132,-23,11),(-129,21,12),(27,-78,11),
                        (79,-131,10),(-25,-130,10),(-76,128,12),(-79,21,12),
                        (-133,-79,14),(-75,-131,15),(128,71,13),
                        (23,140,16),(134,24,15),(-22,129,14)):
            z = self.dome(x,y)
            self.turn([(0,z-6,.81),(rad,z,.84),(rad*.68,z+5,.915),(0,z+7.5,.932)],
                      6,centre=(x,y))

    def ribbon(self, direction, band):
        # Each crossing has one raised strip and one low one. Flatten the
        # ends into the pinched rim, leaving the glaze visible in the gaps.
        pitch = 52
        y = pitch*band
        reach = sqrt(207**2-y*y)
        count = 2*round(reach/(27,38,54)[self.level])
        section = [(-1,-3),(-1,1),(-.77,4.4),(0,6),(.77,4.4),(1,1),(1,-3)]
        if self.level == 1:
            section = [section[i] for i in (0,1,3,5,6)]
        if self.level == 2:
            section = [(-1,-3),(-.87,4),(.87,4),(1,-3)]
        n = len(section)
        ends = []
        for i in range(count+1):
            t = 2*i/count-1
            x = t*reach
            phase = band*14+direction*5+x*.086
            mid = y+1.9*sin(phase*.36)+1.06*cos(phase)
            width = 13.0 + 1.3*cos(phase*.7) + .8*sin(phase*1.1)
            row, coords = [], []
            for j,(lateral,dz) in enumerate(section):
                v = mid + width*lateral
                u = x - t*lateral*width*y/reach
                z = self.dome(u,v) + 5.2 + 5.3*cos(pi*(x/pitch+band+direction))
                z += dz + 1.2*sin(phase+.4*j)
                # Hold the last span above the filling. The final row
                # closes inside the pinched rim, below the lowest pleat.
                if i in (0,count):
                    u = t*sqrt(207**2-v*v)
                    z = 86 + .31*dz
                elif i in (1,count-1):
                    u = (-1 if t<0 else 1)*sqrt(182**2-v*v)
                    z = 95 + .75*dz + .8*sin(phase)

                row.append(self.point(-v,u,z) if direction else self.point(u,v,z))
                coords.append((.07+.86*i/count,.036+.076*(band+2)+.053*j/(n-1)))
            if i:
                for j in range(n):
                    k = (j+1)%n
                    self.panel([last[j],last[k],row[k],row[j]],
                               [prev[j],prev[k],coords[k],coords[j]])
            if i in (0,count):
                ends.append(row)
            last,prev = row,coords
        for row in ends:
            self.panel(row,[(.5+.03*u,.6+.004*z) for u,z in section],smooth=False)

    def finish(self, materials):
        self.plate()
        self.shell()
        self.preserve()
        for direction in (0,1):
            for band in range(-2,3):
                self.ribbon(direction,band)
        bm = self.mesh
        # Match the original plate's base and the visible top of its pastry.
        top = max(v.co.z for v in bm.verts)
        for v in bm.verts:
            if v.co.z>.05:
                v.co.z = .05+(v.co.z-.05)*(.001*HEIGHT-.05)/(top-.05)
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


def preview(name, folder, files, tint=None):
    mat = bpy.data.materials.new(name)
    mat.use_nodes = True
    tree = mat.node_tree
    bsdf = tree.nodes.get('Principled BSDF')
    def link(output, target):
        tree.links.new(output,target)
    for i,(channel, path) in enumerate(files.items()):
        node = tree.nodes.new('ShaderNodeTexImage')
        node.location = (-840,350-i*400)
        node.image = bpy.data.images.load(str(folder/path))
        node.image.filepath = '//' + Path(os.path.relpath(folder/path,HERE)).as_posix()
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
                convert.location = (-430,-70)
                link(source,convert.inputs['Color'])
                link(convert.outputs['Normal'],bsdf.inputs['Normal'])
            if channel == 'ORM':
                split = tree.nodes.new('ShaderNodeSeparateColor')
                split.location = (-420,-450)
                link(source,split.inputs[0])
                link(split.outputs[1],bsdf.inputs['Roughness'])
    return mat


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    pottery = HERE.parents[2]/'Pottery'
    cobalt = json.loads((pottery/'art_manifest.json').read_text())['materials'][DISH]
    pastry.bake(HERE)
    mats = [preview(DISH,pottery,cobalt['textures'],cobalt['base_tint']),
            preview(FOOD,HERE,pastry.MAPS)]
    (HERE/'Export').mkdir(exist_ok=True)
    files, triangles = [], []
    for level in range(3):
        ob = Pie(level).finish(mats)
        triangles.append(len(ob.data.polygons))
        print('PASTRY',level,triangles[-1])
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
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'Bakery.blend'),relative_remap=False,compress=True)
    record = dict(content_path=FOLDER+'/'+NAME, dimensions_m=[.50225,.50225,HEIGHT*.001],
                  fbx=files[0],lod_fbx=files,triangles=triangles[0],triangles_per_lod=triangles,
                  materials=[DISH,FOOD],families=['421 items/food/food-'],reference_frames=[11],
                  collision_mode='visual',collision_hulls=0,pivot='base_center',import_normals=True,
                  lod_screen_sizes=[1.,.0448,.0224], nanite=False)
    record['class'] = 'prop_small'
    spec = dict(source='Bakery.blend',assets={NAME:record},materials={
        DISH:dict(reuse_existing=True,package='/Game/Dink/Materials/Pottery/'+DISH),
        FOOD:dict(textures=pastry.MAPS,normal_strength=.95,specular=.36)})
    (HERE/'art_manifest.json').write_text(json.dumps(spec,indent=2)+'\n')


if __name__=='__main__':
    build()
