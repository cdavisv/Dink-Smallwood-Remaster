"""Rebuild the six meadow clumps and their three detail levels from the existing atlas."""

import json
import sys
from pathlib import Path

import bpy
import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'src'))
import bl_atlas
import bl_tree as tree
import veg_meadow as grass
from make_manifest import USAGE


def check_blades(mesh):
    """Validate the exported mesh including corner UVs and packed wind colours."""
    wind = mesh.color_attributes['Wind'].data
    uvs = mesh.uv_layers[0].data
    roots = set()
    for face in mesh.polygons:
        indices = list(face.loop_indices)
        uv = np.array([uvs[i].uv[:] for i in indices])
        colors = np.array([wind[i].color[:] for i in indices])
        if face.area < 1e-7 or np.ptp(uv, axis=0).min() < 1e-6 or np.ptp(colors[:, 1]) > 1e-5:
            raise ValueError(f'Invalid strip on {mesh.name}')
        pinned = colors[:, 2] == 0
        if pinned.all() or not pinned.any():
            continue  # stationary thatch or the upper half of a curved strip
        if pinned.sum() != 2:
            raise ValueError(f'Invalid wind weights on {mesh.name}')
        xyz = np.array([mesh.vertices[mesh.loops[i].vertex_index].co[:] for i in indices])
        base = xyz[pinned].mean(0)
        if base[2] > 0.01 or xyz[~pinned, 2].min() <= base[2]:
            raise ValueError(f'Floating or inverted tuft on {mesh.name}')
        roots.add((*np.round(base[:2], 5), colors[0, 1], *uv[pinned].min(0), *uv[pinned].max(0)))
    return roots


def main():
    bl_atlas.reset()
    manifest = ROOT / 'manifest.json'
    data = json.loads(manifest.read_text())
    rows = {a['name']: a for a in data['assets']}
    weak = json.loads((ROOT / 'src/weaknesses.json').read_text())
    source = ROOT / 'Blend/VEG_meadow.blend'
    for i, name in enumerate(grass.MEADOW):
        row = rows[name]
        if row['source_blend'] != 'Blend/VEG_meadow.blend' or len(row['lods']) != 3:
            raise ValueError(name)
        row['usage'] = USAGE[name]
        row['known_weaknesses'] = list(dict.fromkeys(weak[name] + weak['_meadow']))
        previous = None
        prior_roots = None
        for level, lod in enumerate(row['lods']):
            obj = grass.build(name, level)
            mesh = obj.data
            lo, hi = tree.bounds(obj)
            uv = np.array([d.uv[:] for d in mesh.uv_layers[0].data])
            if not (np.isfinite([lo, hi]).all() and lo[2] == 0.0 and uv.min() >= 0 and uv.max() <= 1):
                raise ValueError(f'Invalid geometry on {obj.name}')
            if (abs(hi[:2] + lo[:2]) * 0.5 > 0.1 * (hi - lo)[:2] + 0.01).any():
                raise ValueError(f'Off-center {obj.name}')
            roots = check_blades(mesh)
            if len(roots) != (16, 8, 4)[level] or (prior_roots is not None and not roots <= prior_roots):
                raise ValueError(f'Drifting roots on {obj.name}')
            prior_roots = roots
            if [mat.name for mat in mesh.materials] != row['materials'] or lod['lod'] != level:
                raise ValueError(f'Material or LOD mismatch on {obj.name}')
            tris = tree.tri_count(obj)
            if previous is not None and tris >= previous:
                raise ValueError(f'Non-decreasing detail on {name}')
            previous = tris
            if level == 0:
                row['dimensions_m'] = [round(float(x), 3) for x in hi - lo]
                row['lod0_triangles'] = tris
            lod.update(triangles=tris, vertices=len(mesh.vertices), issues=[])
            tree.export_fbx(obj, str(ROOT / lod['fbx']))
            print('PATCH', obj.name, tris, lo.round(2).tolist(), hi.round(2).tolist(), flush=True)
            obj.location = (i * 12.0, level * 12.0, 0.0)
    for img in bpy.data.images:
        if img.source == 'FILE' and img.filepath:
            path = Path(img.filepath).resolve()
            if not path.is_file():
                raise ValueError(path)
            img.filepath = bpy.path.relpath(str(path), start=str(source.parent))
    bpy.ops.wm.save_as_mainfile(filepath=str(source), compress=True, relative_remap=False)
    manifest.write_text(json.dumps(data, indent=1))


if __name__ == '__main__':
    main()
