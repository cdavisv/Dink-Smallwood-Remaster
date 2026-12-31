"""Read lantern supports back from the saved packages in a fresh Unreal process."""
import json
from pathlib import Path
import unreal

root = Path(unreal.Paths.convert_relative_path_to_full(unreal.Paths.project_dir()))
kit = root/'SourceAssets/Art/Stonebrook/Refinements/LanternIron'
spec = json.loads((kit/'art_manifest.json').read_text())
env = json.loads((root/'Content/Dink/Data/Environment/environment.json').read_text())
props = env['indoor']['props']
iron = unreal.load_asset(spec['materials']['MI_S440_WornIron']['package'])
editor = unreal.get_default_object(unreal.StaticMeshEditorSubsystem)
report = {}
for name, row in spec['assets'].items():
    mount = props['lantern_'+name.split('_')[-1].lower()]
    mesh = unreal.load_asset(row['content_path'])
    assert mesh and mesh.get_path_name() == mount['mesh']
    assert mesh.get_material(0) == iron and iron
    assert mesh.get_num_lods() == 3 and not mesh.get_editor_property('nanite_settings').enabled
    sizes = list(editor.get_lod_screen_sizes(mesh))
    assert all(abs(a-b) < .00001 for a,b in zip(sizes, row['lod_screen_sizes'], strict=True))
    body = mesh.get_editor_property('body_setup')
    hull = body.get_editor_property('agg_geom')
    assert hull.export_text() == type(hull)().export_text()
    levels = []
    for i, count in enumerate(row['triangles_per_lod']):
        desc = mesh.get_static_mesh_description(i)
        assert mesh.get_num_triangles(i) == desc.get_triangle_count() == count
        assert mesh.get_num_sections(i) == 1 and editor.get_lod_material_slot(mesh, i, 0) == 0
        pts = [desc.get_vertex_position(unreal.VertexID(j)) for j in range(desc.get_vertex_count())]
        lo, hi = min(p.z for p in pts), max(p.z for p in pts)
        assert abs(lo + 1.56) < .01 and abs(hi - mount['mount_cm'] - .45) < .01
        levels.append(dict(z_cm=[lo,hi], triangles=count))
    report[name] = dict(lods=levels, screens=sizes, material=iron.get_path_name())
assert len(report) == 3
(root/'Saved/LanternIron.json').write_text(json.dumps(report,indent=2))
unreal.log('LANTERN IRON VERIFIED')
