#!/usr/bin/env python3
"""World heightfield ("landforms") from the 1997 map: real shape under the flat ground sheets.

    python3 Scripts/export_landforms.py [--data <data repo>] [--bundle ImportData] [--out Content/Dink/Data/Environment]
                                        [--screens all|N,N-M,...] [--preview <dir>] [--check] [--preserve-outside-escarpment <dir>]

Owner direction of 15 Nov 2026 ("real shape to the landscape, reshape terrain since we can, photoreal, not blocky").
The SIMULATION stays the 1997 hardness: this is presentation only (coordinator decision of 16 Nov 2026: a VISUAL height
layer; UDinkLandformsSubsystem lays a ground mesh WITHOUT collision, the player's capsule keeps the importer's flat
floor and only his drawn body stands on this ground). Rules, in order of precedence:

  * Ground a player can reach in 1997 (walkable components that tools/analyse marks `reached`, plus the hardboxes
    of the things that stand on it) is LAND: 0 .. about 0.5 m of gentle, low-frequency undulation, never below 0
    (only the player's drawn body wades), worn a few centimetres where the tiles are paths, and sloping to 0 at the
    water's edge (banks). Its slope stays gentle (his drawn feet follow it).
  * The main escarpment on sheets 6 and 7 includes long stretches of walkable ground. Give it a continuous
    ridge with a grade limit, easing to the old surface at both lips, water, passes and placed structures.
  * Water (water tiles nobody reaches, the collision's water fill) is a BED below the 3 cm water surface, deepening
    away from the shore. The shoreline used for banks and beds is the DRAWN waterline of the natural shorelines (PR #150:
    the alpha of the export's ground masks is the signed distance from it, +-2 m), so the bank meets the drawn water
    exactly; away from that band the 1997 water outline with its tile steps rounded off takes over, joined to the drawn
    line by a correction that fades over DRAWN_FADE_M. Banks curve, never stair. Walkable 1997 ground the drawn water
    covers stays at 0 (just under the 3 cm surface: the shallow edge; bridge decks stay level).
  * Ground nobody reaches rises where its tiles paint rock (cliff faces, rock masses, cave walls), forest canopy
    (rolling hills under the pines) or unreachable land, and drops where they paint chasms. The rise grows with the
    distance from reachable ground and is capped by the PLAY CAMERA (boom 400 cm, pitch -12, free yaw): within the
    boom's reach of any walkable point the ground stays under the line from the camera to Dink (CAMERA_* below), so
    no hill ever stands between the camera and the player. Further away cliffs stand up to their full height.
  * Interiors, dungeons, settlements, screens dressed by an authored art manifest and the 1997 building facades stay
    flat (0), with a smooth falloff into their neighbours, so authored meshes, houses and floors are untouched.

Everything is computed on ONE raster of the whole 32 x 24 screen map (CELL_PX map pixels per cell), so screens that
share an edge share the same heights there. Output, per screen that has any height:

  landforms.json  schema dink-landforms/1: grid spacing, per screen its atlas cell, mm range, flags; the screens list
  landforms.png   16-bit greyscale atlas, one (601/GRID_PX + 1) x (401/GRID_PX + 1) vertex tile per screen;
                  value = height in mm + 32768 at map pixel (i * GRID_PX, j * GRID_PX).

Stdlib + numpy + Pillow. Deterministic (same input, same bytes).
"""
from __future__ import annotations

import argparse
import csv
import hashlib
import io
import json
import math
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from rock_beds import rock_beds  # noqa: E402
from remaster_paths import default_data_repo  # noqa: E402
from export_import_bundle import label_components, read_index_png  # noqa: E402

SCHEMA = "dink-landforms/1"
COLS, ROWS = 32, 24
SW, SH = 600, 400
CELL_PX = 5            # raster cell (map pixels)
GRID_PX = 10           # output vertex spacing (map pixels): 61 x 41 vertices per screen
GW, GH = SW // GRID_PX + 1, SH // GRID_PX + 1

# land
LAND_BASE_M = 0.10     # lowest open ground (paths dip from here, never below 0)
LAND_AMP_M = 0.34      # undulation on top (two octaves of smooth value noise)
LAND_WAVE_PX = 420.0   # about 29 m in the wilderness layout
PATH_WEAR_M = 0.06
BANK_M = 1.6           # e-folding width of the bank (land side)
FOOTHILL_M = 0.10      # open ground rises a little towards rock
WALK_RISE_MAX_M = 0.14 # what the final smoothing may lift reachable ground above its own land height
# water
WADE_DEPTH_M = 0.25    # walkable 1997 water (fords, shallows): shin deep, knee at most where it is widest
WADE_WIDTH_M = 1.1     # e-folding width from the walkable water's edge
BED_DEPTH_M = 0.9      # rivers and ponds (the far backdrop skirt lies at -1.5 m: stay above it)
SEA_BED_DEPTH_M = 1.3
BED_WIDTH_M = 7.0      # width of the fall from the shelf to the full depth
BED_SHELF_M = 2.0      # shallow shelf along the shore
BED_SHELF_DEPTH_M = 0.04
SHORE_BLUR_PX = 30.0   # rounds the tile steps of the 1997 outline ...
SHORE_DEVIATION_PX = 25.0   # ... within half a tile of it (coordinator decision of 15 Nov 2026)
SHORE_RANGE_CM = 400.0      # the ground masks' alpha: 0.5 at the drawn waterline, +-0.5 over +-2 m (export_import_bundle.py)
DRAWN_BAND = 0.47           # alpha within 0.5 +- this is inside the measured band (not clipped)
DRAWN_FADE_M = 2.5          # the drawn line's correction of the 1997 shoreline fades over this distance outside the band
# rises (metres above the land height), by tile class of the unreached ground
RISE = {"cliff_face": (4.2, 1.8), "rock_mass": (3.2, 1.6), "cave_wall": (3.6, 1.4), "canopy": (1.5, 5.0), "hill": (0.9, 4.0)}
CHASM_DEPTH_M = 1.3
# the play camera (Scripts/PhotorealQA/town_script.py: boom 400 cm, pitch -12, free yaw; zoom to 650 cm)
CAMERA_BASE_M = 0.45   # pivot (capsule centre, 0.96 m) minus the boom probe and a margin
CAMERA_SLOPE = 0.18    # tan(12 deg) = 0.21, with a margin
CAMERA_REACH_M = 7.0   # beyond the zoomed-out boom: the cap opens up
CAMERA_OPEN_SLOPE = 1.0
SOFT_MIN_M = 0.12
# flat things
FLAT_FALLOFF_M = 6.0
PAD_M = 1.2            # a building's footprint (structure sets, town houses) is levelled this far round it ...
PAD_FALLOFF_M = 3.5    # ... and blends back into the land over this distance
FINAL_BLUR_CELLS = 1.2
RISE_BLUR_CELLS = 3.0

ROCK_CLASSES = ("cliff_face", "rock_mass", "cave_wall")
FLAT_TILE_CLASSES = ("structure_facade", "lava", "wood_floor", "stone_floor")
LEVEL_GROUND_CLASSES = ("ice",)   # walkable ground that is level by nature: a frozen lake has no swell (30 Nov 2026)
PATH_CLASSES = ("path", "dirt")


# ------------------------------------------------------------------------------------------------ raster helpers
def box_blur(a: np.ndarray, r: int, axis: int) -> np.ndarray:
    if r <= 0:
        return a
    pad = [(0, 0)] * a.ndim
    pad[axis] = (r + 1, r)
    c = np.cumsum(np.pad(a, pad, mode="edge"), axis=axis, dtype=np.float64)
    n = a.shape[axis]
    hi = np.take(c, np.arange(2 * r + 1, 2 * r + 1 + n), axis=axis)
    lo = np.take(c, np.arange(0, n), axis=axis)
    return ((hi - lo) / (2 * r + 1)).astype(np.float32)


def gauss(a: np.ndarray, sigma_cells: float) -> np.ndarray:
    """Three box passes per axis (close to a Gaussian of that sigma)."""
    if sigma_cells <= 0.05:
        return a.astype(np.float32)
    r = max(1, int(round(math.sqrt(12.0 * sigma_cells * sigma_cells / 3.0 + 1.0) / 2.0 - 0.5)))
    out = a.astype(np.float32)
    for axis in (0, 1):
        for _ in range(3):
            out = box_blur(out, r, axis)
    return out


def distance(src: np.ndarray, limit_cells: int) -> np.ndarray:
    """Chamfer (3-4) distance in cells from the True cells of src, saturating at limit_cells."""
    big = np.float32(limit_cells + 1)
    d = np.where(src, np.float32(0), big).astype(np.float32)
    for _ in range(limit_cells + 1):
        prev = d
        n = d.copy()
        n[1:, :] = np.minimum(n[1:, :], d[:-1, :] + 1)
        n[:-1, :] = np.minimum(n[:-1, :], d[1:, :] + 1)
        n[:, 1:] = np.minimum(n[:, 1:], d[:, :-1] + 1)
        n[:, :-1] = np.minimum(n[:, :-1], d[:, 1:] + 1)
        s2 = np.float32(math.sqrt(2.0))
        n[1:, 1:] = np.minimum(n[1:, 1:], d[:-1, :-1] + s2)
        n[1:, :-1] = np.minimum(n[1:, :-1], d[:-1, 1:] + s2)
        n[:-1, 1:] = np.minimum(n[:-1, 1:], d[1:, :-1] + s2)
        n[:-1, :-1] = np.minimum(n[:-1, :-1], d[1:, 1:] + s2)
        d = np.minimum(n, big)
        if np.array_equal(d, prev):
            break
    return d


def value_noise(shape, wave_cells: float, seed: int) -> np.ndarray:
    """Smooth 0..1 noise: a coarse random lattice, bicubic-resized (deterministic)."""
    h, w = shape
    gh, gw = int(math.ceil(h / wave_cells)) + 3, int(math.ceil(w / wave_cells)) + 3
    rng = np.random.default_rng(seed)
    lattice = rng.random((gh, gw)).astype(np.float32)
    img = Image.fromarray(lattice).resize((int(gw * wave_cells), int(gh * wave_cells)), Image.BICUBIC)
    a = np.asarray(img, dtype=np.float32)[int(wave_cells):int(wave_cells) + h, int(wave_cells):int(wave_cells) + w]
    lo, hi = np.percentile(a, 1), np.percentile(a, 99)
    return np.clip((a - lo) / max(hi - lo, 1e-6), 0.0, 1.0)


def drawn_shore(screens: list, bundle: Path, H: int, W: int, cpx: int):
    """Signed distance (m, + land, - water) from the DRAWN waterline on the raster, from each outdoor screen's ground
    mask alpha (texel i of 96 at map x = i / 95 * 600, j of 64 at y = j / 63 * 400, edge to edge); NaN where a mask is
    missing or its alpha is clipped (farther than ~2 m from the line)."""
    out = np.full((H, W), np.nan, np.float32)
    n_masks = 0
    for s in screens:
        rel = s.get("ground_mask")
        if s.get("excluded") or not rel or s["indoor"] or s["sheet"].startswith("interior:"):
            continue
        path = bundle / rel
        if not path.exists():
            continue
        img = Image.open(path)
        if img.mode != "RGBA":
            continue
        a = np.asarray(img, dtype=np.float32)[:, :, 3] / 255.0           # 64 x 96
        mh, mw = a.shape
        c, r = s["col"], s["row"]
        px = (np.arange(SW // cpx) + 0.5) * cpx
        py = (np.arange(SH // cpx) + 0.5) * cpx
        u = px / SW * (mw - 1)
        v = py / SH * (mh - 1)
        u0 = np.clip(np.floor(u).astype(int), 0, mw - 2); fu = u - u0
        v0 = np.clip(np.floor(v).astype(int), 0, mh - 2); fv = v - v0
        top = a[v0][:, u0] * (1 - fu) + a[v0][:, u0 + 1] * fu
        bot = a[v0 + 1][:, u0] * (1 - fu) + a[v0 + 1][:, u0 + 1] * fu
        al = top * (1 - fv)[:, None] + bot * fv[:, None]
        d = np.where(np.abs(al - 0.5) < DRAWN_BAND, (al - 0.5) * SHORE_RANGE_CM / 100.0, np.nan)
        out[r * SH // cpx:(r + 1) * SH // cpx, c * SW // cpx:(c + 1) * SW // cpx] = d
        n_masks += 1
    return out, n_masks


def fade_out(values: np.ndarray, known: np.ndarray, decay: np.ndarray, steps: int) -> np.ndarray:
    """`values` where `known`, carried outward one cell per step (mean of the known 4-neighbours) times `decay`."""
    v = np.where(known, values, 0.0).astype(np.float64)
    k = known.copy()
    for _ in range(steps):
        acc = np.zeros_like(v)
        cnt = np.zeros_like(v)
        for dy, dx in ((0, 1), (0, -1), (1, 0), (-1, 0)):
            kv = np.roll(k, (dy, dx), axis=(0, 1))
            vv = np.roll(v, (dy, dx), axis=(0, 1))
            acc += np.where(kv, vv, 0.0)
            cnt += kv
        new = ~k & (cnt > 0)
        if not new.any():
            break
        v = np.where(new, acc / np.maximum(cnt, 1) * decay, v)
        k = k | new
    return np.where(k, v, 0.0).astype(np.float32)


def building_pads(project: Path, screens: list, H: int, W: int, cpx: int):
    """-> list of (bool footprint mask on the raster, dilated by PAD_M) for every building footprint of the structure sets
    and town houses (Content/Dink/Data/Art/*.json `footprints`: map px, yaw, rect_cm local)."""
    by_num = {s["screen"]: s for s in screens}
    pads = []
    for name in ("town_houses.json", "structure_sets.json"):
        f = project / "Content/Dink/Data/Art" / name
        if not f.exists():
            continue
        rows = json.loads(f.read_text()).get("screens", {})
        for key, row in rows.items():
            s = by_num.get(int(key))
            if not s or s.get("excluded"):
                continue
            mpp = math.dist(s["corners"]["nw"], s["corners"]["ne"]) / SW
            for fp in row.get("footprints", []) or []:
                (px, py), yaw, (x0, y0, x1, y1) = fp["px"], math.radians(fp.get("yaw", 0.0)), fp["rect_cm"]
                pad = PAD_M * 100.0
                x0, y0, x1, y1 = x0 - pad, y0 - pad, x1 + pad, y1 + pad
                gx = s["col"] * SW + px
                gy = s["row"] * SH + py
                r = math.hypot(max(abs(x0), abs(x1)), max(abs(y0), abs(y1))) / (100.0 * mpp)
                ys = slice(max(0, int((gy - r) // cpx)), min(H, int((gy + r) // cpx) + 1))
                xs = slice(max(0, int((gx - r) // cpx)), min(W, int((gx + r) // cpx) + 1))
                if ys.start >= ys.stop or xs.start >= xs.stop:
                    continue
                cy, cx = np.mgrid[ys, xs]
                dx = ((cx + 0.5) * cpx - gx) * mpp * 100.0
                dy = ((cy + 0.5) * cpx - gy) * mpp * 100.0
                lx = dx * math.cos(yaw) + dy * math.sin(yaw)
                ly = -dx * math.sin(yaw) + dy * math.cos(yaw)
                m = np.zeros((H, W), bool)
                m[ys, xs] = (lx >= x0) & (lx <= x1) & (ly >= y0) & (ly <= y1)
                if m.any():
                    pads.append(m)
    return pads


def smin(a, b, k):
    """Smooth minimum (k in the units of a and b)."""
    return np.minimum(a, b) - k * np.log1p(np.exp(-np.abs(a - b) / k))


def parse_screens(text: str):
    if text in ("", "all"):
        return None
    out = set()
    for part in text.split(","):
        if "-" in part:
            a, b = part.split("-")
            out.update(range(int(a), int(b) + 1))
        elif part:
            out.add(int(part))
    return out


# ------------------------------------------------------------------------------------------------ inputs
def flat_screens(project: Path, screens: list) -> dict:
    """Screens that keep a flat floor: interiors, dungeons, settlements, authored art screens, town houses."""
    out = {}
    for s in screens:
        n = s["screen"]
        if s["indoor"]:
            out[n] = "indoor"
        elif s["kind"] in ("interior", "dungeon"):
            out[n] = s["kind"]
        elif s["kind"] == "settlement":
            out[n] = "settlement"
    art = project / "Content/Dink/Data/Art"
    for f in sorted(art.glob("*.json")):
        try:
            j = json.loads(f.read_text())
        except Exception:
            continue
        if not isinstance(j, dict):
            continue
        for key in ("hide_screen_visuals", "authored_collision_screens"):
            for v in j.get(key) or []:
                if isinstance(v, (int, float)):
                    out.setdefault(int(v), f"authored ({f.name})")
        if isinstance(j.get("screen"), int) and j.get("hide_screen_visuals"):
            out.setdefault(int(j["screen"]), f"authored ({f.name})")
        if f.name == "town_houses.json" and isinstance(j.get("screens"), dict):
            for k in j["screens"]:
                out.setdefault(int(k), "town houses")
    return out


def reached_mask(sid: str, hard: np.ndarray, comps: list) -> tuple[np.ndarray, int]:
    """Pixels of the walkable components tools/analyse marks reached (matched by area and bbox, as the bundle export
    does). A component it labelled differently counts as reached when a reached component's centroid lies in it or
    their boxes overlap by more than half (never raise ground someone may stand on)."""
    walk = hard == 0
    labels, n = label_components(walk)
    if n == 0:
        return np.zeros_like(walk), 0
    flat = labels.ravel()
    area = np.bincount(flat, minlength=n + 1)
    yy, xx = np.indices(labels.shape)
    bx0 = np.full(n + 1, SW); by0 = np.full(n + 1, SH); bx1 = np.zeros(n + 1, int); by1 = np.zeros(n + 1, int)
    nz = flat > 0
    np.minimum.at(bx0, flat[nz], xx.ravel()[nz]); np.minimum.at(by0, flat[nz], yy.ravel()[nz])
    np.maximum.at(bx1, flat[nz], xx.ravel()[nz] + 1); np.maximum.at(by1, flat[nz], yy.ravel()[nz] + 1)
    key = {(int(area[l]), int(bx0[l]), int(by0[l]), int(bx1[l]), int(by1[l])): l for l in range(1, n + 1)}
    reached = np.zeros(n + 1, bool)
    unmatched = 0
    for c in comps:
        k = (int(c["area_px"]), *[int(v) for v in c["bbox"]])
        if k in key:
            if c.get("reached"):
                reached[key[k]] = True
            continue
        if not c.get("reached"):
            continue
        unmatched += 1
        cx, cy = int(c["centroid"][0]), int(c["centroid"][1])
        if 0 <= cx < SW and 0 <= cy < SH and labels[cy, cx] > 0:
            reached[labels[cy, cx]] = True
        x0, y0, x1, y1 = c["bbox"]
        sub = labels[y0:y1, x0:x1]
        for l in np.unique(sub[sub > 0]):
            ox = max(0, min(x1, bx1[l]) - max(x0, bx0[l])); oy = max(0, min(y1, by1[l]) - max(y0, by0[l]))
            if ox * oy > 0.5 * (bx1[l] - bx0[l]) * (by1[l] - by0[l]):
                reached[l] = True
    return reached[labels] & walk, unmatched


# ------------------------------------------------------------------------------------------------ main build
def build(data: Path, bundle: Path, project: Path, only=None, log=print):
    screens = json.loads((bundle / "screens.json").read_text())["screens"]
    collision = json.loads((bundle / "collision.json").read_text())["screens"]
    tile_classes = {int(r["tile_num"]): r for r in csv.DictReader(open(data / "tools/data/tile_classes.csv", encoding="utf-8"))}
    connectivity = json.loads((data / "tools/analyse/out/connectivity.json").read_text())["components"]
    dinkex = data / "tools/dinkex/out"
    flat_of = flat_screens(project, screens)
    if only is not None:
        # a test region: everything outside it keeps its flat sheet, and the region falls off to meet it
        for s in screens:
            if s["screen"] not in only:
                flat_of.setdefault(s["screen"], "outside the landforms region")

    W, H = COLS * SW // CELL_PX, ROWS * SH // CELL_PX
    cpx = CELL_PX
    valid = np.zeros((H, W), bool)          # an outdoor screen with height here
    mpp = np.full((H, W), 0.069, np.float32)  # metres per map pixel of the cell's screen
    sea = np.zeros((H, W), np.float32)
    escarpment = np.zeros((H, W), bool)
    flat_src = np.zeros((H, W), bool)
    frac = {k: np.zeros((H, W), np.float32) for k in ("reach", "obj", "water", "water_reached", "rock_cliff_face", "rock_rock_mass",
                                                       "rock_cave_wall", "canopy", "chasm", "hill", "path", "facade")}
    by_num = {s["screen"]: s for s in screens}
    stats = {"screens": 0, "unmatched_components": 0}
    for s in screens:
        n = s["screen"]
        if s.get("excluded"):
            continue
        c, r = s["col"], s["row"]
        ys, xs = slice(r * SH // cpx, (r + 1) * SH // cpx), slice(c * SW // cpx, (c + 1) * SW // cpx)
        corners = s["corners"]
        m_per_px = math.dist(corners["nw"], corners["ne"]) / SW
        mpp[ys, xs] = m_per_px
        if n in flat_of:
            flat_src[ys, xs] = True
        if s["indoor"] or s["sheet"].startswith("interior:"):
            continue
        sea[ys, xs] = float(s.get("water_sea", 1.0 if s["kind"] == "sea" else 0.0) or 0.0)
        scr = json.loads((dinkex / "screens" / f"{s['id']}.json").read_text())
        hard = read_index_png(dinkex / scr["hardness"]["image"])
        terr = np.empty((8, 12), object)
        terr[:] = ""
        for t in scr["tiles"]:
            terr[t["row"], t["col"]] = (tile_classes.get(t["num"]) or {}).get("terrain", "")
            if t["num"]//128 in (5,6) and terr[t["row"], t["col"]] == "cliff_face":
                y0, x0 = ys.start + t["row"]*50//cpx, xs.start + t["col"]*50//cpx
                escarpment[y0:y0+50//cpx,x0:x0+50//cpx] = True
        tpix = np.repeat(np.repeat(terr, 50, axis=0), 50, axis=1)
        reached, unmatched = reached_mask(s["id"], hard, connectivity.get(s["id"], []))
        stats["unmatched_components"] += unmatched
        coll = collision.get(s["id"], {})
        fill_water = np.zeros((SH, SW), bool)
        for x0, y0, x1, y1 in coll.get("fill_water", []):
            fill_water[y0:y1, x0:x1] = True
        fill_solid = np.zeros((SH, SW), bool)
        for x0, y0, x1, y1 in coll.get("fill_solid", []):
            fill_solid[y0:y1, x0:x1] = True
        obj = np.isin(hard, (100, 200))
        is_water_tile = tpix == "water"
        # water the collision lets a walker into (hardness 0, not filled): fords and shallows; wading water, never raised
        wade_water = is_water_tile & (hard == 0) & ~fill_water & ~fill_solid
        reached = reached | wade_water
        free = ~reached & ~obj
        water = (is_water_tile & ~reached) | fill_water
        rocks = {k: free & (tpix == k) & ~water for k in ROCK_CLASSES}
        canopy = free & (tpix == "forest_canopy") & ~water
        chasm = free & np.isin(tpix, ("chasm", "void")) & ~water
        facade = free & np.isin(tpix, FLAT_TILE_CLASSES) & ~water
        facade = facade | (np.isin(tpix, LEVEL_GROUND_CLASSES) & ~water)
        hill = free & ~water & ~canopy & ~chasm & ~facade & ~np.logical_or.reduce(list(rocks.values()))
        path = reached & np.isin(tpix, PATH_CLASSES)

        def down(m):
            return m.reshape(SH // cpx, cpx, SW // cpx, cpx).mean(axis=(1, 3)).astype(np.float32)

        frac["reach"][ys, xs] = down(reached)
        frac["obj"][ys, xs] = down(obj)
        frac["water"][ys, xs] = down(water)
        frac["water_reached"][ys, xs] = down(is_water_tile & reached & ~fill_water)
        for k in ROCK_CLASSES:
            frac["rock_" + k][ys, xs] = down(rocks[k])
        frac["canopy"][ys, xs] = down(canopy)
        frac["chasm"][ys, xs] = down(chasm)
        frac["hill"][ys, xs] = down(hill)
        frac["path"][ys, xs] = down(path)
        frac["facade"][ys, xs] = down(facade)
        valid[ys, xs] = True
        stats["screens"] += 1
    log(f"landforms: {stats['screens']} outdoor screens rasterised ({W} x {H} cells of {cpx} px), "
        f"{stats['unmatched_components']} reached components matched loosely")

    mpc = mpp * cpx                                   # metres per cell
    land_support = (frac["reach"] + frac["obj"]) >= 0.5
    walk = frac["reach"] >= 0.5
    # --- land undulation (map-pixel space: continuous over every shared edge)
    wave = LAND_WAVE_PX / cpx
    n1 = value_noise((H, W), wave, 1997)
    n2 = value_noise((H, W), wave * 0.37, 2026)
    n3 = value_noise((H, W), wave * 0.6, 15)
    land = LAND_BASE_M + LAND_AMP_M * (0.72 * n1 + 0.28 * n2)
    land -= PATH_WEAR_M * np.clip(gauss(frac["path"], 2.0) * 1.6, 0.0, 1.0)
    # --- shoreline: signed distance (cells, + land, - water) to the 1997 water outline, steps rounded off
    water = frac["water"] >= 0.5
    water_any = water | (frac["water_reached"] >= 0.5)
    lim = 80
    d_out = distance(water_any, lim)
    d_in = distance(~water_any, lim)
    sd = np.where(water_any, -(d_in - 0.5), d_out - 0.5).astype(np.float32)
    sd_s = gauss(sd, SHORE_BLUR_PX / cpx)
    dev = SHORE_DEVIATION_PX / cpx
    sd_s = np.clip(sd_s, sd - dev, sd + dev)
    s_1997 = sd_s * mpc
    # the drawn waterline (#150) where the masks measure it; the 1997 shoreline beyond, joined by a fading correction
    s_draw, n_masks = drawn_shore(screens, bundle, H, W, cpx)
    band = np.isfinite(s_draw) & valid
    corr = fade_out(np.where(band, s_draw - s_1997, 0.0), band, np.exp(-mpc / DRAWN_FADE_M), 40)
    s_m = np.where(band, s_draw, s_1997 + corr).astype(np.float32)
    drawn_water = valid & (s_m < 0)
    stats["drawn_masks"] = n_masks
    stats["drawn_band_cells"] = int(band.sum())
    log(f"landforms: drawn waterline from {n_masks} ground masks ({int(band.sum())} cells in the measured band)")
    bank = np.where(s_m > 0, 1.0 - np.exp(-np.maximum(s_m, 0) / BANK_M), 0.0)
    depth = BED_DEPTH_M + (SEA_BED_DEPTH_M - BED_DEPTH_M) * sea
    # a shallow shelf first (the shore water's clear-to-deep colour runs over the first two metres of the mask, and the
    # single-layer water darkens with real depth), then the bed falls away
    t = np.clip((np.maximum(-s_m, 0) - BED_SHELF_M) / BED_WIDTH_M, 0.0, 1.0)
    bed = -(BED_SHELF_DEPTH_M * np.clip(np.maximum(-s_m, 0) / 0.5, 0.0, 1.0) + depth * t * t * (3.0 - 2.0 * t))
    # --- rises of the ground nobody reaches
    d_walk = distance(land_support | water_any, 160) * mpc        # metres to reachable ground (or water's edge)
    rise = np.zeros((H, W), np.float32)
    for k in ROCK_CLASSES:
        amp, width = RISE[k]
        f = gauss(frac["rock_" + k], 1.0)
        rise = np.maximum(rise, f * amp * (0.75 + 0.5 * n3) * (1.0 - np.exp(-d_walk / width)))
    for k in ("canopy", "hill"):
        amp, width = RISE[k]
        f = gauss(frac[k], 1.0)
        rise = np.maximum(rise, f * amp * (0.6 + 0.8 * n3) * (1.0 - np.exp(-d_walk / width)))
    rise = gauss(rise, RISE_BLUR_CELLS)            # the 1997 outlines scallop; a hillside does not
    rock_any = sum(frac["rock_" + k] for k in ROCK_CLASSES)
    d_rock = distance(rock_any >= 0.5, 40) * mpc
    land = land + FOOTHILL_M * np.exp(-d_rock / 3.0) * (1.0 - walk * 0.3)
    chasm_drop = gauss(frac["chasm"], 1.0) * CHASM_DEPTH_M * (1.0 - np.exp(-d_walk / 1.2))
    # --- compose
    # walkable 1997 land under the drawn water (its shallow edge, bridge decks) is not a bed: bank 0 there, i.e. 0
    bed_here = drawn_water & ~(walk & ~(frac["water_reached"] >= 0.5))
    h = np.where(bed_here, bed, land * bank)
    h = h + rise - chasm_drop
    # --- the play camera: under the line from the camera to Dink within the boom's reach of any walkable point
    d_cam = distance(walk, 200) * mpc
    cap = np.where(d_cam <= CAMERA_REACH_M, CAMERA_BASE_M + CAMERA_SLOPE * d_cam,
                   CAMERA_BASE_M + CAMERA_SLOPE * CAMERA_REACH_M + CAMERA_OPEN_SLOPE * (d_cam - CAMERA_REACH_M))
    h = np.where(h > land, smin(h, land + cap, SOFT_MIN_M), h)
    # --- flat things (interiors, settlements, authored screens, building facades) with a smooth falloff
    flat = flat_src | (frac["facade"] >= 0.5)
    d_flat = distance(flat, 200) * mpc
    f = 1.0 - np.clip(d_flat / FLAT_FALLOFF_M, 0.0, 1.0)
    f = f * f * (3.0 - 2.0 * f)
    h = (1.0 - f) * h + f * np.minimum(bed * drawn_water, 0.0)
    # --- final smoothing, then the hard rules on reachable ground
    h = gauss(h, FINAL_BLUR_CELLS)
    # --- buildings (#184 structure sets, town houses) stand on level ground: each footprint (plus PAD_M) at its mean
    # height, blending back over PAD_FALLOFF_M (a house is one mesh at one height; a slope under it would bury a corner)
    pads = building_pads(project, screens, H, W, cpx)
    used = 0
    for m in pads:
        escarpment[m] = False
        dry = m & ~drawn_water & ~(frac["water_reached"] >= 0.5)
        wet = dry.sum() < 0.7 * m.sum()
        # a bridge or a jetty over water: its walkable deck at 0 (the bridge mesh's level), the water keeps its bed
        level = 0.0 if wet else float(h[dry].mean())
        used += 1
        yy, xx = np.nonzero(m)
        g = 40
        ys = slice(max(0, yy.min() - g), min(H, yy.max() + g + 1))
        xs = slice(max(0, xx.min() - g), min(W, xx.max() + g + 1))
        d = distance(m[ys, xs], g) * mpc[ys, xs]
        t = 1.0 - np.clip(d / PAD_FALLOFF_M, 0.0, 1.0)
        t = t * t * (3.0 - 2.0 * t)
        blend = ((1.0 - t) * h[ys, xs] + t * level).astype(np.float32)
        # never over the walkable 1997 water (fords): it keeps its wading depth below
        keep = (frac["water_reached"][ys, xs] >= 0.5) | (~walk[ys, xs] if wet else False)
        h[ys, xs] = np.where(keep, h[ys, xs], blend)
    stats["building_pads"] = used
    land_cap = (1.0 - f) * land * bank + WALK_RISE_MAX_M
    # water the 1997 hardness lets Dink walk (fords, shallows): he wades in it, shallow at its edges and at most WADE_DEPTH_M
    # deep; the rest of the walkable ground stays at or above 0 (the importer's flat floor). Deep, blocked water keeps its bed.
    wade_water = frac["water_reached"] >= 0.5
    d_wade = distance(~wade_water, 40) * mpc
    wade = -WADE_DEPTH_M * (1.0 - np.exp(-np.maximum(d_wade - 0.5 * mpc, 0) / WADE_WIDTH_M))
    wade = gauss(np.where(wade_water, wade, 0.0), 1.0)
    floor = np.where(wade < -0.005, np.maximum(wade, -WADE_DEPTH_M), 0.0)
    h = np.where(walk, np.clip(h, floor, np.maximum(land_cap, floor)), h)
    h = np.where(walk & wade_water, np.minimum(h, floor), h)
    h = np.where(valid, h, 0.0).astype(np.float32)
    escarpment &= valid & ~flat & ~water_any & ~drawn_water & ~wade_water & (h >= 0)
    # Leave the fitted rim of a shaft, an entrance or the moving boulder on the original bed.
    placements = json.loads((bundle/"placements.json").read_text())["placements"]
    for p in placements:
        if not p["is_warp"] and p["class_id"] != "ground_hole_dark" and p["script"] != "s1-roc":
            continue
        s = by_num[p["screen"]]
        i = (s["col"]*SW + p["map_x"])//cpx
        j = (s["row"]*SH + p["map_y"])//cpx
        escarpment[max(0,j-11):j+12, max(0,i-11):i+12] = False
    lift = np.zeros_like(h)
    yy,xx = np.nonzero(escarpment)
    if len(yy):
        x0,y0 = max(0,xx.min()-2), max(0,yy.min()-2)
        window = np.s_[y0:yy.max()+3, x0:xx.max()+3]
        old = h[window].copy()
        h[window] = escarpment_height(old, escarpment[window], mpc[window], (x0,y0))
        lift[window] = h[window]-old
        stats["escarpment_cells"] = int(np.count_nonzero(h[window]>old))
    return {"h": h, "bundle": bundle, "placements": placements, "escarpment_lift": lift, "valid": valid, "walk": walk, "water": water_any | drawn_water, "drawn_water": drawn_water, "s_m": s_m, "mpp": mpp, "flat_of": flat_of, "screens": screens,
            "by_num": by_num, "W": W, "H": H, "stats": stats, "rise": rise, "frac": frac}


def escarpment_height(base, mask, metres, origin=(0,0)):
    """Lift the walkable core without moving the valley floor or cutting off the route across screen rims.

    Propagate a grade limit in *metres*, including diagonals. Work on the combined region so the shaping runs
    across map seams and winds down naturally around openings. Never lower existing peaks or alter the water.
    """
    if not mask.any():
        return base
    y,x = np.indices(mask.shape, dtype=np.float32)
    x += origin[0]
    y += origin[1]
    crest = (3.63 + 1.06*np.sin(x*.058+y*.044) + .52*np.sin(y*.067-x*.109)
             + .29*np.sin(x*.196+np.sin(y*.143)*1.4) + .16*np.cos(y*.284+x*.109))
    # Leave one cell of the original surface at the outer boundary so that the
    # bilinear vertex sampler never writes through to a different biome or settlement.
    active = mask.copy()
    active[1:-1,1:-1] &= mask[2:,1:-1] & mask[:-2,1:-1] & mask[1:-1,2:] & mask[1:-1,:-2]
    top = np.where(active, np.maximum(crest,base), base)
    # Softer seams wash back further than neighbouring resistant rock.
    metres = metres*(.92+.08*np.sin(.094*x+.6*np.sin(y*.11)))
    # No step over 0.285 m per metre of travel. The eight directions bound the intermediate grades too.
    for _ in range(96):
        prev = top
        top = prev.copy()
        for dy,dx in ((0,1),(1,0),(1,1),(1,-1)):
            a = (slice(dy,None),slice(max(dx,0),min(dx,0) or None))
            b = (slice(None,-dy or None),slice(max(-dx,0),-max(dx,0) or None))
            limit = (0.285*math.hypot(dx,dy))*np.minimum(metres[a],metres[b])
            np.minimum(top[a], prev[b]+limit, out=top[a])
            np.minimum(top[b], prev[a]+limit, out=top[b])
        np.maximum(top,base,out=top)
        if np.array_equal(prev,top):
            break
    return top


def vertex_grid(h: np.ndarray, col: int, row: int) -> np.ndarray:
    """Heights (m) at map pixels (i * GRID_PX, j * GRID_PX) of one screen, bilinear on the cell centres."""
    cpx = CELL_PX
    gx = (col * SW + np.arange(GW) * GRID_PX) / cpx - 0.5
    gy = (row * SH + np.arange(GH) * GRID_PX) / cpx - 0.5
    gx = np.clip(gx, 0, h.shape[1] - 1.001)
    gy = np.clip(gy, 0, h.shape[0] - 1.001)
    x0 = np.floor(gx).astype(int); y0 = np.floor(gy).astype(int)
    fx = (gx - x0)[None, :]; fy = (gy - y0)[:, None]
    a = h[np.ix_(y0, x0)]; b = h[np.ix_(y0, x0 + 1)]; c = h[np.ix_(y0 + 1, x0)]; d = h[np.ix_(y0 + 1, x0 + 1)]
    return (a * (1 - fx) + b * fx) * (1 - fy) + (c * (1 - fx) + d * fx) * fy


def checks(res, grids: dict) -> dict:
    """Walkable slope, camera line of sight on a sample of walkable points, seam continuity."""
    h, walk, mpp = res["h"], res["walk"], res["mpp"]
    mpc = mpp * CELL_PX
    # slope between neighbouring walkable cells only (a walkable cell beside a cliff is not on the cliff)
    sl = []
    for dy, dx in ((0, 1), (1, 0), (1, 1), (1, -1)):
        b = np.roll(h, (-dy, -dx), axis=(0, 1))
        wb = np.roll(walk, (-dy, -dx), axis=(0, 1))
        ok = walk & wb
        if dy:
            ok[-dy:, :] = False
        if dx > 0:
            ok[:, -dx:] = False
        if dx < 0:
            ok[:, :-dx] = False
        sl.append((np.abs(b - h) / (mpc * math.hypot(dx, dy)))[ok])
    ws = np.concatenate(sl) if sl else np.zeros(0)
    out = {"walk_slope_max_deg": float(np.degrees(np.arctan(ws.max()))) if ws.size else 0.0,
           "walk_slope_p99_deg": float(np.degrees(np.arctan(np.percentile(ws, 99)))) if ws.size else 0.0,
           "walk_slope_p999_deg": float(np.degrees(np.arctan(np.percentile(ws, 99.9)))) if ws.size else 0.0,
           "walk_cells_over_20deg": int((ws > math.tan(math.radians(20))).sum()),
           "walk_height_min_m": float(h[walk].min()) if walk.any() else 0.0, "walk_height_max_m": float(h[walk].max()) if walk.any() else 0.0}
    # camera: boom 400 cm at pitch -12 from the pivot 96 cm above the feet, 16 yaws, every 6th walkable cell;
    # a ray is blocked when the ground anywhere along it comes within the boom's probe (12 cm) of the line
    ys, xs = np.nonzero(walk)
    sel = np.arange(0, len(ys), 6)
    ys, xs = ys[sel], xs[sel]
    blocked = 0
    worst = {}
    pitch = math.radians(12.0)
    for k in range(16):
        a = 2 * math.pi * k / 16
        ray = np.zeros(len(ys), bool)
        for t in np.linspace(0.1, 1.0, 12):
            dist_m = 4.0 * math.cos(pitch) * t
            line = h[ys, xs] + 0.96 + 4.0 * math.sin(pitch) * t
            step = dist_m / mpc[ys, xs]
            sx = np.clip(np.round(xs + math.cos(a) * step).astype(int), 0, h.shape[1] - 1)
            sy = np.clip(np.round(ys + math.sin(a) * step).astype(int), 0, h.shape[0] - 1)
            ray |= h[sy, sx] > line - 0.12
        blocked += int(ray.sum())
        for yy, xx in zip(ys[ray], xs[ray]):
            scr = (yy * CELL_PX // SH) * COLS + (xx * CELL_PX // SW) + 1
            worst[scr] = worst.get(scr, 0) + 1
    out["camera_rays"] = int(len(ys) * 16)
    out["camera_rays_blocked"] = blocked
    out["camera_blocked_rays_by_screen"] = dict(sorted(worst.items(), key=lambda kv: -kv[1])[:15])
    # seams: shared edge values of grid neighbours must be equal (they are sampled from one raster)
    worst_seam = 0.0
    for n, g in grids.items():
        c, r = (n - 1) % COLS, (n - 1) // COLS
        e = grids.get(n + 1) if c + 1 < COLS else None
        if e is not None:
            worst_seam = max(worst_seam, float(np.abs(g[:, -1] - e[:, 0]).max()))
        s = grids.get(n + COLS)
        if s is not None:
            worst_seam = max(worst_seam, float(np.abs(g[-1, :] - s[0, :]).max()))
    out["seam_max_mm"] = round(worst_seam * 1000.0, 3)
    return out


def windemere_bed(grid):
    """Submerge the dry ridges beneath the missing deck. Keep gameplay on the flat bridge."""
    y, x = np.indices(grid.shape) * GRID_PX
    centre = 188 + 4 * np.sin((x-153) * .056)
    depth = np.clip((59. - abs(y-centre)) / 26., 0., 1.)
    depth *= np.clip((93. - abs(x-250.)) / 41., 0., 1.)
    return np.minimum(grid, -.34 * depth, where=depth > 0., out=grid.copy())


def koka_bed(grid):
    """Bring the hard western lip down to the ford where fish1 lands its splash.

    Stay within the existing wading depth. End a full row short of the seam.
    """
    y, x = np.indices(grid.shape) * GRID_PX
    radius = np.hypot((x - 184.) / 34., (y - 370.) / 28.)
    t = np.clip((1 - radius) * 1.8, 0., 1.)
    bed = -.165 + .065 * radius
    return grid + np.minimum(bed - grid, 0.) * (t*t*(3 - 2*t))


def grade_escarpment(grids, screens, floors):
    """Constrain the actual quantised surface along the four pairs of neighbouring vertices.

    The world layout stretches and shears the map. Each screen contributes its own metre distances.
    Two sides of a rim address one height, so the tighter limit wins. Only new rises can be lowered.
    """
    if not floors:
        return
    shape = ROWS*(GH-1)+1, COLS*(GW-1)+1
    ceiling = np.zeros(shape, np.int32)
    ground = np.zeros_like(ceiling)
    edges = []
    u,v = np.meshgrid(np.linspace(0,1,GW),np.linspace(0,1,GH))
    u,v = u[...,None],v[...,None]
    windows = {}
    for n,base in floors.items():
        s = screens[n]
        x,y = s["col"]*(GW-1),s["row"]*(GH-1)
        cut = windows[n] = np.s_[y:y+GH,x:x+GW]
        ceiling[cut] = np.rint(grids[n]*1000)
        ground[cut] = np.rint(base*1000)
        nw,ne,sw,se = [np.asarray(s["corners"][k]) for k in ("nw","ne","sw","se")]
        xy = (1-v)*((1-u)*nw+u*ne)+v*((1-u)*sw+u*se)
        ids = (y+np.arange(GH)[:,None])*shape[1]+x+np.arange(GW)
        for dy,dx in ((0,1),(1,0),(1,1),(1,-1)):
            a = (slice(dy,None),slice(max(dx,0),min(dx,0) or None))
            b = (slice(None,-dy or None),slice(max(-dx,0),-max(dx,0) or None))
            mm = np.floor(np.linalg.norm(xy[a]-xy[b],axis=2)*300.).astype(np.int32)
            edges.append((ids[a].ravel(),ids[b].ravel(),mm.ravel()))
    i,j,limit = (np.concatenate(items) for items in zip(*edges))
    height = ceiling.ravel()
    for _ in range(GW+GH):
        previous = height.copy()
        np.minimum.at(height,i,previous[j]+limit)
        np.minimum.at(height,j,previous[i]+limit)
        np.maximum(height,ground.ravel(),out=height)
        if np.array_equal(height,previous):
            break
    else:
        raise ValueError("Escarpment grade did not settle")
    for n,cut in windows.items():
        grids[n] = ceiling[cut]*.001


# Half-width of the supplied pool mesh and the surveyed dry contact elevation in metres.
# On 58 the old isolated peak lifted the entire body above the neighbouring ground.
POOL_BEDS = {
    'S058_P06': (2.60,.342), 'S091_P21': (1.15,.365), 'S092_P01': (1.30,.205),
    'S094_P01': (1.30,.332), 'S157_P04': (1.40,.212), 'S158_P07': (1.55,.210),
    'S222_P04': (1.10,.320), 'S222_P05': (1.80,.372), 'S238_P12': (1.55,1.039),
}


def pool_beds(grids, screens, placements):
    """Seat a placed, level blood sheet. Keep every shared rim and wet bed fixed."""
    y,x = np.mgrid[0:1:complex(GH),0:1:complex(GW)]
    u,v = x[...,None],y[...,None]
    for p in placements:
        n = p['screen']
        if p['id'] not in POOL_BEDS or n not in grids:
            continue
        half,z = POOL_BEDS[p['id']]
        s = screens[n]
        nw,ne,sw,se = (np.array(s['corners'][k]) for k in ('nw','ne','sw','se'))
        xy = (1-v)*((1-u)*nw+u*ne)+v*((1-u)*sw+u*se)
        # Cover every cell under the square, including its anchor at the map
        # hotspot and the horizontal shift from that point to the sprite centre.
        centre = np.array(p['world']) + [p['card']['offset_x_m'],0.]
        dx,dy = np.moveaxis(np.abs(xy-centre),-1,0)
        step = max(np.max(np.abs(np.diff(xy,axis=axis)).sum(axis=2)) for axis in (0,1))
        gap = np.hypot(np.maximum(0.,dx-half-step),np.maximum(0.,dy-half-step))
        g = grids[n]
        # Ease the transition into the slope. Do not introduce a sharp step at
        # the south edge where the enclosing ridge on 58 rises away from the pool.
        # Clamp once against a fixed profile, so a second export cannot
        # push the same ground further down. Approach the pool horizontally.
        limit = .21*gap**2/(.43+gap)
        eased = np.clip(g,z-limit,z+limit)
        if np.any((g<=0)&(gap==0)) or np.any(gap[[0,-1],:]<2.1) or np.any(gap[:,[0,-1]]<2.1):
            raise ValueError('Pool overlaps water or a screen edge on '+p['id'])
        fixed = np.where((gap<5.5)&(g>0),eased,g)
        if not (np.array_equal(fixed[[0,-1]],g[[0,-1]]) and np.array_equal(fixed[:,[0,-1]],g[:,[0,-1]])):
            raise ValueError('Pool disturbed a shared rim on '+p['id'])
        grids[n] = fixed


def installed_grids(directory):
    """Load the actual per-screen values for a scoped refresh, rejecting an incomplete or mismatched atlas."""
    meta = json.loads((directory/"landforms.json").read_text())
    payload = (directory/meta["atlas"]).read_bytes()
    if (meta["schema"] != SCHEMA or meta["grid_px"] != GRID_PX or meta["grid"] != [GW,GH]
            or hashlib.sha1(payload).hexdigest() != meta["atlas_sha1"]):
        raise ValueError("Incompatible installed landforms")
    atlas = np.asarray(Image.open(io.BytesIO(payload))).astype(np.int32) - 32768
    result = {}
    for row in meta["screens"]:
        x,y = row["atlas"]
        tile = atlas[y:y+GH,x:x+GW]
        if tile.shape != (GH,GW) or tile.min()!=row["min_mm"] or tile.max()!=row["max_mm"]:
            raise ValueError(f"Corrupt landform on screen {row['screen']}")
        result[row["screen"]] = tile * .001
    return result


def chasm_island(grid):
    """Keep the isolated cap on SCR_093. Cut down only the old dome above it."""
    y, x = np.mgrid[:GH, :GW]
    dx, dy = x - 29., y - 30.
    # A dipping bed, with a broken step on the south-east corner.
    fault = .36 * np.clip(.7*dx + dy - 1.1 + .6*np.sin(dx), 0., 1.)
    shelf = 1.17 - .033*dx + .021*dy + .079*np.sin(1.4*dx + .8*dy) - fault
    cap = (np.abs(dx) <= 8) & (np.abs(dy) <= 8)
    return np.where(cap, np.minimum(grid, shelf), grid)


SHEET_BANKS = (244, 385, 438, 465, 494, 633, 736)


def shore_samples(mask):
    """Bilinear sampling at the actual terrain vertices, including both ends."""
    x = np.linspace(0., mask.shape[1]-1, GW)
    y = np.linspace(0., mask.shape[0]-1, GH)
    cols = np.array([np.interp(x, np.arange(mask.shape[1]), row) for row in mask])
    return np.array([np.interp(y, np.arange(mask.shape[0]), col) for col in cols.T]).T


def sheet_bed(grid, mask):
    """Fit a dry bank and a shallow wading bed. Leave shared edges for the join pass."""
    a = shore_samples(mask)
    depth = np.clip(1. - a/127.5, 0., 1.)
    bed = -.23 * depth**1.4
    wet = np.where(depth >= .96, np.minimum(grid, bed), bed)
    fitted = np.where(a >= 127.5, np.maximum(grid, 0.), wet)
    result = grid.copy()
    result[1:-1, 1:-1] = fitted[1:-1, 1:-1]
    return result


def sheet_beds(grids, bundle, screens):
    def alpha(n):
        with Image.open(bundle / screens[n]['ground_mask']) as im:
            return np.asarray(im.getchannel('A'))

    for n in SHEET_BANKS:
        if n in grids:
            grids[n] = sheet_bed(grids[n], alpha(n))

    # At the river mouth, the marsh and Koka beach a wet bank itself
    # crosses a screen edge. Work on one strip including the shared row
    # and lower the dry shoulder gently, leaving the other joins alone.
    for first, last, axis in ((464, 465, 1), (633, 634, 1), (704, 736, 0)):
        if first not in grids or last not in grids:
            continue
        def pair(a, b):
            return np.concatenate((np.take(a, np.arange(a.shape[axis]-1), axis=axis), b), axis=axis)
        z = pair(grids[first], grids[last])
        a = pair(shore_samples(alpha(first)), shore_samples(alpha(last)))
        y, x = np.indices(z.shape)
        if first == 464:
            zone = (y >= 14) & (y <= 34) & (x >= 55) & (x < 67)
        elif first == 633:
            zone = (y >= 26) & (y < 40) & (x >= 41) & (x < 66)
        else:
            zone = (y >= 37) & (y <= 73) & (x >= 48)
        # Higher ground slopes into the channel at up to 18 cm per
        # grid interval. Do not deepen an already submerged shelf.
        bed = np.where(zone & (a < 127.5), -.23*np.clip(1. - a/127.5, 0., 1.)**1.4, np.inf)
        for _ in range(12):
            padded = np.pad(bed, 1, mode='edge')
            rim = np.minimum.reduce((padded[1:-1,:-2], padded[1:-1,2:],
                                     padded[:-2,1:-1], padded[2:,1:-1]))
            bed = np.minimum(bed, rim+.18)
        z = np.where(zone, np.minimum(z, bed), z)
        grids[first] = z[:GH, :GW]
        grids[last] = z[-GH:, -GW:]


def islet_beds(grids,bundle,screens):
    """Continue the two isolated water fills to open sea, leaving shared rows and the cliff footings intact."""
    for n in (117,298):
        if n not in grids:
            continue
        s = screens[n]
        if s['reached']:
            raise ValueError(f'Review the playable shore on {n} before deepening it')
        with Image.open(bundle/s['ground_mask']) as im:
            alpha = shore_samples(np.asarray(im.getchannel('A')))
        y,x = np.indices((GH,GW))
        if n==117:
            # Return to the house on 149 across the last six metres.
            fade = np.clip((GH-1.-y)/7.,0.,1.)
            keep = (y<5) & (x>=7) & (x<=55)
        else:
            # Only the east side joins another screen (the turf on 299).
            fade = np.clip((GW-1.-x)/5.,0.,1.)
            keep = ((y<5) & (x<=30)) | ((x<5) & (y<=24))
        deep = np.clip(1.-alpha/127.5,0.,1.)
        bed = -1.34*deep**1.65*fade
        grids[n] = np.where((deep>0.) & (fade>0.) & ~keep,np.minimum(grids[n],bed),grids[n])


def lake_edge(grids):
    """Bring the exposed outer bank of the castle down to the ice plane."""
    # The inaccessible northern lip has no adjoining screen. The atlas
    # would otherwise leave a vertical skirt above the new lake surface.
    # Cap the signed height at 27 cm per 90 cm, stopping at the first
    # ten rows. A shared limit on both sides preserves the three joins.
    limit = .27 * np.arange(10)[:, None]
    for n in (14, 15, 16, 17):
        if n in grids:
            z = grids[n].copy()
            z[:10] = np.minimum(z[:10], limit)
            grids[n] = z


def restore_flat_slots(grids, slots):
    """Restore sub-5 mm tiles omitted by write(), keeping their neighbours' exact shared samples."""
    if not grids.keys() <= slots:
        raise ValueError("Terrain slots changed. Rebuild the full atlas for this layout.")
    for n in slots - grids.keys():
        flat = np.zeros((GH, GW))
        if (n-1) % COLS and n-1 in grids:
            flat[:, 0] = grids[n-1][:, -1]
        if n % COLS and n+1 in grids:
            flat[:, -1] = grids[n+1][:, 0]
        if n-COLS in grids:
            flat[0, :] = grids[n-COLS][-1, :]
        if n+COLS in grids:
            flat[-1, :] = grids[n+COLS][0, :]
        if np.abs(flat).max() > .005:
            raise ValueError(f"Missing non-flat terrain at {n}")
        grids[n] = flat


def shore_change(fitted, before, after):
    """Move an installed vertex towards the new bank by at most the paired export's change.

    A full terrain regeneration also resets local art fits. Use the same generator for
    both bundles so a vertex away from the edit stays put. At an overlapping fit, keep
    a deepened bed if the new bank would only lower it partway to its installed depth.
    """
    change = after - before
    return fitted + np.clip(after - fitted, np.minimum(change, 0.), np.maximum(change, 0.))


def refresh_fits(bundle: Path, source: Path, out: Path, island=False, sheets=False, lake=False, rocks=False, islets=False, shore_pair=None):
    """Patch the installed grid without regenerating earlier hand-fitted shafts or banks."""
    grids = installed_grids(source)
    screens = {s['screen']:s for s in json.loads((bundle/'screens.json').read_text())['screens']}
    placements = json.loads((bundle/'placements.json').read_text())['placements']
    meta = json.loads((source/'landforms.json').read_text())
    for row in meta['screens']:
        s = screens[row['screen']]
        if row['corners'] != [s['corners'][k] for k in ('nw','ne','sw','se')]:
            raise ValueError('Terrain and placement layouts do not match')
    if shore_pair:
        before, after = (installed_grids(path) for path in shore_pair)
        restore_flat_slots(before, grids.keys())
        restore_flat_slots(after, grids.keys())
        for path in shore_pair:
            for row in json.loads((path / "landforms.json").read_text())["screens"]:
                s = screens[row["screen"]]
                if row["corners"] != [s["corners"][k] for k in ("nw", "ne", "sw", "se")]:
                    raise ValueError("Cannot fit banks across different world layouts")
        for n, fitted in grids.items():
            grids[n] = shore_change(fitted, before[n], after[n])
    elif islets:
        islet_beds(grids,bundle,screens)
    elif rocks:
        rock_beds(grids, bundle, screens, placements)
    elif lake:
        lake_edge(grids)
    elif sheets:
        sheet_beds(grids, bundle, screens)
    elif island:
        grids[93] = chasm_island(grids[93])
    else:
        pool_beds(grids,screens,placements)
    atlas = np.array(Image.open(source/meta['atlas']),dtype=np.uint16)
    for row in meta['screens']:
        x,y = row['atlas']
        mm = np.rint(grids[row['screen']]*1000).astype(np.int32)
        atlas[y:y+GH,x:x+GW] = mm+32768
        row['min_mm'],row['max_mm'] = int(mm.min()),int(mm.max())
    out.mkdir(parents=True,exist_ok=True)
    dest = out/meta['atlas']
    Image.fromarray(atlas).save(dest,format='PNG',compress_level=9)
    meta['atlas_sha1'] = hashlib.sha1(dest.read_bytes()).hexdigest()
    (out/'landforms.json').write_text(json.dumps(meta,indent=1)+'\n')


def write(res, out_dir: Path, only=None, log=print, preserve=None):
    h = res["h"]
    grids, rows = {}, []
    installed = installed_grids(preserve) if preserve else {}
    floors = {}
    for s in res["screens"]:
        n = s["screen"]
        if s.get("excluded") or s["indoor"] or s["sheet"].startswith("interior:"):
            continue
        if only is not None and n not in only:
            continue
        g = vertex_grid(h, s["col"], s["row"])
        if n == 93:
            g = chasm_island(g)
        elif n == 533:
            g = windemere_bed(g)
        elif n == 727:
            g = koka_bed(g)
        uplift = vertex_grid(res["escarpment_lift"],s["col"],s["row"])
        if preserve:
            # Absolute samples make this repeatable, even when writing back into the same directory.
            g = np.where(uplift>0, g, installed.get(n, 0.0))
        if uplift.any():
            floors[n] = g-uplift
        if np.abs(g).max() < 0.005:
            continue
        grids[n] = g
    if preserve and grids.keys() != installed.keys():
        raise ValueError("Screen set changed during scoped escarpment refresh")
    grade_escarpment(grids,res["by_num"],floors)
    if not preserve:
        pool_beds(grids,res["by_num"],res["placements"])
        sheet_beds(grids, res["bundle"], res["by_num"])
        lake_edge(grids)
        islet_beds(grids,res["bundle"],res["by_num"])
        rock_beds(grids, res["bundle"], res["by_num"], res["placements"])
    names = sorted(grids)
    per_row = 16
    atlas_w = per_row * GW
    atlas_h = max(1, (len(names) + per_row - 1) // per_row) * GH
    atlas = np.full((atlas_h, atlas_w), 32768, np.uint16)
    for i, n in enumerate(names):
        ax, ay = (i % per_row) * GW, (i // per_row) * GH
        mm = np.clip(np.round(grids[n] * 1000.0), -32000, 32000).astype(np.int32)
        atlas[ay:ay + GH, ax:ax + GW] = (mm + 32768).astype(np.uint16)
        s = res["by_num"][n]
        c = s["corners"]
        c0, r0 = s["col"], s["row"]
        cells = (slice(r0 * SH // CELL_PX, (r0 + 1) * SH // CELL_PX), slice(c0 * SW // CELL_PX, (c0 + 1) * SW // CELL_PX))
        wade = bool((res["walk"][cells] & (h[cells] < -0.01)).any())
        rows.append({"screen": n, "atlas": [ax, ay], "min_mm": int(mm.min()), "max_mm": int(mm.max()), "wade": wade,
                     "flat": res["flat_of"].get(n, ""), "corners": [c["nw"], c["ne"], c["sw"], c["se"]]})
    buf = io.BytesIO()
    Image.fromarray(atlas).save(buf, format="PNG", optimize=False, compress_level=9)
    png = buf.getvalue()
    header = {
        "schema": SCHEMA,
        "note": "World heightfield of the landforms pass (Scripts/export_landforms.py; UDinkLandformsSubsystem). Per screen a "
                f"{GW} x {GH} vertex grid at {GRID_PX} map px, 16-bit atlas landforms.png (mm + 32768). Presentation and the "
                "player's own footing only: the 1997 hardness, NPCs, creatures and missiles are unchanged. dink.Landforms 0 turns it off.",
        "grid_px": GRID_PX, "grid": [GW, GH], "atlas": "landforms.png", "atlas_size": [atlas_w, atlas_h],
        "atlas_sha1": hashlib.sha1(png).hexdigest(),
        "params": {k: v for k, v in globals().items() if k.isupper() and isinstance(v, (int, float))},
        "screens": rows,
    }
    out_dir.mkdir(parents=True, exist_ok=True)
    (out_dir / "landforms.png").write_bytes(png)
    (out_dir / "landforms.json").write_text(json.dumps(header, indent=1) + "\n", encoding="utf-8")
    log(f"landforms: wrote {len(rows)} screens, atlas {atlas_w} x {atlas_h} ({len(png) // 1024} KB) to {out_dir}")
    return grids


def preview(res, out: Path, log=print):
    """Overview images: hillshade of the whole map and a height colour map."""
    out.mkdir(parents=True, exist_ok=True)
    h, mpc = res["h"], res["mpp"] * CELL_PX
    gy, gx = np.gradient(h)
    gx, gy = gx / mpc, gy / mpc
    az, alt = math.radians(315), math.radians(40)
    shade = np.clip(math.sin(alt) + math.cos(alt) * (gx * -math.sin(az) - gy * -math.cos(az)) / np.sqrt(1 + gx * gx + gy * gy) * 1.0, 0, 1)
    shade = np.clip((math.sin(alt) * 1.0 - (gx * math.cos(az) + gy * math.sin(az)) * math.cos(alt)) / np.sqrt(1 + gx * gx + gy * gy), 0, 1)
    # colour: water blue, land green-brown by height, rock grey
    t = np.clip(h / 4.0, -1, 1)
    r = np.where(t < 0, 0.15 + 0.1 * (1 + t), 0.35 + 0.5 * t)
    g = np.where(t < 0, 0.30 + 0.2 * (1 + t), 0.45 + 0.25 * t)
    b = np.where(t < 0, 0.55 + 0.3 * (1 + t), 0.25 + 0.55 * t)
    rgb = np.dstack([r, g, b]) * (0.35 + 0.65 * shade[..., None])
    rgb = np.where(res["valid"][..., None], rgb, 0.08)
    img = Image.fromarray((np.clip(rgb, 0, 1) * 255).astype(np.uint8), "RGB")
    img.save(out / "landforms_overview.png")
    img.resize((img.width // 2, img.height // 2), Image.BOX).save(out / "landforms_overview_half.png")
    log(f"landforms: previews in {out}")


def main(argv=None) -> int:
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default=str(default_data_repo(here)), help="data repo root (tools/*/out)")
    ap.add_argument("--bundle", default=str(here / "ImportData"), help="the world export (screens.json, collision.json)")
    ap.add_argument("--out", default=str(here / "Content/Dink/Data/Environment"))
    ap.add_argument("--screens", default="all", help="screens to write (all, or N,N-M,...): the rest stay flat")
    ap.add_argument("--preview", default="", help="write overview images here")
    fits = ap.add_mutually_exclusive_group()
    fits.add_argument("--shore-change", type=Path, nargs=3, metavar=("FITTED", "BEFORE", "AFTER"),
                      help="apply just the difference between paired world exports to the pre-edit fitted atlas")
    fits.add_argument("--islet-beds", type=Path, metavar="DIR",
                      help="Fit the submerged sides of 117 and 298 to open water")
    fits.add_argument("--rock-beds", type=Path, metavar="DIR",
                      help="Fit open granite patches to an installed terrain atlas")
    fits.add_argument("--lake-edge", type=Path, metavar="DIR",
                      help="Update only the northern snow castle bank of an installed terrain atlas")
    fits.add_argument("--sheet-beds", type=Path, metavar="DIR",
                      help="fit only the seven shallow banks in this installed landform atlas")
    fits.add_argument("--chasm-island", type=Path, metavar="DIR",
                      help="only level the isolated cap in the Darklands chasm in this installed atlas")
    fits.add_argument("--pool-beds",type=Path,metavar="DIR",
                    help="only seat the nine fixed outdoor pool sheets in this installed atlas")
    ap.add_argument("--preserve-outside-escarpment", type=Path, metavar="DIR",
                    help="retain every other vertex of an installed landform atlas")
    ap.add_argument("--check", action="store_true", help="print the slope, camera and seam checks as JSON")
    args = ap.parse_args(argv)
    only = parse_screens(args.screens)
    if args.shore_change or args.pool_beds or args.chasm_island or args.sheet_beds or args.lake_edge or args.rock_beds or args.islet_beds:
        if args.check or args.preview or only is not None or args.preserve_outside_escarpment:
            ap.error("A local fit takes only an installed atlas, --bundle and --out")
        source = (args.shore_change[0] if args.shore_change else
                  args.pool_beds or args.chasm_island or args.sheet_beds or args.lake_edge or args.rock_beds or args.islet_beds)
        refresh_fits(Path(args.bundle), source, Path(args.out), shore_pair=args.shore_change and args.shore_change[1:],
                     island=bool(args.chasm_island), sheets=bool(args.sheet_beds), lake=bool(args.lake_edge),
                     rocks=bool(args.rock_beds), islets=bool(args.islet_beds))
        return 0
    if args.preserve_outside_escarpment and only is not None:
        ap.error("the escarpment shares seams across screens and requires --screens all")
    res = build(Path(args.data).resolve(), Path(args.bundle).resolve(), here, only)
    grids = write(res, Path(args.out).resolve(), only, preserve=args.preserve_outside_escarpment)
    if args.preview:
        preview(res, Path(args.preview))
    if args.check:
        print(json.dumps(checks(res, grids), indent=1))
    return 0


if __name__ == "__main__":
    sys.exit(main())
