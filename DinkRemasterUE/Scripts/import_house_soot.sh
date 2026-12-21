#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
mkdir -p Saved/Logs
log=Saved/Logs/import_house_soot.log
env -u DISPLAY -u WAYLAND_DISPLAY "${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}/Engine/Binaries/Linux/UnrealEditor-Cmd" \
    "$PWD/DinkRemaster.uproject" -run=pythonscript -script="$PWD/Scripts/import_house_soot.py" \
    -nullrhi -unattended -nocrashreports -nosplash -nopause -nosound -stdout -FullStdOutLogOutput >"$log" 2>&1
grep 'DINK HOUSE SOOT IMPORT OK:' "$log"
