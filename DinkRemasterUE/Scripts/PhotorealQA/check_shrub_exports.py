"""Round-trip the shrub FBXs in Blender. Run in a disposable background process."""
import json
from pathlib import Path

import bpy
import numpy as np

root = Path(__file__).resolve().parents[2] / 'SourceAssets/Art/PhotorealPass/Vegetation'
assets = [a for a in json.loads((root / 'manifest.json').read_text())['assets']
          if a['name'].startswith('SM_Veg_Bush_')]
assert len(assets) == 4
for asset in assets:
    assert [row['lod'] for row in asset['lods']] == [0, 1, 2]
    for row in asset['lods']:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        file = root / row['fbx']
        bpy.ops.import_scene.fbx(filepath=str(file), colors_type='LINEAR')
        obj, = [o for o in bpy.context.scene.objects if o.type == 'MESH']
        mesh = obj.data
        assert [m.name for m in mesh.materials] == asset['materials'], file
        assert all(abs(s - 1) < .001 for s in obj.scale), file
        assert mesh.has_custom_normals, file
        xyz = np.array([obj.matrix_world @ v.co for v in mesh.vertices])
        assert np.allclose(np.ptp(xyz, axis=0), asset['dimensions_m'], atol=.001), file
        assert abs(xyz[:, 2].min()) < .001, file
        assert np.max(np.abs(xyz.max(0)[:2] + xyz.min(0)[:2])) < .001, file
        faces = mesh.polygons
        assert len(faces) == row['triangles'] and all(len(f.vertices) == 3 for f in faces), file
        assert {i for f in faces for i in f.vertices} == set(range(len(mesh.vertices))), file
        assert min(f.area for f in faces) > 1e-10, file
        assert {f.material_index for f in faces} == {0, 1}, file
        uv = np.array([p.uv[:] for p in mesh.uv_layers[0].data])
        assert uv.min() >= -1e-4 and uv.max() <= 1.0001, file
        wind = np.array([p.color[:] for p in mesh.color_attributes['Wind'].data])
        assert wind.min() >= 0 and wind.max() <= 1.001 and np.ptp(wind, axis=0).min() > .2, file
        print('Checked', file.name, len(faces), 'triangles')
        # Bare wood can set the overall bounds. Compare the actual leaf
        # envelope too, so the crown cannot stretch into the empty space.
        leaves = xyz[np.unique([i for f in faces if f.material_index == 1 for i in f.vertices])]
        envelope = np.stack([leaves.min(0), leaves.max(0)])
        if row['lod'] == 0:
            near = envelope
        else:
            assert np.max(np.abs(envelope - near)) < .10, (file, envelope - near)
        if row['lod'] == 2:
            # Trace each woody tip back to ground. Tubes intersect at
            # their centre lines, with distinct vertices on their skins.
            wood = [list(f.vertices) for f in faces if f.material_index == 0]
            indices, faces_local = np.unique(np.asarray(wood).ravel(), return_inverse=True)
            points = xyz[indices]
            adjacent = np.linalg.norm(points[:, None] - points[None, :], axis=2) < .03
            for face in faces_local.reshape(-1, 3):
                adjacent[np.ix_(face, face)] = True
            rooted = points[:, 2] < .03
            while True:
                reached = adjacent[rooted].any(axis=0)
                if np.array_equal(rooted, reached):
                    break
                rooted = reached
            assert rooted.all(), f'{file} has disconnected wood'
