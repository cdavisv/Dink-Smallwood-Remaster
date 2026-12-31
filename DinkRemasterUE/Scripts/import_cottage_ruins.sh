#!/usr/bin/env bash
# Import the exterior debris for the burnt cottage. Keep the live roofs, room and characters.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export DINK_ART_SOURCE="$PWD/SourceAssets/Art/StonebrookRuins"
export DINK_ART_MATERIAL_FOLDER=/Game/Dink/Materials/StonebrookRuins
export DINK_ART_TEXTURE_FOLDER=/Game/Dink/Textures/StonebrookRuins
spec=$(mktemp "$DINK_ART_SOURCE/.exterior-XXXXXX.json")
export DINK_ART_MANIFEST="${spec##*/}"
export DINK_ART_LAYOUT=$(mktemp --suffix=.json)
export DINK_ART_OUTPUT_NAME=cottage_debris_$$
trap 'rm -f "$spec" "$DINK_ART_LAYOUT" "Content/Dink/Data/Art/$DINK_ART_OUTPUT_NAME.json"' EXIT
python3 -I - <<'PY'
from pathlib import Path
import json
import os

source = Path(os.environ['DINK_ART_SOURCE'])
spec = json.loads((source / 'ruins_manifest.json').read_text())
names = ['SM_Door_Cottage_Fallen_01', 'SM_Debris_AshPile_Large_01', 'SM_Debris_AshPile_Small_01']
names.extend('SM_Decal_Scorch_Ground_' + size for size in ('1m5_01', '2m_01', '2m_02', '3m_01'))
spec['assets'] = {name:spec['assets'][name] for name in names}
used = {m for a in spec['assets'].values() for m in a['materials']}
spec['materials'] = {name:spec['materials'][name] for name in sorted(used)}
# Cold ash has no emissive contribution. Leave the burning state's E map in the source kit.
del spec['materials']['MI_Ruin_AshEmber']['textures']['E']
spec['materials']['MI_Ruin_ScorchGround'].update(masked=True, preserve_alpha_coverage=True)
for a in spec['assets'].values():
    a.update(nanite=False, import_normals=True, lod_screen_sizes=[1., .17, .065])
(source / os.environ['DINK_ART_MANIFEST']).write_text(json.dumps(spec))
Path(os.environ['DINK_ART_LAYOUT']).write_text(json.dumps(dict(screen=439, elements=[], replacements=[])))
PY
DINK_ART_LOG_SUFFIX=_cottage_ruins bash Scripts/import_stonebrook_art.sh
