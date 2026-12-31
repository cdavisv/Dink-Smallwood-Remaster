"""Validate the reopened Blender file including relative texture links."""
import json
from pathlib import Path

import bpy

here = Path(__file__).resolve().parent
assert Path(bpy.data.filepath).resolve() == here/'WaterPlants.blend'
records = json.loads((here/'art_manifest.json').read_text())['assets']
assert len(records) == 3 and len(bpy.data.objects) == 9
for key, row in records.items():
    for lod in row['lods']:
        obj = bpy.data.objects[f"{key}_LOD{lod['lod']}"]
        assert [m.name for m in obj.data.materials] == row['materials']
        assert obj.data.has_custom_normals and obj.data.color_attributes.get('Wind')
        obj.data.calc_loop_triangles()
        assert len(obj.data.loop_triangles)==lod['triangles']
        assert min(t.area for t in obj.data.loop_triangles)>1e-9
        assert max(abs(a-b) for a,b in zip(obj.dimensions,row['dimensions_m']))<.024
images = [i for i in bpy.data.images if i.source=='FILE' and i.filepath]
assert len(images)>=3
for img in images:
    assert img.filepath.startswith('//') and Path(bpy.path.abspath(img.filepath)).is_file(), img.filepath
print('WaterPlants OK, nine meshes and all linked textures')
