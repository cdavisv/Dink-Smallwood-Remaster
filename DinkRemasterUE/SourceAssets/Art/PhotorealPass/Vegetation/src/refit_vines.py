"""Rebuild the six hanging and creeping vine forms without touching other models."""
import bpy
import json
import numpy as np
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import bl_tree as tree
import vines
import veg_under

source = ROOT/'Blend/VEG_under.blend'
manifest = ROOT/'manifest.json'
bpy.ops.wm.open_mainfile(filepath=str(source))
bpy.context.preferences.filepaths.save_version = 0
rows = json.loads(manifest.read_text())
weak = json.loads((ROOT/'src/weaknesses.json').read_text())
assets = rows['assets']
first = next(i for i,a in enumerate(assets) if a['name']==vines.NAMES[0])
prototype = assets[first]
assets[:] = [a for a in assets if a['name'] not in vines.NAMES]
for index,name in enumerate(vines.NAMES):
    lods = []
    for level in range(3):
        key = f'{name}_LOD{level}'
        old = bpy.data.objects.get(key)
        location = ((first+index)*12.,level*12.,0.)
        if old:
            location = old.location.copy()
            data = old.data
            bpy.data.objects.remove(old,do_unlink=True)
            bpy.data.meshes.remove(data)
        ob = veg_under.build_vines(name,level)
        assert ob.name==key
        slots = [m.name for m in ob.data.materials]
        assert slots==['MI_Veg_DarkBark','MI_Veg_GroundCover']
        lo,hi = tree.bounds(ob)
        assert np.isfinite([lo,hi]).all() and abs(lo[2])<1e-5 and np.max(abs((hi+lo)[:2]))<1e-5
        uv = np.array([d.uv[:] for d in ob.data.uv_layers[0].data])
        assert uv.min()>=-.0001 and uv.max()<=1.0001
        triangles = tree.tri_count(ob)
        if not level:
            size = [round(float(x),3) for x in hi-lo]
            assert triangles<=6000
        else:
            assert triangles<lods[-1]['triangles']
        path = f'Export/{key}.fbx'
        lods.append(dict(lod=level,triangles=triangles,vertices=len(ob.data.vertices),fbx=path,issues=[]))
        print(name,level,triangles,'triangles',np.round(hi-lo,3).tolist())
        tree.export_fbx(ob,str(ROOT/path))
        ob.location = location
    textures = []
    sources = set()
    for slot in slots:
        mat = rows['materials'][slot]
        sources.update(mat['third_party'])
        for role in mat['maps']:
            filename = f"Export/Textures/{mat['texture_set']}_{role}.png"
            with (ROOT/filename).open('rb') as f:
                header = f.read(24)
            dimensions = [int.from_bytes(header[i:i+4],'big') for i in (16,20)]
            textures.append(dict(file=filename,size=dimensions,material=slot,role=role))
    assets.insert(first+index,dict(prototype,name=name,dimensions_m=size,lod0_triangles=lods[0]['triangles'],
                                  lods=lods,materials=slots,textures=textures,two_sided=slots[1:],
                                  third_party=sorted(sources),known_weaknesses=weak[name]))
bpy.ops.file.make_paths_relative()
bpy.ops.wm.save_as_mainfile(filepath=str(source),relative_remap=True,compress=True)
manifest.write_text(json.dumps(rows,indent=1))
