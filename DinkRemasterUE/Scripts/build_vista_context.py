#!/usr/bin/env python3
"""Build the cosmetic context manifest from the reviewed Blender compositions."""
import argparse
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from vista_import_support import sha, validate_bundle


def build(project):
    source = project / 'SourceAssets/Art/Stonebrook/InteriorVistaV3'
    _, proposal, bundle_sha = validate_bundle(source)
    revision = project / 'SourceAssets/Art/Stonebrook/InteriorVistaV4'
    additions_path = revision / 'additions.json'
    additions = json.loads(additions_path.read_text())
    if additions.get('base_scene_sha256') != sha(source / 'Stonebrook_InteriorVista_Candidate_V3.blend'):
        raise ValueError('Horizon composition references a different source scene')
    if additions.get('new_mesh_packages') != 0 or len(additions.get('instances', [])) != 43:
        raise ValueError('Unexpected horizon composition inventory')
    scene_sha = sha(revision / 'Stonebrook_HorizonV4.blend')
    additions_sha = sha(additions_path)
    receipt_path = revision / 'source-verification.json'
    if not receipt_path.is_file():
        raise ValueError('Run the V4 Blender source checker before building context Data')
    receipt = json.loads(receipt_path.read_text())
    if not isinstance(receipt, dict) or receipt.get('schema') != 'dink-vista-source-verification/2' or receipt.get('passed') is not True:
        raise ValueError('V4 source verification is missing or failed')
    if receipt.get('composition_scene_sha256') != scene_sha or receipt.get('composition_additions_sha256') != additions_sha:
        raise ValueError('V4 source verification is stale for scene/additions')
    if receipt.get('base_scene_sha256') != additions['base_scene_sha256'] or receipt.get('existing_mesh_objects') != 519 or receipt.get('existing_mesh_transform_geometry_uv_material_changes') != []:
        raise ValueError('V4 source verification does not preserve the 519-object baseline')
    names = sorted(row['name'] for row in additions['instances'])
    checked = receipt.get('checked_instances', [])
    if receipt.get('new_instance_count') != 43 or receipt.get('new_mesh_packages') != 0 or receipt.get('new_instances') != names or len(checked) != 43 or sorted(row.get('name', '') for row in checked) != names:
        raise ValueError('V4 source verification did not check all 43 additions')
    if receipt.get('missing_texture_references') != [] or receipt.get('all_texture_paths_project_relative') is not True:
        raise ValueError('V4 source verification has unresolved texture references')
    rows = []
    for index, placement in enumerate(proposal['instances'] + additions['instances']):
        if placement['collision'] is not False or placement['camera_occluder'] is not False:
            raise ValueError('Cosmetic context cannot own collision or camera policy')
        name = ('Vista_%03d_%s' % (index, placement['name']) if index < 316 else placement['name'])
        rows.append({'name': name, 'mesh': placement['asset_path_proposal'],
                     'world_cm': placement['world_cm_proposal'],
                     'rotation_deg': [0, placement['UE_yaw_deg'], 0],
                     'scale': placement['scale'], 'collision': False, 'camera_occluder': False})
    if len(rows) != 359 or len({row['name'] for row in rows}) != 359:
        raise ValueError('Unexpected or duplicate context instances')
    return {'schema': 'dink-art/1', 'screen': 1,
            'context': {'visibility': 'owner_screen_only', 'render_only': True},
            'elements': rows,
            'source_provenance': {'source_bundle_sha256': bundle_sha,
                'composition_source': str(revision.relative_to(project) / 'Stonebrook_HorizonV4.blend'),
                'composition_scene_sha256': scene_sha,
                'composition_additions_sha256': additions_sha}}


PINE = '/Game/Dink/Foliage/StonebrookFields/Refinements/SM_Pine_Stonebrook_V3.SM_Pine_Stonebrook_V3'

# The two photoreal pine variants spread much farther than the proxy trees.
# Keep their crowns clear of the south cottage and bed both root fans in
# the sloping ground. XY cm from the NW corner of room 1, Z cm, yaw, XY scale, Z scale.
# A height alone retains the original XY, yaw and scale.
WOODLAND = {
    'Vista_179_Vista_PineLayer_0': (-1305, 5295, 219.8, 18, 0.91, 0.91),
    'Vista_180_Vista_PineLayer_1': (-1705, 4660, 198.0, 138, 1.02, 1.02),
    'Vista_181_Vista_PineLayer_2': (1687, 5350, 205.0, -79, 0.94, 0.94),
    'Vista_182_Vista_PineLayer_3': (2052, 5505, 203.0, 163, 0.91, 0.91),
    'Vista_183_Vista_PineLayer_4': (234.3,),
    'Vista_184_Vista_PineLayer_5': (133.5,),
    'Vista_185_Vista_PineLayer_6': (-1715, 1180, 234.0, 68, 0.88, 0.88),
    'Vista_186_Vista_PineLayer_7': (227.3,),
    'Vista_231_Vista_Pine_0': (221.2,),
    'Vista_232_Vista_Pine_1': (-1475, 2815, 129.0, -125, 0.77, 0.77),
    'Vista_233_Vista_Pine_2': (-1825, 3405, 191.1, 29, 0.66, 0.66),
    'Vista_234_Vista_Pine_3': (2467, 5315, 241.0, -17, 0.8, 0.8),
    'Vista_235_Vista_Pine_4': (178.8,),
    'Vista_236_Vista_Pine_5': (4810, 4265, 127.5, 12, 0.92, 0.92),
    'Vista_237_Vista_Pine_6': (223.0,),
    'Vista_238_Vista_Pine_7': (143.4,),
    'Vista_239_Vista_Pine_8': (207.5,),
    'Vista_240_Vista_Pine_9': (3965, -465, 178.9, 27, 0.78, 0.78),
    'VistaV4_Woodland_00': (45, 5590, 77.4, 66, 0.48, 0.94),
    'VistaV4_Woodland_01': (-555, 5565, 93.1, 123, 0.53, 1.03),
    'VistaV4_Woodland_02': (1370, -375, 163.4, -17, 0.68, 0.68),
    'VistaV4_Woodland_03': (4685, -255, 139.1, -27, 0.83, 0.83),
    'VistaV4_Woodland_04': (1318, 5125, 112.3, 160, 0.46, 0.64),
    'VistaV4_Woodland_05': (1283, 4625, 26.0, 18, 0.48, 0.68),
    'VistaV4_Woodland_06': (4755, 3265, 117.3, -52, 0.91, 0.91),
    'VistaV4_Woodland_07': (2855, 4955, 147.2, -37, 0.99, 0.99),
}


def fit_woodland(rows, room):
    """Keep the approved proxy and the engine's existing foliage swaps."""
    pines = [r for r in rows if r['mesh'] == PINE]
    if len(pines) != len(WOODLAND) or {r['name'] for r in pines} != WOODLAND.keys():
        raise ValueError('Expected the 26 original vista pines')
    nw = room['corners']['nw']
    x0, y0 = (round(100 * m) for m in nw[:2])
    for row in pines:
        fit = WOODLAND[row['name']]
        if len(fit) == 1:
            row['world_cm'][2] = fit[0]
        else:
            x, y, z, yaw, width, height = fit
            row['world_cm'] = [x0 + x, y0 + y, z]
            row['rotation_deg'] = [0, yaw, 0]
            row['scale'] = [width, width, height]


def build_runtime(project):
    """Apply the current room layout, cottages, woodland and verge to the verified composition."""
    from world_scale_convert_art import convert_manifest
    from vista_verge import fit_lane, fit_verge

    manifest = build(project)
    # Screen 1 corners in metres in the source layout, before its 1.75 to
    # 2 m/tile conversion. The V3 doorway is at map pixel (303.5, 400).
    original = {'nw': [-1851.3391, 3918.4598], 'ne': [-1825.0891, 3918.4598],
                'sw': [-1851.3391, 3935.9598], 'se': [-1825.0891, 3935.9598]}
    screens = json.loads((project / 'ImportData/screens.json').read_text())['screens']
    room, = [s for s in screens if s['screen'] == 1]
    convert_manifest(manifest, {1: {'corners': original}}, {1: room}, dict(space=0, object=0, ratio=[]))

    # Use the intact fieldstone model directly. Only the playable house
    # on 439 participates in the vision-driven burning and ruin swaps.
    old = '/Game/Dink/Kits/StonebrookExterior/SM_Cottage_Stonebrook_01.SM_Cottage_Stonebrook_01'
    neighbours = [row for row in manifest['elements'] if row['mesh'] == old]
    if {r['name'] for r in neighbours} != {'Vista_174_Vista_Neighbor_East', 'Vista_175_Vista_Neighbor_SouthWest'}:
        raise ValueError('Expected the two original neighbouring cottages')
    for row in neighbours:
        row['mesh'] = '/Game/Dink/Photoreal/Structures/SM_Cottage_Stonebrook_PR.SM_Cottage_Stonebrook_PR'
        # The stone steps extend past the flat pads. Bed the bottom of the
        # apron below the lowest point of the underlying ground (-0.44 cm).
        row['world_cm'][2] = -1.35
    fit_woodland(manifest['elements'], room)
    fit_verge(project, manifest['elements'], room)
    fit_lane(manifest['elements'])
    return manifest


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, required=True,
                        help='Explicit destination, including a private QA manifest path')
    parser.add_argument('--check', action='store_true', help='Compare the destination without writing it')
    parser.add_argument('--runtime', action='store_true', help='Apply the current room scale, neighbours, woodland and verge')
    args = parser.parse_args()
    project = Path(__file__).resolve().parent.parent
    manifest = build_runtime(project) if args.runtime else build(project)
    if args.check:
        if json.loads(args.output.read_text()) != manifest:
            raise SystemExit('Context manifest differs from reviewed source compositions')
    else:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(manifest, indent=2) + '\n')
    print('VISTA CONTEXT OK: 359 render-only placements from reviewed Blender sources')


if __name__ == '__main__':
    main()
