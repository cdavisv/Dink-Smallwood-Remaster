#!/usr/bin/env bash
# Visual fragments in the burnt room. Reuse the exterior's charred oak.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export DINK_ART_SOURCE="$PWD/SourceAssets/Art/CottageDebris"
export DINK_ART_MATERIAL_FOLDER=/Game/Dink/Materials/StonebrookRuins
export DINK_ART_TEXTURE_FOLDER=/Game/Dink/Textures/StonebrookRuins
layout=$(mktemp --suffix=.json)
out=cottage_fragments_$$
trap 'rm -f "$layout" "Content/Dink/Data/Art/$out.json"' EXIT
echo '{"screen":1,"elements":[],"replacements":[]}' > "$layout"
DINK_ART_LAYOUT="$layout" DINK_ART_OUTPUT_NAME="$out" DINK_ART_LOG_SUFFIX=_cottage_fragments \
  bash Scripts/import_stonebrook_art.sh
