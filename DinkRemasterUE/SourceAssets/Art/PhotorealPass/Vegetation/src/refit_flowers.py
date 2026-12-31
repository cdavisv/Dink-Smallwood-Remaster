"""Rebuild just wildflowers and planted beds at all three detail levels."""
import bpy
import json
import numpy as np
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'src'))
import bl_tree as tree
import flowers
import veg_ground

source = ROOT/'Blend/VEG_ground.blend'
manifest = ROOT/'manifest.json'
bpy.ops.wm.open_mainfile(filepath=str(source))
bpy.context.preferences.filepaths.save_version = 0
rows = json.loads(manifest.read_text())
names = set(flowers.SIZE)
for asset in rows['assets']:
    name = asset['name']
    if name not in names:
        continue
    names.remove(name)
    asset["families"] = ["flower_bed_row" if name==flowers.BED else "flower_small"]
    master = bpy.data.objects[name+'_LOD0']
    lo,hi = tree.bounds(master)
    assert tree.tri_count(master)==asset['lod0_triangles']
    for level in (0,1,2):
        row = asset['lods'][level]
        key = name+f'_LOD{level}'
        old = bpy.data.objects[key]
        location = old.location.copy()
        data = old.data
        bpy.data.objects.remove(old,do_unlink=True)
        bpy.data.meshes.remove(data)
        ob = veg_ground.build(name,level)
        assert ob.name==key and [m.name for m in ob.data.materials]==asset['materials']
        bounds = np.array(tree.bounds(ob))
        assert np.isfinite(bounds).all() and np.max(abs(bounds-[lo,hi]))<.0001
        uv = np.array([d.uv[:] for d in ob.data.uv_layers[0].data])
        assert np.isfinite(uv).all()
        leaves = [i for face in ob.data.polygons if face.material_index==0 for i in face.loop_indices]
        uv = uv[leaves]
        assert uv.min()>=-.0001 and uv.max()<=1.0001
        triangles = tree.tri_count(ob)
        if level==0:
            assert triangles <= (6000 if name==flowers.BED else 2700)
            asset['dimensions_m'] = [round(float(x),3) for x in hi-lo]
            asset.update(lod0_triangles=triangles, known_weaknesses=json.loads((ROOT/'src/weaknesses.json').read_text())[name])
        else:
            assert triangles<asset['lods'][level-1]['triangles']
        row.update(triangles=triangles,vertices=len(ob.data.vertices),issues=[])
        print(name,level,triangles,'triangles',bounds.round(2).tolist())
        tree.export_fbx(ob,str(ROOT/row['fbx']))
        ob.location = location
assert not names
bpy.ops.wm.save_as_mainfile(filepath=str(source),relative_remap=True,compress=True)
manifest.write_text(json.dumps(rows,indent=1))
