"""Reopen the prop and shop sign packages in a fresh Unreal Python commandlet."""
import json
from pathlib import Path

import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
MESHES = (unreal.get_editor_subsystem(unreal.StaticMeshEditorSubsystem)
          or unreal.get_default_object(unreal.StaticMeshEditorSubsystem))


def check(row, folder):
    name = row['name']
    mesh = unreal.load_asset('/Game/Dink/Photoreal/' + folder + '/' + name)
    if not mesh or MESHES.get_lod_count(mesh) != 3:
        raise ValueError(f'{name} needs all three levels')
    levels = list(MESHES.get_lod_screen_sizes(mesh))
    # Match the outdoor camera at 90 degrees horizontal and 16:9. The stock
    # imported thresholds of 0.75 and 0.5625 lost boards even at four metres.
    radius = mesh.get_bounds().sphere_radius
    expected = [1.0, *(round(radius * 16 / 9 / cm, 4) for cm in (1000, 2000))]
    if len(levels) != 3 or any(abs(a - b) > 1e-5 for a, b in zip(levels, expected)):
        raise ValueError(f'{name} changed distances {levels}, expected {expected}')
    for i in range(3):
        if not mesh.get_num_sections(i):
            raise ValueError(f'{name} empty level {i}')
        for s in range(mesh.get_num_sections(i)):
            slot = MESHES.get_lod_material_slot(mesh, i, s)
            if slot < 0 or not mesh.get_material(slot):
                raise ValueError(f'{name} missing material on level {i}, section {s}')
        if name.startswith(('SM_Crate_', 'SM_ShopSign_', 'SM_Chair_Oak_', 'SM_Bench_Oak_', 'SM_Table_Oak_Long_')) and mesh.get_num_triangles(i) != row[f'lod{i}_triangles']:
            raise ValueError(f'{name} changed triangle count on level {i}')


for kit, target in [('Props', 'Props'), ('ShopSigns', 'Structures')]:
    manifest = json.loads((ROOT / 'SourceAssets/Art/PhotorealPass' / kit / 'manifest.json').read_text())
    entries = manifest.get('modules') or manifest['assets']
    for entry in entries:
        check(entry, target)
    unreal.log(f'DINK PROP LODS OK: {kit}, {len(entries)} meshes')
