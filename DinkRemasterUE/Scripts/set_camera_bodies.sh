#!/usr/bin/env bash
# Run Scripts/set_camera_bodies.py: the houses and castle walls get a body for the outdoor camera. One Unreal step.
set -uo pipefail
PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UE_ROOT="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}"
LOG="$PROJECT_DIR/Saved/Logs/set_camera_bodies.log"
mkdir -p "$PROJECT_DIR/Saved/Logs"
env -u DISPLAY -u WAYLAND_DISPLAY "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor-Cmd" \
  "$PROJECT_DIR/DinkRemaster.uproject" -run=pythonscript \
  -script="$PROJECT_DIR/Scripts/set_camera_bodies.py" \
  -nullrhi -unattended -nocrashreports -nosplash -nopause -nosound -stdout -FullStdOutLogOutput >"$LOG" 2>&1
rc=$?
if [[ $rc -eq 0 ]] && grep -q 'CAMERA BODIES OK:' "$LOG"; then
  grep 'CAMERA BODIES OK:' "$LOG" | tail -1 | sed 's/^.*CAMERA BODIES/CAMERA BODIES/'
else
  echo "CAMERA BODIES FAILED (exit $rc): $LOG"; grep -A8 'LogPython: Error\|Traceback' "$LOG" | head -30; exit 1
fi
