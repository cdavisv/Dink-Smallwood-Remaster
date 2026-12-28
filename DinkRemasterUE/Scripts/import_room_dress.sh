#!/usr/bin/env bash
# Interior dressing import (Scripts/import_room_dress.py). Re-runnable. Run through the Unreal queue.
set -uo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UE_ROOT="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}"
LOG="$PROJECT_DIR/Saved/Logs/import_room_dress.log"
mkdir -p "$PROJECT_DIR/Saved/Logs"
env -u DISPLAY -u WAYLAND_DISPLAY "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd" \
  "$PROJECT_DIR/DinkRemaster.uproject" -run=pythonscript -script="$PROJECT_DIR/Scripts/import_room_dress.py" \
  -nullrhi -unattended -nocrashreports -nosplash -nopause -nosound -stdout -FullStdOutLogOutput >"$LOG" 2>&1
rc=$?
if [[ $rc -eq 0 ]] && grep -q 'DINK ROOM DRESS IMPORT OK' "$LOG"; then
  grep 'DINK ROOM DRESS IMPORT OK' "$LOG" | tail -1 | sed 's/^.*DINK ROOM/DINK ROOM/'
else
  echo "ROOM DRESS IMPORT FAILED (exit $rc): $LOG"; grep 'LogPython: Error' "$LOG" | head -14; exit 1
fi
