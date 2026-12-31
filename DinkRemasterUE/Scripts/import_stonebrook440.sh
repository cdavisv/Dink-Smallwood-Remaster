#!/usr/bin/env bash
# Import the Stonebrook440 kit (SourceAssets/Art/Stonebrook440: the two-storey house and its yard props) into
# /Game/Dink/Kits/Stonebrook440 with Scripts/import_stonebrook_art.py. Meshes, materials and textures only: the kit's own
# layout (layout_440.json) asks for authored collision on screen 440 and is NOT published; the house and the yard are placed
# by Scripts/assemble_structures.py (structure_sets.json), which leaves the 1997 hardness as it is. Re-runnable. One Unreal step.
set -uo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
SRC="$PROJECT_DIR/SourceAssets/Art/Stonebrook440"
python3 -I - "$SRC" <<'PY' || exit 2
import json, os, sys
src = sys.argv[1]
m = json.load(open(src + '/art_manifest.json'))
for name, a in m['assets'].items():      # the importer's field names
    a['class'] = {'building': 'building', 'prop': 'prop', 'prop_small': 'prop_small'}.get(a.get('cls'), 'prop')
    a['collision_mode'] = 'complex'
# Use the same graphs as the material-only import.
for finish in ('Thatch', 'Rubble', 'WeatheredOak', 'LeadedGlass'):
    m['materials']['MI_S440_' + finish]['house_finish'] = finish
wood, tools, block, yard, straw, water, upright = [os.environ.get('DINK_440_' + key + '_ONLY') == '1'
                           for key in ('WOODPILE', 'TOOLS', 'BLOCK', 'YARD', 'STRAW', 'WATER', 'UPRIGHT')]
if sum((wood, tools, block, yard, straw, water, upright)) > 1:
    raise ValueError('Choose only one 440 subset')
if upright:
    names = [f'SM_{kind}_Ash_01' for kind in ('Pitchfork', 'Scythe', 'Hoe', 'Shovel')]
    m['assets'] = {name: m['assets'][name] for name in names}
    if any(row['materials'] != ['MI_S440_HandTools'] for row in m['assets'].values()):
        raise ValueError('Rebuild the upright tools with finish_upright.py first')
    m['materials'] = {'MI_S440_HandTools': dict(m['materials']['MI_S440_HandTools'], reuse_existing=True)}
elif wood or block or yard or straw or water:
    if water:
        names = ['SM_WaterTrough_Oak_01']
    elif straw:
        names = ['SM_HayBale_01']
    elif yard:
        names = ['SM_WaterTrough_Oak_01', 'SM_Wheelbarrow_Oak_01']
    else:
        names = ['SM_ChoppingBlock_Axe_01' if block else 'SM_Woodpile_Split_01']
    m['assets'] = {name: m['assets'][name] for name in names}
    m['materials'] = {key: dict(m['materials'][key], reuse_existing=block or (water and key != 'MI_Fields_StreamWater'))
                      for asset in m['assets'].values() for key in asset['materials']}
elif tools:
    names = ['SM_Axe_Felling_01', 'SM_Hatchet_01', 'SM_Tongs_Iron_01']
    m['assets'] = {name:m['assets'][name] for name in names}
    m['materials'] = {'MI_S440_HandTools':m['materials']['MI_S440_HandTools']}
json.dump(m, open(src + '/import_manifest.json', 'w'), indent=1)
json.dump({'schema': 'dink-art/1', 'screen': 440, 'replacements': [], 'elements': [], 'hide_origins': [], 'hide_screen_visuals': [],
           'authored_collision_screens': []}, open(src + '/import_layout.json', 'w'), indent=1)
PY
DINK_ART_SOURCE="$SRC" DINK_ART_MANIFEST=import_manifest.json DINK_ART_LAYOUT=import_layout.json DINK_ART_OUTPUT_NAME=stonebrook440_import \
DINK_ART_INSTANCED_USAGE=1 DINK_ART_MATERIAL_FOLDER=/Game/Dink/Materials/Stonebrook440 DINK_ART_TEXTURE_FOLDER=/Game/Dink/Textures/Stonebrook440 DINK_ART_LOG_SUFFIX=_440 \
  "$PROJECT_DIR/Scripts/import_stonebrook_art.sh"
rc=$?
# the importer always writes a runtime manifest; this kit has none (see above)
for generated in "$PROJECT_DIR/Content/Dink/Data/Art/stonebrook440_import.json" "$SRC/import_manifest.json" "$SRC/import_layout.json"; do
  if [[ -f "$generated" ]]; then unlink "$generated"; fi
done
exit $rc
