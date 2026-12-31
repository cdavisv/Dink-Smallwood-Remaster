"""Rebuild the trough and wheelbarrow in the assembled Stonebrook farm kit."""
import sys
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from finish_tools import common, library_material, publish, read, update_geometry
from yard_joinery import Joinery, trough, barrow

TROUGH = 'SM_WaterTrough_Oak_01'
BARROW = 'SM_Wheelbarrow_Oak_01'
WATER = 'MI_Fields_StreamWater'
IRON = 'MI_S440_WornIron'
OAK = 'MI_S440_WorkedOak'


def assemble():
    manifest = read('art_manifest.json')
    blend = ROOT / manifest['source']
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    source = read('../StonebrookFields/art_manifest.json')['materials'][WATER]
    maps = {key: '../StonebrookFields/' + path for key, path in source['textures'].items()}
    # Shallow water shares the field texture set. Two ripples from the
    # environment library cross the slower wave in the runtime material.
    water = library_material(manifest, WATER, maps, 'Textures/StonebrookFields', .15, 1.52,
                             base_tint=[6.3, 4.3, 3.9], uv_pan_speed=[.013, .003], specular=.255,
                             basin=dict(normal_map='/Game/Dink/Textures/Environment/T_Env_WaterNormal',
                                        waves=[[2.13, .034, -.014], [4.87, -.021, .063]],
                                        scatter=[.0028, .0067, .0075], absorb=[.041, .022, .018]))
    # The Blender preview has one normal strength. The runtime normal uses three slopes.
    manifest['materials'][WATER].pop('normal_strength')
    iron = library_material(manifest, IRON, manifest['materials']['MI_Stonebrook_WroughtIron']['textures'],
                            'Textures/Stonebrook440', .63, 3.8, base_tint=[6.5, 7.3, 8.5])
    grain = read('../SharedMaterials/manifest.json')['materials']['OakLonggrain2m']
    maps = {k: '../SharedMaterials/' + row['file'] for k, row in grain['textures'].items()}
    oak = library_material(manifest, OAK, maps, 'Materials/Shared/Textures', .98, 2.45, wear_uv1=True,
                           notes='Shared long grain. UV1 U carries weathering and handling.')
    # The file paths remain canonical. Give Blender and glTF the same
    # texture names as the installed Unreal packages.
    for material in (oak, iron, water):
        for node in material.node_tree.nodes:
            if node.type == 'TEX_IMAGE':
                node.image.name = Path(node.image.filepath).stem
    shared = [oak, iron]
    by_name = {a.name: a for a in common.find_assets()}
    changed = []
    for name, build, mats, description in [
            (TROUGH, trough, shared + [water], 'Watertight oak trough with folded iron bands and a separate water surface'),
            (BARROW, barrow, shared, 'Splayed oak wheelbarrow with a spoked wheel, iron tyre and turned handles')]:
        if name == BARROW and '--trough-only' in sys.argv:
            continue
        asset, row = by_name[name], manifest['assets'][name]
        changed.append(asset)
        if name == TROUGH:
            # Single Layer Water requires conventional static mesh sections.
            asset.coll['dink_nanite'] = 'no'
            row['nanite'] = False
        if len(asset.renders) != 3:
            raise ValueError(name)
        layout = {}
        for i, obj in enumerate(asset.renders):
            if obj.name != f'{name}_LOD{i}':
                raise ValueError(obj.name)
            builder = Joinery(i)
            build(builder)
            builder.install(obj, mats, row['dimensions_m'], layout)
        asset.coll['dink_source'] = description + '. Original geometry in yard_joinery.py. Shared Stonebrook materials.'
        row['description'] = description
        row['materials'] = [mat.name for mat in mats]
        row.pop('bake', None)
        manifest['materials'].pop('MI_S440_' + name[3:], None)
        update_geometry(manifest, asset)
    publish(manifest, changed, blend, shared_maps=True)


if __name__ == '__main__':
    assemble()
