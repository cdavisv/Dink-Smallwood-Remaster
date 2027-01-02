#!/usr/bin/env bash
# Cook and package the game target (Linux, Development) with RunUAT BuildCookRun.
#
#   Scripts/package.sh                        stage to Saved/StagedBuilds
#   Scripts/package.sh /abs/or/rel/dir        stage to that directory (result: <dir>/Linux/...)
#   Scripts/package.sh [dir] -CookAll         anything after the directory goes straight to RunUAT
#
# First run 7 Nov 2026 (see Plugins/DinkParity/Docs/packaged_probe.md): 40 s from an empty Saved/Cooked (cook 22 s, shaders came from the DDC),
# 30-65 s when only code changed; stage ~1.5 GB (Content/Paks: 575 MB .ucas + 11 MB .pak of raw Dink/Data; binary 300 MB + 296 MB debug files).
#
# Linux Vulkan packaging also needs Python 3 and bubblewrap for the reviewed
# ShaderPrint workaround; it overlays one temporary header without Engine host edits.
# Needs: an imported greybox (Scripts/import_greybox.sh --region all: GameDefaultMap is the
# git-ignored L_Greybox_World), Content/Characters (Scripts/copy_template_content.sh), and a built
# editor (Scripts/build.sh): the cook runs UnrealEditor-Cmd, and by default UAT is told NOT to
# rebuild the editor target so it cannot disturb an editor another agent is using.
#
# Env (all optional):
#   UE_ROOT                 engine (default ~/UnrealEngine/UE_5.8.4)
#   DINK_PACKAGE_TARGET     game target (default DinkRemaster)
#   DINK_PACKAGE_CONFIG     Development (default) or DebugGame. Shipping only with DINK_PACKAGE_RELEASE=1: it has no automation
#                           tests, so the same commit must first pass Scripts/run_packaged_tests.sh as a Development package.
#   DINK_PACKAGE_RELEASE=1  the package for players: Shipping, no debug symbol files in the stage.
#   DINK_PACKAGE_MAPS       '+'-separated maps to cook (default /Game/Dink/_Generated/Maps/L_Greybox_World;
#                           its streaming sublevels are cooked by reference)
#   DINK_COOK_DIRS          '+'-separated extra content dirs (absolute) to cook. Default: every existing one
#                           of Dink/{Kits,Props,Foliage,Camera,Refinements,Audio,Creatures,NPC,Hero,Materials,Textures,Photoreal,WorldLife,_Generated/Sprites,_Generated/Shared}, Characters and Input:
#                           the runtime loads these by string path from Data/Art and Data/Audio JSON,
#                           which the cook cannot see (including runtime-selected sprite frames). Set to "none" to disable.
#   DINK_COMPILE_EDITOR=1   let UAT build the editor target too (default: -nocompileeditor)
#   DINK_ALLOW_CONCURRENT=1 run even though an editor / UBT / UAT process is already running
#   DINK_PACKAGE_ZEN        off (default since 25 Nov 2026): cook with -AdditionalCookerOptions=-SkipZenStore (loose cooked
#                           files and a packagestore.manifest; a stale Saved/Cooked/Linux/ue.projectstore is removed first),
#                           so the stage step never reads an oplog from the Zen server.
#                           launch: the engine default (cooked output in the Zen store). package.sh then starts the shared Zen
#                           server with Engine/Binaries/Linux/ZenLaunch, sponsored by its own PID, and waits for
#                           http://[::1]:8558/health/ready (DINK_ZEN_HEALTH_URL overrides it) before UAT starts.
#                           Why off: on 23 and 25 Nov 2026 the stage step sat for ever at "Reading oplog from Zen" even with the
#                           server up and answering (the oplog URL returned 9.4 MB in 18 ms to curl): UE 5.8.4's UAT reads each
#                           oplog entry's attachment inside a Parallel.ForEach with a synchronous HttpClient.Send and
#                           ReadAsByteArrayAsync().Wait() (Scripts/Oplog/OplogReader.cs, OplogEntry.cs: DownloadAttachment), and
#                           with this project's ~10,000 packages the thread pool starves: 775 threads, 760 open connections,
#                           2 % CPU, no progress in 4 minutes.
#   DINK_PACKAGE_LOW_MEMORY=1  cook with four cores and frequent garbage collection: about 13 GB free is enough (10 minutes).
#   DINK_PACKAGE_STALL_SECS no-progress watchdog (default 900, 0 = off): when package.log does not grow for this long, the
#                           UAT process group started by THIS script (and only it) is stopped and the script exits 5.
#
# Log: Saved/Logs/package.log. Prints one PACKAGE OK / PACKAGE FAILED line. Exit code is UAT's
# (2 = preflight failed, 3 = UAT succeeded but the binary is missing, 4 = a path of this machine in the Shipping binary, or string-path content missing from the package:
# Scripts/check_package_content.py, 5 = the no-progress watchdog stopped UAT, 6 = DINK_PACKAGE_ZEN=launch and the Zen server
# did not answer).
set -euo pipefail

PROJECT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
UPROJECT="$PROJECT_DIR/DinkRemaster.uproject"
UE_ROOT="${UE_ROOT:-$HOME/UnrealEngine/UE_5.8.4}"
RUN_UAT="$UE_ROOT/Engine/Build/BatchFiles/RunUAT.sh"
UNREAL_PAK="$UE_ROOT/Engine/Binaries/Linux/UnrealPak"
TARGET="${DINK_PACKAGE_TARGET:-DinkRemaster}"
RELEASE="${DINK_PACKAGE_RELEASE:-0}"
if [[ "$RELEASE" == "1" ]]; then CONFIG=Shipping; else CONFIG="${DINK_PACKAGE_CONFIG:-Development}"; fi
MAPS="${DINK_PACKAGE_MAPS:-/Game/Dink/_Generated/Maps/L_Greybox_World}"
LOG_DIR="$PROJECT_DIR/Saved/Logs"
LOG="$LOG_DIR/package.log"

fail() { echo "PACKAGE FAILED: $*"; exit 2; }

# ---- arguments: optional stage directory first, the rest is passed to RunUAT ----
STAGE="$PROJECT_DIR/Saved/StagedBuilds"
if [[ $# -gt 0 && "$1" != -* ]]; then
	STAGE="$1"
	shift
fi
mkdir -p "$STAGE"
STAGE="$(cd "$STAGE" && pwd)"   # RunUAT needs an absolute path
EXTRA_ARGS=("$@")

# ---- preflight ----
[[ -x "$RUN_UAT" ]] || fail "RunUAT not found at $RUN_UAT (set UE_ROOT)"
[[ -f "$UPROJECT" ]] || fail "project not found at $UPROJECT"
[[ "$RELEASE" == "1" || ( "$CONFIG" != "Shipping" && "$CONFIG" != "Test" ) ]] || fail "DINK_PACKAGE_CONFIG=$CONFIG compiles automation tests out; use Development, or DINK_PACKAGE_RELEASE=1 for the players' package"
[[ -f "$PROJECT_DIR/Binaries/Linux/libUnrealEditor-DinkRemaster.so" ]] || fail "editor target not built (the cook runs the editor); run Scripts/build.sh first"
[[ -f "$PROJECT_DIR/Content/Dink/Data/Story/dink.json" ]] || fail "Content/Dink/Data/Story/dink.json missing (Scripts/sync_story.py): the story is not a uasset and is staged as raw data"
[[ -f "$PROJECT_DIR/Content/Dink/Data/Facts/dink_globals.csv" ]] || fail "Content/Dink/Data/Facts/dink_globals.csv missing (Scripts/regen_globals.py)"

# GameDefaultMap (Config/DefaultEngine.ini) and every map we are told to cook must exist on disk:
# the greybox is git-ignored and generated.
DEFAULT_MAP="$(sed -n 's/^GameDefaultMap=//p' "$PROJECT_DIR/Config/DefaultEngine.ini" | tail -1 | tr -d '\r')"
DEFAULT_MAP="${DEFAULT_MAP%%.*}"
declare -a MAP_LIST=()
IFS='+' read -r -a MAP_LIST <<<"$MAPS"
declare -a MAPS_TO_CHECK=("${MAP_LIST[@]}")
[[ -n "$DEFAULT_MAP" ]] && MAPS_TO_CHECK+=("$DEFAULT_MAP")
for m in "${MAPS_TO_CHECK[@]}"; do
	m="${m%%.*}"
	file="$PROJECT_DIR/Content/${m#/Game/}.umap"
	[[ -f "$file" ]] || fail "map $m not found ($file). The greybox is generated: run Scripts/import_greybox.sh --region all"
done

# Busy = a headless editor/test/cook, UBT or UAT anywhere, or an editor/game of THIS project (another agent's visible
# playtest game of a different project directory, e.g. ~/Work/DinkPlaytestStage, does not use our Content/Saved/DDC).
if [[ -z "${DINK_ALLOW_CONCURRENT:-}" ]]; then
	# By process NAME (as the shared machine's gate does): a command line that only mentions the editor (another session's
	# waiting loop, a shell whose arguments name it) is not a running editor.
	busy="$(ps -eo pid=,comm=,args= | awk '$2=="UnrealEditor-Cmd" || $2=="UnrealEditor-Cm" || ($2=="dotnet" && ($3 ~ /UnrealBuildTool\.dll$/ || $4 ~ /UnrealBuildTool\.dll$/)) || ($2=="dotnet" && $0 ~ /AutomationTool\.dll/) || ($2 ~ /^(bash|sh)$/ && $4 ~ /RunUAT\.sh$/)' || true)"
	busy_here="$(ps -eo pid=,comm=,args= | awk '$2=="UnrealEditor" || $2=="UnrealEditor-Cm"' | grep -F "$UPROJECT" || true)"
	if [[ -n "$busy$busy_here" ]]; then
		fail "an editor, UnrealBuildTool or AutomationTool process is already running; the machine cannot hold two (DINK_ALLOW_CONCURRENT=1 to override): $(echo "$busy$busy_here" | head -1 | cut -c1-160)"
	fi
fi

# Characters (the template mannequin) is git-ignored and referenced by soft path from ADinkGreyboxCharacter.
[[ -d "$PROJECT_DIR/Content/Characters" ]] || echo "WARNING: Content/Characters missing (Scripts/copy_template_content.sh): the player pawn will have no mesh"

# The probe lives in the DinkProbe module (DeveloperTool, DinkParity plugin); the plugin must not be allow-listed to the editor.
if grep -A3 '"Name": "DinkParity"' "$UPROJECT" | grep -q '"Editor"'; then
	echo "NOTE: DinkParity is allow-listed to the editor in DinkRemaster.uproject: this package will contain no Dink.* automation tests (see Plugins/DinkParity/Docs/packaged_probe.md)"
fi

# ---- the extra cook directories ----
declare -a COOK_DIRS=()
if [[ "${DINK_COOK_DIRS:-}" != "none" ]]; then
	if [[ -n "${DINK_COOK_DIRS:-}" ]]; then
		IFS='+' read -r -a COOK_DIRS <<<"$DINK_COOK_DIRS"
	else
		for d in Dink/Kits Dink/Props Dink/Foliage Dink/Camera Dink/Refinements Dink/Audio Dink/Creatures Dink/NPC Dink/Hero Dink/Materials Dink/Textures Dink/Photoreal Dink/WorldLife Dink/_Generated/Sprites Dink/_Generated/Shared Characters Input; do
			if [[ -d "$PROJECT_DIR/Content/$d" ]]; then COOK_DIRS+=("$PROJECT_DIR/Content/$d"); fi
		done
	fi
fi

join_plus() { local IFS='+'; echo "$*"; }

# ---- the Zen store (see DINK_PACKAGE_ZEN above) ----
ZEN_MODE="${DINK_PACKAGE_ZEN:-off}"
LOW_MEMORY_COOK=""
if [[ "${DINK_PACKAGE_LOW_MEMORY:-0}" == "1" ]]; then
	LOW_MEMORY_COOK=" -CoreLimit=4 -ini:Editor:[CookPlatformDataCacheSettings]:Texture2D=2,[CookSettings]:PackagesPerGC=600,[CookSettings]:SoftGCMinimumPeriodSeconds=10,[CookSettings]:SoftGCTimeFractionBudget=0.12"
	EXTRA_ARGS+=(-CookPartialGC)
fi
ZEN_URL="${DINK_ZEN_HEALTH_URL:-http://[::1]:8558/health/ready}"
declare -a ZEN_COOK_ARGS=()
case "$ZEN_MODE" in
	launch)
		ZEN_LAUNCH="$UE_ROOT/Engine/Binaries/Linux/ZenLaunch"
		[[ -x "$ZEN_LAUNCH" ]] || fail "ZenLaunch not found at $ZEN_LAUNCH (or set DINK_PACKAGE_ZEN=off)"
		command -v curl >/dev/null || fail "curl is needed to check the Zen server (or set DINK_PACKAGE_ZEN=off)"
		env -u WAYLAND_DISPLAY -u DISPLAY "$ZEN_LAUNCH" "$UPROJECT" -Sponsor=$$ >/dev/null 2>&1 || true
		zen_ok=0
		for _ in $(seq 1 30); do
			if curl -s -m 5 "$ZEN_URL" 2>/dev/null | grep -q OK; then zen_ok=1; break; fi
			sleep 1
		done
		if [[ $zen_ok -ne 1 ]]; then echo "PACKAGE FAILED: the Zen server does not answer $ZEN_URL (DINK_PACKAGE_ZEN=off cooks without it)"; exit 6; fi
		echo "package: Zen server answers $ZEN_URL (sponsored by package.sh pid $$)"
		;;
	off)
		ZEN_COOK_ARGS=("-AdditionalCookerOptions=-SkipZenStore$LOW_MEMORY_COOK")
		rm -f "$PROJECT_DIR/Saved/Cooked/Linux/ue.projectstore"
		echo "package: cooking without the Zen store (DINK_PACKAGE_ZEN=off)"
		;;
	*) fail "DINK_PACKAGE_ZEN=$ZEN_MODE: use launch or off" ;;
esac

mkdir -p "$LOG_DIR"

# - BuildCookRun runs UBT (-build), the cook commandlet (-cook), then stages and paks (-stage -pak).
# - -clientconfig=Development, not Shipping: WITH_DEV_AUTOMATION_TESTS and the AutomationController
#   module only exist in non-Shipping/Test configurations, and DeveloperTool modules need
#   bBuildDeveloperTools (also true only outside Shipping/Test).
# - -target=<game target>, no -server: one Game target, no dedicated server.
# - -pak -iostore -compressed: the project sets bUseIoStore=True; assets go to .utoc/.ucas, the
#   files staged as UFS (Dink/Data: story JSON, CSVs, hardness txt) go to the .pak.
# - -MapsToCook: the generated world map (cooks its sublevels by reference). GameDefaultMap is
#   cooked regardless.
# - -cookdir: content only reachable through string paths in Data/Art, Data/Audio JSON and
#   LoadObject calls (see DINK_COOK_DIRS).
# - -nocompileeditor: do not rebuild UnrealEditor targets (another agent may be running one);
#   build the editor first with Scripts/build.sh.
# - -ubtargs=-WaitMutex: queue behind another UBT instead of failing.
# - NO -SkipCookingEditorContent: the engine's Landmass plugin (loaded by the editor as a startup package, not ours) has
#   materials that reference /Engine/EditorMaterials and /Engine/EditorResources; with that flag the cook ends with 16
#   "Content is missing from cook" errors (first run, 7 Nov 2026: exit 25). Cooking the few editor-content packages
#   it needs costs seconds.
# - -prereqs is absent (Windows redistributables); -package/-archive are not used:
#   -stagingdirectory is the output.
# - WAYLAND_DISPLAY/DISPLAY unset like build.sh/test.sh (neither the build nor the cooker needs a display).
UAT_ARGS=(
	BuildCookRun
	-project="$UPROJECT"
	-noP4 -utf8output -unattended -NoSplash
	-platform=Linux -targetplatform=Linux
	-target="$TARGET" -clientconfig="$CONFIG"
	-build -cook -stage -pak -iostore -compressed
	-stagingdirectory="$STAGE"
	-MapsToCook="$(join_plus "${MAP_LIST[@]}")"
	-ubtargs=-WaitMutex
)
if [[ ${#COOK_DIRS[@]} -gt 0 ]]; then UAT_ARGS+=("-cookdir=$(join_plus "${COOK_DIRS[@]}")"); fi
if [[ "$RELEASE" == "1" ]]; then UAT_ARGS+=(-nodebuginfo); fi
if [[ "${DINK_COMPILE_EDITOR:-0}" != "1" ]]; then UAT_ARGS+=(-nocompileeditor); fi
if [[ ${#ZEN_COOK_ARGS[@]} -gt 0 ]]; then UAT_ARGS+=("${ZEN_COOK_ARGS[@]}"); fi
if [[ ${#EXTRA_ARGS[@]} -gt 0 ]]; then UAT_ARGS+=("${EXTRA_ARGS[@]}"); fi

echo "package: $TARGET Linux $CONFIG -> $STAGE (log: $LOG)"
start=$(date +%s)
rc=0
# UAT runs in its own process group (setsid) so the watchdog can stop exactly this tree and nothing else on the machine.
setsid env -u WAYLAND_DISPLAY -u DISPLAY python3 "$PROJECT_DIR/Scripts/shaderprint_vulkan_workaround.py" --engine "$UE_ROOT/Engine" -- "$RUN_UAT" "${UAT_ARGS[@]}" >"$LOG" 2>&1 &
uat_pid=$!
STALL="${DINK_PACKAGE_STALL_SECS:-900}"
stalled=0
if [[ "$STALL" =~ ^[0-9]+$ && "$STALL" -gt 0 ]]; then
	last_size=-1; still=0; poll=1
	while kill -0 "$uat_pid" 2>/dev/null; do
		sleep "$poll"
		size=$(stat -c %s "$LOG" 2>/dev/null || echo 0)
		if [[ "$size" == "$last_size" ]]; then still=$((still + poll)); else still=0; last_size=$size; fi
		if [[ $still -ge $STALL ]]; then
			stalled=1
			echo "package: package.log has not grown for ${STALL}s: stopping UAT process group $uat_pid" | tee -a "$LOG"
			kill -TERM -- "-$uat_pid" 2>/dev/null || true
			for _ in $(seq 1 20); do kill -0 "$uat_pid" 2>/dev/null || break; sleep 1; done
			kill -KILL -- "-$uat_pid" 2>/dev/null || true
			break
		fi
	done
fi
wait "$uat_pid" || rc=$?
if [[ $stalled -eq 1 ]]; then rc=5; fi
secs=$(( $(date +%s) - start ))

ERR_RE='(: |^)(fatal )?error|Error: |LogCook: Error'
errors=$(grep -cE "$ERR_RE" "$LOG" || true)
warnings=$(grep -cE ': warning|Warning: ' "$LOG" || true)
uat_result=$(grep -E 'AutomationTool exiting with ExitCode=|^BUILD (SUCCESSFUL|FAILED)' "$LOG" | tail -1 || true)

BIN="$STAGE/Linux/$TARGET/Binaries/Linux/$TARGET"
if [[ "$CONFIG" != "Development" ]]; then BIN="$BIN-Linux-$CONFIG"; fi
if [[ $rc -eq 0 && ! -x "$BIN" ]]; then
	rc=3
	uat_result="UAT reported success but $BIN is missing"
fi

if [[ $rc -eq 0 ]]; then
	# Best-effort check that the raw data really went into a pak (verified 7 Nov 2026).
	staged_note="staged data not checked (UnrealPak missing)"
	if [[ -x "$UNREAL_PAK" ]]; then
		staged_note="WARNING: Dink/Data/Story/dink.json NOT found in any pak"
		for pak in "$STAGE/Linux/$TARGET/Content/Paks/"*.pak; do
			[[ -f "$pak" ]] || continue
			# (capture first: grep -q closing the pipe early would make UnrealPak die of SIGPIPE and pipefail report failure)
			listing="$("$UNREAL_PAK" "$pak" -List 2>&1 || true)"
			if grep -q 'Dink/Data/Story/dink.json' <<<"$listing"; then
				staged_note="Dink/Data staged in $(basename "$pak")"
				break
			fi
		done
	fi
	# Every asset the runtime loads by string path (Data JSON, C++ literals) must be in the package; the cook cannot
	# see those references (13 Nov 2026: no /Game/Dink/Photoreal package was cooked). DINK_SKIP_CONTENT_CHECK=1 skips.
	content_note="string-path content not checked"
	if [[ -x "$UNREAL_PAK" && "${DINK_SKIP_CONTENT_CHECK:-0}" != "1" ]]; then
		content_rc=0
		content_note="$(python3 -I "$PROJECT_DIR/Scripts/check_package_content.py" --project "$PROJECT_DIR" --stage "$STAGE" --unreal-pak "$UNREAL_PAK" 2>&1)" || content_rc=$?
		if [[ $content_rc -ne 0 ]]; then
			echo "PACKAGE FAILED (exit 4) in ${secs}s: the package lacks runtime-bound content."
			echo "$content_note"
			exit 4
		fi
		content_note="$(head -1 <<<"$content_note")"
	fi
	# A release must not carry the builder's home folder (a user name) in its program: 8-bit or UTF-16 text.
	if [[ "$CONFIG" == Shipping ]]; then
		wide="$(sed -E 's/[^[:alnum:]]/\\&/g; s/(\\?.)/\1\\x00/g' <<<"$HOME/")"
		if LC_ALL=C grep -aqF "$HOME/" "$BIN" || LC_ALL=C grep -aqP "$wide" "$BIN"; then
			echo "PACKAGE FAILED (exit 4) in ${secs}s: $(basename "$BIN") contains a path of the build machine: strings -a \"$BIN\" | grep -F \"\$HOME/\""
			exit 4
		fi
	fi
	# The credits page points to the licence texts beside the game.
	if [[ "$TARGET" == DinkRemaster ]]; then
		install -m 644 "$PROJECT_DIR/THIRD_PARTY_NOTICES.md" "$STAGE/Linux/" || fail "could not stage the licence notices"
	fi
	# Ship the optional travel settings beside the unmodified Unreal launcher.
	if [[ "$TARGET" == DinkRemaster && "$CONFIG" == Development ]]; then
		[[ -x "$STAGE/Linux/DinkRemaster.sh" ]] || fail "missing Linux launcher"
		install -m 755 "$PROJECT_DIR/Scripts/DinkRemaster-Performance.sh" "$STAGE/Linux/" || fail "could not stage performance launcher"
	fi
	echo "PACKAGE OK: $TARGET Linux $CONFIG in ${secs}s (${uat_result:-no result line}; ${warnings} warnings; $staged_note; $content_note) binary: $BIN log: $LOG"
else
	echo "PACKAGE FAILED (exit $rc) in ${secs}s: ${errors} errors, ${warnings} warnings (${uat_result:-no result line}). First errors:"
	grep -E "$ERR_RE" "$LOG" | head -20 || true
	echo "full log: $LOG"
fi
exit $rc
