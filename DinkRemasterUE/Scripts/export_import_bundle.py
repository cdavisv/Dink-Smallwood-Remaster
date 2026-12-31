#!/usr/bin/env python3
"""Gather everything the greybox importer needs from the data repo into ImportData/.

    python3 Scripts/export_import_bundle.py [--data ../Dink-Smallwood-Remaster] [--out ImportData]

The Unreal importer (DinkImport, Scripts/import_greybox.sh) reads ONLY this bundle, never the
data repo. The bundle is deterministic (no timestamps): exporting twice from the same data gives
byte-identical files, so the importer's hashes (and therefore its "no drift" check) are stable.

Inputs (all regenerable, git-ignored `out/` folders of the data repo's tools; see its AGENTS.md):
  tools/dinkex/out/screens/*.json, hardness/*.png, tiles/*.png, sprites/<seq>/<NN>.png
  tools/analyse/out/world_layout.json, warps.json, interiors.json, encounters.json,
                    vision_variants.json, regions.csv, connectivity.json (incl. `designed_joins`: owner
                    decisions such as the cobbler's booth doorway, applied to tiles and hardness here)
  tools/data/sprite_classes.csv, tile_classes.csv
  tools/dinkc/out/script_kinds.csv, ast/*.json

Outputs (ImportData/, git-ignored):
  bundle.json       manifest: source commit + input hashes, settings, counts per region, start
  screens.json      one record per used screen (corners in metres, music, indoor, encounter, vision)
  placements.json   one record per active placement (layout position, card geometry, classes)
  warps.json        one record per warp trigger (93 sprite warps + script-warp sources)
  collision.json    per screen: merged hardness rectangles in map pixels, per collision class
  samples.json      per screen: walkable / blocked sample points for the parity tests; screen links
  ground/SCR_nnn.png   tile layer at the original 600x400 (the importer stretches it to 1024x512)
  sprites/<seq>_<NN>.png  every placed picture, RGBA, resampled to power-of-two (nearest)

Stdlib + numpy + Pillow (both on the dev machine).
"""
from __future__ import annotations

from remaster_paths import default_data_repo
from shore_dressing import write_shores
from sync_gameplay_data import release_picture_keys, saved_picture_keys

import argparse
import csv
import hashlib
import json
import math
import os
import random
import subprocess
import sys
import time
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

EXPORTER_VERSION = "dink-bundle/1"
SPRITE_MAX = 1024
SAMPLES_PER_SCREEN = 8

# Hardness codes (tools/dinkex README): 0 walkable, 1 solid, 2 low, 3 other, 100 sprite hardbox,
# 200 warp trigger hardbox. Collision classes written to collision.json:
#   solid  = codes 1, 3        -> profile DinkHardSolid (blocks everything)
#   low    = code 2            -> profile DinkHardLow (blocks pawns, projectiles cross)
#   sprite = code 100          -> DinkHardSolid (sprite hardboxes; kept apart so they stay traceable)
#   warp   = code 200          -> DinkHardSolid (the original blocks and triggers on warp hardboxes)
#   fill_water = walkable (code 0) pixels of components whose terrain is water   -> DinkHardLow
#   fill_solid = walkable pixels of components whose terrain is forest canopy, void or chasm -> DinkHardSolid
# The fills exist because the original draws tile hardness as outlines only (open sea, canopy
# interiors and the black void around rooms are hardness 0); tools/analyse shows that no such
# component is ever reached, so filling them changes nothing the player could do in the original
# except closing its 10 "edge leaks".
# Component classes follow tools/analyse/analyse/connectivity.py (tile_group): the class of a
# component is the terrain GROUP with the most pixels under it.
TERRAIN_GROUP = {"water": "water", "forest_canopy": "canopy", "void": "void", "chasm": "void",
                 "lava": "blocked", "rock_mass": "blocked", "cave_wall": "blocked", "structure_facade": "blocked"}
GROUPS = ["land", "water", "canopy", "void", "blocked"]
FILL_GROUP = {"water": "fill_water", "canopy": "fill_solid", "void": "fill_solid"}


def tile_group(row) -> str:
    if row is None:
        return "land"
    t = row["terrain"]
    if t in TERRAIN_GROUP:
        return TERRAIN_GROUP[t]
    if t == "cliff_face" or row["walkable_hint"] == "no":
        return "blocked"
    return "land"

# Card scale: things whose footprint is part of the layout-stretched ground (buildings, walls,
# trees, rocks, furniture...) use the local layout scale so card, ground painting and hardness
# blocker agree. Characters and small loose things use the base scale (true human size), so a
# villager is not 4x taller in a settlement.
BASE_SCALE_CATEGORIES = {"npc", "enemy", "animal", "pickup", "effect", "ui"}


def hero_pace(layout):
    """Run (and walk) factor per screen kind (doc/remaster/WORLD_SCALE.md): the kind's layout scale over the reference
    scale in regions.toml [pace] that the hero's 6 m/s run was tuned at. Monsters move in 1997 pixels, so their world
    speed is proportional to the layout scale; the run follows it so a running Dink keeps his margin (owner decision A75)."""
    scale = layout.get("scale", {})
    pace = layout.get("pace", {}) or {}
    ref = pace.get("reference", {}) or {}
    walk_follows = bool(pace.get("walk_follows_scale", False))
    run = {k: round(float(scale[k]) / float(ref[k]), 4) for k in sorted(scale) if ref.get(k)}
    walk = {k: (run[k] if walk_follows else 1.0) for k in run}
    # per screen: the centre's metres per pixel over the same screen's in the layout solved at the reference scale
    # (rubber-sheet screens between kinds get their own factor); the kind's factor is the fallback
    screens = {}
    for s in layout.get("screens", []):
        r = s.get("pace_m_per_px_reference")
        if r:
            screens[str(s["screen"])] = round(float(s["m_per_px_center"]) / float(r), 4)
    return {"schema": "dink-hero-pace/2",
            "note": "Generated by Scripts/export_import_bundle.py from tools/analyse/regions.toml ([scale] over [pace] reference); "
                    "never hand-edit. ADinkGreyboxCharacter multiplies its 600 cm/s run and its acceleration by screens[n] of the "
                    "screen Dink is on (else run[kind]), and its 170 cm/s walk by walk[kind] (dink.Hero.WorldScalePace 0: both 1).",
            "scale": {k: scale[k] for k in sorted(scale)}, "reference": {k: ref[k] for k in sorted(ref)},
            "run": run, "walk": walk, "screens": screens}


def write_hero_pace(here, layout):
    path = here / "Content/Dink/Data/Gameplay/hero_pace.json"
    text = json.dumps(hero_pace(layout), indent=1, sort_keys=True) + "\n"
    if not path.exists() or path.read_text() != text:
        path.write_text(text)


def sha1_bytes(b: bytes) -> str:
    return hashlib.sha1(b).hexdigest()


def sha1_json(obj) -> str:
    return sha1_bytes(json.dumps(obj, sort_keys=True, separators=(",", ":")).encode())


def sha1_file(path: Path) -> str:
    h = hashlib.sha1()
    with open(path, "rb") as f:
        for chunk in iter(lambda: f.read(1 << 20), b""):
            h.update(chunk)
    return h.hexdigest()


def write_json(path: Path, obj, indent=None) -> None:
    text = json.dumps(obj, sort_keys=False, indent=indent, separators=(",", ":") if indent is None else None)
    path.write_text(text + "\n", encoding="utf-8")


def write_png_if_changed(path: Path, img: Image.Image) -> None:
    """Pillow PNG output is deterministic for the same pixels; skip rewriting identical files."""
    import io
    buf = io.BytesIO()
    img.save(buf, format="PNG", optimize=False, compress_level=6)
    data = buf.getvalue()
    if path.exists() and path.stat().st_size == len(data) and path.read_bytes() == data:
        return
    path.write_bytes(data)


# ---------------------------------------------------------------------------------------------
# Photoreal pass: per-screen terrain layer masks for the master ground material (M_Env_Terrain).
# The tile classes (tools/data/tile_classes.csv) choose up to three layers of the catalogue
# SourceAssets/Art/PhotorealPass/Environment/terrain_layers.json; transition tiles are split per
# pixel by colour distance to the mean colours of their two classes. The mask is 96x64 (8 px per
# tile), RGB = weights of layers A, B, C. Screens dominated by unmapped classes (wood floors,
# building facades, void) keep the original painted ground.
TERRAIN_MASK_W, TERRAIN_MASK_H = 96, 64
COVER_DIV = 2   # the grass cover grid is the mask at half resolution (48 x 32 per screen, sampled bilinearly; 24 x 16 before)
# The master material blends four layers: the mask's RGB carry the first three weights, the fourth takes what
# they leave (1 - R - G - B). A screen with more layers folds the smallest into a layer of the same family
# (the look is close; the audit lists it as merged) or, failing that, into the nearest other layer (listed as dropped).
TERRAIN_MAX_LAYERS = 4
TERRAIN_FAMILIES = (("MeadowTurf", "RockyGrass", "WildGrass"), ("Snow", "SnowTrampled"), ("EarthPath", "TransitionDirt"),
                    ("DrySand", "WetSand"), ("CliffRock", "CaveRock", "GraniteScree"), ("CobbleStreet", "DungeonFlagstone"))
TERRAIN_NEAREST = {
    "GraniteScree": ("RockyGrass", "ScorchedSoil", "Snow", "MeadowTurf"),
    "CliffRock": ("RockyGrass", "ScorchedSoil", "EarthPath"), "CaveRock": ("CaveFloor", "ScorchedSoil"), "CaveFloor": ("CaveRock",),
    "EarthPath": ("DrySand", "ForestFloor", "ScorchedSoil"), "TransitionDirt": ("DrySand", "ForestFloor"),
    "ForestFloor": ("EarthPath", "MeadowTurf"), "DrySand": ("ShingleBeach", "EarthPath"), "WetSand": ("PondMud", "ShingleBeach", "EarthPath"),
    "ShingleBeach": ("DrySand", "WetSand"), "MeadowTurf": ("ForestFloor",), "RockyGrass": ("ForestFloor",),
    "DungeonMasonry": ("CobbleStreet", "DungeonFlagstone"), "CobbleStreet": ("DungeonMasonry", "EarthPath"),
    "Snow": ("CliffRock",), "SnowTrampled": ("CliffRock",), "ScorchedSoil": ("CaveRock", "CliffRock"), "LavaCrust": ("ScorchedSoil", "CaveRock"),
}


def pack_woodland_path(weights: dict) -> dict:
    """184 has five surfaces. The path and rocky grass never meet. The
    north section uses EarthPath in the southern RockyGrass slot."""
    packed = dict(weights)
    dirt = packed.pop("EarthPath")
    cut = round((len(dirt) - 1) * 160 / 400)
    if dirt[cut - 2:].max() > .01 or packed["RockyGrass"][:cut + 3].max() > .01:
        raise ValueError("The path on 184 needs a new boundary clear of rocky grass")
    packed["RockyGrass"] = packed["RockyGrass"] + dirt
    return packed


def fold_terrain_layers(weights: dict, limit: int = TERRAIN_MAX_LAYERS, keep: dict | None = None):
    """Fold the smallest layers of `weights` (name -> weight array) into others until at most `limit` are left.
    -> (weights, merged {layer: the same-family layer that draws it}, dropped {layer: the other layer that draws it}).
    Pure bookkeeping: a screen with `limit` layers or fewer comes back untouched. `keep` (layer -> priority, natural
    outlines): layers of a lower priority fold first, whatever their size (a neighbour's sliver before the screen's
    own layers, a layer that never reaches the rim before one that does)."""
    weights = dict(weights)
    merged, dropped = {}, {}
    size = (lambda k: (float(weights[k].sum()), k)) if keep is None else (lambda k: (keep.get(k, 0), float(weights[k].sum()), k))
    while len(weights) > limit:
        victim = target = None
        # with priorities only the lowest group is a candidate: a neighbour's sliver goes before ANY of the screen's own
        # layers, even one that has a relative to merge into
        low = min(keep.get(k, 0) for k in weights) if keep is not None else None
        candidates = [k for k in weights if keep is None or keep.get(k, 0) == low]
        for name in sorted(candidates, key=size):     # the smallest layer that has a relative on the screen goes first
            family = next((f for f in TERRAIN_FAMILIES if name in f), ())
            relatives = [k for k in family if k in weights and k != name]
            if relatives:
                victim, target = name, max(relatives, key=size)
                # A granite patch can straddle a rim. Folding one half into
                # sandstone leaves a straight colour change through the stones.
                # On grassland, use the granite for short rocky banks too.
                # Under a large cliff retain both rocks by combining the grasses.
                if (victim == "GraniteScree" and target == "CliffRock" and target in candidates
                        and "MeadowTurf" in weights and (keep is None or low == 3)):
                    if weights[target].mean() < .12:
                        victim, target = target, victim
                    elif "RockyGrass" in candidates:
                        victim, target = "RockyGrass", "MeadowTurf"
                merged[victim] = target
                break
        if victim is None:
            victim = min(candidates, key=size)
            target = next((k for k in TERRAIN_NEAREST.get(victim, ()) if k in weights), None) or max((k for k in weights if k != victim), key=size)
            dropped[victim] = target
        weights[target] = weights[target] + weights.pop(victim)
        for book in (merged, dropped):                 # a layer folded earlier follows its target
            for k, v in list(book.items()):
                if v == victim: book[k] = target
    return weights, merged, dropped


def load_terrain_catalogue(project: Path):
    path = project / "SourceAssets/Art/PhotorealPass/Environment/terrain_layers.json"
    if not path.exists():
        return None
    cat = json.loads(path.read_text())
    manifest = project / "SourceAssets/Art/PhotorealPass/Terrain/manifest.json"
    sets = {s["name"]: s for s in json.loads(manifest.read_text())["sets"]} if manifest.exists() else {}
    layers = {}
    for name, row in cat["layers"].items():
        if row["source"] == "terrain":
            if row["set"] not in sets:
                continue
            tile_m = float(sets[row["set"]]["tile_size_m"])
        else:
            tile_m = float(row["tile_m"])
        tile_m *= float(row.get("tile_scale", 1.0))
        layers[name] = {"name": name, "tile_cm": round(tile_m * 100.0, 3), "normal_strength": float(row.get("normal_strength", 1.0)),
                        "backlight": float(row.get("backlight", 0.0)), "emissive": float(row.get("emissive", 0.0))}
        # only written when set, so the rows of other layers stay as they were
        if row.get("structured"):
            layers[name]["structured"] = 1.0
        if row.get("structured") or row.get("drift") is False:
            layers[name]["drift"] = 0.0
    cat["resolved_layers"] = layers
    return cat


def terrain_class_means(tile_classes: dict, tileset) -> dict:
    """Mean RGB of every terrain class over its non-transition tiles (tileset art)."""
    sums, counts = {}, {}
    for row in tile_classes.values():
        if row.get("is_transition") == "1":
            continue
        ts = tileset(int(row["tileset"]))
        if ts is None:
            continue
        cell = int(row["cell"])
        x, y = (cell % 12) * 50, (cell // 12) * 50
        if x + 50 > ts.width or y + 50 > ts.height:
            continue
        mean = np.asarray(ts.crop((x, y, x + 50, y + 50)), dtype=np.float64).reshape(-1, 3).mean(axis=0)
        sums[row["terrain"]] = sums.get(row["terrain"], 0) + mean
        counts[row["terrain"]] = counts.get(row["terrain"], 0) + 1
    return {k: sums[k] / counts[k] for k in sums}


def signed_shore_distance(water: np.ndarray, px_cm: float) -> np.ndarray:
    """Signed distance (cm) to the waterline on a small boolean grid: positive on land, negative in water.
    A screen without water returns +inf-like (far), one without land -far."""
    far = 1.0e4
    inside = np.argwhere(water)
    outside = np.argwhere(~water)
    out = np.full(water.shape, far)
    if len(inside) == 0:
        return out
    if len(outside) == 0:
        return -out
    d = np.sqrt(((inside[:, None, :] - outside[None, :, :]) ** 2).sum(axis=2)) * px_cm
    out[tuple(outside.T)] = d.min(axis=0) - 0.5 * px_cm
    out[tuple(inside.T)] = -(d.min(axis=1) - 0.5 * px_cm)
    return out


SHORE_PX_CM = 600.0 / TERRAIN_MASK_W * 4.38     # one mask texel (6.25 map px of about 4.4 cm)
SHORE_RANGE_CM = 400.0                           # alpha 0.5 +- 0.5 over +-2 m from the waterline
SHORE_CAP_CELLS = 11                             # beyond 2 m (7.3 texels) plus bilinear slack the alpha is clamped anyway
SHORE_MARGIN_CELLS = 12                          # texels of the neighbours' water round a screen's own (> SHORE_CAP_CELLS)


def water_cells(fill_water=None, shore_water=None) -> np.ndarray:
    """The 64 x 96 texel grid of a screen's drawn water (as terrain_mask's shore): the collision's water fill, or
    where it has none the drawn water's shape (the water tiles, or the shaped water)."""
    if (fill_water is None or not fill_water.any()) and shore_water is not None:
        fill_water = shore_water
    if fill_water is None or not fill_water.any():
        return np.zeros((TERRAIN_MASK_H, TERRAIN_MASK_W), bool)
    fw = np.asarray(Image.fromarray(fill_water.astype(np.uint8) * 255).resize((TERRAIN_MASK_W, TERRAIN_MASK_H), Image.BOX))
    return fw > 127


def capped_shore_distance(water: np.ndarray, px_cm: float, cap: int = SHORE_CAP_CELLS) -> np.ndarray:
    """signed_shore_distance (cm, positive on land, negative in water, between cell centres) for every cell whose
    waterline lies within `cap` cells; farther cells get +-1e4. Exact where it is not capped, and linear in the grid
    size, so it runs on a screen with its neighbours round it."""
    far = 1.0e4
    h, w = water.shape
    to_water = np.full(water.shape, np.inf)
    to_land = np.full(water.shape, np.inf)
    wp = np.pad(water, cap, constant_values=False)
    lp = np.pad(~water, cap, constant_values=False)
    for dy in range(-cap, cap + 1):
        for dx in range(-cap, cap + 1):
            r = math.hypot(dy, dx)
            if r > cap or (dy == 0 and dx == 0):
                continue
            sw = wp[cap + dy:cap + dy + h, cap + dx:cap + dx + w]
            sl = lp[cap + dy:cap + dy + h, cap + dx:cap + dx + w]
            np.minimum(to_water, np.where(sw, r, np.inf), out=to_water)
            np.minimum(to_land, np.where(sl, r, np.inf), out=to_land)
    out = np.where(water, -(to_land * px_cm - 0.5 * px_cm), to_water * px_cm - 0.5 * px_cm)
    return np.where(np.isinf(out), np.where(water, -far, far), out)


# the eight screens round screen n on the 1997 map: (column step, row step, corner pairs (own, theirs) that a
# neighbour placed against it in the world layout shares with it)
SHORE_NEIGHBOURS = (
    (-1, -1, (("nw", "se"),)), (0, -1, (("nw", "sw"), ("ne", "se"))), (1, -1, (("ne", "sw"),)),
    (-1, 0, (("nw", "ne"), ("sw", "se"))), (1, 0, (("ne", "nw"), ("se", "sw"))),
    (-1, 1, (("sw", "ne"),)), (0, 1, (("sw", "nw"), ("se", "ne"))), (1, 1, (("se", "nw"),)))


def world_neighbours(n: int, corners: dict) -> dict:
    """(column step, row step) -> screen number of the up to eight screens round n on the 1997 map that also lie
    against it in the world layout (they share the corners of the edge or corner between them; tools/analyse moves
    some screens, and indoor screens sit anywhere). `corners`: screen -> {nw, ne, sw, se} in metres."""
    col, row = (n - 1) % MAP_COLUMNS, (n - 1) // MAP_COLUMNS
    out = {}
    own = corners.get(n)
    if own is None:
        return out
    for dc, dr, pairs in SHORE_NEIGHBOURS:
        if not (0 <= col + dc < MAP_COLUMNS) or row + dr < 0:
            continue
        m = n + dc + dr * MAP_COLUMNS
        other = corners.get(m)
        if other is not None and all(math.dist(own[a], other[b]) < 0.01 for a, b in pairs):
            out[(dc, dr)] = m
    return out


def shore_alpha(n: int, cells: dict, neighbours: dict) -> np.ndarray:
    """The terrain mask's alpha of screen n (64 x 96, 0..1: 0.5 at the waterline, 1 two metres or more on land, 0 two
    metres or more into the water) with the waterline found across screen borders: the shore distance is measured on
    the screen's water grid with SHORE_MARGIN_CELLS of the world-adjacent neighbours' grids round it (`cells`: screen
    -> water_cells; `neighbours`: world_neighbours of n; a side without a neighbour repeats the screen's own edge,
    which is the same as measuring inside the screen only). The texels hold the distance at points spread from edge
    to edge (texel 0 on the west edge, texel 95 on the east edge), so the two screens of a border hold the same
    value on it and the water's depth and colour run on across it."""
    m = SHORE_MARGIN_CELLS
    h, w = TERRAIN_MASK_H, TERRAIN_MASK_W
    own = cells[n]
    window = np.pad(own, m, mode="edge")
    for (dc, dr), other in neighbours.items():
        grid = cells.get(other)
        if grid is None:
            continue
        ys = slice(0, m) if dr < 0 else slice(m, m + h) if dr == 0 else slice(m + h, m + h + m)
        xs = slice(0, m) if dc < 0 else slice(m, m + w) if dc == 0 else slice(m + w, m + w + m)
        gy = slice(h - m, h) if dr < 0 else slice(0, h) if dr == 0 else slice(0, m)
        gx = slice(w - m, w) if dc < 0 else slice(0, w) if dc == 0 else slice(0, m)
        window[ys, xs] = grid[gy, gx]
    if not window.any():
        return np.ones((h, w))
    sd = capped_shore_distance(window, SHORE_PX_CM)
    # sample points: x = i / (w - 1) of the screen width, in window cell coordinates (cell centres at k + 0.5)
    cx = np.arange(w) * (w / (w - 1.0)) - 0.5 + m
    cy = np.arange(h) * (h / (h - 1.0)) - 0.5 + m
    x0 = np.clip(np.floor(cx).astype(int), 0, w + 2 * m - 2); fx = cx - x0
    y0 = np.clip(np.floor(cy).astype(int), 0, h + 2 * m - 2); fy = cy - y0
    top = sd[y0][:, x0] * (1 - fx) + sd[y0][:, x0 + 1] * fx
    bottom = sd[y0 + 1][:, x0] * (1 - fx) + sd[y0 + 1][:, x0 + 1] * fx
    d = top * (1 - fy)[:, None] + bottom * fy[:, None]
    return np.clip(0.5 + d / SHORE_RANGE_CM, 0.0, 1.0)


# ---------------------------------------------------------------------------------------------
# Natural shorelines (owner direction of 15 Nov 2026: water edges curve, they do not step like the 1997 tiles).
# The 1997 water outline (the collision's water fill, or the water tiles where the runtime draws a sheet) is
# smoothed in WORLD space: each screen is worked on a grid of SHAPE_CELL_PX cells with its world-adjacent
# neighbours' water round it, blurred, bent by a low-frequency noise that is a function of the map position (so
# two screens agree on their border), and held near the 1997 outline. Its signed distance gives the terrain mask's
# alpha (the shore material's depth, the terrain's wet bank), the drawn water's extent and the grass cover.
# Presentation only: the collision, the hardness and every probe trace stay 1997.
SHAPE_CELL_PX = 600.0 / (TERRAIN_MASK_W * 2)      # 3.125 map px: half a mask texel
SHAPE_H, SHAPE_W = TERRAIN_MASK_H * 2, TERRAIN_MASK_W * 2
SHAPE_MARGIN = 92               # neighbour halo for the bend filter and shore distance band
SHAPE_SIGMA_PX = 26.0
SHAPE_NOISE_PX = 149.0
SHAPE_OFFSET_PX = 6.0           # keep the old low-collision edge under water even at a convex tip
SHAPE_LAND_CORE_PX = 48.0       # land this far outside it stays land: the drawn water never strays more than that


def neighbour_window(n: int, grids: dict, neighbours: dict, margin: int) -> np.ndarray:
    """Screen n's grid (`grids[n]`) with `margin` cells of its world-adjacent neighbours' grids round it (same shape;
    a side without a neighbour repeats the screen's own edge)."""
    own = grids[n]
    h, w = own.shape
    window = np.pad(own, margin, mode="edge")
    for (dc, dr), other in neighbours.items():
        grid = grids.get(other)
        if grid is None:
            continue
        ys = slice(0, margin) if dr < 0 else slice(margin, margin + h) if dr == 0 else slice(margin + h, margin + h + margin)
        xs = slice(0, margin) if dc < 0 else slice(margin, margin + w) if dc == 0 else slice(margin + w, margin + w + margin)
        gy = slice(h - margin, h) if dr < 0 else slice(0, h) if dr == 0 else slice(0, margin)
        gx = slice(w - margin, w) if dc < 0 else slice(0, w) if dc == 0 else slice(0, margin)
        window[ys, xs] = grid[gy, gx]
    # a corner without its diagonal screen continues the edge neighbour's strip (so screen n and that neighbour
    # see the same thing there) instead of repeating n's own corner
    for dc, dr in ((-1, -1), (1, -1), (-1, 1), (1, 1)):
        if (dc, dr) in neighbours:
            continue
        ys = slice(0, margin) if dr < 0 else slice(margin + h, margin + h + margin)
        xs = slice(0, margin) if dc < 0 else slice(margin + w, margin + w + margin)
        if neighbours.get((0, dr)) in grids:
            col = margin if dc < 0 else margin + w - 1                    # the north/south strip's end column, sideways
            window[ys, xs] = window[ys, col:col + 1]
        elif neighbours.get((dc, 0)) in grids:
            row = margin if dr < 0 else margin + h - 1                    # the west/east strip's end row, up or down
            window[ys, xs] = window[row:row + 1, xs]
    return window


def water_tiles_fine(tiles: list, tile_classes: dict) -> np.ndarray:
    """400 x 600: the screen's water tiles as 50 px squares (the 1997 outline of water the runtime draws as a sheet)."""
    out = np.zeros((400, 600), bool)
    for t in tiles:
        if (tile_classes.get(t["num"]) or {}).get("terrain") == "water":
            out[t["row"] * 50:t["row"] * 50 + 50, t["col"] * 50:t["col"] * 50 + 50] = True
    return out


def shape_cells(water: np.ndarray) -> np.ndarray:
    """SHAPE_H x SHAPE_W cells of a 400 x 600 water mask (more than half the cell's pixels)."""
    if water is None or not water.any():
        return np.zeros((SHAPE_H, SHAPE_W), bool)
    return np.asarray(Image.fromarray(water.astype(np.uint8) * 255).resize((SHAPE_W, SHAPE_H), Image.BOX)) > 127


def map_noise(n: int, h: int, w: int, margin: int, cell_px: float, lattice_px: float = SHAPE_NOISE_PX) -> np.ndarray:
    """Value noise (-0.5..0.5, smooth) at the cells of screen n's window, as a function of the 1997 map position
    (column * 600 + x, row * 400 + y), so neighbouring screens draw the same bend on their border."""
    col, row = (n - 1) % MAP_COLUMNS, (n - 1) // MAP_COLUMNS
    gx = col * 600.0 + (np.arange(w + 2 * margin) - margin + 0.5) * cell_px
    gy = row * 400.0 + (np.arange(h + 2 * margin) - margin + 0.5) * cell_px
    fx, fy = gx / lattice_px, gy / lattice_px
    ix, iy = np.floor(fx).astype(np.int64), np.floor(fy).astype(np.int64)
    tx, ty = fx - ix, fy - iy
    tx, ty = tx * tx * (3 - 2 * tx), ty * ty * (3 - 2 * ty)

    def lattice(a, b):
        v = (a[None, :] * 374761393 + b[:, None] * 668265263) & 0xFFFFFFFF
        v = ((v ^ (v >> 13)) * 1274126177) & 0xFFFFFFFF
        return ((v ^ (v >> 16)) & 0xFFFF) / 65535.0 - 0.5

    v00, v10, v01, v11 = lattice(ix, iy), lattice(ix + 1, iy), lattice(ix, iy + 1), lattice(ix + 1, iy + 1)
    top = v00 * (1 - tx)[None, :] + v10 * tx[None, :]
    bottom = v01 * (1 - tx)[None, :] + v11 * tx[None, :]
    return top * (1 - ty)[:, None] + bottom * ty[:, None]


def gaussian_blur(a: np.ndarray, sigma: float) -> np.ndarray:
    """Separable Gaussian blur of a float array (edges repeat)."""
    r = int(math.ceil(3 * sigma))
    k = np.exp(-0.5 * (np.arange(-r, r + 1) / sigma) ** 2)
    k /= k.sum()
    # One contiguous row at a time avoids a full-sized temporary per kernel tap.
    for _ in range(2):
        rows = np.pad(a, ((0, 0), (r, r)), mode="edge")
        a = np.stack([np.convolve(row, k, mode="valid") for row in rows]).T
    return a


# Open stretches of the river. Each guide starts in local map pixels and
# continues through adjacent screens. Fade it out before islands and forks.
# (upstream screen, start, end, wavelength, phase in turns)
RIVER_REACHES = (
    (427, 380., 1440., 675., -.18),
    (469, 35., 2200., 780., .63),
    (473, 260., 1050., 620., -.10),
    (475, 135., 1140., 735., .12),
)


def meander_banks(n, field, sd, margin):
    """Bend both banks together across straight reaches and soften the old elbows."""
    for first, start, end, wavelength, phase in RIVER_REACHES:
        offset = (n - first) * 600.
        if offset + 600. < start - margin * SHAPE_CELL_PX or offset > end + margin * SHAPE_CELL_PX:
            continue
        x = offset + (np.arange(field.shape[1]) - margin + .5) * SHAPE_CELL_PX
        t = (x - start) / wavelength
        # Vary the phase along the reach to avoid regularly repeating scallops.
        angle = 2 * np.pi * (t + phase) + .32 * np.sin(4.6 * t)
        ramp = np.clip(np.minimum(x - start, end - x) / 145., 0., 1.)
        weight = ramp * ramp * (3. - 2. * ramp)
        # Shift the contour along its normal. A single lateral displacement
        # expands the outer bank and draws in the opposite one. Preserve the
        # fitted elbows, especially where the old channel turns across a join.
        normal_y = np.gradient(field, SHAPE_CELL_PX, axis=0)
        shift = 22. * np.sin(angle) * np.clip(normal_y, -1., 1.)
        # Ease into the two limits instead of clipping the peaks to long,
        # level shelves. Preserve the stronger curvature at existing corners.
        offset = 27. + 20. * np.tanh((sd - field - 20. + shift) / 19.)
        target = gaussian_blur(sd - offset, 12. / SHAPE_CELL_PX)
        target = np.clip(target, sd - SHAPE_LAND_CORE_PX, sd - SHAPE_OFFSET_PX)
        field += weight * (target - field)
    return field


def smooth_water_window(n: int, window: np.ndarray, margin: int) -> np.ndarray:
    """Fair the signed bank distance across screen borders, inside the playable envelope.

    Blurring coverage alone rounds the occasional corner but snaps an entire straight
    reach to the minimum setback. Vary the setback along both banks, then diffuse the
    distance field over successive passes. Project each pass back into the allowed band so narrow rivers
    cannot close and the original blocking water is never exposed. The export checks
    the resulting player-only band against routes, warps and placements separately.
    """
    if not window.any() or window.all():
        return window.copy()
    h, w = window.shape[0] - 2 * margin, window.shape[1] - 2 * margin
    sd = signed_distance_cells(window, SHAPE_CELL_PX)
    bend = map_noise(n, h, w, margin, SHAPE_CELL_PX)
    scallop = map_noise(n, h, w, margin, SHAPE_CELL_PX, 59.)
    # Centre straight reaches closer to the source. Reserve the outer part of
    # the one-tile envelope for the inside of a bend.
    field = sd - 19. - 60. * bend - 16. * scallop
    for _ in range(6):
        field = gaussian_blur(field, SHAPE_SIGMA_PX / SHAPE_CELL_PX)
        field = np.clip(field, sd - SHAPE_LAND_CORE_PX, sd - SHAPE_OFFSET_PX)
    return meander_banks(n, field, sd, margin) < 0.


def distance_cells(mask: np.ndarray) -> np.ndarray:
    """Exact Euclidean distance (in cells, between cell centres) from every cell to the nearest True cell; inf when
    there is none. Two passes: along each column, then the lower envelope along each row."""
    h, w = mask.shape
    big = float(h + w)
    g = np.where(mask, 0.0, big)
    for y in range(1, h):
        g[y] = np.minimum(g[y], g[y - 1] + 1)
    for y in range(h - 2, -1, -1):
        g[y] = np.minimum(g[y], g[y + 1] + 1)
    xs = np.arange(w, dtype=np.float64)
    dx2 = (xs[:, None] - xs[None, :]) ** 2                               # (x, x')
    out = np.empty((h, w))
    for y0 in range(0, h, 32):
        g2 = g[y0:y0 + 32] ** 2                                         # (rows, x')
        out[y0:y0 + 32] = np.sqrt((dx2[None, :, :] + g2[:, None, :]).min(axis=2))
    return np.where(out >= big, np.inf, out)


def signed_distance_cells(water: np.ndarray, cell: float) -> np.ndarray:
    """signed_shore_distance without a size limit: positive on land, negative in water, `cell` units per cell."""
    if not water.any():
        return np.full(water.shape, 1.0e4)
    if water.all():
        return np.full(water.shape, -1.0e4)
    return np.where(water, -(distance_cells(~water) - 0.5), distance_cells(water) - 0.5) * cell


def shaped_water_window(n: int, base: dict, neighbours: dict) -> np.ndarray:
    """Screen n's window (SHAPE_MARGIN cells of the world-adjacent neighbours round it) of the natural water shape."""
    return smooth_water_window(n, neighbour_window(n, base, neighbours, SHAPE_MARGIN), SHAPE_MARGIN)


def shore_distance_cm(n: int, base: dict, neighbours: dict) -> np.ndarray:
    """THE SHORELINE FIELD (for the water and for anything that follows the water, e.g. banks sloping into it):
    signed distance in cm from the natural waterline, positive on land, negative in water, on screen n's
    SHAPE_H x SHAPE_W cells (SHAPE_CELL_PX map px each; cell (i, j) centres at map x = (j + 0.5) * SHAPE_CELL_PX,
    y = (i + 0.5) * SHAPE_CELL_PX). Continuous across screen borders; exact up to the window margin (SHAPE_MARGIN cells,
    about 5 m) beyond the screen, +-1e4 where a whole window is land or water.
    `base`: screen -> shape_cells of the 1997 water outline (the export's `shape_base`); `neighbours`: world_neighbours."""
    m = SHAPE_MARGIN
    sd = signed_distance_cells(shaped_water_window(n, base, neighbours), SHAPE_CELL_PX * 4.38)
    return sd[m:m + SHAPE_H, m:m + SHAPE_W]


def painted_sheet(ground: Image.Image, tiles: np.ndarray) -> np.ndarray:
    """Trace the original blue bank inside the water tiles, including the painted spill onto adjacent tiles."""
    r, g, b = np.moveaxis(np.asarray(ground.convert("RGB"), dtype=np.int16), 2, 0)
    blue = (b > g + 9) & (b > r + 13)
    # Restrict colour selection to the vicinity of the actual pond or beach.
    near = np.asarray(Image.fromarray(tiles.astype(np.uint8)).filter(ImageFilter.MaxFilter(25)))
    return shape_cells(blue & (near > 0))


def fit_sheet(n: int, shaped: np.ndarray, painted: np.ndarray, neighbours: dict) -> np.ndarray:
    """Round shallow, walkable water. Never applied to a filled screen or to the collision raster."""
    m = SHAPE_MARGIN
    h, w = painted.shape
    # Broader bends on rivers and marshes. The cove on 385 is only half a tile
    # deep, with a town wall just behind the beach.
    sigma = 10. if n == 385 else 20.
    blurred = gaussian_blur(painted.astype(float), sigma / SHAPE_CELL_PX)
    curl = map_noise(n, h, w, 0, SHAPE_CELL_PX, 95.)
    ripple = map_noise(n, h, w, 0, SHAPE_CELL_PX, 43.)
    candidate = blurred - .405 + .25 * curl + .092 * ripple
    y, x = np.indices((h, w))
    if n == 385:
        # The seaward face of the north wall starts at map y 84. Taper
        # the inlet into sand before it reaches the foundation.
        pier = np.clip((x * SHAPE_CELL_PX - 300.) / 40., 0., 1.)
        candidate -= pier * np.maximum(0., (y + .5) * SHAPE_CELL_PX - 68.) * .045
    # Distance to the adjoining sheet, in map pixels. Ease back into its
    # outline over the last few metres. Keep the shared samples exact.
    gap = np.full((h, w), 1e4)
    for side, distance in [((-1, 0), x), ((1, 0), w-1-x), ((0, -1), y), ((0, 1), h-1-y)]:
        if side in neighbours:
            gap = np.minimum(gap, distance * SHAPE_CELL_PX)
    blend = np.clip((gap - 6.) / 55., 0., 1.)
    old = shaped[m:m+h, m:m+w]
    field = np.clip(-signed_distance_cells(old, SHAPE_CELL_PX) / 45., -.5, .5)
    fitted = (1.-blend)*field + blend*candidate > 0.
    # Adjacent filled screens have wider channels. Match their banks with a
    # gradual bend instead of carrying a nearly vertical step over the seam.
    px = (x+.5) * SHAPE_CELL_PX
    py = (y+.5) * SHAPE_CELL_PX
    if n == 465:
        u = np.clip((px - 6.) / 176., 0., 1.)
        u = u*u*(3.-2.*u)
        top = 150.*(1.-u) + (195. - 4.*curl)*u
        foot = 331.*(1.-u) + (300. + 5.*curl)*u
        fitted = np.where(px < 185., (py >= top) & (py <= foot), fitted)
        # The eastern arm curves round the corner of the last house.
        dy = np.clip((py - 213.) / 174., 0., 1.)
        head = 150. + 55. * (1.-np.cos(np.pi * np.clip((600.-px)/46., 0., 1.))) * .5
        inside = 548. + (1.-(1.-dy)**3)*41. + 2.5*curl
        fitted = np.where(px > 535., (py >= head) & (px >= inside), fitted)
    elif n == 633:
        # The bank runs from (412,400) to (600,300) in the enlarged layout.
        # Carry its tangent through the marsh and into the two neighbouring bays.
        u = np.clip((px-412.)/188., 0., 1.)
        bank = 400. - 81.*np.sqrt(u) - 19.*u*u + 10.*np.sin(2.*np.pi*u)**2 * curl
        bank += 11.*np.sin(2.*np.pi*u-.4)*np.sin(np.pi*u)
        fitted = (px >= 412.) & (py >= bank)
    result = shaped.copy()
    result[m:m+h, m:m+w] = fitted
    for side, target, edge in [((-1, 0), np.s_[:, :m], np.s_[:, m:m+1]),
                               ((1, 0), np.s_[:, -m:], np.s_[:, -m-1:-m]),
                               ((0, -1), np.s_[:m, :], np.s_[m:m+1, :]),
                               ((0, 1), np.s_[-m:, :], np.s_[-m-1:-m, :])]:
        if side not in neighbours:
            result[target] = result[edge]
    return result


def natural_shore(n: int, base: dict, neighbours: dict, take_back=None, painted=None):
    """-> (terrain mask alpha 64 x 96 as shore_alpha, the screen's shaped water SHAPE_H x SHAPE_W) for screen n.
    `base`: screen -> shape_cells of its 1997 water outline; `neighbours`: world_neighbours of n; `take_back`: screen
    cells where the drawn water goes back to the 1997 line (water_band_blockers could not block it)."""
    window = shaped_water_window(n, base, neighbours)
    cells = fit_shore(n, window, base, neighbours, take_back, painted)
    return shore_alpha_window(window), cells


def fit_shore(n, window, base, neighbours, take_back, painted):
    """Fit the central screen in place. The full export reconciles its neighbours after all fits."""
    if painted is not None:
        window[:] = fit_sheet(n, window, painted, neighbours)
    m = SHAPE_MARGIN
    cells = window[m:m + SHAPE_H, m:m + SHAPE_W]
    if take_back is not None:
        cells &= ~(take_back & ~base[n])
    return cells


def shore_alpha_window(shaped):
    m = SHAPE_MARGIN
    sd = signed_distance_cells(shaped, SHAPE_CELL_PX * 4.38)          # cm
    if shaped.any() and not shaped.all():
        # A sub-texel filter removes the stair left by rasterising the curve.
        # Grade the submerged shelf over a longer arc on the inside of bends.
        # The second pass never crosses the wet/dry boundary or moves blockers.
        sd = gaussian_blur(sd, 1.35)
        arc = gaussian_blur(sd, 8.)
        shoal = np.clip(-sd / 100., 0., 1.)
        sd += shoal * np.clip(arc - sd, 0., 55.)
    # texel i of the mask holds the distance at x = i / 95 of the screen width (edge to edge, as shore_alpha)
    cx = np.arange(TERRAIN_MASK_W) * (SHAPE_W / (TERRAIN_MASK_W - 1.0)) - 0.5 + m
    cy = np.arange(TERRAIN_MASK_H) * (SHAPE_H / (TERRAIN_MASK_H - 1.0)) - 0.5 + m
    x0 = np.floor(cx).astype(int); fx = cx - x0
    y0 = np.floor(cy).astype(int); fy = cy - y0
    top = sd[y0][:, x0] * (1 - fx) + sd[y0][:, x0 + 1] * fx
    bottom = sd[y0 + 1][:, x0] * (1 - fx) + sd[y0 + 1][:, x0 + 1] * fx
    d = top * (1 - fy)[:, None] + bottom * fy[:, None]
    return np.clip(0.5 + d / SHORE_RANGE_CM, 0.0, 1.0)


def water_draw_rects(shaped: np.ndarray, pad_cells: int = 3):
    """Map-pixel rects [x0, y0, x1, y1) that cover the shaped water with `pad_cells` to spare: where the water
    surface is laid (the shore material clears it at the waterline)."""
    if not shaped.any():
        return []
    grown = np.asarray(Image.fromarray(shaped.astype(np.uint8) * 255).filter(ImageFilter.MaxFilter(2 * pad_cells + 1))) > 0
    out = []
    for x0, y0, x1, y1 in mask_to_rects(grown):
        out.append([int(math.floor(x0 * SHAPE_CELL_PX)), int(math.floor(y0 * SHAPE_CELL_PX)),
                    int(min(600, math.ceil(x1 * SHAPE_CELL_PX))), int(min(400, math.ceil(y1 * SHAPE_CELL_PX)))])
    return out


CAPSULE_CM = 28.0              # the player's capsule radius (ADinkGreyboxCharacter)
BAND_CAPSULE_SLACK_PX = 3      # the checks take the capsule this much wider (map px: the layout stretches screens)
BAND_REACH_PX = 12             # a talk, touch or pick-up reaches this far past the capsule (as check_player_blockers.py)
BAND_REPAIR_PX = 16            # where the band would cut something off, it is taken back this far round the problem
BAND_MIN_PIECE_PX = 25         # walkable scraps smaller than this are not places
BAND_WIDTH_SHARE = 0.3         # on narrow land the band takes at most this share of the land's width per side
BAND_KEEP_PX = 6               # and always leaves the capsule's width and this much to walk


def disc_shift_any(mask: np.ndarray, r: int, want_all: bool) -> np.ndarray:
    """Disc erosion (want_all: every pixel within r is set) or dilation (any pixel within r is set); edges count as set
    for erosion (the next screen goes on) and as unset for dilation."""
    if r <= 0:
        return mask.copy()
    h, w = mask.shape
    pad = np.pad(mask, r, constant_values=want_all)
    out = np.ones_like(mask) if want_all else np.zeros_like(mask)
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy > r * r:
                continue
            sl = pad[r + dy:r + dy + h, r + dx:r + dx + w]
            if want_all:
                out &= sl
            else:
                out |= sl
    return out


def band_problems(walk_ok: np.ndarray, band: np.ndarray, r: int, points) -> np.ndarray:
    """Where blocking `band` (pixels the player could walk in 1997) for the player would cut something off: a mask of
    the trouble spots (empty when there are none). The capsule centre may stand on walk_ok shrunk by r (the screen's
    edges continue into the next screen). Trouble: a piece of a walkable area that loses its link to the area's largest
    piece and to every screen edge; a stretch of a screen edge the player crossed that is closed; one of `points`
    (map px of placements with a script, a brain or a warp, warp pixels, reached areas) the player reached before and no
    longer reaches from the main pieces."""
    before = disc_shift_any(walk_ok, r, True)
    after = before & ~disc_shift_any(band, r, False)
    trouble = np.zeros_like(walk_ok)
    areas, n_areas = label_components(before)
    pieces, _ = label_components(after)
    main = np.zeros_like(walk_ok)
    edge = np.zeros_like(walk_ok)
    edge[0, :] = edge[-1, :] = True
    edge[:, 0] = edge[:, -1] = True     # (a scrap on the edge is still entered from the next screen)
    for k in range(1, n_areas + 1):
        ids, counts = np.unique(pieces[areas == k], return_counts=True)
        keep = sorted(((c, i) for i, c in zip(ids.tolist(), counts.tolist()) if i != 0), reverse=True)
        if not keep:
            if (areas == k).sum() >= BAND_MIN_PIECE_PX:
                trouble |= areas == k                                   # the whole area is gone
            continue
        main |= pieces == keep[0][1]
        for c, i in keep[1:]:
            piece = pieces == i
            if c >= BAND_MIN_PIECE_PX:
                trouble |= piece                                        # a split: a passage closed (even if both ends
            elif (piece & edge).any():                                  # still reach the next screen)
                main |= piece
    # each run of the edge the player could cross must keep a crossing
    for side in range(4):
        lb = (before[0, :], before[-1, :], before[:, 0], before[:, -1])[side]
        la = (after[0, :], after[-1, :], after[:, 0], after[:, -1])[side]
        d = np.diff(np.concatenate(([0], lb.astype(np.int8), [0])))
        for a, b in zip(np.flatnonzero(d == 1).tolist(), np.flatnonzero(d == -1).tolist()):
            if not la[a:b].any():
                if side == 0: trouble[0, a:b] = True
                elif side == 1: trouble[-1, a:b] = True
                elif side == 2: trouble[a:b, 0] = True
                else: trouble[a:b, -1] = True
    reach = BAND_REACH_PX + r
    for x, y in points:
        x, y = int(x), int(y)
        if not (0 <= x < 600 and 0 <= y < 400):
            continue
        win = (slice(max(0, y - reach), y + reach + 1), slice(max(0, x - reach), x + reach + 1))
        if before[win].any() and not main[win].any():
            trouble[win] = True
    return trouble


def water_band_blockers(shaped_px: np.ndarray, walk_ok: np.ndarray, water_px: np.ndarray, cm_per_px: float, points, *, river_reach=False):
    """-> (band, the drawn water given back): the drawn water over ground the player could walk in 1997 (`shaped_px` &
    `walk_ok`, 400 x 600) that gets player-only blockers, so Dink stops at the drawn waterline. `water_px`: the 1997
    water (the collision's water fill). On narrow land (a bridge between two waters, a beach under a cliff) the band is
    shrunk: at most BAND_WIDTH_SHARE of the land's local width per side, and it always leaves the capsule's width
    and BAND_KEEP_PX to walk. Where blocking it would still cut off a passage, an edge crossing, a placement or a warp
    (band_problems), it is taken back round the trouble until the passage is clear. Try a narrower bank before returning the whole band. The drawn
    water follows the band (what is given back is drawn at the 1997 line)."""
    band = shaped_px & walk_ok
    if not band.any():
        return band, np.zeros_like(band)
    r = int(math.ceil(CAPSULE_CM / max(cm_per_px, 0.5))) + BAND_CAPSULE_SLACK_PX
    full = band.copy()
    # on 2 px cells, the screen's edges going on: the land's local width (twice the largest distance to anything not
    # walkable within SHAPE_LAND_CORE_PX) and the distance from the 1997 water
    pad = 40
    walk_h = np.pad(walk_ok.reshape(200, 2, 300, 2).all(axis=(1, 3)), pad, mode="edge")
    water_h = np.pad(water_px.reshape(200, 2, 300, 2).any(axis=(1, 3)), pad, mode="edge")
    half_width = np.minimum(distance_cells(~walk_h), 255.0)
    near_max = np.asarray(Image.fromarray(half_width.astype(np.uint8)).filter(ImageFilter.MaxFilter(2 * int(SHAPE_LAND_CORE_PX / 2) + 1)))
    width_px = 4.0 * near_max[pad:-pad, pad:-pad]                      # cells -> px, half width -> width
    from_water_px = 2.0 * distance_cells(water_h)[pad:-pad, pad:-pad]
    allowed = np.minimum(np.minimum(SHAPE_LAND_CORE_PX, BAND_WIDTH_SHARE * width_px), (width_px - 2 * r - BAND_KEEP_PX) / 2.0)
    band &= np.repeat(np.repeat(from_water_px <= allowed, 2, axis=0), 2, axis=1)
    # nothing the player must reach (a script, a brain, a warp) gets new water round it: its 1997 surroundings stay
    yy, xx = np.mgrid[0:400, 0:600]
    for x, y in points:
        band &= (xx - x) ** 2 + (yy - y) ** 2 > (BAND_REACH_PX + 2 * r) ** 2
    # A split near one end of a long river used to cancel both banks
    # across the entire screen. Retry from the protected outline, keeping
    # less of its width. Each attempt must pass the same rectangle checks.
    protected = band
    for fraction in (1., .5, .25):
        if fraction < 1.:
            narrow = from_water_px <= allowed * fraction
            band = protected & np.repeat(np.repeat(narrow, 2, axis=0), 2, axis=1)
        # A narrow strip along a river can be hundreds of pixels long.
        # Opening one end exposes the next isolated piece. Grow the repair
        # radius along those reaches before abandoning both banks. Always
        # verify the quantised rectangles, including on the final attempt.
        for attempt in range(12 if river_reach else 6):
            trouble = band_problems(walk_ok, rects_mask(blocker_rects(band)), r, points)
            if not trouble.any():
                return band, full & ~band
            repair = BAND_REPAIR_PX * (1 + max(0, attempt - 4)**2)
            near = distance_cells(trouble.reshape(200, 2, 300, 2).any(axis=(1, 3))) <= (2 * r + repair) / 2.0
            repaired = band & ~np.repeat(np.repeat(near, 2, axis=0), 2, axis=1)
            if np.array_equal(repaired, band):
                break
            band = repaired
    return np.zeros_like(band), full


def rects_mask(rects, shape=(400, 600)) -> np.ndarray:
    out = np.zeros(shape, bool)
    for x0, y0, x1, y1 in rects:
        out[y0:y1, x0:x1] = True
    return out


def blocker_rects(band: np.ndarray):
    """Map-pixel rects [x0, y0, x1, y1) of the band on the mask's texel grid (6.25 px; a texel at least half band)."""
    if not band.any():
        return []
    cells = np.asarray(Image.fromarray(band.astype(np.uint8) * 255).resize((TERRAIN_MASK_W, TERRAIN_MASK_H), Image.BOX)) >= 128
    step = 600.0 / TERRAIN_MASK_W
    return [[int(round(x0 * step)), int(round(y0 * step)), int(round(x1 * step)), int(round(y1 * step))] for x0, y0, x1, y1 in mask_to_rects(cells)]


WET_BED_BAND_CM = 60.0      # the water bed's layer (WetSand) runs this far up the bank from the drawn waterline (shore-distance cm)


BANK_WIDTH_RANGE = (0.3, 2.5)   # the band's width over the map: it pinches out to 18 cm and opens into 1.5 m beaches
BANK_WIDTH_WAVELENGTHS_PX = ((210.0, 0.7), (75.0, 0.3))     # about 9 m and 3 m along the shore


def bank_width_factor(n: int) -> np.ndarray:
    """How wide the bank band is at each texel of screen n's edge-aligned mask, as a factor of WET_BED_BAND_CM
    (BANK_WIDTH_RANGE). A function of the global map position, so two screens agree where they meet. A band of one
    width along every step of a shore read as a kerb from above (audit 23 Dec, item 4); presentation only."""
    from ground_layer_fields import screen_origin_px, value_noise
    ox, oy = screen_origin_px(n)
    gy, gx = np.mgrid[0:TERRAIN_MASK_H, 0:TERRAIN_MASK_W].astype(np.float64)
    gx = ox + gx * (600.0 / (TERRAIN_MASK_W - 1.0))
    gy = oy + gy * (400.0 / (TERRAIN_MASK_H - 1.0))
    v = sum(a * value_noise(gx, gy, wl, 4117 + j) for j, (wl, a) in enumerate(BANK_WIDTH_WAVELENGTHS_PX))
    t = np.clip(0.5 + v * 0.9, 0.0, 1.0)
    t = t * t * (3.0 - 2.0 * t)
    lo, hi = BANK_WIDTH_RANGE
    return lo + (hi - lo) * t * t          # squared: mostly narrow, now and then a beach


def wet_bed_follows_shore(rgba: np.ndarray, names: list, bed: str, width=None) -> np.ndarray:
    """The terrain mask (64 x 96 x 4, 0..1: RGB = weights of layers 1-3, the fourth layer what they leave, alpha = the
    shore distance) with the water bed's layer (`bed`, the layer of the water tiles) laid exactly under the drawn
    water and WET_BED_BAND_CM up the bank, fading into the layers already there: the sand under the water ends on the
    waterline, not on the 1997 tiles. A mask that does not carry `bed` among its four layers comes back unchanged."""
    if bed not in names[:4]:
        return rgba
    k = names.index(bed)
    w = np.concatenate([rgba[:, :, :3], 1.0 - rgba[:, :, :3].sum(axis=2, keepdims=True)], axis=2)
    w = np.clip(w, 0.0, 1.0)
    d = (rgba[:, :, 3] - 0.5) * SHORE_RANGE_CM                         # cm from the waterline, + on land
    t = 1.0 - np.clip(d / (WET_BED_BAND_CM * (1.0 if width is None else width)), 0.0, 1.0)
    t = t * t * (3.0 - 2.0 * t)
    one = np.zeros(4); one[k] = 1.0
    w = w * (1.0 - t[:, :, None]) + one[None, None, :] * t[:, :, None]
    out = rgba.copy()
    out[:, :, :3] = w[:, :, :3]
    return out


def terrain_mask(scr: dict, ground: "Image.Image", tile_classes: dict, cat: dict, means: dict, fill_water=None, indoor=False, facts=None, shore_water=None,
                 raw_out=None):
    """-> (layers [dict], RGBA mask Image, grass cover base64 or None), or (None, None, None) when the screen
    keeps its painted ground. Alpha is the signed distance to the waterline: 128 at the shore, 255 at 2 m or
    more on land (also the value without water), 0 at 2 m or more into the water.
    `facts` (a dict) is filled with what the art audit needs to know about the screen's ground: the tile classes
    on it, the layer each maps to, the layers the mask carries and the layers folded into others (merged, dropped).
    `raw_out` (a dict) receives the 1997 tile weights before folding (`weights`: layer -> 64 x 96 cells), whether the
    screen keeps its painted ground (`painted`) and its water cells (`water`), for naturalise_ground_masks."""
    layers = cat["resolved_layers"]
    class_map = dict(cat["classes"])
    if indoor:
        class_map.update(cat.get("classes_indoor", {}))
    elif "chasm" in class_map and any((tile_classes.get(t["num"]) or {}).get("terrain") == "chasm" for t in scr["tiles"]):
        # Black tiles inside the Darklands drop share its rock lip. The other
        # outdoor void is a forest clearing surrounded by the mainland woods.
        class_map["void"] = class_map["chasm"]
    class_layer = {c: l for c, l in class_map.items() if l in layers}
    secondary = {c: v for c, v in cat.get("class_secondary", {}).items() if v[0] in layers}
    px = TERRAIN_MASK_W // 12
    small = np.asarray(ground.resize((TERRAIN_MASK_W, TERRAIN_MASK_H), Image.BOX), dtype=np.float64)
    weights = {}
    unmapped = 0

    def add(layer, r, c, w):
        a = weights.setdefault(layer, np.zeros((TERRAIN_MASK_H, TERRAIN_MASK_W)))
        a[r * px:(r + 1) * px, c * px:(c + 1) * px] += w

    # '@surroundings' classes (the picture of a building's upper storeys, drawn over open ground behind the assembled
    # houses): each tile takes the layer of the nearest tile of ordinary ground on the screen
    surround = {c for c, l in class_map.items() if l == "@surroundings"}
    ordinary = [(t["row"], t["col"], class_layer[(tile_classes.get(t["num"]) or {}).get("terrain", "")]) for t in scr["tiles"]
                if (tile_classes.get(t["num"]) or {}).get("terrain", "") in class_layer
                and (tile_classes.get(t["num"]) or {}).get("terrain") not in ("water", "void", "chasm")]
    fallback = cat.get("surroundings_fallback")
    surrounded = {}
    for t in scr["tiles"]:
        row = tile_classes.get(t["num"])
        terrain = row["terrain"] if row else ""
        r, c = t["row"], t["col"]
        if terrain in surround:
            near = min(ordinary, key=lambda o: ((o[0] - r) ** 2 + (o[1] - c) ** 2, o[2]))[2] if ordinary else fallback
            if near in layers:
                add(near, r, c, 1.0)
                surrounded[near] = surrounded.get(near, 0) + 1
                continue
        if terrain not in class_layer:
            unmapped += 1
            continue
        parts = [p for p in (row.get("blend_classes") or "").split("|") if p in class_layer and p in means]
        if row.get("is_transition") == "1" and len(parts) == 2 and class_layer[parts[0]] != class_layer[parts[1]]:
            block = small[r * px:(r + 1) * px, c * px:(c + 1) * px]
            d0 = np.linalg.norm(block - means[parts[0]], axis=2)
            d1 = np.linalg.norm(block - means[parts[1]], axis=2)
            w1 = np.clip(0.5 + (d0 - d1) / (np.linalg.norm(means[parts[0]] - means[parts[1]]) + 1e-6), 0.0, 1.0)
            add(class_layer[parts[0]], r, c, 1.0 - w1)
            add(class_layer[parts[1]], r, c, w1)
            continue
        if terrain in secondary:
            add(class_layer[terrain], r, c, 1.0 - secondary[terrain][1])
            add(secondary[terrain][0], r, c, secondary[terrain][1])
        else:
            add(class_layer[terrain], r, c, 1.0)
    painted = not weights or unmapped > 0.10 * len(scr["tiles"])
    if raw_out is not None:
        raw_out.update(weights={k: v.copy() for k, v in weights.items()}, painted=bool(painted), water=None)
    tiles_of = {k: round(float(v.sum()) / (px * px), 2) for k, v in weights.items()}
    weights, merged, dropped = fold_terrain_layers(weights)
    names = [] if painted else sorted(weights, key=lambda k: (-weights[k].sum(), k))
    if facts is not None:
        classes = {}
        for t in scr["tiles"]:
            row = tile_classes.get(t["num"])
            terrain = (row["terrain"] if row else "") or "unclassified"
            classes[terrain] = classes.get(terrain, 0) + 1
        facts.update({
            "indoor": bool(indoor), "classes": dict(sorted(classes.items())),
            "layer_of": {c: class_layer[c] if c in class_layer else "@surroundings" for c in sorted(classes) if c in class_layer or c in surround},
            "surroundings": dict(sorted(surrounded.items())),      # tiles of '@surroundings' classes per layer they took
            "layers": list(names), "painted_ground": bool(painted), "unmapped_tiles": int(unmapped),
            # layers the mask does not carry (more than TERRAIN_MAX_LAYERS on the screen): tiles' worth of weight and
            # the layer that draws them instead; `merged` into a layer of the same family, `dropped` into another one
            "merged": {k: {"tiles": tiles_of[k], "drawn_as": merged[k]} for k in sorted(merged)} if not painted else {},
            "dropped": {k: {"tiles": tiles_of[k], "drawn_as": dropped[k]} for k in sorted(dropped)} if not painted else {},
            "water_surface": bool(fill_water is not None and fill_water.any())})
    if painted:
        return None, None, None
    stack = np.zeros((TERRAIN_MASK_H, TERRAIN_MASK_W, max(3, len(names))))
    for i, name in enumerate(names):
        stack[:, :, i] = weights[name]
    total = stack.sum(axis=2, keepdims=True)
    first = np.zeros(stack.shape[2]); first[0] = 1.0
    stack = np.where(total > 1e-6, stack / np.maximum(total, 1e-6), first)
    # 3x3 box blur with edge clamp: one-texel soft edges, then the material's height blend shapes them
    pad = np.pad(stack, ((1, 1), (1, 1), (0, 0)), mode="edge")
    stack = sum(pad[dy:dy + TERRAIN_MASK_H, dx:dx + TERRAIN_MASK_W] for dy in range(3) for dx in range(3)) / 9.0
    shore = np.full((TERRAIN_MASK_H, TERRAIN_MASK_W), 1.0)
    water_small = np.zeros((TERRAIN_MASK_H, TERRAIN_MASK_W), bool)
    if (fill_water is None or not fill_water.any()) and shore_water is not None:
        fill_water = shore_water      # no water fill in the collision: the drawn water's tiles give the shore (natural_shore reshapes it)
    if fill_water is not None and fill_water.any():
        fw = np.asarray(Image.fromarray(fill_water.astype(np.uint8) * 255).resize((TERRAIN_MASK_W, TERRAIN_MASK_H), Image.BOX))
        water_small = fw > 127
        px_cm = 600.0 / TERRAIN_MASK_W * 4.38  # about 4.4 cm per map pixel
        shore = np.clip(0.5 + signed_shore_distance(water_small, px_cm) / 400.0, 0.0, 1.0)
    if raw_out is not None:
        raw_out["water"] = water_small
    rgba = np.dstack([np.clip(stack[:, :, :3], 0.0, 1.0), shore])   # a fourth layer is what R + G + B leave
    img = Image.fromarray((rgba * 255.0 + 0.5).astype(np.uint8), "RGBA")
    cover = None
    grass = cat.get("grass_layer", "MeadowTurf")
    if grass in names:
        g = stack[:, :, names.index(grass)] * (~water_small)
        g = g.reshape(TERRAIN_MASK_H // COVER_DIV, COVER_DIV, TERRAIN_MASK_W // COVER_DIV, COVER_DIV).mean(axis=(1, 3))
        import base64
        cover = base64.b64encode((np.clip(g, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8).tobytes()).decode("ascii")
    return [layers[n] for n in names], img, cover


THIN_GRASS = {"RockyGrass": 0.7}   # share of the meadow's grass cover a stony patch carries: with grass.min_cover 0.5 about a
                                   # third of the carpet's clumps stand on it, shortened (the runtime's edge taper), so the
                                   # patch reads as worn stony turf and not as a cut-out in the lawn (audit 23 Dec, item 3)


PACKED_CHANNEL_SCREENS = {184}     # a second surface shares the RockyGrass channel there (pack_woodland_path)
# The stones, plates and ground heights of the Scarps and RockBeds kits are fitted to these screens' masks (fit_sha256 in
# their manifests; tests test_low_cliffs, test_rock_beds). They keep the plain outlines and the even bank, so the installed
# rock still lies on its own scree. A screen can leave this list when its kit is fitted and built again.
FITTED_ROCK_SCREENS = {177, 241, 246, 247, 249, 250, 251, 252, 276, 277, 284, 286, 288, 348, 349, 377, 505, 523, 573, 735, 765, 766}


def ground_cover(pixels: np.ndarray, names: list, material: str, water=None, minimum=0, thin=None):
    """Both vegetation masks follow the final terrain blend and exclude drawn water. `thin`: layer -> share of its
    weight that counts as cover as well (THIN_GRASS)."""
    import base64

    def weight(layer):
        return pixels[:, :, layer].astype(float) if layer < 3 else np.maximum(255 - pixels[:, :, :3].astype(int).sum(2), 0).astype(float)
    cover = weight(names.index(material))
    for other, share in (thin or {}).items():
        if other in names:
            cover = cover + share * weight(names.index(other))
    cover = np.minimum(cover, 255.0)
    if water is not None:
        cover = np.where(water, 0, cover)
    h, w = cover.shape
    cover = cover.reshape(h // COVER_DIV, COVER_DIV, w // COVER_DIV, COVER_DIV).mean(axis=(1, 3))
    if cover.max() < minimum:  # slivers below the lowest planting threshold
        return None
    return base64.b64encode((cover + 0.5).astype(np.uint8).tobytes()).decode("ascii")


def windemere_channel(alpha: np.ndarray) -> np.ndarray:
    """Join the two banks of water under the story bridge on screen 533."""
    y, x = np.mgrid[0:400:complex(alpha.shape[0]), 0:600:complex(alpha.shape[1])]
    centre = 188 + 4 * np.sin((x-153) * .056)
    bank = np.clip((abs(y-centre) - 33.) / 30., 0., 1.)
    blend = np.clip((104. - abs(x-250.)) / 41., 0., 1.)
    return np.minimum(alpha, 1. - blend * (1. - bank))


def koka_tidepool(alpha: np.ndarray) -> np.ndarray:
    """Distance to the shallow channel beneath the fish in the Koka causeway.

    The water layer already covers the ford. Its broad sand mask erases
    both the takeoff at (211,372) and the splash at (181,373). Follow the
    existing wading bed. Leave the edges and player blockers untouched.
    """
    y, x = np.mgrid[0:400:complex(alpha.shape[0]), 0:600:complex(alpha.shape[1])]
    centre = 367 + 4 * np.sin((x-165)*.046)
    radius = 19 + 3 * np.sin((x-127)*.085)
    side = np.maximum(np.maximum(168-x, x-221), 0)
    distance = np.hypot(side, (y-centre)*1.16) - radius
    water = np.clip(.5 + distance/49., .09, 1.)
    # Preserve the last row for the matching south screen. The channel
    # shallows into a sandbar before the seam.
    weight = np.clip((397-y)/10., 0., 1.) * np.clip((y-322)/12., 0., 1.)
    weight *= np.clip((250-x)/20., 0., 1.)
    return np.minimum(alpha, 1. - weight * (1. - water))


SCORCH_M = (0.5, 2.3)     # width of the burnt band where turf meets lava: solid black soil up to the first, gone at the second


def scorched_turf_edge(rgb: np.ndarray, names: list, corners: dict, grass: str) -> np.ndarray:
    """The turf of the Hellfire cave (85, 86) burns off before it reaches the lava: the 1997 tiles draw a charred lip
    there. The third channel becomes scorched soil on the turf's side of the edge; the lava keeps its outline, which
    is what hurts the player. The band wanders with a noise laid in world space, so it meets across the two screens."""
    h, w = rgb.shape[:2]
    lava, turf = rgb[:, :, names.index("LavaCrust")], rgb[:, :, names.index(grass)]
    u, v = np.meshgrid(np.linspace(0, 1, w), np.linspace(0, 1, h))
    nw, ne, sw = (np.asarray(corners[k][:2], float) for k in ("nw", "ne", "sw"))
    x, y = (nw[i] + u * (ne[i] - nw[i]) + v * (sw[i] - nw[i]) for i in (0, 1))
    cell = 0.5 * (np.hypot(*(ne - nw)) / (w - 1) + np.hypot(*(sw - nw)) / (h - 1))         # the texels are square
    far = distance_cells(lava >= 0.5) * cell
    wander = (0.5 * np.sin(1.13 * x + 1.7 * np.sin(0.61 * y)) + 0.3 * np.sin(2.31 * y - 1.4 * np.sin(1.9 * x))
              + 0.2 * np.sin(4.7 * x + 3.9 * y))
    t = np.clip((far + 0.75 * wander - SCORCH_M[0]) / (SCORCH_M[1] - SCORCH_M[0]), 0.0, 1.0)
    burnt = 1.0 - t * t * (3.0 - 2.0 * t)
    out = np.zeros_like(rgb)
    out[:, :, names.index("LavaCrust")] = lava
    out[:, :, names.index(grass)] = turf * (1.0 - burnt)
    out[:, :, 2] = turf * burnt
    return out


def naturalise_ground_masks(out: Path, cat: dict, ground_raw: dict, ground_masks: dict, corners: dict, ground_classes: dict,
                            layer_cover: dict, shore_water_cells: dict = None, woodland_cover: dict = None,
                            outcrops: dict | None = None) -> dict:
    """Replace the tile-shaped layer weights of every outdoor screen's terrain mask by natural outlines computed in
    world space with the screens round it (Scripts/ground_layer_fields.py: rounded, noise-bent within half a tile of
    the 1997 outline, feathered, continuous across screen borders), then write the masks. Indoor floors keep their
    tile weights. Every mask is written edge-aligned (texel 0 on the west edge, texel 95 on the east edge), as
    M_Env_Terrain's clamped lookup shows on the border (ground_layer_fields.py). The shore distance is shared without changing the wet/dry sign.
    `ground_raw`: screen -> terrain_mask's raw_out plus `indoor`; `ground_masks`: screen -> (mask Image, layer rows,
    screens.json record), updated in place with the new layers and hash; `corners`: screen -> world corners;
    `ground_classes` (facts) and `layer_cover` are updated for the screens whose layers change.
    `shore_water_cells`: screen -> the drawn (natural_shore) water on the mask's texels; where a screen has some, the
    water bed follows the drawn waterline (wet_bed_follows_shore) and the grass cover keeps out of it. This is the one
    writer of the masks. -> counts."""
    from ground_layer_fields import RAGGED_BEND, RAGGED_FEATHER_PX
    from ground_layer_fields import settle_scree, STRUCTURED_BEND, region_sources, connected_weights, connectivity_faults, edge_aligned_own, smooth_screen_layers, share_mask_borders
    layers = cat["resolved_layers"]
    grass = cat.get("grass_layer", "MeadowTurf")
    bed = cat.get("classes", {}).get("water", "WetSand")
    shore_water_cells = shore_water_cells or {}
    bend = {k: STRUCTURED_BEND for k, row in layers.items() if row.get("structured")}
    # stony meadow patches: a ragged, wide-feathered outline instead of a softened tile block (audit 23 Dec, item 3)
    ragged = {k: RAGGED_FEATHER_PX for k in THIN_GRASS if k in layers}
    bend.update({k: RAGGED_BEND for k in ragged})
    # patch size varies over a field for the layers the 1997 map scatters in small patches (not paths, ledges or
    # the ground round them)
    vary = {k: 1.0 for k in ("RockyGrass", "WildGrass", "TransitionDirt") if k in layers}
    outdoor = {m for m, r in ground_raw.items() if not r.get("indoor") and r.get("weights")}
    stats = {"natural": 0, "indoor": 0, "bleed_folded": 0, "own_folded": 0, "split_before": 0, "merged_before": 0,
             "split": 0, "merged": 0, "final_split": 0, "final_merged": 0, "final_split_screens": [], "final_merged_screens": []}
    px = TERRAIN_MASK_W // 12
    final_masks = {}
    for n, (img, _, rec) in sorted(ground_masks.items()):
        rgba = np.asarray(img).astype(np.float64) / 255.0
        raw = ground_raw[n]
        if raw.get("indoor") or n not in outdoor:
            rgb = edge_aligned_own({c: rgba[:, :, c] for c in range(3)})
            rgba = np.dstack([rgb[0], rgb[1], rgb[2], rgba[:, :, 3]])
            names = [r["name"] for r in rec["ground_layers"]]
            if {"LavaCrust", grass} <= set(names) and len(names) == 2:
                rgba[:, :, :3] = scorched_turf_edge(rgba[:, :, :3], names, corners[n], grass)
                names = names + ["ScorchedSoil"]
                rows = [layers[k] for k in names]
                ground_masks[n] = (img, rows, rec)
                rec["ground_layers"] = rows
                if str(n) in ground_classes:
                    ground_classes[str(n)]["layers"] = names
                if str(n) in layer_cover:
                    layer_cover[str(n)] = ground_cover((rgba * 255.0 + 0.5).astype(np.uint8), names, grass)
            stats["indoor"] += 1
        else:
            neighbours = {k: m for k, m in world_neighbours(n, corners).items() if m in outdoor}
            # 184 packs its path into the RockyGrass channel north of y 160 (pack_woodland_path): there the stony ground
            # keeps the plain outline that stays clear of that line, and takes no thin grass (PACKED_CHANNEL_SCREENS)
            plain = n in PACKED_CHANNEL_SCREENS or n in FITTED_ROCK_SCREENS
            smooth = smooth_screen_layers(n, {m: ground_raw[m]["weights"] for m in [n] + list(neighbours.values())}, neighbours,
                                          {k: v for k, v in bend.items() if k not in ragged} if plain else bend, vary=vary,
                                          report=stats, fixed={cat.get("classes", {}).get("water", "WetSand")},
                                          feather=None if plain else ragged)
            own = raw["weights"]
            if n == 184:
                # DinkLandforms::SplitBank changes the textures above y=160.
                # Keep the four original tile layers and the transition path.
                path_tiles = round(float(own["EarthPath"].sum()) / (px * px), 2)
                smooth, own = pack_woodland_path(smooth), pack_woodland_path(own)
            rim = {k: float(v[0].sum() + v[-1].sum() + v[:, 0].sum() + v[:, -1].sum()) for k, v in smooth.items()}
            # the screen's own layers keep their channels (the smallest own layer folds only when the own layers alone
            # are more than four); a neighbour's sliver folds first, one that reaches the rim last of them
            # (priority 3: a layer of the screen's tile classes; 2: one that only comes from a transition tile's colour split)
            f0 = ground_classes.get(str(n)) or {}
            tile_layers = {f0.get("layer_of", {}).get(c) for c, k in (f0.get("classes") or {}).items() if k} | set(f0.get("surroundings") or {})
            keep = {k: 3 if k in tile_layers else 2 if k in own and float(own[k].sum()) > 0.0 else (1 if rim[k] > 0.5 else 0) for k in smooth}
            weights, merged, dropped = fold_terrain_layers(smooth, keep=keep)
            if outcrops and n in outcrops:
                settle_scree(weights, n, corners[n], outcrops[n], rgba[:, :, 3])
            # the written winners keep every 1997 region of the screen in one piece and apart (after blur, feather, fold)
            weights = connected_weights(weights, own, report=stats.setdefault("final_fix", {}))
            names = sorted(weights, key=lambda k: (-weights[k].sum(), k))
            # the written mask against the 1997 tiles: no 1997 layer region split in two, no two joined (per screen)
            own_names = sorted(own)
            own_frac = np.stack([own[k] for k in own_names]); own_frac = own_frac / np.maximum(own_frac.sum(axis=0, keepdims=True), 1e-6)
            res_names = sorted(weights)
            res_win = np.array(res_names)[np.argmax(np.stack([weights[k] for k in res_names]), axis=0)]
            own_src = region_sources(own_frac, np.argmax(own_frac, axis=0))
            for k in set(own_names) & set(res_names):
                sp, mg = connectivity_faults(own_src[own_names.index(k)], res_win == k)
                stats["final_split"] += sp; stats["final_merged"] += mg
                if sp: stats["final_split_screens"].append((n, k))
                if mg: stats["final_merged_screens"].append((n, k))
            stack = np.stack([weights[k] for k in names], axis=2)
            stack = stack / np.maximum(stack.sum(axis=2, keepdims=True), 1e-6)
            rgb = np.zeros((TERRAIN_MASK_H, TERRAIN_MASK_W, 3))
            rgb[:, :, :min(3, len(names))] = stack[:, :, :3]
            rgba = np.dstack([rgb, rgba[:, :, 3]])
            rows = [layers[k] for k in names]
            ground_masks[n] = (img, rows, rec)
            rec["ground_layers"] = rows
            tiles_of = lambda k: round(float((own[k] if k in own else smooth[k]).sum()) / (px * px), 2)
            facts = ground_classes.get(str(n))
            if facts is not None:
                facts["layers"] = list(names)
                if n == 184:
                    facts["regional_layers"] = {"EarthPath": {"channel": "RockyGrass", "north_of": 160, "tiles": path_tiles}}
                # a layer the screen's own tiles do not have (it only reaches in from a neighbour's outline) is not
                # counted as merged or dropped; it is listed apart
                facts["merged"] = {k: {"tiles": tiles_of(k), "drawn_as": merged[k]} for k in sorted(merged) if k in own}
                facts["dropped"] = {k: {"tiles": tiles_of(k), "drawn_as": dropped[k]} for k in sorted(dropped) if k in own}
                folded = dict(merged, **dropped)
                bleed = {k: {"tiles": tiles_of(k), "drawn_as": folded[k]} for k in sorted(folded) if k not in own}
                if bleed:
                    facts["neighbour_layers_folded"] = bleed
                else:
                    facts.pop("neighbour_layers_folded", None)
                facts["outline"] = "natural"
            stats["bleed_folded"] += sum(1 for k in list(dropped) + list(merged) if k not in own)
            stats["own_folded"] += sum(1 for k in list(dropped) + list(merged) if k in own)
            stats["natural"] += 1
        water = shore_water_cells.get(n)
        if water is not None and water.any():
            rgba = wet_bed_follows_shore(rgba, [r["name"] for r in rec["ground_layers"]], bed, None if n in FITTED_ROCK_SCREENS else bank_width_factor(n))
        final_masks[n] = (np.clip(rgba, 0.0, 1.0) * 255.0 + 0.5).astype(np.uint8)

    # The local connectivity pass and wet bed can change a previously shared edge.
    # Finish every screen before reconciling its rim, then hash exactly what we write.
    outside = {n: a for n, a in final_masks.items() if n in outdoor}
    names_by_screen = {n: [r["name"] for r in ground_masks[n][2]["ground_layers"]] for n in outside}
    stats["shared_samples"] = share_mask_borders(outside, names_by_screen, {n: world_neighbours(n, corners) for n in outside},
                                                 bed=bed, meadow=grass, align_shore=True)
    for n, names in names_by_screen.items():
        img, rows, rec = ground_masks[n]
        if len(names) > len(rows):
            rows = [layers[k] for k in names]
            ground_masks[n] = (img, rows, rec)
            rec["ground_layers"] = rows
            if str(n) in ground_classes:
                ground_classes[str(n)]["layers"] = names
        # Sample after wet-bed placement and border blending so grass does not grow
        # over the new sand or stop short of the meadow on the other side.
        water = shore_water_cells.get(n, ground_raw[n].get("water"))
        if grass in names:
            layer_cover[str(n)] = ground_cover(outside[n], names, grass, water, thin=None if n in PACKED_CHANNEL_SCREENS else THIN_GRASS)
        else:
            layer_cover.pop(str(n), None)
        if woodland_cover is not None and "ForestFloor" in names:
            cover = ground_cover(outside[n], names, "ForestFloor", water, minimum=96)
            if cover:
                woodland_cover[str(n)] = cover
    for n, pixels in final_masks.items():
        rec = ground_masks[n][2]
        channel = {533: windemere_channel, 727: koka_tidepool}.get(n)
        if channel:
            pixels = pixels.copy()
            pixels[:, :, 3] = np.rint(255 * channel(pixels[:, :, 3] / 255.)).astype(np.uint8)
        mask = Image.fromarray(pixels)
        write_png_if_changed(out / "ground_mask" / f"{rec['id']}.png", mask)
        rec["ground_mask_hash"] = sha1_bytes(mask.tobytes() + json.dumps(rec["ground_layers"], sort_keys=True).encode())
    return stats


FOREST_CLEAR_PX = 40      # about 2.8 m in the wilderness layout: the reach of a large pine's lower boughs
FOREST_CAMERA_PX = 110     # about 7.5 m: the camera boom (4 m) plus a crown


def forest_points(screen: int, tiles: list, tile_classes: dict, walk_ok: np.ndarray):
    """Where trees stand on a screen's forest-canopy tiles (the 1997 tiles paint a closed pine forest there):
    one [map_x, map_y, edge] per tile, edge 1 when a neighbouring tile of the screen is not canopy. The trees have
    no collision and their boughs reach metres from the trunk, so a point is only kept when
      - nobody can walk within FOREST_CLEAR_PX of it (no bough over ground a player stands on), and
      - no walkable ground lies up to FOREST_CAMERA_PX north of it within FOREST_CLEAR_PX to either side: the play
        camera hangs about 4 m south of the hero, and a tree there would stand between the two.
    A transition tile gets its tree on the forest side or none. Positions are jittered by a stable hash of screen
    and tile."""
    canopy = {(t["row"], t["col"]) for t in tiles if (tile_classes.get(t["num"]) or {}).get("terrain") == "forest_canopy"}
    points = []
    for row, col in sorted(canopy):
        edge = int(any((row + dr, col + dc) not in canopy for dr in (-1, 0, 1) for dc in (-1, 0, 1)
                       if 0 <= row + dr < 8 and 0 <= col + dc < 12))
        for attempt in range(8):
            h = hashlib.md5(f"{screen}:{row}:{col}:{attempt}".encode()).digest()
            x = col * 50 + 25 + int((int.from_bytes(h[0:2], "little") / 65535.0 - 0.5) * 38)
            y = row * 50 + 25 + int((int.from_bytes(h[2:4], "little") / 65535.0 - 0.5) * 38)
            c = FOREST_CLEAR_PX
            if not walk_ok[max(0, y - c):min(400, y + c + 1), max(0, x - c):min(600, x + c + 1)].any() \
                    and not walk_ok[max(0, y - FOREST_CAMERA_PX):y + 1, max(0, x - c):min(600, x + c + 1)].any():
                points.append([x, y, edge])
                break
    return points


RELIEF_CLASSES = ("cliff_face", "rock_mass", "cave_wall")
RELIEF_MIN_CLEAR_PX = 10      # about 45 cm: a smaller stone is not worth standing up
RELIEF_MAX_CLEAR_PX = 40


def relief_points(screen: int, tiles: list, tile_classes: dict, walk_ok: np.ndarray, warp: np.ndarray, entries=(), indoor=False):
    """Where rock may stand on a screen's cliff-face, rock-mass and cave-wall tiles without anybody ever meeting
    it: one [map_x, map_y, clear_px, tier, class index] per tile, clear_px = the radius round the point in which
    nobody can stand (RELIEF_MIN_CLEAR_PX..RELIEF_MAX_CLEAR_PX; tiles with less get no point).
    tier 1: no walkable pixel at all within clear_px (the 1997 hardness blocks the whole disc).
    tier 2 (outdoor screens only): the only walkable pixels within clear_px lie in a pocket: a walkable component
    of this screen that touches no screen edge, holds no warp pixel, no placement and no point of `entries` (map
    pixels: centroids of the components the route analysis reaches), so a walking player cannot enter it and
    nothing was put there for him.
    The rock is visual only (no collision); the runtime shows tier 1 by default (dink.Relief)."""
    labels, _ = label_components(walk_ok)
    open_labels = set(labels[0, :].tolist()) | set(labels[-1, :].tolist()) | set(labels[:, 0].tolist()) | set(labels[:, -1].tolist())
    open_labels |= set(labels[warp].tolist())
    for ex, ey in entries:
        if 0 <= int(ey) < 400 and 0 <= int(ex) < 600:
            open_labels.add(int(labels[int(ey), int(ex)]))
    open_labels.discard(0)
    reachable = np.isin(labels, sorted(open_labels)) if open_labels else np.zeros_like(walk_ok)
    points = []
    for t in sorted(tiles, key=lambda t: (t["row"], t["col"])):
        terrain = (tile_classes.get(t["num"]) or {}).get("terrain")
        if terrain not in RELIEF_CLASSES:
            continue
        h = hashlib.md5(f"relief:{screen}:{t['row']}:{t['col']}".encode()).digest()
        x = t["col"] * 50 + 25 + int((h[0] / 255.0 - 0.5) * 16)
        y = t["row"] * 50 + 25 + int((h[1] / 255.0 - 0.5) * 16)
        for tier, mask in ((1, walk_ok),) if indoor else ((1, walk_ok), (2, reachable)):
            clear = 0
            for r in range(RELIEF_MAX_CLEAR_PX, RELIEF_MIN_CLEAR_PX - 1, -2):
                y0, y1, x0, x1 = max(0, y - r), min(400, y + r + 1), max(0, x - r), min(600, x + r + 1)
                yy, xx = np.ogrid[y0:y1, x0:x1]
                if not (mask[y0:y1, x0:x1] & ((yy - y) ** 2 + (xx - x) ** 2 <= r * r)).any():
                    clear = r
                    break
            if clear:
                points.append([x, y, clear, tier, RELIEF_CLASSES.index(terrain)])
                break
    return points


SEA_LAYERS = ("DrySand", "ShingleBeach")
MAP_COLUMNS = 32          # screen n sits at column (n - 1) % 32, row (n - 1) // 32 of the 1997 map


def water_is_sea(kind: str, layers) -> bool:
    """The importer's own rule for the colour of a screen's water (DinkGreyboxAssets.cpp, the shore water instance):
    a screen of kind "sea", or one whose mask carries dry sand or shingle, has the sea's blue-green body; anything
    else is silty pond water. WetSand is every water bed, pond or sea, so it does not count."""
    return kind == "sea" or bool(set(layers or []) & set(SEA_LAYERS))


def map_neighbours(n: int) -> list:
    """Screen numbers west, east, north and south of screen n on the 1997 map, without wrapping across a row end
    (screen 385 is the west end of its row: 384 is the east end of the row above, not its neighbour)."""
    col = (n - 1) % MAP_COLUMNS
    return ([n - 1] if col > 0 else []) + ([n + 1] if col < MAP_COLUMNS - 1 else []) + [n - MAP_COLUMNS, n + MAP_COLUMNS]


SEA_OPEN_WATER_TILES = 90  # of a screen's 96 tiles: a screen that is (nearly) all water is open sea, whatever its tiles


def water_meets(a_rects, b_rects, side: str) -> bool:
    """Whether the water fills of two screens meet across their shared edge: `side` "E" (b is east of a) or "S"
    (b is south of a); rects are [x0, y0, x1, y1) map pixels. More than 5 px of shared water edge counts."""
    if side == "E":
        a = [(r[1], r[3]) for r in a_rects if r[2] >= 600]; b = [(r[1], r[3]) for r in b_rects if r[0] <= 0]
    else:
        a = [(r[0], r[2]) for r in a_rects if r[3] >= 400]; b = [(r[0], r[2]) for r in b_rects if r[1] <= 0]
    return any(min(p[1], q[1]) - max(p[0], q[0]) > 5 for p in a for q in b)


def water_links(water: dict) -> dict:
    """screen -> the neighbouring water screens its water joins (`water` as in water_sea_weights): their fills meet
    across the shared edge (`water_meets`), or one of the two is a runtime sheet. Never across a row end."""
    links = {n: set() for n in water}
    for n, w in water.items():
        for m in map_neighbours(n):
            o = water.get(m)
            if o is None or m in links[n]:
                continue
            if w["sheet"] or o["sheet"]:
                joined = True
            elif m == n + 1:
                joined = water_meets(w["fill"], o["fill"], "E")
            elif m == n - 1:
                joined = water_meets(o["fill"], w["fill"], "E")
            elif m == n + MAP_COLUMNS:
                joined = water_meets(w["fill"], o["fill"], "S")
            else:
                joined = water_meets(o["fill"], w["fill"], "S")
            if joined:
                links[n].add(m)
                links[m].add(n)
    return links


def water_sea_weights(water: dict) -> dict:
    """How much of the sea's colour each screen's water takes, 0 (silty pond water) to 1 (the sea's blue-green).
    `water`: screen number -> {"kind", "layers" (the mask's), "tiles" (water tiles of 96), "fill" (fill_water rects),
    "sheet" (True when the runtime draws the water: `water_tiles`)}.

    Rivers in the 1997 map run into the sea as one body of water, and the importer used to colour each screen on its
    own (`water_is_sea`), so open sea with only wet sand (the south coast, the water round Koka Isle) was pond-olive
    and straight seams ran along screen edges. Now: open water (SEA_OPEN_WATER_TILES) and the importer's sea screens
    are the sea; water one screen away from them is sea too, two screens away half and half, further away pond. A
    screen whose water joins two or more sea screens is sea (a strip of coast between two sea screens, the corner of
    an estuary). Between two joined screens the colour never steps by more than half. Screens join when their fills
    meet across the shared edge (`water_meets`); a sheet joins any neighbour with water.
    Neighbours never wrap across a row end (`map_neighbours`)."""
    links = water_links(water)
    dist = {n: 0 for n in sorted(water) if water_is_sea(water[n]["kind"], water[n]["layers"]) or water[n]["tiles"] >= SEA_OPEN_WATER_TILES}
    queue = sorted(dist)
    while queue:
        n = queue.pop(0)
        for m in sorted(links[n]):
            if m not in dist:
                dist[m] = dist[n] + 1
                queue.append(m)
    base = {n: 1.0 if dist.get(n, 99) <= 1 else 0.5 if dist.get(n) == 2 else 0.0 for n in water}
    weight = {n: 1.0 if base[n] < 1.0 and sum(base[m] == 1.0 for m in links[n]) >= 2 else base[n] for n in water}
    changed = True
    while changed:                      # no step bigger than half between joined screens: raise the lower side
        changed = False
        for n in sorted(weight):
            top = max([weight[m] for m in links[n]] + [0.0]) - 0.5
            if top > weight[n]:
                weight[n] = top
                changed = True
    return weight


def open_coast(screens):
    """Water drawn to the outside of the mainland flows into the surrounding sea, even without beach tiles."""
    sheet = {s['screen'] for s in screens if s['sheet']=='mainland'}
    outlets = set()
    for s in screens:
        n = s['screen']
        if n not in sheet:
            continue
        neighbours = set(map_neighbours(n)) & sheet
        for x,y,u,v in s.get('water_draw',[]):
            if ((x==0 and n-1 not in neighbours) or (u==600 and n+1 not in neighbours)
                    or (y==0 and n-32 not in neighbours) or (v==400 and n+32 not in neighbours)):
                outlets.add(n)
                break
    return outlets


def mark_sea_water(ground_classes: dict, kinds: dict, fills: dict, outlets=()) -> dict:
    """`water_sea` (0..1, `water_sea_weights`) on every screen whose tiles hold water; returns screen -> weight.
    `kinds`: screen -> kind; `fills`: screen -> fill_water rects. The importer colours a water fill with it and the
    runtime colours a water sheet (`water_tiles`) with it."""
    water = {}
    for number, row in ground_classes.items():
        if row.get("classes", {}).get("water"):
            n = int(number)
            water[n] = {"kind": kinds.get(n, ""), "layers": row.get("layers") or [], "tiles": row["classes"]["water"],
                        "fill": fills.get(n) or [], "sheet": bool(row.get("water_tiles"))}
    links = water_links(water)
    weights = water_sea_weights(water)
    # Only the isolated inlets lack a neighbour to carry sea colour.
    # Keep the existing upstream gradient of every connected river.
    for n in outlets:
        if n in weights and not links[n]:
            weights[n] = 1.
    patches = water_sea_patches(weights, links)
    for n, weight in weights.items():
        ground_classes[str(n)]["water_sea"] = weight
        ground_classes[str(n)]["water_sea_patch"] = patches[n]
    return weights


def water_sea_patches(weights: dict, links: dict) -> dict:
    """screen -> its sea weight at nine points [NW, N, NE, W, centre, E, SW, S, SE] (corners, edge middles, centre;
    rows north to south). M_Env_WaterShore blends between them over the screen, so the colour runs on across a
    border instead of stepping at it: the middle of an edge to a joined screen (`links`) holds the mean of the two
    weights, a corner the mean of the joined screens round it; toward a screen it does not join, its own weight.
    Two joined screens therefore hold the same values all along their shared edge."""
    def corner(cc: int, rr: int) -> dict:
        # the up to four screens round map corner (column cc, row rr), grouped by how their water joins
        round_it = [r * MAP_COLUMNS + c + 1 for r in (rr - 1, rr) for c in (cc - 1, cc)
                    if 0 <= c < MAP_COLUMNS and r >= 0 and (r * MAP_COLUMNS + c + 1) in weights]
        group = {s: {s} for s in round_it}
        for a in round_it:
            for b in round_it:
                if b in links.get(a, ()) and group[a] is not group[b]:
                    merged = group[a] | group[b]
                    for s in merged:
                        group[s] = merged
        return {s: sum(weights[t] for t in g) / len(g) for s, g in group.items()}

    patches = {}
    for n in sorted(weights):
        col, row = (n - 1) % MAP_COLUMNS, (n - 1) // MAP_COLUMNS
        own = weights[n]
        edge = lambda m: (own + weights[m]) / 2.0 if m in links.get(n, ()) else own
        west = edge(n - 1) if col > 0 else own
        east = edge(n + 1) if col < MAP_COLUMNS - 1 else own
        north, south = edge(n - MAP_COLUMNS), edge(n + MAP_COLUMNS)
        nw, ne = corner(col, row)[n], corner(col + 1, row)[n]
        sw, se = corner(col, row + 1)[n], corner(col + 1, row + 1)[n]
        patches[n] = [round(v, 3) for v in (nw, north, ne, west, own, east, sw, south, se)]
    return patches


def water_tile_rects(tiles: list, tile_classes: dict):
    """Map-pixel rectangles [x0, y0, x1, y1] of a screen's water tiles, row runs merged."""
    water = sorted((t["row"], t["col"]) for t in tiles if (tile_classes.get(t["num"]) or {}).get("terrain") == "water")
    rects = []
    for row, col in water:
        if rects and rects[-1][1] == row * 50 and rects[-1][2] == col * 50:
            rects[-1][2] = col * 50 + 50
        else:
            rects.append([col * 50, row * 50, col * 50 + 50, row * 50 + 50])
    return rects


def next_pow2(n: int) -> int:
    p = 1
    while p < n:
        p <<= 1
    return p


def bilinear(c, x, y):
    """World metres of map pixel (x, y) on a screen with corners c (nw/ne/sw/se). Same as
    tools/analyse: u = x/600, v = y/400, P = (1-u)(1-v)nw + u(1-v)ne + (1-u)v sw + uv se."""
    u, v = x / 600.0, y / 400.0
    nw, ne, sw, se = c["nw"], c["ne"], c["sw"], c["se"]
    px = (1 - u) * (1 - v) * nw[0] + u * (1 - v) * ne[0] + (1 - u) * v * sw[0] + u * v * se[0]
    py = (1 - u) * (1 - v) * nw[1] + u * (1 - v) * ne[1] + (1 - u) * v * sw[1] + u * v * se[1]
    return [round(px, 4), round(py, 4)]


# ---------------------------------------------------------------------------------------------
# Hardness: rectangles and components


def mask_to_rects(mask: np.ndarray):
    """Greedy merge of a boolean mask into axis-aligned rectangles [x0, y0, x1, y1) (map pixels):
    horizontal runs per row, then identical runs on consecutive rows are merged vertically."""
    h, w = mask.shape
    rects = []
    active = {}  # (x0, x1) -> y0
    padded = np.zeros((h, w + 2), dtype=np.int8)
    padded[:, 1:-1] = mask
    d = np.diff(padded, axis=1)
    for y in range(h):
        starts = np.flatnonzero(d[y] == 1)
        ends = np.flatnonzero(d[y] == -1)
        runs = set(zip(starts.tolist(), ends.tolist()))
        for key in list(active):
            if key not in runs:
                rects.append([key[0], active.pop(key), key[1], y])
        for key in runs:
            if key not in active:
                active[key] = y
    for key, y0 in active.items():
        rects.append([key[0], y0, key[1], h])
    rects.sort(key=lambda r: (r[1], r[0]))
    return rects


def label_components(mask: np.ndarray):
    """4-connected labelling of a boolean mask via row runs + union-find. Returns int32 labels
    (0 = background, 1..n) and n."""
    h, w = mask.shape
    padded = np.zeros((h, w + 2), dtype=np.int8)
    padded[:, 1:-1] = mask
    d = np.diff(padded, axis=1)
    parent = []

    def find(a):
        while parent[a] != a:
            parent[a] = parent[parent[a]]
            a = parent[a]
        return a

    rows = []
    prev = []
    for y in range(h):
        starts = np.flatnonzero(d[y] == 1).tolist()
        ends = np.flatnonzero(d[y] == -1).tolist()
        cur = []
        j = 0
        for s, e in zip(starts, ends):
            rid = len(parent)
            parent.append(rid)
            while j < len(prev) and prev[j][1] <= s:
                j += 1
            k = j
            while k < len(prev) and prev[k][0] < e:
                ra, rb = find(rid), find(prev[k][2])
                if ra != rb:
                    parent[max(ra, rb)] = min(ra, rb)
                k += 1
            cur.append((s, e, rid))
        rows.append(cur)
        prev = cur
    labels = np.zeros((h, w), dtype=np.int32)
    remap = {}
    for y, cur in enumerate(rows):
        for s, e, rid in cur:
            root = find(rid)
            lab = remap.setdefault(root, len(remap) + 1)
            labels[y, s:e] = lab
    return labels, len(remap)


# Designed joins (tools/analyse regions.toml [[join]], resolved in connectivity.json `designed_joins`): owner
# decisions that change the 1997 map for the remaster, applied here exactly as tools/analyse/analyse/joins.py applies
# them to its own copy, so components, fills and collision agree with the analysis. Per side: the named void tiles
# take the named floor tile (number, tileset cell and source rectangle of that tile elsewhere on the screen); the
# `open` rectangle becomes hardness 0 (the passage); free pixels of the named tiles within JAMB_PX of it become
# hardness 1 (the jambs that keep the passage apart from the void, which is still filled solid).
JOIN_JAMB_PX = 2


def join_tiles(scr: dict, side: dict) -> None:
    by_num = {}
    for t in scr["tiles"]:
        by_num.setdefault(t["num"], t)
    for jt in side["tiles"]:
        i = jt["row"] * 12 + jt["col"]
        old = scr["tiles"][i]
        if old["num"] != jt["from"]:
            raise SystemExit(f"EXPORT FAILED: designed join on {scr['id']}: tile ({jt['col']}, {jt['row']}) is {old['num']}, "
                             f"connectivity.json says {jt['from']} (stale tools/analyse output?)")
        new = dict(by_num[jt["to"]])
        for k in ("id", "index", "col", "row", "x", "y"):
            new[k] = old[k]
        scr["tiles"][i] = new


def join_hardness(hard: np.ndarray, side: dict) -> np.ndarray:
    x0, y0, x1, y1 = side["open"]
    out = hard.copy()
    opened = np.zeros(hard.shape, bool)
    opened[y0:y1, x0:x1] = True
    tiles = np.zeros(hard.shape, bool)
    for jt in side["tiles"]:
        tiles[jt["row"] * 50:(jt["row"] + 1) * 50, jt["col"] * 50:(jt["col"] + 1) * 50] = True
    ring = np.zeros(hard.shape, bool)
    ring[max(0, y0 - JOIN_JAMB_PX):min(400, y1 + JOIN_JAMB_PX), max(0, x0 - JOIN_JAMB_PX):min(600, x1 + JOIN_JAMB_PX)] = True
    closed = tiles & (hard == 0) & ring & ~opened
    out[opened] = 0
    out[closed] = 1
    return out


def read_index_png(path: Path) -> np.ndarray:
    img = Image.open(path)
    if img.mode != "P" and img.mode != "L":
        raise SystemExit(f"{path}: expected an 8-bit palette/greyscale hardness PNG, got {img.mode}")
    return np.array(img, dtype=np.uint8)


# ---------------------------------------------------------------------------------------------
# Layout sanity: screens must not overlap in the world


def _poly(corners):
    return [tuple(corners["nw"]), tuple(corners["ne"]), tuple(corners["se"]), tuple(corners["sw"])]


def _area(p):
    return abs(sum(p[i][0] * p[(i + 1) % len(p)][1] - p[(i + 1) % len(p)][0] * p[i][1] for i in range(len(p)))) / 2


def _clip(subject, clipper):
    """Sutherland-Hodgman intersection of two convex polygons."""
    def inside(pt, a, b):
        return (b[0] - a[0]) * (pt[1] - a[1]) - (b[1] - a[1]) * (pt[0] - a[0]) >= 0

    def cross_point(p1, p2, a, b):
        (x1, y1), (x2, y2), (x3, y3), (x4, y4) = p1, p2, a, b
        den = (x1 - x2) * (y3 - y4) - (y1 - y2) * (x3 - x4)
        t = ((x1 - x3) * (y3 - y4) - (y1 - y3) * (x3 - x4)) / den
        return (x1 + t * (x2 - x1), y1 + t * (y2 - y1))

    if sum(clipper[i][0] * clipper[(i + 1) % 4][1] - clipper[(i + 1) % 4][0] * clipper[i][1] for i in range(4)) < 0:
        clipper = clipper[::-1]
    out = subject
    for i in range(len(clipper)):
        a, b = clipper[i], clipper[(i + 1) % len(clipper)]
        inp, out = out, []
        if not inp:
            break
        prev = inp[-1]
        for cur in inp:
            if inside(cur, a, b):
                if not inside(prev, a, b):
                    out.append(cross_point(prev, cur, a, b))
                out.append(cur)
            elif inside(prev, a, b):
                out.append(cross_point(prev, cur, a, b))
            prev = cur
    return out


def find_overlaps(layout_screens, min_area_m2=1.0):
    """[(area m2, id a, id b)] for every pair of screens whose quads overlap in the world."""
    items = [(s["id"], _poly(s["corners"])) for s in layout_screens]
    boxes = {sid: (min(x for x, _ in p), min(y for _, y in p), max(x for x, _ in p), max(y for _, y in p)) for sid, p in items}
    found = []
    for i, (a, pa) in enumerate(items):
        ba = boxes[a]
        for b, pb in items[i + 1:]:
            bb = boxes[b]
            if ba[2] <= bb[0] or bb[2] <= ba[0] or ba[3] <= bb[1] or bb[3] <= ba[1]:
                continue
            inter = _clip(pa, pb)
            if len(inter) >= 3 and _area(inter) > min_area_m2:
                found.append((round(_area(inter), 1), a, b))
    return sorted(found, reverse=True)


# ---------------------------------------------------------------------------------------------
# Vision rules from the DinkC ASTs


def vision_rules(ast_dir: Path, script: str):
    """[(vision value, condition text, line)] for every `&vision = N` in a script, with the
    conjunction of the enclosing if/else conditions (engine-effective text). Early returns are
    not modelled (a later assignment may also need the earlier conditions to be false)."""
    path = ast_dir / f"{script}.json"
    if not path.exists():
        return []
    ast = json.loads(path.read_text(encoding="utf-8"))
    out = []

    def cond_text(node):
        eng = node.get("engine") or {}
        return eng.get("effective") or node.get("cond_text") or "?"

    def walk(node, conds):
        if isinstance(node, list):
            for n in node:
                walk(n, conds)
            return
        if not isinstance(node, dict):
            return
        t = node.get("type")
        if t == "assign" and node.get("target") == "&vision" and node.get("op") == "=":
            val = node.get("value") or {}
            if val.get("type") == "int":
                out.append((int(val["value"]), " && ".join(conds) if conds else "always", node.get("line")))
            return
        if t == "if":
            c = cond_text(node)
            walk(node.get("then"), conds + [f"({c})"])
            if node.get("else") is not None:
                walk(node.get("else"), conds + [f"!({c})"])
            return
        for key in ("body", "then", "else", "procedures"):
            if key in node:
                walk(node[key], conds)

    for proc in ast.get("procedures", []):
        walk(proc.get("body", []), [])
    return out


# ---------------------------------------------------------------------------------------------


def git_head(repo: Path) -> str:
    try:
        return subprocess.run(["git", "-C", str(repo), "rev-parse", "--short", "HEAD"], capture_output=True,
                              text=True, check=True).stdout.strip()
    except Exception:
        return "unknown"



def main(argv=None) -> int:
    here = Path(__file__).resolve().parent.parent
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--data", default=str(default_data_repo(here)), help="data repo root")
    ap.add_argument("--out", default=str(here / "ImportData"), help="bundle directory")
    args = ap.parse_args(argv)

    t0 = time.time()
    data = Path(args.data).resolve()
    out = Path(args.out).resolve()
    dinkex = data / "tools/dinkex/out"
    analyse = data / "tools/analyse/out"
    classes = data / "tools/data"
    dinkc = data / "tools/dinkc/out"

    required = {
        dinkex / "screens": "cd tools/dinkex && python3 -m dinkex extract --data ../../bin/dink --out out",
        analyse / "world_layout.json": "cd tools/analyse && python3 -m analyse build --ir ../dinkex/out --out out",
        classes / "sprite_classes.csv": "(tracked in the data repo)",
        dinkc / "script_kinds.csv": "cd tools/dinkc && python3 -m dinkc build --scripts ../../bin/dink/story --map ../../bin/dink/map.dat --dat ../../bin/dink/dink.dat --out out",
    }
    for path, cmd in required.items():
        if not path.exists():
            print(f"EXPORT FAILED: missing {path}\n  regenerate in the data repo with: {cmd}", file=sys.stderr)
            return 2

    out.mkdir(parents=True, exist_ok=True)
    (out / "ground").mkdir(exist_ok=True)
    (out / "ground_mask").mkdir(exist_ok=True)
    terrain_cat = load_terrain_catalogue(here)
    terrain_means = None
    layer_cover = {}
    ground_classes = {}
    shape_base = {}       # screen -> shape_cells of its 1997 water outline (every screen: each sees its neighbours')
    shore_walk = {}       # screen with a water fill -> (1997 walkable ground without it, cm per map px, points to keep reaching)
    sheets = {}           # original shore artwork on screens without water fill
    ground_raw = {}       # screen -> the 1997 tile weights of its terrain mask (terrain_mask raw_out), for naturalise_ground_masks
    ground_masks = {}     # screen -> (terrain mask, its layers, screens.json record): alpha after the loop, written by naturalise_ground_masks
    (out / "sprites").mkdir(exist_ok=True)

    layout = json.loads((analyse / "world_layout.json").read_text())
    warps_in = json.loads((analyse / "warps.json").read_text())
    interiors = json.loads((analyse / "interiors.json").read_text())
    encounters = json.loads((analyse / "encounters.json").read_text())
    visions = json.loads((analyse / "vision_variants.json").read_text())
    connectivity = json.loads((analyse / "connectivity.json").read_text())
    regions_csv = {r["id"]: r for r in csv.DictReader(open(analyse / "regions.csv", encoding="utf-8"))}
    sprite_classes = {(int(r["seq"]), int(r["frame"])): r for r in csv.DictReader(open(classes / "sprite_classes.csv", encoding="utf-8"))}
    tile_classes = {int(r["tile_num"]): r for r in csv.DictReader(open(classes / "tile_classes.csv", encoding="utf-8"))}
    script_kinds = {r["script"]: r for r in csv.DictReader(open(dinkc / "script_kinds.csv", encoding="utf-8"))}

    problems = []  # data issues found while exporting (reported, not fatal)

    layout_by_screen = {s["screen"]: s for s in layout["screens"]}
    base_m_per_px = float(layout["base_m_per_px"])

    interior_of = {}
    for it in interiors["interiors"]:
        for sid in it["screens"]:
            interior_of[sid] = it
    enc_by_screen = {e["screen"]: e for e in encounters["screens"]}
    vis_by_screen = {v["screen"]: v for v in visions["screens"]}
    reached_centroids = {}
    for sid, comps in connectivity["components"].items():
        reached_centroids[sid] = [c for c in comps if c.get("reached")]
    join_sides = {}
    for j in connectivity.get("designed_joins", []):
        for side in j["sides"]:
            join_sides.setdefault(side["screen"], []).append(side)

    def group_of(sheet: str) -> str:
        if sheet.startswith("interior:"):
            return "interiors"
        return sheet

    tileset_cache = {}

    def tileset(n: int):
        if n not in tileset_cache:
            p = dinkex / "tiles" / f"ts{n:02d}.png"
            tileset_cache[n] = Image.open(p).convert("RGB") if p.exists() else None
        return tileset_cache[n]

    screens_out, placements_out, collision_out, samples_out = [], [], {}, {}
    pic_keys = {}
    vision_rule_cache = {}
    fill_conflicts = []
    rect_total = 0

    # Overlapping screens would put one screen's blockers on top of another's walkable ground.
    # tools/analyse keeps grid pieces that touch nothing at their nominal position, which can land
    # on stretched neighbours (SCR_299 "Islets" on SCR_333 Murkwood in the 5 Nov 2026 data). The
    # unreached screen of an overlapping pair is excluded; two reached screens overlapping stop the export.
    excluded = {}
    overlaps = find_overlaps(layout["screens"])
    for area_m2, a, b in overlaps:
        ra, rb = regions_csv.get(a, {}).get("reached") == "1", regions_csv.get(b, {}).get("reached") == "1"
        if ra and rb:
            print(f"EXPORT FAILED: reached screens {a} and {b} overlap by {area_m2} m2 in world_layout.json", file=sys.stderr)
            return 1
        loser, winner = (b, a) if ra else (a, b)
        excluded[loser] = f"overlaps {winner} by {area_m2} m2 in tools/analyse world_layout.json (layout bug); unreached, so left out"
        problems.append(f"{loser}: {excluded[loser]}")

    screen_files = sorted((dinkex / "screens").glob("SCR_*.json"))
    for sf in screen_files:
        scr = json.loads(sf.read_text())
        n = scr["screen"]
        sid = scr["id"]
        lay = layout_by_screen.get(n)
        if lay is None:
            problems.append(f"{sid}: in dinkex but not in world_layout.json; skipped")
            continue
        corners = lay["corners"]
        reg = regions_csv.get(sid, {})
        for side in join_sides.get(sid, []):
            join_tiles(scr, side)

        # --- ground image from the tile layer
        ground = Image.new("RGB", (600, 400), (255, 0, 255))
        groups = np.zeros((8, 12), dtype=np.int64)
        for t in scr["tiles"]:
            ts = tileset(t["tileset"])
            src = t["src"]
            if ts is not None and t["src_in_bounds"]:
                ground.paste(ts.crop((src["x"], src["y"], src["x"] + src["w"], src["y"] + src["h"])), (t["x"], t["y"]))
            else:
                problems.append(f"{t['id']}: tileset ts{t['tileset']:02d} missing or source out of bounds; magenta")
            groups[t["row"], t["col"]] = GROUPS.index(tile_group(tile_classes.get(t["num"])))
        # native 600x400; the importer stretches it to a power of two (StretchToPowerOfTwo)
        write_png_if_changed(out / "ground" / f"{sid}.png", ground)
        ground_hash = sha1_bytes(ground.tobytes())
        # --- hardness -> collision rectangles
        hard = read_index_png(dinkex / scr["hardness"]["image"])
        if hard.shape != (400, 600):
            problems.append(f"{sid}: hardness image is {hard.shape}, expected (400, 600)")
        for side in join_sides.get(sid, []):
            hard = join_hardness(hard, side)
        walk = hard == 0
        labels, ncomp = label_components(walk)
        # terrain group per pixel (tile = 50x50), class per component = group with most pixels
        gpix = np.repeat(np.repeat(groups, 50, axis=0), 50, axis=1)
        gc = np.bincount((labels * len(GROUPS) + gpix).ravel(), minlength=(ncomp + 1) * len(GROUPS))
        comp_group = np.argmax(gc.reshape(ncomp + 1, len(GROUPS)), axis=1)
        comp_classes = {lab: GROUPS[int(comp_group[lab])] for lab in range(1, ncomp + 1)}
        flat = labels.ravel()
        comp_area = np.bincount(flat, minlength=ncomp + 1).tolist()
        yy, xx = np.indices(labels.shape)
        bx0 = np.full(ncomp + 1, 600); by0 = np.full(ncomp + 1, 400)
        bx1 = np.zeros(ncomp + 1, int); by1 = np.zeros(ncomp + 1, int)
        nz = flat > 0
        np.minimum.at(bx0, flat[nz], xx.ravel()[nz]); np.minimum.at(by0, flat[nz], yy.ravel()[nz])
        np.maximum.at(bx1, flat[nz], xx.ravel()[nz] + 1); np.maximum.at(by1, flat[nz], yy.ravel()[nz] + 1)
        comp_bbox = {lab: [int(bx0[lab]), int(by0[lab]), int(bx1[lab]), int(by1[lab])] for lab in range(1, ncomp + 1)}
        water_labels = [lab for lab, g in comp_classes.items() if FILL_GROUP.get(g) == "fill_water"]
        solid_labels = [lab for lab, g in comp_classes.items() if FILL_GROUP.get(g) == "fill_solid"]
        fill_water = np.isin(labels, water_labels) if water_labels else np.zeros_like(walk)
        fill_solid = np.isin(labels, solid_labels) if solid_labels else np.zeros_like(walk)
        # cross-check against tools/analyse: no reached component may be filled
        for c in reached_centroids.get(sid, []):
            cx, cy = int(c["centroid"][0]), int(c["centroid"][1])
            # match by area + bbox (analyse labels the permissive mask; where no vision variant or
            # removable hardbox differs, its components equal these exactly)
            match = [lab for lab in comp_classes if comp_area[lab] == c["area_px"] and comp_bbox[lab] == list(c["bbox"])]
            if match:
                lab = match[0]
                if lab in water_labels or lab in solid_labels:
                    fill_conflicts.append(f"{sid}#{c['k']} is reached ({c['area_px']} px) but was filled as {comp_classes[lab]}")
            else:
                # permissive component differs: no reached pixel may be filled. Check the bbox
                # overlap of filled components with a reached component of class land.
                x0, y0, x1, y1 = c["bbox"]
                inside = (fill_water | fill_solid)[y0:y1, x0:x1]
                if c["class"] == "land" and inside.mean() > 0.5:
                    fill_conflicts.append(f"{sid}#{c['k']} is reached, unmatched, and more than half its bbox is filled")
        classes_masks = {
            "solid": (hard == 1) | (hard == 3),
            "low": hard == 2,
            "sprite": hard == 100,
            "warp": hard == 200,
            "fill_water": fill_water,
            "fill_solid": fill_solid,
        }
        other = ~np.isin(hard, [0, 1, 2, 3, 100, 200])
        if other.any():
            problems.append(f"{sid}: {int(other.sum())} hardness pixels with unknown codes {sorted(set(hard[other].tolist()))}; treated as solid")
            classes_masks["solid"] |= other
        rects = {k: mask_to_rects(m) for k, m in classes_masks.items()}
        ground_layers, ground_mask = (None, None)
        if terrain_cat is not None:
            if terrain_means is None:
                terrain_means = terrain_class_means(tile_classes, tileset)
            ground_classes[str(n)] = {}
            # the 1997 water outline: the collision's water fill, or the water tiles the runtime draws as a sheet;
            # natural_shore smooths it with the neighbours' after the loop
            shore_water = None if fill_water.any() or scr["indoor"] else water_tiles_fine(scr["tiles"], tile_classes)
            raw = {}
            ground_layers, ground_mask, cover = terrain_mask(scr, ground, tile_classes, terrain_cat, terrain_means, fill_water, bool(scr["indoor"]),
                                                             facts=ground_classes[str(n)], shore_water=shore_water, raw_out=raw)
            if shore_water is not None and shore_water.any():
                sheets[n] = painted_sheet(ground, shore_water)
            shape_base[n] = shape_cells(fill_water if fill_water.any() else shore_water)
            ground_raw[n] = dict(raw, indoor=bool(scr["indoor"]))
            if ground_mask is not None:
                if cover is not None:
                    layer_cover[str(n)] = cover
                # written after the loop (shore_alpha, then naturalise_ground_masks)

        rect_total += sum(len(v) for v in rects.values())
        coll_hash = sha1_json(rects)
        collision_out[sid] = rects

        # --- samples for the parity tests (deterministic)
        rng = random.Random(n * 7919)
        walk_ok = walk & ~fill_water & ~fill_solid
        if str(n) in ground_classes:
            trees = forest_points(n, scr["tiles"], tile_classes, walk_ok)
            if trees:
                ground_classes[str(n)]["trees"] = trees
            entries = [c["centroid"] for c in reached_centroids.get(sid, [])] + [(p.get("x", -1), p.get("y", -1)) for p in scr.get("placements") or []]
            relief = relief_points(n, scr["tiles"], tile_classes, walk_ok, hard == 200, entries, bool(scr["indoor"]))
            if fill_water.any():
                # what the player must keep reaching when the drawn water's edge gets player-only blockers (water_band_blockers)
                must = [c["centroid"] for c in reached_centroids.get(sid, [])]
                must += [(p.get("map_x", -1), p.get("map_y", -1)) for p in scr.get("placements") or []
                         if p.get("script") or p.get("brain") not in (None, 0, "0", "") or p.get("is_warp") or p.get("warp_map")]
                must += [((r[0] + r[2]) / 2, (r[1] + r[3]) / 2) for r in rects.get("warp", [])]
                shore_walk[n] = (walk_ok, fill_water, float(lay["m_per_px_center"]) * 100.0, must)
            if relief:
                ground_classes[str(n)]["relief"] = relief
            # water tiles the collision gives no water fill (their hardness blocks them, or the riverbed is ground a
            # player walks): the runtime lays a water surface over them (visual only, dink.WaterTiles)
            if ground_classes[str(n)].get("classes", {}).get("water") and not ground_classes[str(n)].get("water_surface"):
                ground_classes[str(n)]["water_tiles"] = water_tile_rects(scr["tiles"], tile_classes)
        ys, xs = np.nonzero(walk_ok)
        wsamp = []
        if len(xs):
            for i in sorted(rng.sample(range(len(xs)), min(SAMPLES_PER_SCREEN, len(xs)))):
                # keep the sample one pixel away from any blocked pixel so a 1 cm probe is unambiguous
                x, y = int(xs[i]), int(ys[i])
                if 0 < x < 599 and 0 < y < 399 and walk_ok[y - 1:y + 2, x - 1:x + 2].all():
                    wsamp.append({"x": x + 0.5, "y": y + 0.5, "world": bilinear(corners, x + 0.5, y + 0.5)})
        bsamp = []
        for cls, codes in (("solid", (1, 3, 100, 200)), ("low", (2,))):
            m = np.isin(hard, codes)
            ys, xs = np.nonzero(m)
            for i in sorted(rng.sample(range(len(xs)), min(SAMPLES_PER_SCREEN // 2, len(xs)))) if len(xs) else []:
                x, y = int(xs[i]), int(ys[i])
                bsamp.append({"x": x + 0.5, "y": y + 0.5, "world": bilinear(corners, x + 0.5, y + 0.5), "class": cls,
                              "code": int(hard[y, x])})
        samples_out[sid] = {"walkable": wsamp, "blocked": bsamp}

        # --- vision
        vis = vis_by_screen.get(sid)
        vision_info = None
        if vis:
            rules = {}
            for script in sorted(vis.get("vision_setting_scripts", {})):
                if script not in vision_rule_cache:
                    vision_rule_cache[script] = vision_rules(dinkc / "ast", script)
                for val, cond, line in vision_rule_cache[script]:
                    rules.setdefault(str(val), []).append(f"{script}:{line} [{cond}]")
            values = sorted(int(v) for v in vis["visions"])
            for v in values:
                if str(v) not in rules:
                    rules[str(v)] = ["unknown: no script found on this screen assigns &vision = %d" % v]
                    problems.append(f"{sid}: vision {v} is used by placements but no script found on the screen assigns it")
            vision_info = {"values": values, "rules": rules, "setting_scripts": sorted(vis.get("vision_setting_scripts", {}))}

        enc = enc_by_screen.get(sid)
        interior = interior_of.get(sid)
        screen_rec = {
            "id": sid,
            "screen": n,
            "col": scr["col"],
            "row": scr["row"],
            "region": lay["region"],
            "region_name": reg.get("region_name", lay["region"]),
            "name": reg.get("sub_area", ""),
            "kind": lay["kind"],
            "sheet": lay["sheet"],
            "group": group_of(lay["sheet"]),
            "indoor": bool(scr["indoor"]),
            "music": {"raw": scr["music"]["raw"], "action": scr["music"]["action"], "file": scr["music"].get("file")},
            "base_script": scr.get("base_script") or "",
            "encounter": {"screenlock": bool(enc), "locking": bool(enc and enc.get("locking")),
                          "scripts": sorted({s["script"] for s in enc["scripts"]}) if enc else [],
                          "provisional": bool(enc and enc.get("provisional"))},
            "interior": {"id": interior["id"], "name": interior.get("name", ""), "kind": interior.get("kind", "")} if interior else None,
            "vision": vision_info,
            "corners": corners,
            "center": lay["center"],
            "m_per_px_center": lay["m_per_px_center"],
            "ground_image": f"ground/{sid}.png",
            "ground_hash": ground_hash,
            "collision_hash": coll_hash,
            "rect_counts": {k: len(v) for k, v in rects.items()},
            "reached": reg.get("reached") == "1",
            "excluded": excluded.get(sid, ""),
        }
        screen_rec["hash"] = sha1_json(screen_rec)
        # Presentation only, deliberately outside the screen hash: actors and collision do not depend on it.
        if ground_mask is not None:
            screen_rec["ground_layers"] = ground_layers
            screen_rec["ground_mask"] = f"ground_mask/{sid}.png"
            ground_masks[n] = (ground_mask, ground_layers, screen_rec)
        screens_out.append(screen_rec)

        # --- placements
        lay_pl = {p["id"]: p for p in lay["placements"]}
        for p in scr["placements"]:
            pid = p["id"]
            lp = lay_pl.get(pid)
            if lp is None:
                problems.append(f"{pid}: placement missing from world_layout.json; position computed here")
                w = bilinear(corners, p["map_x"], p["map_y"])
                lp = {"x": w[0], "y": w[1], "m_per_px": lay["m_per_px_center"], "scale_x": lay["m_per_px_center"],
                      "scale_y": lay["m_per_px_center"], "rot_deg": 0.0, "size_factor": 1.0}
            sc = sprite_classes.get((p["seq"], p["frame"]))
            if sc is None:
                problems.append(f"{pid}: (seq {p['seq']}, frame {p['frame']}) not in sprite_classes.csv")
            category = sc["category"] if sc else "other"
            pic = p.get("pic")
            card = None
            if pic:
                key = f"{pic['seq']}_{pic['frame']:02d}"
                pic_keys.setdefault(key, pic["image"])
                size = p["size_percent"] / 100.0
                mode = "base" if category in BASE_SCALE_CATEGORIES else "layout"
                sx = (base_m_per_px if mode == "base" else lp["scale_x"]) * size
                sz = (base_m_per_px if mode == "base" else lp["m_per_px"]) * size
                ox, oy = pic["origin"]["x"], pic["origin"]["y"]
                card = {
                    "sprite": key,
                    "scale_mode": mode,
                    "width_m": round(pic["width"] * sx, 4),
                    "height_m": round(pic["height"] * sz, 4),
                    # card centre relative to the placement point, in the card's own frame:
                    # x along the screen's east axis, z up (origin pixel row = ground)
                    "offset_x_m": round((pic["width"] / 2.0 - ox) * sx, 4),
                    "offset_z_m": round(-(pic["height"] - oy) * sz, 4),
                    "pixel_w": pic["width"],
                    "pixel_h": pic["height"],
                }
            vision = int(p["vision"])
            vrule = None
            if vision:
                vrule = (vision_info or {}).get("rules", {}).get(str(vision), ["unknown"])
            # representation: background (type 0) decoration becomes instanced geometry, except
            # when it needs per-object state (vision-gated or a warp) or has no picture to instance.
            if p["type"] == 0 and not vision and not p["is_warp"] and card is not None:
                rep = "instance"
            else:
                rep = "actor"
            script = p.get("script") or ""
            sk = script_kinds.get(script)
            stamp = p.get("hardness_stamp")
            rec = {
                "id": pid,
                "screen": n,
                "index": p["index"],
                "map_x": p["map_x"],
                "map_y": p["map_y"],
                "world": [lp["x"], lp["y"]],
                "m_per_px": lp["m_per_px"],
                "scale_x": lp["scale_x"],
                "scale_y": lp["scale_y"],
                "rot_deg": lp["rot_deg"],
                "size_factor": lp["size_factor"],
                "seq": p["seq"],
                "frame": p["frame"],
                "type": p["type"],
                "kind": p["kind"],
                "size_percent": p["size_percent"],
                "brain": p["brain"],
                "script": script,
                "script_kind": sk["kind"] if sk else ("" if not script else "unknown"),
                "vision": vision,
                "vision_rule": vrule,
                "hardness": {"rect": [stamp["x0"], stamp["y0"], stamp["x1"], stamp["y1"]], "kind": stamp["kind"]} if stamp else None,
                "is_warp": bool(p["is_warp"]),
                "class_id": sc["class_id"] if sc else "",
                "category": category,
                "name": sc["name"] if sc else "",
                "treatment": sc["treatment"] if sc else "",
                "card": card,
                "representation": rep,
                "group": group_of(lay["sheet"]),
                "region": lay["region"],
                "excluded": excluded.get(sid, ""),
            }
            if sk is None and script:
                problems.append(f"{pid}: script '{script}' not in script_kinds.csv")
            rec["hash"] = sha1_json(rec)
            placements_out.append(rec)

    # --- natural shorelines (natural_shore): the 1997 water outline smoothed in world space with the neighbours'
    # water round each screen. The terrain mask's alpha is the shaped water's shore distance (continuous across
    # screen borders, so water deepens and clears the same way on both sides), the drawn water surface covers the
    # shaped water (`water_draw`), and grass keeps out of it. Presentation only (outside the screen hash, like the mask).
    world_corners = {s["screen"]: s["corners"] for s in screens_out}
    water_band_report = []
    outlines = {}
    shore_water_cells = {}    # screen -> the shaped water on the mask's 64 x 96 texels (grass cover, wet bed)
    for n, (ground_mask, ground_layers, screen_rec) in sorted(ground_masks.items()):
        near = world_neighbours(n, world_corners)
        window = shaped_water_window(n, shape_base, near)
        take_back = None
        if n in shore_walk:
            # Dink stops at the drawn waterline: player-only blockers over the drawn water that covers ground he could
            # walk in 1997, except where they would cut something off (there the drawn water goes back to the 1997 line)
            walk_ok, water_px, cm_per_px, must = shore_walk[n]
            m = SHAPE_MARGIN
            cells = window[m:m + SHAPE_H, m:m + SHAPE_W]
            shaped_px = np.asarray(Image.fromarray(cells.astype(np.uint8) * 255).resize((600, 400), Image.NEAREST)) > 0
            reach = any(0 <= (n - first) * 600 < end for first, _, end, _, _ in RIVER_REACHES)
            band, back = water_band_blockers(shaped_px, walk_ok, water_px, cm_per_px, must, river_reach=reach)
            if band.any():
                ground_classes[str(n)]["water_block"] = blocker_rects(band)
            if back.any():
                take_back = np.asarray(Image.fromarray(back.astype(np.uint8) * 255).resize((SHAPE_W, SHAPE_H), Image.BOX)) >= 128
                water_band_report.append((n, int(band.sum()), int(back.sum())))
        shaped = fit_shore(n, window, shape_base, near, take_back, sheets.get(n))
        if collision_out.get(screen_rec["id"], {}).get("fill_water"):
            screen_rec["water_draw"] = water_draw_rects(shaped)
        outlines[n] = shaped.copy()
        shore_water_cells[n] = shaped.reshape(TERRAIN_MASK_H, 2, TERRAIN_MASK_W, 2).mean(axis=(1, 3)) > 0.5
    # Measure once from final neighbours after protecting paths and fitting painted
    # shallows. Both sides of a join must see the same submerged shelf.
    for n, (ground_mask, layers, record) in ground_masks.items():
        near = world_neighbours(n, world_corners)
        window = neighbour_window(n, outlines, near, SHAPE_MARGIN)
        alpha = shore_alpha_window(window)
        rgba = np.asarray(ground_mask).copy()
        rgba[:, :, 3] = (alpha * 255. + .5).astype(np.uint8)
        ground_masks[n] = (Image.fromarray(rgba, "RGBA"), layers, record)
    blocked = {n: len(r["water_block"]) for n, r in ((int(k), v) for k, v in ground_classes.items()) if r.get("water_block")}
    print(f"  water shapes: player-only blockers along the drawn waterline on {len(blocked)} screens ({sum(blocked.values())} rects); "
          f"drawn water taken back to the 1997 line on {len(water_band_report)} screens: "
          + ", ".join(f"{n} ({b} px kept, {k} px back)" for n, b, k in water_band_report))

    by_id = {p["id"]: p for p in placements_out}
    screen_by_num = {s["screen"]: s for s in screens_out}

    # Fitted replacements can release into any authored frame of their source sequence.
    # Include these images through the SAME ordinary texture generation path, never a private QA asset pack.
    family_policy = json.loads((here / "Content/Dink/Data/Art/families.json").read_text())
    canonical_sequences = json.loads((dinkex / "sequences.json").read_text())["sequences"]
    for key, image in release_picture_keys(family_policy, placements_out, canonical_sequences).items():
        pic_keys.setdefault(key, image)
    # Pictures a script saves for a placement (editor_seq / editor_frame: the flat barrel, the open chest) are shown on later
    # visits (UDinkGameplay::PresentPlacementPictures); the importer builds their sprite materials whatever region it imports.
    story = data / "bin/dink/story"
    saved_pictures = saved_picture_keys({p.stem: p.read_text(errors="replace") for p in sorted(story.glob("*.c"))}, canonical_sequences)
    for key, image in saved_pictures.items():
        pic_keys.setdefault(key, image)
    # Script-created sprites without a family mesh are drawn as their 1997 picture on a card (A53): every picture listed
    # in Content/Dink/Data/Art/sprite_pictures.json (Scripts/export_sprite_pictures.py) gets its texture and material too.
    script_pictures = here / "Content/Dink/Data/Art/sprite_pictures.json"
    if script_pictures.exists():
        wanted = set(json.loads(script_pictures.read_text())["pictures"])
        for sequence in canonical_sequences:
            for frame in sequence["frames"]:
                key = f"{sequence['seq']}_{frame['frame']:02d}"
                if key in wanted and frame.get("image"):
                    pic_keys.setdefault(key, frame["image"])
    # Sequences a script replaces with init("load_sequence_now ...") (Seth's pose and walks, s7-mil.c): their frames come from
    # the 1997 archives, keyed "init_<file>_<frame>" (export_sprite_pictures.init_frames).
    from export_sprite_pictures import init_frames
    init_images = {}
    for key, (image, _size) in init_frames(data / "bin/dink", {p.stem: p.read_text(errors="replace") for p in sorted(story.glob("*.c"))}).items():
        init_images[key] = image
        pic_keys.setdefault(key, f"init:{key}")

    # --- sprites
    sprites_out = {}
    for key, image in sorted(pic_keys.items()):
        img = init_images[key] if key in init_images else Image.open(dinkex / image).convert("RGBA")
        w, h = img.size
        pw, ph = min(next_pow2(w), SPRITE_MAX), min(next_pow2(h), SPRITE_MAX)
        arr = np.array(img)
        # bleed opaque colours into transparent pixels (colour-key RGB is white or black) so
        # filtering does not draw a fringe around the cut-out
        alpha = arr[..., 3] > 0
        rgb = arr[..., :3].astype(np.float32)
        filled = alpha.copy()
        for _ in range(4):
            if filled.all():
                break
            acc = np.zeros_like(rgb)
            cnt = np.zeros(filled.shape, dtype=np.float32)
            for dy, dx in ((-1, 0), (1, 0), (0, -1), (0, 1)):
                sh = np.roll(np.roll(filled, dy, 0), dx, 1)
                acc += np.roll(np.roll(rgb, dy, 0), dx, 1) * sh[..., None]
                cnt += sh
            grow = ~filled & (cnt > 0)
            rgb[grow] = acc[grow] / cnt[grow][:, None]
            filled |= grow
        arr[..., :3] = np.clip(rgb, 0, 255).astype(np.uint8)
        out_img = Image.fromarray(arr, "RGBA").resize((pw, ph), Image.NEAREST)
        write_png_if_changed(out / "sprites" / f"{key}.png", out_img)
        sprites_out[key] = {"file": f"sprites/{key}.png", "source": image, "width": w, "height": h,
                            "tex_width": pw, "tex_height": ph, "hash": sha1_bytes(arr.tobytes())}
        if key in saved_pictures:
            sprites_out[key]["saved"] = True

    # --- warps
    warps_out = []

    def world_quad(screen_num, rect):
        c = screen_by_num[screen_num]["corners"]
        x0, y0, x1, y1 = rect
        return [bilinear(c, x0, y0), bilinear(c, x1, y0), bilinear(c, x1, y1), bilinear(c, x0, y1)]

    for w in warps_in["sprite_warps"]:
        pl = by_id.get(w["id"])
        if pl is None:
            problems.append(f"warp {w['id']}: no placement record")
            continue
        rect = pl["hardness"]["rect"] if pl["hardness"] else None
        if rect is None:
            problems.append(f"warp {w['id']}: no hardness stamp; trigger from picture hardbox")
        dst = screen_by_num.get(w["dst_screen"])
        rec = {
            "id": w["id"], "source": "sprite", "placement": w["id"], "src_screen": w["src_screen"],
            "trigger_mode": "walk_in", "trigger_rect": rect,
            "trigger_quad": world_quad(w["src_screen"], rect) if rect else None,
            "dst_screen": w["dst_screen"], "dst_x": w["dst_x"], "dst_y": w["dst_y"], "dst_valid": bool(w["dst_valid"] and dst),
            "dst_world": bilinear(dst["corners"], w["dst_x"], w["dst_y"]) if dst else None,
            "kind": w["kind"], "anim_seq": w.get("anim_seq"), "vision": w.get("vision", 0),
            "return_warps": w.get("return_warps", []), "one_way": bool(w.get("one_way")),
            "src_region": w.get("src_region"), "dst_region": w.get("dst_region"), "script": w.get("script") or "",
            "note": "",
        }
        rec["hash"] = sha1_json(rec)
        warps_out.append(rec)

    for w in warps_in["script_warps"]:
        dst = screen_by_num.get(w["dst_screen"])
        base = {
            "source": "script", "script": w["script"], "line": w["line"], "dst_screen": w["dst_screen"],
            "dst_x": w["dst_x"], "dst_y": w["dst_y"], "dst_valid": bool(w["dst_valid"] and dst),
            "dst_world": bilinear(dst["corners"], w["dst_x"], w["dst_y"]) if dst else None,
            "kind": w["kind"], "anim_seq": None, "vision": 0, "return_warps": w.get("return_warps", []),
            "one_way": bool(w.get("one_way")), "dst_region": w.get("dst_region"),
        }
        if w["dst_y"] > 400 or w["dst_x"] > 600 or w["dst_x"] < 0 or w["dst_y"] < 0:
            problems.append(f"warp {w['id']}: destination ({w['dst_x']},{w['dst_y']}) lies outside screen {w['dst_screen']}'s 600x400 map; extrapolated")
        sources = []
        if w.get("src_how") == "placed":
            for sn in w["src_screens"]:
                for p in placements_out:
                    if p["screen"] == sn and p["script"] == w["script"]:
                        sources.append(p)
            if not sources:
                problems.append(f"warp {w['id']}: src_how=placed but no placement on {w['src_screens']} runs {w['script']}")
        for p in sources:
            if p["hardness"]:
                rect = p["hardness"]["rect"]
            elif p["card"]:
                # no hardbox: a trigger around the placement's feet (the sprite's lower third)
                pw, ph = p["card"]["pixel_w"], p["card"]["pixel_h"]
                rect = [p["map_x"] - pw // 4, p["map_y"] - ph // 8, p["map_x"] + pw // 4, p["map_y"] + ph // 8]
            else:
                rect = [p["map_x"] - 15, p["map_y"] - 10, p["map_x"] + 15, p["map_y"] + 10]
            rec = dict(base, id=f"{w['id']}@{p['id']}", warp=w["id"], placement=p["id"], src_screen=p["screen"],
                       trigger_mode="touch_approx", trigger_rect=rect, trigger_quad=world_quad(p["screen"], rect),
                       src_region=screen_by_num[p["screen"]]["region"],
                       note=f"script warp: {w['script']} line {w['line']}; story conditions and dialogue are not modelled, walking into the placement fires it")
            rec["hash"] = sha1_json(rec)
            warps_out.append(rec)
        if not sources:
            for sn in w["src_screens"]:
                if sn not in screen_by_num:
                    continue
                rec = dict(base, id=f"{w['id']}@SCR_{sn:03d}", warp=w["id"], placement=None, src_screen=sn,
                           trigger_mode="script_only", trigger_rect=None, trigger_quad=None,
                           src_region=screen_by_num[sn]["region"],
                           note=f"script warp fired {w.get('src_how')}; no placement to walk into, so the trigger is inactive (marker only)")
                rec["hash"] = sha1_json(rec)
                warps_out.append(rec)

    # --- start
    start_cfg = {"screen": 1, "x": 314, "y": 161, "dir": 4}  # main.c &player_map = 1; start-1.c sp_x 334 (-20), sp_y 161, sp_dir 4
    start = dict(start_cfg, world=bilinear(screen_by_num[1]["corners"], start_cfg["x"], start_cfg["y"]),
                 note="new game: main.c make_global_int(&player_map, 1); start-1.c click(): sp_x(1,334) sp_y(1,161) sp_dir(1,4); "
                      "screen 1 is Dink's house (vision 0 = intact; vision 1/2 = burning/burnt, set by s1-h1-s on &story)")

    # --- links for the continuity test: walkable grid crossings inside one sheet
    links = []
    sheet_of = {s["id"]: s["sheet"] for s in screens_out}
    for c in connectivity["crossings"]:
        if not c.get("walkable"):
            continue
        a, b = c["a"], c["b"]
        if a not in sheet_of or b not in sheet_of:
            continue
        links.append({"a": a, "b": b, "dir": c["dir"], "axis": c["axis"], "from": c["from"], "to": c["to"],
                      "same_sheet": sheet_of[a] == sheet_of[b], "reached": bool(c.get("reached"))})
    seams = [l for l in links if not l["same_sheet"]]

    # --- counts per region (the import tests compute their expectations from these)
    regions = sorted({s["region"] for s in screens_out})

    def counts_for(pred_screen):
        scr_ids = {s["screen"] for s in screens_out if pred_screen(s) and not s["excluded"]}
        pls = [p for p in placements_out if p["screen"] in scr_ids]
        ws = [w for w in warps_out if w["src_screen"] in scr_ids]
        return {
            "screens": len(scr_ids),
            "indoor_screens": sum(1 for s in screens_out if s["screen"] in scr_ids and s["indoor"]),
            "placements": len(pls),
            "placement_actors": sum(1 for p in pls if p["representation"] == "actor"),
            "placement_instances": sum(1 for p in pls if p["representation"] == "instance"),
            "vision_gated": sum(1 for p in pls if p["vision"]),
            "warps": len(ws),
            "sprite_warps": sum(1 for w in ws if w["source"] == "sprite"),
            "script_warps": sum(1 for w in ws if w["source"] == "script"),
            "encounter_screens": sum(1 for s in screens_out if s["screen"] in scr_ids and s["encounter"]["screenlock"]),
        }

    counts = {"all": counts_for(lambda s: True)}
    for r in regions:
        counts[r] = counts_for(lambda s, r=r: s["region"] == r)

    inputs = {}
    for p in [analyse / f for f in ("world_layout.json", "warps.json", "interiors.json", "encounters.json",
                                    "vision_variants.json", "regions.csv", "connectivity.json")] + \
             [classes / "sprite_classes.csv", classes / "tile_classes.csv", dinkc / "script_kinds.csv"]:
        inputs[str(p.relative_to(data))] = sha1_file(p)

    if terrain_cat is not None:
        # the colour of each screen's water, sea to pond (visual only; the importer reads `water_sea` for water fills)
        sea = mark_sea_water(ground_classes, {s["screen"]: s["kind"] for s in screens_out},
                             {s["screen"]: collision_out.get(s["id"], {}).get("fill_water") or [] for s in screens_out},
                             open_coast(screens_out))
        for s in screens_out:
            if s["screen"] in sea and (collision_out.get(s["id"], {}).get("fill_water")):
                s["water_sea"] = sea[s["screen"]]
                s["water_sea_patch"] = ground_classes[str(s["screen"])]["water_sea_patch"]
        # natural land-layer outlines across screen borders (after the sea colour, which reads the 1997 layers);
        # presentation only (outside the screen hash, like the mask)
        woodland_cover = {}
        structures = here / "Content/Dink/Data/Art/structure_sets.json"
        sets = json.loads(structures.read_text())["screens"] if structures.exists() else {}
        outcrops = {int(k): group["modules"] for k, row in sets.items()
                    for group in row["houses"] if group["kind"] == "outcrops"}
        natural = naturalise_ground_masks(out, terrain_cat, ground_raw, ground_masks, {s["screen"]: s["corners"] for s in screens_out},
                                          ground_classes, layer_cover, shore_water_cells, woodland_cover, outcrops)
        print(f"terrain masks: {natural['natural']} outdoor screens with natural layer outlines, {natural['indoor']} kept tile-shaped "
              f"(indoor); folded for want of a mask channel: {natural['bleed_folded']} neighbour layers, {natural['own_folded']} own layers")
        print(f"terrain masks: 1997 layer regions split by the smoothing {natural['split_before']} -> {natural['split']}, joined "
              f"{natural['merged_before']} -> {natural['merged']} (window); written masks before the final check split "
              f"{natural['final_fix'].get('split_before', 0)}, joined {natural['final_fix'].get('merged_before', 0)}; written split {natural['final_split']}, "
              f"joined {natural['final_merged']}: " + ", ".join(f"{n} {k}" for n, k in (natural['final_split_screens'] + natural['final_merged_screens'])[:40]))
    write_json(out / "screens.json", {"schema": EXPORTER_VERSION + "/screens", "screens": screens_out})
    if terrain_cat is not None:
        # Runtime grass scatter hook (UDinkEnvironmentSubsystem): meadow coverage per screen (w x h, sampled bilinearly).
        cover_dir = here / "Content/Dink/Data/Environment"
        cover_dir.mkdir(parents=True, exist_ok=True)
        write_shores(out, screens_out, ground_classes, cover_dir / "shore_dressing.json")
        cover_text = json.dumps({"schema": "dink-environment-layer-cover/1", "layer": terrain_cat.get("grass_layer", "MeadowTurf"),
                                 "w": TERRAIN_MASK_W // COVER_DIV, "h": TERRAIN_MASK_H // COVER_DIV, "screens": layer_cover,
                                 "woodland": woodland_cover}, sort_keys=True)
        cover_file = cover_dir / "layer_cover.json"
        if not cover_file.exists() or cover_file.read_text() != cover_text:
            cover_file.write_text(cover_text)
        # What each screen's ground is made of (Scripts/art_coverage.py screen_ground_state reads it with ground_review.json).
        classes_text = json.dumps({"schema": "dink-environment-ground-classes/3",
                                   "note": "Generated by Scripts/export_import_bundle.py; never hand-edit. Per screen: tile classes (tiles of 96), "
                                           "the terrain layer each class maps to, the layers the screen's mask carries (at most four), "
                                           "the layers folded into another one (merged: same family, dropped: another layer), "
                                           "where trees stand on its forest-canopy tiles (map x, y, 1 on the forest's edge), where rock may stand on its cliff, "
                                           "rock-mass and cave-wall tiles (`relief`: map x, y, clear radius px, tier 1 = hardness blocks the disc / 2 = only an "
                                           "enclosed pocket is walkable there, class 0 cliff_face 1 rock_mass 2 cave_wall), whether the importer draws a water "
                                           "surface, the water tiles the runtime covers when it does not (`water_tiles`: map-pixel rects), and how much "
                                           "of the sea's colour the screen's water takes (`water_sea`, 0 pond .. 1 sea, water_sea_weights; `water_sea_patch`: the weight at its corners, edge middles and centre, water_sea_patches).",
                                   "screens": ground_classes}, sort_keys=True, indent=0) + "\n"
        classes_file = cover_dir / "ground_classes.json"
        if not classes_file.exists() or classes_file.read_text() != classes_text:
            classes_file.write_text(classes_text)
    write_hero_pace(here, layout)
    write_json(out / "placements.json", {"schema": EXPORTER_VERSION + "/placements", "placements": placements_out})
    write_json(out / "warps.json", {"schema": EXPORTER_VERSION + "/warps", "warps": warps_out})
    write_json(out / "collision.json", {"schema": EXPORTER_VERSION + "/collision",
                                        "classes": {"solid": "codes 1,3", "low": "code 2", "sprite": "code 100",
                                                    "warp": "code 200", "fill_water": "code 0, water component",
                                                    "fill_solid": "code 0, canopy/void/chasm component"},
                                        "screens": collision_out})
    write_json(out / "samples.json", {"schema": EXPORTER_VERSION + "/samples", "screens": samples_out, "links": links})
    write_json(out / "sprites.json", {"schema": EXPORTER_VERSION + "/sprites", "sprites": sprites_out})
    bundle = {
        "schema": EXPORTER_VERSION,
        "source": {"data_repo_commit": git_head(data), "inputs": inputs},
        "transform": {
            "map_pixel": "map_x = placement x - 20, map_y = y; u = map_x/600, v = map_y/400",
            "world_metres": "bilinear blend of the screen's corners nw/ne/sw/se (tools/analyse world_layout.json); x east, y south",
            "unreal": "X = 100 * x_east_m, Y = 100 * y_south_m, Z = 100 * height_m (left-handed, Z up; no mirroring)",
        },
        "base_m_per_px": base_m_per_px,
        "ground_texture": [600, 400],
        "start": start,
        "regions": regions,
        "groups": sorted({s["group"] for s in screens_out}),
        "counts": counts,
        "rect_total": rect_total,
        "seams_in_links": len(seams),
        "fill_conflicts": fill_conflicts,
        "designed_joins": [{"id": j["id"], "decided": j["decided"], "screens": j["screens"],
                            "open": {sd["screen"]: sd["open"] for sd in j["sides"]}}
                           for j in connectivity.get("designed_joins", [])],
        "overlaps": [{"area_m2": a, "a": x, "b": y} for a, x, y in overlaps],
        "excluded_screens": excluded,
        "problems": problems,
        "files": {
            name: sha1_file(out / name) for name in
            ("screens.json", "placements.json", "warps.json", "collision.json", "samples.json", "sprites.json")
        },
    }
    write_json(out / "bundle.json", bundle, indent=1)
    secs = time.time() - t0
    c = counts["all"]
    print(f"EXPORT OK in {secs:.1f}s: {c['screens']} screens, {c['placements']} placements "
          f"({c['placement_actors']} actors, {c['placement_instances']} instances), {c['warps']} warp triggers "
          f"({c['sprite_warps']} sprite, {c['script_warps']} script), {len(sprites_out)} sprites, {rect_total} collision rects, "
          f"{len(problems)} data notes, {len(fill_conflicts)} fill conflicts -> {out}")
    sb = counts.get("stonebrook")
    if sb:
        print(f"  stonebrook: {sb}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
