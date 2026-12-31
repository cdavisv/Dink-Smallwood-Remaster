"""Read saved Unreal packages in a fresh commandlet after the brick_hearth import."""
from pathlib import Path
import json
import sys

import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
sys.path.insert(0, str(ROOT/'Scripts'))
from checked_oak_mesh import verify

kit = ROOT/'SourceAssets/Art/Stonebrook/Refinements/BrickHearth'
spec = json.loads((kit/'art_manifest.json').read_text())
name, = spec['assets']
row = spec['assets'][name]
original = unreal.load_asset('/Game/Dink/Photoreal/Props/SM_Fireplace_Fieldstone_PR')
mesh = unreal.load_asset(row['content_path'])
slots = {key: unreal.load_asset(data.get('package', '/Game/Dink/Materials/BrickHearth/'+key))
         for key, data in spec['materials'].items()}
proof = verify(mesh, original, dict(row, render_only=True), slots)
editor = unreal.get_default_object(unreal.StaticMeshEditorSubsystem)
sizes = list(editor.get_lod_screen_sizes(mesh))
assert len(sizes) == 3 and sizes == list(editor.get_lod_screen_sizes(original))
assert all(abs(a-b)<.00001 for a,b in zip(sizes,row['lod_screen_sizes']))
counts = [mesh.get_num_triangles(i) for i in range(3)]
assert counts == row['triangles_per_lod'], counts
for i in range(3):
    assert mesh.get_static_mesh_description(i).get_triangle_count() == counts[i]
    assert mesh.get_num_sections(i) == 4
    indices = [editor.get_lod_material_slot(mesh, i, section) for section in range(4)]
    assert sorted(mesh.get_material(j).get_name() for j in indices) == sorted(slots)
    assert editor.get_num_uv_channels(mesh, i) >= 2
library = unreal.MaterialEditingLibrary
for key, data in spec['materials'].items():
    if data.get('reuse_existing'):
        continue
    mat = slots[key]
    props = unreal.MaterialProperty
    # NullRHI has no compiled shader texture list. Trace the saved pins.
    stack = [library.get_material_property_input_node(mat, prop) for prop in
             (props.MP_BASE_COLOR, props.MP_NORMAL, props.MP_ROUGHNESS)]
    seen, used = set(), set()
    while stack:
        node = stack.pop()
        if not node or node.get_path_name() in seen:
            continue
        seen.add(node.get_path_name())
        if isinstance(node, unreal.MaterialExpressionTextureSample):
            used.add(node.get_editor_property('texture').get_path_name())
        stack.extend(library.get_inputs_for_material_expression(mat, node))
    for file in data['textures'].values():
        texture = unreal.load_asset(data['library_textures']+'/'+Path(file).stem)
        assert texture and texture.get_path_name() in used, (key, file, used)
    assert library.get_material_property_input_node(mat, unreal.MaterialProperty.MP_EMISSIVE_COLOR) is None
proof.update(lod_triangles=counts, lod_screen_sizes=sizes)
(ROOT/'Saved/BrickHearth.json').write_text(json.dumps(proof,indent=2))
unreal.log('BRICK HEARTH VERIFIED')
