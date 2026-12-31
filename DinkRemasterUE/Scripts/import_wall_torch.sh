#!/usr/bin/env bash
set -eu
project=$(cd "$(dirname "$0")/.." && pwd)
ue="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}"
log=$project/Saved/Logs/import_wall_torch.log
mkdir -p "$project/Saved/Logs"
env -u DISPLAY -u WAYLAND_DISPLAY "$ue/Engine/Binaries/Linux/UnrealEditor-Cmd" \
    "$project/DinkRemaster.uproject" -run=pythonscript -script="$project/Scripts/import_wall_torch.py" \
    -nullrhi -unattended -nocrashreports -nosplash -nopause -nosound -stdout -FullStdOutLogOutput >"$log" 2>&1 || {
    tail -40 "$log"
    exit 1
}
grep 'DINK WALL TORCH OK' "$log"
