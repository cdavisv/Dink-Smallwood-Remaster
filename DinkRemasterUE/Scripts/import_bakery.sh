#!/usr/bin/env bash
# Supply the dish and the pastry material. Keep both original layouts intact.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export DINK_ART_SOURCE="$PWD/SourceAssets/Art/Stonebrook/Refinements/Bakery"
export DINK_ART_MATERIAL_FOLDER=/Game/Dink/Materials/Bakery
export DINK_ART_TEXTURE_FOLDER=/Game/Dink/Textures/Bakery
export DINK_ART_INSTANCED_USAGE=1
layout=$(mktemp --suffix=.json)
out=bakery_import_$$
trap 'rm -f "$layout" "Content/Dink/Data/Art/$out.json"' EXIT
echo '{"screen":70,"elements":[],"replacements":[]}' > "$layout"
DINK_ART_LAYOUT="$layout" DINK_ART_OUTPUT_NAME="$out" DINK_ART_LOG_SUFFIX=_bakery \
  bash Scripts/import_stonebrook_art.sh
python3 -I "$DINK_ART_SOURCE/portable.py"
