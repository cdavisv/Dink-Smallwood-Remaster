#!/usr/bin/env bash
# The family rows place the tools. This import only supplies the three meshes.
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
export DINK_ART_SOURCE="$PWD/SourceAssets/Art/FieldTools"
layout=$(mktemp --suffix=.json)
out=field_tools_import_$$
trap 'rm -f "$layout" "Content/Dink/Data/Art/$out.json"' EXIT
echo '{"screen":440,"elements":[],"replacements":[]}' > "$layout"
DINK_ART_LAYOUT="$layout" DINK_ART_OUTPUT_NAME="$out" DINK_ART_LOG_SUFFIX=_field_tools \
  bash Scripts/import_stonebrook_art.sh
