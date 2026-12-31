"""Build screen 471's three stream plants using the vegetation kit's blade atlas."""
import json
import math
from pathlib import Path
import random
import sys

import bpy
import numpy as np

HERE = Path(__file__).resolve().parent
VEG = HERE.parents[1] / 'PhotorealPass/Vegetation'
sys.path.insert(0, str(VEG/'src'))
import bl_tree as tree
from veg_ground import STRIP, gc_mat

# Tufts follow the fans of the old 65/5, 65/6 and 65/1 cards. Root x, y in
# metres, mature blade length, width, count and direction of the outer leaf.
FANS = {
    5: [(-.054, .02, .58, .046, 7, 2.5), (.07, -.03, .38, .039, 5, -.46)],
    6: [(-.05, -.02, .61, .042, 6, .71), (.14, .01, .28, .035, 4, -.94),
        (-.12, .065, .32, .031, 4, 3.2)],
    1: [(-.24, .02, .51, .021, 13, 2.9), (-.09, .07, .69, .028, 16, 1.7),
        (.03, -.06, .91, .028, 19, .24), (.19, .01, .63, .024, 13, -1.1),
        (.31, .09, .46, .022, 9, -.61)]
}


def grow(mesh, rng, fan, index, lod, max_droop=math.pi):
    x, y, height, width, count, direction = fan
    # Each fan opens progressively from a rolled young spear to low, older
    # leaves. Keep the same roots, wind phase and blade tips at every distance.
    age = index/(count-1)
    theta = direction + 2.39996*index + rng.uniform(-.28, .28)
    out = np.array([math.cos(theta), math.sin(theta), 0.])
    side = np.array([-out[1], out[0], 0.])
    up = np.array([0., 0., 1.])
    foot = np.array([x, y, 0.]) + out * (.008 + .032*age)
    phase = rng.random()
    length = height*rng.uniform(.86, 1.1)*(1-.21*age)
    wide = width*rng.uniform(.76, 1.17)
    twist = rng.uniform(-1.02, 1.02)
    lean = rng.uniform(.04, .22) + .33*age
    droop = min(max_droop, .29 + age**1.6*rng.uniform(1.7, 2.35))
    straw = age > .86 and rng.random() < .45
    u0, v0, u1, v1 = STRIP[2 if straw else rng.choice([0, 0, 1])]
    # Integrate the same arc before taking the sparser distant samples.
    rows = (12, 6, 3)[lod]
    cols = (4, 2, 1)[lod]
    verts, normals, uvs, wind, faces = [], [], [], [], []
    center = foot.copy()
    for step in range(49):
        t = step / 48
        if step:
            a = lean + droop*((step-.5)/48)**1.54
            center += (out*math.sin(a) + up*math.cos(a))*(length/48)
        if step % (48//rows):
            continue
        a = lean + droop*t**1.54
        front = out*math.cos(a) - up*math.sin(a)
        along = side*math.cos(t*twist) + front*math.sin(t*twist)
        face = front*math.cos(t*twist) - side*math.sin(t*twist)
        profile = max(.028, 1-t**3.2)*(.57+.43*min(1, t*4))
        for j in range(cols+1):
            s = 2*j/cols-1
            fold = .32*(1-.65*t)
            verts.append(center + wide*profile*.5*(along*s+face*fold*abs(s)))
            normals.append(tree.nrm(-face + along*fold*s + .35*up))
            uvs.append((u0+(u1-u0)*j/cols, v0+(v1-v0)*t))
            wind.append((0., phase, max(0., (t-.18)/.82)**2, 0.))
            if step and j:
                k = len(verts)-1
                faces.append((k-cols-2, k-1, k, k-cols-1))
    mesh.poly(verts, normals, uvs, 0, wind, faces)


def build(fans_by_frame=FANS, destination=HERE, source='WaterPlants.blend', max_droop=math.pi):
    families = {1:'grass_tall', 2:'weed_sprig', 3:'fern', 4:'weed_small',
                5:'weed_small', 6:'weed_small'}
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.context.preferences.filepaths.save_version = 0
    mat = gc_mat()
    records = {}
    for slot, (frame, fans) in enumerate(fans_by_frame.items(), 5):
        name = f'SM_StreamPlant_{frame:02}'
        lods = []
        for level in range(3):
            rng = random.Random(47100+frame)
            mesh = tree.MeshB()
            for fan in fans:
                for i in range(fan[4]):
                    grow(mesh, rng, fan, i, level, max_droop)
            if level == 0:
                offset = tree.recenter(mesh)
            else:
                mesh.v = list(np.asarray(mesh.v)+offset)
            ob = mesh.build(f'{name}_LOD{level}', [mat])
            lo, hi = tree.bounds(ob)
            if level == 0:
                dimensions = hi-lo
            assert np.max(abs(hi-lo-dimensions)) < .024
            file = ob.name+'.fbx'
            bpy.ops.object.select_all(action='DESELECT')
            ob.select_set(True)
            bpy.context.view_layer.objects.active = ob
            bpy.ops.export_scene.fbx(filepath=str(destination/file), use_selection=True, object_types={'MESH'},
                mesh_smooth_type='FACE', use_triangles=True, colors_type='LINEAR',
                apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                bake_anim=False, path_mode='STRIP')
            lods.append(dict(lod=level, triangles=tree.tri_count(ob), fbx=file))
            ob.location = ((slot-5)*1.5, level*1.5, 0.)
        records[name] = dict(content_path='/Game/Dink/Foliage/StonebrookFields/'+name,
            families=[families[frame]], reference_frames=[frame],
            materials=[mat.name], dimensions_m=dimensions.round(6).tolist(),
            lods=lods, triangles=lods[0]['triangles'], collision_hulls=0,
            textures={f'T_Veg_GroundCover_{k}':f'../../PhotorealPass/Vegetation/Export/Textures/T_Veg_GroundCover_{k}.png'
                      for k in ('BC','N','ORM','SSS')})
        records[name]['class'] = 'foliage'
        if frame in FANS:
            records[name]['origin'] = f'S471_P{slot:02}'
    (destination/'art_manifest.json').write_text(json.dumps(dict(source=source,assets=records),indent=2)+'\n')
    bpy.ops.wm.save_as_mainfile(filepath=str(destination/source),relative_remap=True)


if __name__ == '__main__':
    build()
