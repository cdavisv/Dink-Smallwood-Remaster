"""Rebuild the four sequence 179 shrubs in the existing broadleaf source."""
import json
from pathlib import Path
import sys

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import bl_tree as tree
import veg_bush
sys.path.insert(0, str(ROOT.parents[3] / 'Scripts'))
from scrub_private_paths import Rules, binary_fix

source = ROOT / 'Blend/VEG_broadleaf.blend'
manifest = ROOT / 'manifest.json'
rows = json.loads(manifest.read_text())
notes = json.loads((ROOT / 'src/weaknesses.json').read_text())['_bush']
targets = [a for a in rows['assets'] if a['name'] in veg_bush.BUSH]
assert len(targets) == 4 and {a['name'] for a in targets} == set(veg_bush.PROFILES)
bpy.ops.wm.open_mainfile(filepath=str(source))
bpy.context.preferences.filepaths.save_version = 0
for asset in targets:
    name = asset['name']
    assert [r['lod'] for r in asset['lods']] == [0, 1, 2]
    previous = 8001
    for row in asset['lods']:
        level = row['lod']
        key = f'{name}_LOD{level}'
        old = bpy.data.objects[key]
        position = old.location.copy()
        data = old.data
        bpy.data.objects.remove(old, do_unlink=True)
        bpy.data.meshes.remove(data)
        ob = veg_bush.build(name, level)
        mesh = ob.data
        assert ob.name == key and [m.name for m in mesh.materials] == asset['materials']
        assert mesh.has_custom_normals and mesh.color_attributes['Wind']
        assert {p.material_index for p in mesh.polygons} == {0, 1}
        uv = np.array([d.uv[:] for d in mesh.uv_layers[0].data])
        assert uv.min() >= -1e-4 and uv.max() <= 1.0001
        lo, hi = tree.bounds(ob)
        assert np.allclose(hi - lo, veg_bush.PROFILES[name])
        assert np.allclose(lo[:2] + hi[:2], 0) and abs(lo[2]) < 1e-5
        tris = tree.tri_count(ob)
        assert 0 < tris < previous
        previous = tris
        if level == 0:
            asset.update(lod0_triangles=tris, dimensions_m=list(veg_bush.PROFILES[name]),
                         known_weaknesses=notes)
        row.update(triangles=tris, vertices=len(mesh.vertices), issues=[])
        print(key, tris, 'triangles', (hi - lo).round(3).tolist())
        assert row['fbx'] == f'Export/{key}.fbx'
        fbx = ROOT / row['fbx']
        tree.export_fbx(ob, str(fbx))
        # STRIP leaves the blend's original filename in the FBX metadata.
        data = fbx.read_bytes()
        rules = Rules()
        rules.harvest(data)
        clean = binary_fix(data, rules)
        assert len(clean) == len(data) and not rules.findings(clean)
        if clean != data:
            fbx.write_bytes(clean)
        ob.location = position
bpy.ops.wm.save_as_mainfile(filepath=str(source), relative_remap=True, compress=True)
manifest.write_text(json.dumps(rows, indent=1))
