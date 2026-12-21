"""Pines with a high live crown and a forest bank outside the grass map on 134."""
from pathlib import Path
import math
import sys
import json

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT.parent/'Vegetation/src'))
import bl_tree
import veg_pine

bpy.ops.wm.read_factory_settings(use_empty=True)
bpy.context.preferences.filepaths.save_version = 0
rows = []
materials = {name:dict(existing=True) for name in ('MI_Veg_PineBark','MI_Veg_PineNeedles')}
for layer in ('ForestFloor','MeadowTurf'):
    name = 'MI_Env_Terrain_'+layer
    materials[name] = dict(existing=True,folder='/Game/Dink/Materials/Environment')
    bpy.data.materials.new(name)


def bank(name,lod):
    # Start at the four edges of the 30 by 20 m playable ground plane.
    # The nearest row overlaps by 8 cm and is just below the meadow.
    # Keep the corners and the woodland crest in every detail level.
    distances = [(-.08,0.,.25,.6,1.,1.7,2.7,4.,5.5,7.,9.,11.,14.,17.,21.),
                 (-.08,0.,.6,1.,2.7,4.,7.,11.,14.,21.),
                 (-.08,0.,1.,4.,7.,11.,14.,21.)][lod]
    k = (6,4,2)[lod]
    edges = ((15.,10.),(-15.,10.),(-15.,-10.),(15.,-10.),(15.,10.))
    path = []
    for i,(a,b) in enumerate(zip(edges, edges[1:])):
        for t in np.arange(0.,1.,1./(k*(3 if i%2==0 else 2))):
            path.append(tuple((1.-t)*u+t*v for u,v in zip(a,b)))
    vertices,faces = [],[]
    for j,d in enumerate(distances):
        for i,(x,y) in enumerate(path):
            u,v = x*(1.+d/15.),y*(1.+d/10.)
            t = math.atan2(v,u)
            s = .49*math.sin(7*t+.21*d)+.31*math.cos(13*t-.18*d)+.15*math.sin(23*t)
            h = max(0.,d-1.3)**1.07*(.49+.27*s)+min(1.,max(0.,d))*(.14+.12*s)
            vertices.append((u,v,h if d>=0 else -.026))
            if j:
                a = (j-1)*len(path)+i
                b = (j-1)*len(path)+(i+1)%len(path)
                faces.append((a,a+len(path),b+len(path),b))
    mesh = bpy.data.meshes.new(name+f'_LOD{lod}')
    mesh.from_pydata(vertices,[],faces)
    mesh.update()
    for layer in ('MeadowTurf','ForestFloor'):
        mesh.materials.append(bpy.data.materials['MI_Env_Terrain_'+layer])
    uv = mesh.uv_layers.new(name='UVMap')
    for f in mesh.polygons:
        f.use_smooth = True
        f.material_index = int(distances[f.index//len(path)]>=1.)
        assert f.normal.z>0.
        for i in f.loop_indices:
            p = mesh.vertices[mesh.loops[i].vertex_index].co
            uv.data[i].uv = (p.x*.25,p.y*.25)
    ob = bpy.data.objects.new(mesh.name,mesh)
    bpy.context.collection.objects.link(ob)
    return ob


def export(name,build,cls,families):
    bpy.ops.object.select_all(action='DESELECT')
    levels = [build(name,i) for i in range(3)]
    for ob in levels:
        ob.select_set(True)
    bpy.context.view_layer.objects.active = levels[0]
    bpy.context.view_layer.update()
    tri = [bl_tree.tri_count(ob) for ob in levels]
    assert 0 < tri[2] < tri[1] < tri[0]
    # Unreal uses the union of all levels for culling. The distant needle
    # cards cover more area than individual sprays on the near model.
    boxes = np.asarray([ob.bound_box[:] for ob in levels])
    union = boxes.max(axis=(0,1))-boxes.min(axis=(0,1))
    row = dict(name=name,fbx=name+'.fbx',source_blend='Glade.blend',families=families,
               materials=[m.name for m in levels[0].data.materials],
               dimensions_m=union.round(4).tolist(),collision_hulls=0,
               lod_dimensions_m=[np.ptp(b,axis=0).round(4).tolist() for b in boxes])
    row['class'] = cls
    for i,t in enumerate(tri):
        row[f'lod{i}_triangles'] = t
    print(name,tri,row['dimensions_m'],row['materials'])
    bpy.ops.export_scene.fbx(filepath=str(ROOT/row['fbx']),use_selection=True,object_types={'MESH'},
        apply_unit_scale=True,apply_scale_options='FBX_SCALE_ALL',axis_forward='Y',axis_up='Z',
        mesh_smooth_type='OFF',use_triangles=True,use_tspace=False,colors_type='LINEAR',
        bake_anim=False,path_mode='STRIP')
    for i,ob in enumerate(levels):
        ob.location = ((len(rows)-1)*9.,0.,0.) if cls=='foliage' else (0.,0.,0.)
        if i:
            ob.hide_set(True)
            ob.hide_render = True
    rows.append(row)


for i,(height,crown,radius,seed) in enumerate(((11.6,5.25,1.69,1799),(14.3,6.38,2.11,338))):
    name = f'SM_Glade_Pine_{i+1:02d}'
    veg_pine.PINES[name] = dict(seed=seed,H=height,hc=crown,Rmax=radius,r0=.16+.034*i,
                               lean=(.008,-.011),wander=.07,whorl0=.61,nper=(4,6) if i else (5,7),
                               gap=.8,dead_frac=.085,card_scale=.87)
    export(name,veg_pine.build,'foliage',['tree_pine_large'])
export('SM_Glade_Bank',bank,'kit_piece',['grass','forest_canopy'])
bpy.ops.wm.save_as_mainfile(filepath=str(ROOT/'Glade.blend'),compress=True,relative_remap=True)
data = dict(schema='dink-structures/1',source_blend='Glade.blend',modules=rows,
            integration=dict(materials=materials),
            source='Vegetation/src/veg_pine.py. Uses the bark and needles in Vegetation and the terrain previews in Environment.')
(ROOT/'manifest.json').write_text(json.dumps(data,indent=1)+'\n')
