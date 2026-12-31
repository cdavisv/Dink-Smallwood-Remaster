#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "${BASH_SOURCE[0]}")/.."
UE_ROOT="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}"
mkdir -p Saved/Logs
log=Saved/Logs/check_brick_hearth.log
env -u DISPLAY -u WAYLAND_DISPLAY "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd" \
    "$PWD/DinkRemaster.uproject" -run=pythonscript -script="$PWD/Scripts/PhotorealQA/check_brick_hearth.py" \
    -nullrhi -unattended -nocrashreports -nosplash -nopause -nosound -stdout -FullStdOutLogOutput >"$log" 2>&1 \
    || { grep -m 16 'Error:' "$log"; exit 1; }
grep 'LogPython: BRICK HEARTH VERIFIED' "$log"
