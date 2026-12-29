#!/bin/bash
# The girl (NPC/Girl): a child made from the maiden's assembled file (girl_build.py). Blender on the CPU (DINK_CPU=1 PR_CPU=1).
#   run_girl.sh        after run_maiden.sh body (the maiden's SK_Maiden_Photoreal.blend is the input)
set -e
cd "$(dirname "$0")"; CH=$(cd .. && pwd); G=$CH/NPC/Girl
f() { "$@" 2>&1 | grep -E '^\[PR\]|Error|Traceback|line [0-9]+|EXPORT|VALIDATION error|manifest|girl' | cut -c1-300; return 0; }
f python3 -I girl_build.py dress
f python3 -I girl_build.py gear
f python3 -I girl_posy.py tex      # willow, linen, petals and leaves in the right half of her gear set
f python3 -I girl_kerchief.py tex      # the olive cloth, a free rectangle of her gear set
python3 -I fill_gutter.py "$G/Textures"      # no grey between the pieces of a colour map
f blender -b -t 4 "$CH/NPC/Maiden/SK_Maiden_Photoreal.blend" --python girl_build.py
f blender -b -t 4 "$G/SK_Girl_Photoreal.blend" --python girl_props.py      # her flowers and basket (faces of the Gear slot, rigid on the hands)
f blender -b -t 4 "$G/SK_Girl_Photoreal.blend" --python-exit-code 1 --python girl_kerchief.py      # her kerchief (faces of the Gear slot on the head)
f blender -b -t 4 "$G/SK_Girl_Photoreal.blend" --python export_char.py -- "$G/Export" "$G/export_report.json" character_humanoid
f python3 -I girl_build.py manifest
echo "GIRL_DONE $(date +%T)"
