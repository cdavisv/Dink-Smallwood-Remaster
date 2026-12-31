#!/usr/bin/env bash
# Import the torch shield without regenerating the hand-authored room layouts.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export DINK_ART_SOURCE="$PWD/SourceAssets/Art/PhotorealPass/Props/TorchIron"
export DINK_ART_MATERIAL_FOLDER=/Game/Dink/Materials/TorchIron
export DINK_ART_TEXTURE_FOLDER=/Game/Dink/Textures/TorchIron
export DINK_ART_INSTANCED_USAGE=1
layout=$(mktemp --suffix=.json)
out=torch_iron_import_$$
trap 'rm -f "$layout" "Content/Dink/Data/Art/$out.json"' EXIT
echo '{"screen":73,"elements":[],"replacements":[]}' > "$layout"
DINK_ART_LAYOUT="$layout" DINK_ART_OUTPUT_NAME="$out" DINK_ART_LOG_SUFFIX=_torch_iron \
  bash Scripts/import_stonebrook_art.sh
python3 -I - "$DINK_ART_SOURCE" <<'PY'
from pathlib import Path
import sys
sys.path.insert(0, 'SourceAssets/Art/Stonebrook/Refinements/LanternIron')
from portable import clean
clean(Path(sys.argv[1])/'TorchIron.blend')
clean(Path('Content/Dink/Kits/TorchIron/SM_Torch_Wall_Iron.uasset'))
PY
