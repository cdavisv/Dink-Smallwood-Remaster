#!/usr/bin/env bash
# Rebuild the weathered straw material of the two-storey house (440, 618) alone: Scripts/import_thatch_weathering.py. One Unreal step.
set -uo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UE_ROOT="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}"
LOG="$PROJECT_DIR/Saved/Logs/import_thatch_weathering.log"
mkdir -p "$PROJECT_DIR/Saved/Logs"
env -u DISPLAY -u WAYLAND_DISPLAY "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd" \
  "$PROJECT_DIR/DinkRemaster.uproject" -run=pythonscript \
  -script="$PROJECT_DIR/Scripts/import_thatch_weathering.py" \
  -nullrhi -unattended -nocrashreports -nosplash -nopause -nosound -stdout -FullStdOutLogOutput >"$LOG" 2>&1
rc=$?
if [[ $rc -eq 0 ]] && grep -q 'DINK THATCH WEATHERING OK:' "$LOG"; then
  grep 'DINK THATCH WEATHERING OK:' "$LOG" | tail -1 | sed 's/^.*DINK THATCH/DINK THATCH/'
else
  echo "THATCH WEATHERING FAILED (exit $rc): $LOG"; grep -A8 'LogPython: Error\|Traceback' "$LOG" | head -30; exit 1
fi
