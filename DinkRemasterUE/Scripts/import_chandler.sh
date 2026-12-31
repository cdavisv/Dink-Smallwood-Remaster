#!/usr/bin/env bash
# Import the candle kit without regenerating the hand-authored room layouts.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export DINK_ART_SOURCE="$PWD/SourceAssets/Art/Stonebrook/Refinements/Chandler"
export DINK_ART_MATERIAL_FOLDER=/Game/Dink/Materials/Chandler
export DINK_ART_TEXTURE_FOLDER=/Game/Dink/Textures/Chandler
export DINK_ART_INSTANCED_USAGE=1
layout=$(mktemp --suffix=.json)
out=chandler_import_$$
trap 'rm -f "$layout" "Content/Dink/Data/Art/$out.json"' EXIT
echo '{"screen":70,"elements":[],"replacements":[]}' > "$layout"
DINK_ART_LAYOUT="$layout" DINK_ART_OUTPUT_NAME="$out" DINK_ART_LOG_SUFFIX=_chandler \
  bash Scripts/import_stonebrook_art.sh
python3 -I "$DINK_ART_SOURCE/portable.py"
