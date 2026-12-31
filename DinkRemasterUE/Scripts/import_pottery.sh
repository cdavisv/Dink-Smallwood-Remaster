#!/usr/bin/env bash
# The family rows place the vessels. This import only supplies the tableware.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export DINK_ART_SOURCE="$PWD/SourceAssets/Art/Pottery"
export DINK_ART_MATERIAL_FOLDER=/Game/Dink/Materials/Pottery DINK_ART_TEXTURE_FOLDER=/Game/Dink/Textures/Pottery DINK_ART_INSTANCED_USAGE=1
layout=$(mktemp --suffix=.json)
out=pottery_import_$$
trap 'rm -f "$layout" "Content/Dink/Data/Art/$out.json"' EXIT
echo '{"screen":440,"elements":[],"replacements":[]}' > "$layout"
DINK_ART_LAYOUT="$layout" DINK_ART_OUTPUT_NAME="$out" DINK_ART_LOG_SUFFIX=_pottery \
  bash Scripts/import_stonebrook_art.sh
