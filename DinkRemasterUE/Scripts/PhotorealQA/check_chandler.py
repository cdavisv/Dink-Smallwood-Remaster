"""Read saved Unreal packages in a fresh commandlet after the chandler import."""
from pathlib import Path
import json
import sys

import unreal

ROOT = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
sys.path.insert(0, str(ROOT/'Scripts'))
from checked_oak_mesh import verify

kit = ROOT/'SourceAssets/Art/Stonebrook/Refinements/Chandler'
spec = json.loads((kit/'art_manifest.json').read_text())
name, = spec['assets']
row = spec['assets'][name]
original = unreal.load_asset('/Game/Dink/Photoreal/Props/' + name)
mesh = unreal.load_asset(row['content_path'])
slots = {key: unreal.load_asset(data.get('package', '/Game/Dink/Materials/Chandler/'+key))
         for key, data in spec['materials'].items()}
proof = verify(mesh, original, dict(row, render_only=True), slots)
alternate = unreal.load_asset("/Game/Dink/Photoreal/Props/SM_Prop_Candle_Holder_01")
verify(mesh, alternate, dict(row, render_only=True), slots)
editor = unreal.get_default_object(unreal.StaticMeshEditorSubsystem)
sizes = list(editor.get_lod_screen_sizes(mesh))
assert len(sizes) == 3 and sizes == list(editor.get_lod_screen_sizes(original))
assert sizes == list(editor.get_lod_screen_sizes(alternate))
assert all(abs(a-b)<.00001 for a,b in zip(sizes,row['lod_screen_sizes']))
counts = [mesh.get_num_triangles(i) for i in range(3)]
assert counts == row['triangles_per_lod'], counts
for i in range(3):
    assert mesh.get_static_mesh_description(i).get_triangle_count() == counts[i]
    assert mesh.get_num_sections(i) == 2
    indices = [editor.get_lod_material_slot(mesh, i, section) for section in range(2)]
    assert [mesh.get_material(j).get_name() for j in indices] == row["materials"]
for channel, file in spec['materials']['MI_Chandler_Tallow']['textures'].items():
    tex = unreal.load_asset('/Game/Dink/Textures/Chandler/'+Path(file).stem)
    assert tex.blueprint_get_size_x() == tex.blueprint_get_size_y() == 1024
    assert tex.get_editor_property('srgb') == (channel == 'BC')
    if channel=='N':
        assert tex.get_editor_property('flip_green_channel')
        assert tex.get_editor_property('compression_settings') == unreal.TextureCompressionSettings.TC_NORMALMAP
    if channel=='ORM':
        assert tex.get_editor_property('compression_settings') == unreal.TextureCompressionSettings.TC_MASKS
proof.update(lod_triangles=counts, lod_screen_sizes=sizes)
(ROOT/'Saved/Chandler.json').write_text(json.dumps(proof,indent=2))
unreal.log('CHANDLER VERIFIED')
