#!/usr/bin/env python3
"""Inspect a packaged scenery, dense crossing or teleport run. Keep cold arrivals separate from walking."""
import argparse
import csv
import json
import math
import statistics
from pathlib import Path

CROSSINGS = {"exit": (1, 439), "village_walk": (439, 440),
             "east_walk": (407, 408), "forest_walk": (312, 280)}


DENSE = {"enter_walk": (437, 469), "bank_walk": (469, 469), "turn_walk": (469, 437),
         "approach_walk": (437, 437), "repeat_walk": (437, 469)}


TELEPORTS = {"cold": 437, "cold_walk": 469, "room": 229, "return": 437,
             "return_walk": 469, "stream": 471, "bank": 469, "back_walk": 437, "stream_again": 471}


FIRST_VISIT = {"field": 437, "field_walk": 469, "woodland": 312, "woodland_walk": 280,
               "village": 439, "village_walk": 440, "bank": 469, "bank_walk": 437}


def check_walk_budget(frames, limit_ms=None, require_no_hitches=False):
    """Apply optional hard limits to motion, including turns and screen crossings."""
    walk = [r for r in frames if r["segment"].endswith("_walk") or r["segment"] == "exit"]
    if not walk:
        return ["no walking frames"]
    errors = []
    if limit_ms is not None:
        if not math.isfinite(limit_ms) or limit_ms <= 0:
            errors.append("walking frame limit must be finite and positive")
        elif any(not math.isfinite(float(r["frame_ms"])) or float(r["frame_ms"]) <= 0 for r in walk):
            errors.append("invalid walking frame times")
        else:
            misses = [r for r in walk if float(r["frame_ms"]) > limit_ms]
            if misses:
                peak = max(misses, key=lambda r: float(r["frame_ms"]))
                errors.append(f"{len(misses)}/{len(walk)} walking frames exceeded {limit_ms:g} ms, "
                              f"peak {peak['frame_ms']} ms in {peak['segment']}")
    if require_no_hitches:
        for r in walk:
            if not str(r.get("pso_hitches", "")).isdecimal():
                errors.append("missing or invalid walking pipeline counters")
                break
            if int(r["pso_hitches"]):
                errors.append(f"pipeline hitch in {r['segment']} at frame {r['frame']}")
                break
    return errors


def check_collision_budget(segments, limit_ms):
    """Time screen admission, including live verification on creation and rearm."""
    if not math.isfinite(limit_ms) or limit_ms <= 0:
        return ["collision time limit must be finite and positive"]
    errors = []
    verified = 0
    for name, segment in segments.items():
        scopes = segment["scopes"]
        if "Dink_Hard_Acquire" not in scopes and "Dink_Hard_VerifyInputs" not in scopes:
            continue
        verified += 1
        for key in ("Dink_Hard_Begin", "Dink_Hard_LoadSource", "Dink_Hard_VerifyInputs"):
            stats = scopes.get(key, {})
            peak = stats.get("max_frame_ms")
            if not stats.get("calls_per_frame", 0) > 0 or peak is None or not math.isfinite(peak) or peak < 0:
                errors.append(f"{name} missing or invalid {key}")
            elif peak > limit_ms:
                errors.append(f"{name} {key} peaked at {peak:.2f} ms, exceeding {limit_ms:g} ms")
    if not verified:
        errors.append("no measured collision admissions")
    return errors


def check_teleports(run, frames, segments, horizon, first_visit, extended):
    """Measure cold frames separately and check both sides of each subsequent walk."""
    expected = FIRST_VISIT if first_visit else TELEPORTS
    errors = []
    if not frames or not {"grass_pending", "grass_built_in_range"} <= frames[0].keys():
        return ["missing teleport grass counters"]
    if list(dict.fromkeys(r["segment"] for r in frames)) != list(expected):
        errors.append("teleport route missing segments or out of order")
    if "DINK PERF: walk timed out" in (run / "game.log").read_text(encoding="utf-8", errors="replace"):
        errors.append("teleport walk timed out")
    start = None
    for label, end in expected.items():
        rows = [r for r in frames if r["segment"] == label]
        if not rows or label not in segments or len(rows) != segments[label]["frames"]:
            errors.append(f"{label} missing or incomplete")
        elif int(rows[-1]["screen"]) != end:
            errors.append(f"{label} did not reach {end}")
        else:
            walk = label.endswith("_walk")
            if walk and int(rows[0]["screen"]) != start:
                errors.append(f"{label} started on the wrong side of the crossing")
            scopes = segments[label]["scopes"]
            if (walk or first_visit) and end in (437, 469, 440):
                calls = scopes.get("Dink_Hard_PrepareCookedMesh", {}).get("calls_per_frame", 0)
                if not scopes.get("Dink_Hard_ReuseLayer", {}).get("calls_per_frame"):
                    errors.append(f"{label} skipped the prepared layer")
                if round(calls * len(rows)) != {437: 5, 469: 9, 440: 2}[end]:
                    errors.append(f"{label} did not prepare the expected collision bodies")
                for key in ("Dink_Hard_CopyOnEntry", "Dink_Hard_SourceParse"):
                    if scopes.get(key, {}).get("calls_per_frame"):
                        errors.append(f"{label} ran {key}")
            checks = ["sync_loads", "pending_in_view", "late_in_view_dressed"]
            warm = not first_visit and label in {"return", "return_walk", "bank", "back_walk", "stream_again"}
            if (horizon and warm) or (extended and walk):
                checks.extend(("grass_pending", "grass_built_in_range"))
            for key in checks:
                if key not in rows[0] or any(int(r[key]) for r in rows):
                    errors.append(f"{label} failed {key}")
            if extended and first_visit and not walk:
                if not scopes.get("Dink_Env_PublishWorkerGrass", {}).get("calls_per_frame"):
                    errors.append(f"{label} never registered a background batch")
                if int(rows[-1]["grass_pending"]):
                    errors.append(f"{label} had missing cells at the movement deadline")
            if (label in ("cold_walk", "stream") or (first_visit and walk)) and int(rows[-1]["grass_pending"]):
                errors.append(f"{label} never finished the first visit")
            pending = sum(float(r["frame_ms"]) for r in rows if int(r["grass_pending"]))
            builds = sum(int(r["grass_built_in_range"]) for r in rows)
            peak = max(rows, key=lambda r: float(r["frame_ms"]))
            print(f"{label:15} {pending:6.0f} ms with missing cells, {builds} built within draw range, "
                  f"worst {peak['frame_ms']} ms (RHI {peak.get('rhi_ms', '?')}, GPU {peak.get('gpu_ms', '?')})")
        start = end
    return errors


def check(run, preloaded=False, ahead=False, dense=False, forward=False, horizon=False, teleport=False,
          first_visit=False, extended=False, long_lead=False, distant=False, path_ahead=False,
          max_frame_ms=None, max_walk_ms=None, no_walk_hitches=False, extended_path=False, max_collision_ms=None):
    path_ahead = path_ahead or extended_path
    distant = distant or path_ahead
    long_lead = long_lead or distant
    extended = extended or long_lead
    horizon = horizon or extended
    forward = forward or horizon
    ahead = ahead or forward
    preloaded = preloaded or ahead
    crossings = DENSE if dense else CROSSINGS
    with (run / "bench_summary.json").open("rb") as stream:
        summary = json.load(stream)
    with (run / "bench_frames.csv").open(encoding="utf-8-sig") as stream:
        frames = list(csv.DictReader(stream))
    errors = []
    if max_walk_ms is not None or no_walk_hitches:
        errors.extend(check_walk_budget(frames, max_walk_ms, no_walk_hitches))
    if float(summary["dink_settings"]["dink.GrassDensity"]) <= 0:
        errors.append("grass was disabled")
    segments = {s["label"]: s for s in summary["segments"]}
    if max_collision_ms is not None:
        errors.extend(check_collision_budget(segments, max_collision_ms))
        for key in ("Dink_Hard_Begin", "Dink_Hard_LoadSource", "Dink_Hard_VerifyInputs"):
            times = [(s["scopes"][key]["max_frame_ms"], name) for name, s in segments.items()
                     if s["scopes"].get(key, {}).get("max_frame_ms") is not None]
            if times:
                peak, leg = max(times)
                print(f"{key} peak {peak:.2f} ms in {leg}")
    print("segment         frames   p95 ms   max ms   grass ms*   card ms*   pending frames")
    for name, segment in segments.items():
        def peak(scope):
            return segment["scopes"].get(scope, {}).get("max_frame_ms", 0)
        print(f"{name:15} {segment['frames']:6} {segment['p95_ms']:8.1f} {segment['max_ms']:8.1f}"
              f" {peak('Dink_Env_UpdateGrass'):11.2f} {peak('Dink_Greybox_LegacyCards'):10.2f}"
              f" {segment.get('frames_grass_pending', 'unknown'):16}")
    print("* Peak game-thread time per frame. Pending counts include cells behind the camera.")
    if len(frames) > 1 and "gpu_ms" in frames[0]:
        for label, subset in (("Full route", frames),
                              ("Walks", [r for r in frames if r["segment"].endswith("_walk") or r["segment"] == "exit"])):
            if len(subset) < 2:
                continue
            gpu = [float(r["gpu_ms"]) for r in subset]
            frame = [float(r["frame_ms"]) for r in subset]
            if max(gpu) <= 0:
                continue
            print(f"{label} GPU p95 {statistics.quantiles(gpu, n=100, method='inclusive')[94]:.1f} ms, "
                  f"p99 {statistics.quantiles(gpu, n=100, method='inclusive')[98]:.1f} ms, peak {max(gpu):.1f} ms, "
                  f"frame p99 {statistics.quantiles(frame, n=100, method='inclusive')[98]:.1f} ms, "
                  f"{sum(ms > 33.4 for ms in frame)} of {len(frame)} frames over 33.4 ms")
    if max_frame_ms is not None:
        if not math.isfinite(max_frame_ms) or max_frame_ms <= 0:
            errors.append("frame limit must be finite and positive")
        elif not frames or any(not math.isfinite(float(r["frame_ms"])) or float(r["frame_ms"]) <= 0 for r in frames):
            errors.append("missing or invalid frame times")
        else:
            worst = max(frames, key=lambda r: float(r["frame_ms"]))
            if float(worst["frame_ms"]) > max_frame_ms:
                errors.append(f"{worst['segment']} peaked at {worst['frame_ms']} ms, exceeding {max_frame_ms:g} ms")
    if path_ahead:
        if not frames or not {"pso_creates", "pso_hitches", "rhi_ms"} <= frames[0].keys():
            errors.append("missing graphics interface or runtime pipeline counts")
        elif any(int(r[k]) < 0 for r in frames for k in ("pso_creates", "pso_hitches")):
            errors.append("invalid pipeline count")
        else:
            creates = sum(int(r["pso_creates"]) for r in frames)
            slow = sum(int(r["pso_hitches"]) for r in frames)
            print(f"Runtime pipelines created {creates}, slow creations {slow}")
            motion = [r for r in frames if r["segment"].endswith("_walk") or r["segment"] == "exit"]
            print(f"Walking pipelines created {sum(int(r['pso_creates']) for r in motion)}, "
                  f"slow creations {sum(int(r['pso_hitches']) for r in motion)}")
    if horizon:
        if not frames or not {"horizon_detail_instances", "far_detail_instances", "resident_grass_batches"} <= frames[0].keys():
            errors.append("missing distance or resident batch counters")
        else:
            batches = max(int(f["resident_grass_batches"]) for f in frames)
            print(f"Peak resident grass batches {batches}")
            if not 0 < batches <= 256:
                errors.append("unexpected number of batches on this two-area route")
            if any(not 0 <= int(f["horizon_detail_instances"]) <= int(f["far_detail_instances"]) for f in frames):
                errors.append("outlying detail counts exceed the longer lead")
            outdoor = [f for f in frames if f["segment"].endswith("_walk")]
            peak = max((int(f["horizon_detail_instances"]) for f in outdoor), default=0)
            print(f"Peak instances beyond the seven-second patch {peak}")
            legs = FIRST_VISIT if first_visit else TELEPORTS if teleport else crossings
            distance = "horizon_detail_instances"
            for enabled, counter, seconds in (
                (extended, "trail_detail_instances", "ten"),
                (long_lead, "long_detail_instances", "thirteen"),
                (distant, "distant_detail_instances", "sixteen"),
                (path_ahead, "path_detail_instances", "twenty-two"),
                (extended_path, "extended_path_instances", "twenty-eight"),
            ):
                if not enabled:
                    continue
                if counter not in frames[0]:
                    errors.append(f"no count beyond the {seconds}-second patch")
                    continue
                if any(not 0 <= int(r[counter]) <= int(r[distance]) for r in frames):
                    errors.append(f"inconsistent {seconds}-second detail counts")
                distance = counter
                peak = max((int(r[counter]) for r in outdoor), default=0)
                print(f"Peak instances beyond the {seconds}-second patch {peak}")
            for leg in legs:
                if leg.endswith("_walk") and not any(int(r[distance]) for r in outdoor if r["segment"] == leg):
                    errors.append(f"{leg} never loaded details in {distance}")
    if teleport or first_visit:
        return errors + check_teleports(run, frames, segments, horizon, first_visit, extended)
    if dense:
        log = (run / "game.log").read_text(encoding="utf-8", errors="replace")
        if "DINK PERF: walk timed out" in log:
            errors.append("a walk timed out before reaching its target")
        if log.count("DINK PERF: walk arrived") != 2:
            errors.append("both approaches within a screen must reach their targets")
    for name, (start, end) in crossings.items():
        rows = [f for f in frames if f["segment"] == name]
        if not rows or name not in segments:
            errors.append(f"{name} is missing")
            continue
        if len(rows) != segments[name]["frames"]:
            errors.append(f"{name} has an incomplete frame log")
        if int(rows[0]["screen"]) != start or int(rows[-1]["screen"]) != end:
            errors.append(f"{name} did not cross from {start} to {end}")
        counters = ["sync_loads", "pending_in_view", "late_in_view_dressed", "grass_pending"]
        if forward:
            # A newly built cell can miss a frame even if the queue drains on this tick.
            counters.append("grass_built_in_range")
        for key in counters:
            if key not in rows[0]:
                errors.append(f"{name} has no {key} measurement")
                continue
            count = sum(int(f[key]) > 0 for f in rows)
            if count:
                errors.append(f"{name} has {count} frames with {key}")
        if preloaded:
            if "outer_detail_instances" not in rows[0]:
                errors.append(f"{name} has no measurement for distant foliage")
            else:
                counts = [int(f["outer_detail_instances"]) for f in rows]
                print(f"{name} has {min(counts)}–{max(counts)} loaded detail instances in cells centred 46–54 m away")
                if name != "exit" and not any(counts):
                    errors.append(f"{name} has no foliage in the extended range")
            if ahead and name != "exit":
                if "ahead_detail_instances" not in rows[0]:
                    errors.append(f"{name} has no directional detail count")
                else:
                    most_ahead = max(int(f["ahead_detail_instances"]) for f in rows)
                    print(f"{name} peaked at {most_ahead} detail instances beyond the one-second lead")
                    if most_ahead == 0:
                        errors.append(f"{name} never extended coverage in the direction of movement")
                if forward:
                    if "far_detail_instances" not in rows[0]:
                        errors.append(f"{name} has no count beyond the first patch")
                    else:
                        far = [int(f["far_detail_instances"]) for f in rows]
                        if not max(far):
                            errors.append(f"{name} never reached beyond the four-second patch")
                        if any(n < 0 or n > int(f.get("ahead_detail_instances", 0)) for n, f in zip(far, rows)):
                            errors.append(f"{name} counted details outside the lead")
                        print(f"{name} peaked at {max(far)} detail instances beyond the four-second patch")
            if name in {"village_walk", "east_walk", "enter_walk", "turn_walk", "repeat_walk"}:
                scopes = segments[name]["scopes"]
                if dense:
                    expected = 9 if end == 469 else 5
                    fitted = round(scopes.get("Dink_Hard_PrepareCookedMesh", {}).get("calls_per_frame", 0) * len(rows))
                    if fitted != expected:
                        errors.append(f"{name} prepared {fitted} fitted bodies, expected {expected}")
                for scope in ("Dink_Hard_PrepareCookedMesh", "Dink_Hard_ReuseLayer"):
                    if not scopes.get(scope, {}).get("calls_per_frame"):
                        errors.append(f"{name} did not exercise {scope} with scripts enabled")
                for scope in ("Dink_Hard_CopyOnEntry", "Dink_Hard_SourceParse"):
                    if scopes.get(scope, {}).get("calls_per_frame"):
                        errors.append(f"{name} ran {scope} during movement")
    if preloaded:
        arrivals = ("basement", "back") if dense else ("stream", "return")
        for name in arrivals:
            if name not in segments:
                errors.append(f"missing {name} after the walks")
                continue
            if segments[name]["sync_loads"]:
                errors.append(f"{name} loaded packages synchronously {segments[name].get('sync_load_packages', [])}")
            if dense:
                rows = [f for f in frames if f["segment"] == name]
                destination = 229 if name == "basement" else 469
                if not rows or int(rows[-1]["screen"]) != destination:
                    errors.append(f"{name} did not reach screen {destination}")
        if dense and ahead and "basement" in segments:
            scopes = segments["basement"]["scopes"]
            if scopes.get("Dink_Greybox_TraceBakedMask", {}).get("calls_per_frame"):
                errors.append("basement traced a full floor mask")
    walk = [float(f["frame_ms"]) for f in frames if f["segment"] in crossings]
    if len(walk) > 1 and min(walk) > 0:
        percentiles = statistics.quantiles(walk, n=100, method="inclusive")
        print(f"60 fps budget, {sum(ms > 16.67 for ms in walk)} of {len(walk)} walking frames over 16.67 ms")
        print(f"All walks, {len(walk)} frames at {1000 / statistics.mean(walk):.1f} fps, "
              f"p95 {percentiles[94]:.1f} ms, p99 {percentiles[98]:.1f} ms, worst {max(walk):.1f} ms, "
              f"{sum(ms > 33.4 for ms in walk)} over 33.4 ms")
    return errors


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("run", type=Path, help="output directory from run_bench.sh")
    parser.add_argument("--preloaded", action="store_true",
                        help="also require fitted collision preloads and extended foliage at the default settings")
    parser.add_argument("--ahead", action="store_true",
                        help="require the new directional prefetch area as well as --preloaded checks")
    parser.add_argument("--forward", action="store_true",
                        help="require foliage beyond the four-second patch and no cell builds inside draw range")
    parser.add_argument("--horizon", action="store_true",
                        help="check longer coverage, batch counts and reuse after return teleports")
    parser.add_argument("--extended", action="store_true",
                        help="check detail beyond the ten-second patch and full coverage before walking")
    parser.add_argument("--long-lead", action="store_true",
                        help="also require registered details beyond the thirteen-second patch on each walk")
    parser.add_argument("--distant", action="store_true",
                        help="also require registered details beyond the sixteen-second patch on every outdoor walk")
    parser.add_argument("--path-ahead", action="store_true",
                        help="require vegetation beyond the twenty-two-second lead and runtime pipeline counters")
    parser.add_argument("--extended-path", action="store_true",
                        help="also require registered details beyond the 28-second lead during every outdoor walk")
    parser.add_argument("--max-collision-ms", type=float, help="check live collision setup time, including returns")
    parser.add_argument("--max-frame-ms", type=float, help="fail if any frame exceeds the limit, including landings")
    parser.add_argument("--max-walk-ms", type=float, help="limit every walking frame, excluding cold landings")
    parser.add_argument("--no-walk-hitches", action="store_true", help="fail on any walking pipeline hitch")
    route = parser.add_mutually_exclusive_group()
    route.add_argument("--first-visit", action="store_true", help="check first_visit.txt")
    route.add_argument("--dense", action="store_true", help="check dense_walk.txt")
    route.add_argument("--teleport", action="store_true", help="check teleport_walk.txt")
    args = parser.parse_args()
    problems = check(args.run, args.preloaded, args.ahead, args.dense, args.forward, args.horizon, args.teleport,
                     args.first_visit, args.extended, args.long_lead, args.distant, args.path_ahead, args.max_frame_ms,
                     args.max_walk_ms, args.no_walk_hitches, args.extended_path, args.max_collision_ms)
    if problems:
        raise SystemExit("\n".join(problems))
