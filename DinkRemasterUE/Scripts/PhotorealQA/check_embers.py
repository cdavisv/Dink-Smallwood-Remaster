"""Read the saved hearth insert and its packed material in a fresh commandlet."""
import json
from pathlib import Path
import sys
import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
sys.path.insert(0, str(ROOT/'Scripts'))
from checked_oak_mesh import limits

kit = ROOT/'SourceAssets/Art/Stonebrook/Refinements/Embers'
spec = json.loads((kit/'art_manifest.json').read_text())
name, = spec['assets']
row = spec['assets'][name]
mesh = unreal.load_asset(row['content_path'])
key, = row['materials']
material = unreal.load_asset('/Game/Dink/Materials/Embers/'+key)
assert mesh.get_material(0) == material and material.get_name() == key
assert not mesh.get_editor_property('nanite_settings').enabled
body = mesh.get_editor_property('body_setup')
hull = body.get_editor_property('agg_geom')
assert hull.export_text() == type(hull)().export_text()
assert body.get_editor_property('collision_trace_flag') == unreal.CollisionTraceFlag.CTF_USE_DEFAULT
editor = unreal.get_default_object(unreal.StaticMeshEditorSubsystem)
sizes = list(editor.get_lod_screen_sizes(mesh))
assert mesh.get_num_lods() == len(sizes) == 3
assert all(abs(a-b)<.00001 for a,b in zip(sizes,row['lod_screen_sizes']))
counts = [mesh.get_num_triangles(i) for i in range(3)]
assert counts == row['triangles_per_lod'], counts
for i,n in enumerate(counts):
    assert mesh.get_static_mesh_description(i).get_triangle_count() == n
    assert mesh.get_num_sections(i) == 1 and editor.get_lod_material_slot(mesh,i,0) == 0
bounds = limits(mesh)
for a,b,m in zip(*bounds,row['dimensions_m']):
    assert abs(b-a-100*m)<.01, bounds
edit = unreal.MaterialEditingLibrary
glow = edit.get_material_property_input_node(material,unreal.MaterialProperty.MP_EMISSIVE_COLOR)
assert isinstance(glow,unreal.MaterialExpressionMultiply)
maps = spec['materials'][key]['textures']
for channel,file in maps.items():
    tex = unreal.load_asset('/Game/Dink/Textures/Embers/'+Path(file).stem)
    assert tex.blueprint_get_size_x() == tex.blueprint_get_size_y() == 2048
    assert tex.get_editor_property('srgb') == (channel=='BC')
    if channel=='N':
        assert tex.get_editor_property('flip_green_channel')
        assert tex.get_editor_property('compression_settings') == unreal.TextureCompressionSettings.TC_NORMALMAP
    if channel=='ORM':
        assert not tex.get_editor_property('compression_no_alpha')
        assert tex.get_editor_property('compression_settings') == unreal.TextureCompressionSettings.TC_MASKS
proof = dict(mesh=row['content_path'],limits_cm=bounds,material=key,collision=hull.export_text(),
             lod_triangles=counts,lod_screen_sizes=sizes)
(ROOT/'Saved/Embers.json').write_text(json.dumps(proof,indent=2))
unreal.log('EMBERS VERIFIED')
