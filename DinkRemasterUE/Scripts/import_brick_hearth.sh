#!/usr/bin/env bash
# Import the shared brick hearth without regenerating the hand-authored room layouts.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export DINK_ART_SOURCE="$PWD/SourceAssets/Art/Stonebrook/Refinements/BrickHearth"
export DINK_ART_MATERIAL_FOLDER=/Game/Dink/Materials/BrickHearth
export DINK_ART_TEXTURE_FOLDER=/Game/Dink/Textures/BrickHearth
export DINK_ART_INSTANCED_USAGE=1
layout=$(mktemp --suffix=.json)
out=brick_hearth_import_$$
trap 'rm -f "$layout" "Content/Dink/Data/Art/$out.json"' EXIT
echo '{"screen":70,"elements":[],"replacements":[]}' > "$layout"
DINK_ART_LAYOUT="$layout" DINK_ART_OUTPUT_NAME="$out" DINK_ART_LOG_SUFFIX=_brick_hearth \
  bash Scripts/import_stonebrook_art.sh
python3 -I "$DINK_ART_SOURCE/portable.py"
