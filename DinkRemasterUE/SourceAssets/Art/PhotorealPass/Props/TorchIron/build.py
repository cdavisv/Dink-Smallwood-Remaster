"""Fit a forged heat shield to the original baked torch. Shield dimensions in cm."""
from math import cos, sin, tau
from pathlib import Path
import json
import sys

import bmesh
import bpy
from mathutils import Vector

HERE = Path(__file__).resolve().parent
ART = HERE.parents[2]
SOURCE = HERE.parent/'_build/bake/SM_Prop_Torch_Wall_01.blend'
NAME = 'SM_Torch_Wall_Iron'
BAKED = 'MI_Prop_Torch_Wall_01'
IRON = 'MI_S440_WornIron'
sys.path.insert(0, str(ART/'Stonebrook/Refinements/LanternIron'))
from portable import clean


class Shield:
    def __init__(self, mesh, lod):
        self.lod = lod
        self.bm = bm = bmesh.new()
        bm.from_mesh(mesh)
        self.uv = bm.loops.layers.uv.active
        # The old sheet and its three nails are independent closed pieces.
        old = [v for v in bm.verts if v.co.z > .38 and v.co.y > -.09]
        assert len(old) == (110, 41, 20)[lod]
        bmesh.ops.delete(bm, geom=old, context='VERTS')
        self.new = []

    def vertex(self, x, depth, z):
        return self.bm.verts.new(Vector((x, -depth, z)) * .01)

    def face(self, verts):
        face = self.bm.faces.new(verts)
        face.material_index = 1
        face.normal_update()
        dominant = max(range(3), key=lambda i: abs(face.normal[i]))
        a, b = [(1, 2), (0, 2), (0, 1)][dominant]
        for loop in face.loops:
            co = loop.vert.co
            loop[self.uv].uv = (co[a]/.24, co[b]/.24)
        self.new.append(face)

    def loft(self, rings):
        self.face(rings[0][::-1])
        for a, b in zip(rings, rings[1:]):
            for i in range(len(a)):
                self.face([a[i-1], a[i], b[i], b[i-1]])
        self.face(rings[-1])

    def pin(self, x, z):
        # Spacers run into the masonry and stand proud of the face as domed studs.
        n = (10, 7, 5)[self.lod]
        profile = [(-.85,.65), (1.72,.65), (1.78,1.0), (2.09,.91), (2.36,.42)]
        if self.lod:
            profile = [(-.85,.68), (1.93,.92), (2.32,.45)]
        self.loft([[self.vertex(x+r*cos(tau*i/n), depth, z+r*sin(tau*i/n))
                    for i in range(n)] for depth,r in profile])

    def forge(self, mesh):
        # Swaged edges around a shallow central ridge. Turn the lip away from
        # the wall at the crown. Keep the bottom notch clear of the handle.
        outline = [(39.6,1.1), (42.2,4.7), (42.8,6.9), (44,7.3), (48,7.3),
                   (51.2,5.9), (60,5.5), (71,5.7), (79,6.6), (82,7.45),
                   (86,7.45), (87.6,6.8), (88.2,4.8), (91.2,3.4), (95.1,.64)]
        if self.lod == 1:
            outline = [outline[i] for i in (0,1,3,4,5,6,8,9,10,12,14)]
        elif self.lod == 2:
            outline = [outline[i] for i in (0,3,4,6,8,10,14)]
        rings = []
        for z,w in outline:
            lip = 2.4 * max(0, (z-80)/15.1)**2
            shoulder = min(.42, w*.26)
            profile = [(-w,1.22), (w,1.22), (w,1.65), (w-shoulder,1.99),
                       (w-2*shoulder,1.77), (0,1.93), (-w+2*shoulder,1.77),
                       (-w+shoulder,1.99), (-w,1.65)]
            if self.lod == 1:
                profile = [profile[i] for i in (0,1,2,3,5,7,8)]
            elif self.lod == 2:
                profile = [(-w,1.22), (w,1.22), (w,1.86), (-w,1.86)]
            rings.append([self.vertex(x, depth+lip, z) for x,depth in profile])
        self.loft(rings)
        for x,z in ((-4.55,45.7),(4.55,45.7),(-4.0,77.5),(4.0,77.5)):
            self.pin(x,z)
        bmesh.ops.recalc_face_normals(self.bm, faces=self.new)
        bmesh.ops.triangulate(self.bm, faces=self.new)
        assert all(e.is_manifold and e.is_contiguous for e in self.bm.edges if any(f.material_index for f in e.link_faces))
        self.bm.to_mesh(mesh)
        self.bm.free()
        mesh.update()


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    (HERE/'Export').mkdir(exist_ok=True)
    with bpy.data.libraries.load(str(SOURCE)) as (_, data):
        data.objects = [f'SM_Prop_Torch_Wall_01_LOD{i}' for i in range(3)]
    iron = bpy.data.materials.new(IRON)
    iron.diffuse_color = (.09, .075, .061, 1)
    files, counts = [], []
    for level, ob in enumerate(data.objects):
        bpy.context.collection.objects.link(ob)
        ob.name = ob.data.name = f'{NAME}_LOD{level}'
        ob.hide_set(False)
        ob.hide_viewport = ob.hide_render = False
        assert ob.data.materials[0].name == BAKED
        ob.data.materials.append(iron)
        Shield(ob.data, level).forge(ob.data)
        bpy.context.view_layer.update()
        if not level:
            dimensions = list(ob.dimensions)
        counts.append(len(ob.data.loop_triangles))
        bpy.ops.object.select_all(action='DESELECT')
        ob.select_set(True)
        bpy.context.view_layer.objects.active = ob
        files.append(f'Export/{ob.name}.fbx')
        path = HERE/files[-1]
        bpy.ops.export_scene.fbx(filepath=str(path),use_selection=True,apply_unit_scale=True,
            apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',use_triangles=True,
            mesh_smooth_type='EDGE',use_tspace=True,bake_anim=False,path_mode='STRIP',object_types={'MESH'})
        clean(path)
        ob.location.x = .26*level
    assert 6000 >= counts[0] > counts[1] > counts[2]
    print('SHIELD', counts, dimensions)
    source = HERE/'TorchIron.blend'
    bpy.ops.wm.save_as_mainfile(filepath=str(source), relative_remap=True, compress=True)
    spec = dict(source=source.name, assets={NAME: {
        'class':'prop', 'content_path':'/Game/Dink/Kits/TorchIron/'+NAME,
        'dimensions_m':dimensions, 'fbx':files[0], 'lod_fbx':files, 'triangles':counts[0],
        'triangles_per_lod':counts, 'materials':[BAKED,IRON],
        'material_exception':'Reuses the original wall torch bake on the identical ash stave, bracket and charred cloth UV islands. The new shield uses shared worn iron.',
        'families':['wall torch / sconce (dungeon wall light sources)'],
        'collision_mode':'visual', 'collision_hulls':0, 'import_normals':True,
        'lod_screen_sizes':[1.,.12,.044], 'nanite':False}},
        materials={BAKED:dict(reuse_existing=True, package='/Game/Dink/Photoreal/Props/'+BAKED),
                   IRON:dict(reuse_existing=True, package='/Game/Dink/Materials/Stonebrook440/'+IRON)})
    (HERE/'art_manifest.json').write_text(json.dumps(spec,indent=2)+'\n')


if __name__ == '__main__':
    build()
