#!/usr/bin/env bash
# Import the shared joinery material and all four shelf models.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export DINK_ART_SOURCE="$PWD/SourceAssets/Art/ShopShelves"
export DINK_ART_MATERIAL_FOLDER=/Game/Dink/Materials/ShopShelves DINK_ART_TEXTURE_FOLDER=/Game/Dink/Textures/ShopShelves DINK_ART_INSTANCED_USAGE=1
layout=$(mktemp --suffix=.json)
out=shop_shelves_import_$$
trap 'rm -f "$layout" "Content/Dink/Data/Art/$out.json"' EXIT
echo '{"screen":440,"elements":[],"replacements":[]}' > "$layout"
DINK_ART_LAYOUT="$layout" DINK_ART_OUTPUT_NAME="$out" DINK_ART_LOG_SUFFIX=_shop_shelves \
  bash Scripts/import_stonebrook_art.sh
