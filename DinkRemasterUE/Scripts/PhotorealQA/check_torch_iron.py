"""Read the exported shield, all its levels and the flame back in a fresh editor."""
import json
from pathlib import Path
import unreal

root = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
kit = root/'SourceAssets/Art/PhotorealPass/Props/TorchIron'
spec = json.loads((kit/'art_manifest.json').read_text())
env = json.loads((root/'Content/Dink/Data/Environment/environment.json').read_text())['indoor']
prop = env['props']['wall_torch']
editor = unreal.get_default_object(unreal.StaticMeshEditorSubsystem)
row = spec['assets']['SM_Torch_Wall_Iron']
mesh = unreal.load_asset(row['content_path'])
assert mesh and mesh.get_path_name() == prop['mesh']
assert mesh.get_num_lods() == 3 and not mesh.get_editor_property('nanite_settings').enabled
sizes = list(editor.get_lod_screen_sizes(mesh))
assert all(abs(a-b) < .00001 for a,b in zip(sizes, row['lod_screen_sizes'], strict=True))
hull = mesh.get_editor_property('body_setup').get_editor_property('agg_geom')
assert hull.export_text() == type(hull)().export_text()
materials = [unreal.load_asset(spec['materials'][k]['package']) for k in row['materials']]
assert all(m and mesh.get_material(i) == m for i, m in enumerate(materials))
levels = []
for i, count in enumerate(row['triangles_per_lod']):
    desc = mesh.get_static_mesh_description(i)
    assert mesh.get_num_triangles(i) == desc.get_triangle_count() == count
    assert mesh.get_num_sections(i) == 2
    assert [editor.get_lod_material_slot(mesh, i, j) for j in range(2)] == [0, 1]
    pts = [desc.get_vertex_position(unreal.VertexID(j)) for j in range(desc.get_vertex_count())]
    head = max((p for p in pts if p.y > 20), key=lambda p:p.z)
    gap = prop['socket_cm'][2] - head.z
    assert 1 < gap < 1.8 and abs(head.y - prop['socket_cm'][1]) < 1
    assert abs(max(p.z for p in pts)-95.1) < .02
    assert abs(min(p.y for p in pts)+.85) < .02
    levels.append(dict(triangles=count, wick_gap_cm=gap))
fire = unreal.load_asset(env['torch_flame_material'])
assert isinstance(fire, unreal.Material)
assert fire.get_editor_property('blend_mode') == unreal.BlendMode.BLEND_TRANSLUCENT
assert fire.get_editor_property('shading_model') == unreal.MaterialShadingModel.MSM_UNLIT
assert fire.get_editor_property('two_sided')
for key in ('MP_EMISSIVE_COLOR', 'MP_OPACITY', 'MP_WORLD_POSITION_OFFSET'):
    assert unreal.MaterialEditingLibrary.get_material_property_input_node(fire, getattr(unreal.MaterialProperty, key))
report = dict(lods=levels, screens=sizes, materials=[m.get_path_name() for m in materials], flame=fire.get_path_name())
(root/'Saved/TorchIron.json').write_text(json.dumps(report,indent=2))
unreal.log('TORCH IRON VERIFIED')
