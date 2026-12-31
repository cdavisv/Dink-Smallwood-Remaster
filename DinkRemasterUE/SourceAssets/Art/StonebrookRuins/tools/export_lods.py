"""Export one FBX per LOD for every ruin asset (Unreal explicit import_lod path).

The companion exporter (dink.py export_ue) writes the _LOD0.._LOD2 siblings into one FBX; the
Stonebrook import notes record that Unreal merges such siblings instead of building a LOD chain.
Like StonebrookExterior/export_foliage_lods.py this writes Export/.../<Asset>_LOD<n>.fbx: one render
mesh per file, UCX hulls and SOCKET_ empties only in LOD0.  Same FBX settings as export_ue
(FBX_SCALE_ALL, apply_unit_scale=True, Z up, -Y forward).  Does not change source meshes.

    blender -b --factory-startup -t 3 -P export_lods.py
"""
import bpy, json, os, sys
from pathlib import Path
from types import SimpleNamespace

HERE = Path(__file__).resolve().parent
KIT = HERE.parent; UE = KIT.parents[2]
for cand in [UE.parent / 'tools/blender', UE.parent / 'Dink-Smallwood-Remaster/tools/blender']:
    if (cand / 'dinkasset').exists():
        sys.path.insert(0, str(cand)); break
from dinkasset import common, export_ue, fbxparse
from dinkasset import conventions as C


def unwrap_scorch_edges(mesh):
    """Give the masked slab a narrow return into its own quadrant along each edge.

    Top and bottom use the same planar projection in the source blend. Along the
    vertical rim that leaves zero UV area and breaks MikkTSpace tangents.
    """
    uv = mesh.uv_layers.active.data
    center = [(min(l.uv[i] for l in uv) + max(l.uv[i] for l in uv)) / 2 for i in (0, 1)]
    for face in mesh.polygons:
        if abs(face.normal.z) > .5:
            continue
        axis = 0 if abs(face.normal.x) > abs(face.normal.y) else 1
        sign = 1 if face.normal[axis] > 0 else -1
        loops = face.loop_indices
        heights = [mesh.vertices[mesh.loops[k].vertex_index].co.z for k in loops]
        lo, hi = min(heights), max(heights)
        for k, height in zip(loops, heights):
            uv[k].uv[axis] = center[axis] + sign * (.249 - .005 * (hi - height) / (hi - lo))
    mesh.update()
    mesh.calc_loop_triangles()
    for tri in mesh.loop_triangles:
        a, b, c = (uv[k].uv for k in tri.loops)
        if abs((b - a).cross(c - a)) < 1e-9:
            raise ValueError(f'{mesh.name}: degenerate UV on {tri.index}')


bpy.ops.wm.open_mainfile(filepath=str(KIT / 'KIT_StonebrookRuins.blend'))
spec_path = KIT / 'ruins_manifest.json'; spec = json.loads(spec_path.read_text())
scorch_only = os.environ.get('DINK_SCORCH_ONLY') == '1'
prefix = 'SM_Decal_Scorch_Ground_'
report = []
for asset in common.find_assets():
    if scorch_only and not asset.name.startswith(prefix):
        continue
    validation = export_ue.validate.validate_scene(only=[asset.name])
    if validation['summary']['errors']:
        raise RuntimeError(f'validation failed: {asset.name}')
    folder = KIT / ('Export' + C.content_path(asset.cls_name, asset.name, 'StonebrookRuins').rsplit('/', 1)[0])
    folder.mkdir(parents=True, exist_ok=True)
    files = []
    with export_ue.unhidden(asset.all_objects()), common.at_origin(asset):
        for lod in range(3):
            render = bpy.data.objects[asset.name + '_LOD' + str(lod)]
            if asset.name.startswith(prefix):
                unwrap_scorch_edges(render.data)
            proxy = SimpleNamespace(renders=[render], collision=asset.collision if lod == 0 else [], armatures=[],
                                    sockets=asset.sockets if lod == 0 else [])
            target = folder / (asset.name + '_LOD' + str(lod) + '.fbx')
            export_ue.export_fbx(proxy, str(target), 'all', None)
            parsed = fbxparse.inspect(str(target))
            render_nodes = [k for k in parsed['models'] if not k.startswith('UCX_') and not k.startswith('SOCKET_')]
            if render_nodes != [render.name]:
                raise RuntimeError(f'{target.name}: unexpected render nodes {render_nodes}')
            ucx = [k for k in parsed['models'] if k.startswith('UCX_')]
            socks = [k for k in parsed['models'] if k.startswith('SOCKET_')]
            files.append(str(target.relative_to(KIT)))
            report.append({'asset': asset.name, 'lod': lod, 'file': str(target.relative_to(KIT)),
                           'render_nodes': render_nodes, 'ucx_nodes': len(ucx), 'socket_nodes': len(socks),
                           'unit_scale_factor': parsed.get('unit_scale_factor'),
                           'triangles': common.tri_count(render)})
    spec['assets'][asset.name]['lod_fbx'] = files
    spec['assets'][asset.name]['expected_lods'] = 3
if scorch_only:
    old = json.loads((KIT / 'lod_export.json').read_text())['files']
    updates = {a['file']: a for a in report}
    assert len(updates) == 12 and set(updates) == {a['file'] for a in old if a['asset'].startswith(prefix)}
    report = [updates.get(a['file'], a) for a in old]
else:
    spec_path.write_text(json.dumps(spec, indent=2) + '\n')
(KIT / 'lod_export.json').write_text(json.dumps({'passed': True, 'files': report}, indent=2) + '\n')
print('RUIN LOD FBX:', len(updates) if scorch_only else len(report), 'files')
