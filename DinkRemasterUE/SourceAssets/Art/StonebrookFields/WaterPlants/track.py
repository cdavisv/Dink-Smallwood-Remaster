"""Fit a single worn track from the farm door to the grass above the bank."""
import json
import math
from pathlib import Path

import bpy

HERE = Path(__file__).resolve().parent
NAME = 'SM_Path_StreamBank_01'
SLOT = 'MI_Env_Terrain_EarthLane'


def build():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    scene = bpy.context.scene
    scene.unit_settings.system = 'METRIC'
    vertices, uv, faces = [], [], []
    # Two wheel ruts narrow together through the gate. The shoulders run out
    # separately, leaving a ragged strip of turf before the waterline.
    steps, cols = 48, 10
    for i in range(steps+1):
        s = i/steps
        wear = max(0., (s-.76)/.24)
        fade = wear*wear*(3-2*wear)
        bend = .11*math.sin(8*s)*s + .058*math.sin(18*s)
        for j in range(cols+1):
            u = j/cols
            a = 2*u-1
            x = s*(11.2 - (.46+.23*math.sin(6*u+2)+.061*math.sin(21*u)+.033*math.cos(36*u))*fade)
            width = 1.10 + .05*math.sin(21*s+3*a)+.032*math.cos(52*s+4*a)
            y = 1.1556 + bend + a*width*(1-.64*fade)
            vertices.append((x,y,0.))
            # The shared road material reads the first quarter of U. End
            # the two ruts on opposite sides of the central tuft of grass.
            pressure = min(1.,max(0.,(s-.83+.008*math.sin(u*8))/.15))
            shift = math.sin(a*3.14)*pressure**2*.125
            uv.append((.25*(u+shift),1-s))
            if i and j:
                k = len(vertices)-1
                faces.append((k-cols-2,k-1,k,k-cols-1))
    mesh = bpy.data.meshes.new(NAME)
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    obj = bpy.data.objects.new(NAME,mesh)
    scene.collection.objects.link(obj)
    mat = bpy.data.materials.new(SLOT)
    mat.diffuse_color=(.31,.22,.12,1.)
    mesh.materials.append(mat)
    layer = mesh.uv_layers.new(name='UVMap')
    for loop in mesh.loops:
        layer.data[loop.index].uv = uv[loop.vertex_index]
    obj.select_set(True)
    bpy.context.view_layer.objects.active = obj
    bpy.context.view_layer.update()
    assert min(p.normal.z for p in mesh.polygons)>.99
    bpy.ops.export_scene.fbx(filepath=str(HERE/(NAME+'.fbx')), use_selection=True, object_types={'MESH'},
        mesh_smooth_type='FACE', use_triangles=True, apply_scale_options='FBX_SCALE_ALL',
        axis_forward='Y', axis_up='Z', bake_anim=False, path_mode='STRIP')
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE/'BankTrack.blend'),relative_remap=True)
    manifest = dict(name=NAME, content_path='/Game/Dink/Kits/StonebrookFields/'+NAME,
                    triangles=2*len(faces), dimensions_m=[round(v,6) for v in obj.dimensions],
                    materials=[SLOT], fbx=NAME+'.fbx', source_blend='BankTrack.blend', collision_hulls=0)
    manifest['class']='kit_floor'
    (HERE/'track_manifest.json').write_text(json.dumps(manifest,indent=2)+'\n')


if __name__ == '__main__':
    build()
