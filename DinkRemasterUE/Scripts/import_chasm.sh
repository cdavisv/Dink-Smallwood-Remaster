#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p Saved/Logs
log=Saved/Logs/import_chasm.log
env -u DISPLAY -u WAYLAND_DISPLAY "${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}/Engine/Binaries/Linux/UnrealEditor-Cmd" \
    "$PWD/DinkRemaster.uproject" -run=pythonscript -script="$PWD/Scripts/import_chasm.py" \
    -nullrhi -unattended -nocrashreports -nosplash -nopause -nosound -stdout -FullStdOutLogOutput >"$log" 2>&1
grep 'DINK CHASM IMPORT OK:' "$log"
