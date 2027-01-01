#!/usr/bin/env bash
# Usage: story_pictures.sh <chapter...>   e.g. story_pictures.sh Ch2Terris ChKSeth   (the names of Dink.Gameplay.Probe.*)
# Plays story chapters with the probe in the editor binary as a game (-game, offscreen Vulkan, no display, no input) and keeps a picture
# of every beat (screen change, music, menu, step) and of every few story seconds, to look through the whole game by eye.
# Pictures: Saved/StoryPictures/<chapter>/, log: Saved/StoryPictures/<chapter>.log. A chapter starts from the save of the one before it
# (Saved/SaveGames/probe_ch<N>.sav), so run them in order once. A run rewrites that chapter's save and Saved/Narrative trace; the
# reference traces are those of Scripts/test.sh, not of this.
# What is not a defect here: a room without its ceiling or Dink on water in the frame after the probe's own teleport, and grey
# textures while "Preparing ..." is on the screen (the editor still builds them).
# Env: UE_ROOT, PERIOD (story seconds between pictures, default 5), DINK_RESX, DINK_RESY, DINK_CAPTURE_TIMEOUT (seconds per chapter, default 1500).
P="$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)"
UE_ROOT="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}"
[[ $# -gt 0 ]] || { sed -n '2,4p' "$0"; exit 2; }
failed=0
for chapter in "$@"; do
  out="$P/Saved/StoryPictures/$chapter"; log="$P/Saved/StoryPictures/$chapter.log"; mkdir -p "$out"
  env -u WAYLAND_DISPLAY -u DISPLAY timeout "${DINK_CAPTURE_TIMEOUT:-1500}" "$UE_ROOT/Engine/Binaries/Linux/UnrealEditor" "$P/DinkRemaster.uproject" \
    /Game/Dink/_Generated/Maps/L_Greybox_World -game -vulkan -RenderOffscreen -ResX="${DINK_RESX:-960}" -ResY="${DINK_RESY:-540}" \
    -nosplash -unattended -nopause -NoCompile -nosound -norhithread -forcerhibypass \
    -ForceDPCVars=r.Vulkan.Submission.UseInterruptThread=0,r.Vulkan.Submission.UseSubmissionThread=0 \
    -UseFixedTimeStep -FPS=60 -DinkProbeHold "-DinkBeatShots=$out" "-DinkBeatPeriod=${PERIOD:-5}" \
    -ExecCmds="Automation RunTests Dink.Gameplay.Probe.$chapter; Now; Quit" "-abslog=$log" >/dev/null 2>&1
  code=$?
  result="$(grep -ao 'Result={[A-Za-z]*}' "$log" 2>/dev/null | tail -1)"
  echo "$chapter: exit $code, $(find "$out" -name '*.png' | wc -l) pictures, ${result:-no result}"
  [[ $code -eq 0 && "$result" == "Result={Success}" ]] || failed=1
done
exit $failed
