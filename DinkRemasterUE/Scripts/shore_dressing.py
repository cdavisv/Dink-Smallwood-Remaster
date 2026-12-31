"""Place small, non-interactive shore details against the final, curved water masks.

Run by export_import_bundle after ground layers and shoreline alpha are final.
Each point is [map x, map y, mesh index]. The game fits it to the local slope.
"""
from __future__ import annotations

import json
import math
from pathlib import Path
import random

import numpy as np
from PIL import Image


# Preserve indices when a mesh is absent. Stone pivots are at the base and plant pivots at the root.
MESHES = ("Scatter/SM_BeachPebbles_B", "Scatter/SM_BeachPebbles_C", "Scatter/SM_BeachPebbles_D",
          "Vegetation/SM_Veg_Grass_Meadow_02", "Vegetation/SM_Veg_Grass_Meadow_03",
          "Vegetation/SM_Veg_Fern_02",
          # Wasteland litter (23 Dec 2026). The runtime treats every index from 5 up as an upright piece at 0.68 to 1.18
          # of its size, which suits stones, twigs and bones lying on the flat Darklands ground.
          "Scatter/SM_Pebbles_A", "Scatter/SM_Pebbles_B", "Scatter/SM_Pebbles_C",
          "Vegetation/SM_Veg_TwigCluster_01", "Vegetation/SM_Veg_GrassPatch_Dry_01", "Props/SM_Bones_Scatter_PR",
          # Snowfields (30 Dec 2026): wind drifts and field stones with a cap of snow
          "SnowDress/SM_SnowDrift_A", "SnowDress/SM_SnowDrift_B", "SnowDress/SM_SnowDrift_C",
          "SnowDress/SM_SnowStone_A", "SnowDress/SM_SnowStone_B", "SnowDress/SM_SnowStone_C")
WASTE = "ScorchedSoil"
WASTE_STONES, WASTE_TWIGS, WASTE_TUSSOCK, WASTE_BONES = (6, 7, 8), 9, 10, 11
WASTE_MAX = 110       # pieces per screen: with the shore's 100 the same order as before, inside the meadow's instance budget
SNOW, ICE = ("Snow", "SnowTrampled"), ("Ice", "LakeIce")
SNOW_DRIFTS, SNOW_STONES, SNOW_TUSSOCK, SNOW_TWIGS = (12, 13, 14), (15, 16, 17), 10, 9
SNOW_MAX = 90
BANK = {"MeadowTurf", "RockyGrass", "ForestFloor"}
SAND = {"DrySand", "WetSand", "ShingleBeach", "BeachPebbles"}


def shore_points(screen: dict, mask: np.ndarray) -> list[list[int]]:
    """Pick little groups on the dry side. Keep gaps along the bank and scale density in metres."""
    h, w, _ = mask.shape
    alpha = mask[:, :, 3]
    if alpha.min() >= 128 or alpha.max() < 148:
        return []
    layers = [layer["name"] for layer in screen["ground_layers"]]
    rgb = mask[:, :, :3].astype(int)
    weights = np.dstack((rgb, 255 - rgb.sum(axis=2)))[:, :, :len(layers)]
    dominant = np.argmax(weights, axis=2)
    green = np.isin(dominant, [i for i, layer in enumerate(layers) if layer in BANK])
    sand = np.isin(dominant, [i for i, layer in enumerate(layers) if layer in SAND])
    # Alpha 128 is water level, 255 is two metres or more inland.
    sites = np.argwhere((alpha >= 148) & (alpha <= 207) & (green | sand))
    rng = random.Random(0xBADC0DE + screen["screen"])
    order = list(range(len(sites)))
    rng.shuffle(order)
    corners = screen["corners"]
    mx = math.dist(corners["nw"], corners["ne"]) / 600
    my = math.dist(corners["nw"], corners["sw"]) / 400
    anchors = []
    points = []
    for index in order:
        row, col = sites[index]
        x, y = (col + .5) * 600 / w, (row + .5) * 400 / h
        if any(((x - a) * mx) ** 2 + ((y - b) * my) ** 2 < 3.3 ** 2 for a, b in anchors):
            continue
        anchors.append((x, y))
        if rng.random() < .27:
            continue
        # Pebbles at the strand line, taller vegetation on meadow banks. A group can cross
        # from sand to turf, but no member may stray onto a path, quay, snow or open water.
        for _ in range(rng.randint(5, 11)):
            px = round(x + rng.gauss(0, .68) / mx)
            py = round(y + rng.gauss(0, .50) / my)
            if not (2 <= px < 598 and 2 <= py < 398):
                continue
            j, i = py * h // 400, px * w // 600
            depth = alpha[j, i]
            if not 144 <= depth <= 231:
                continue
            if green[j, i] and depth >= 161:
                kind = rng.choice((3, 3, 4, 4, 4, 5))
            elif sand[j, i] or green[j, i]:
                kind = rng.choice((0, 1, 2, 2))
            else:
                continue
            if all(((px - a) * mx) ** 2 + ((py - b) * my) ** 2 > .32 ** 2 for a, b, _ in points):
                points.append([px, py, kind])
        if len(points) >= 100:
            break
    return points[:100]


def wasteland_points(screen: dict, mask: np.ndarray) -> list[list[int]]:
    """Litter on the scorched Darklands ground: loose groups of stones with wide bare gaps between them, here and there
    dead twigs or a dry tussock, rarely bones. Only where the mask is scorched soil through and through (not on the
    chasm lip, a path or a bank), so the wasteland stays bleak and open. Visual only: no collision, and the runtime
    keeps the pieces clear of props and worn ground like the grass."""
    h, w, _ = mask.shape
    layers = [layer["name"] for layer in screen["ground_layers"]]
    if WASTE not in layers:
        return []
    i = layers.index(WASTE)
    rgb = mask[:, :, :3].astype(int)
    soil = (rgb[:, :, i] if i < 3 else 255 - rgb.sum(axis=2)) >= 235
    soil &= mask[:, :, 3] >= 250
    sites = np.argwhere(soil)
    if len(sites) < 40:
        return []
    rng = random.Random(0xA5 + 7919 * screen["screen"])
    order = list(range(len(sites)))
    rng.shuffle(order)
    corners = screen["corners"]
    mx = math.dist(corners["nw"], corners["ne"]) / 600
    my = math.dist(corners["nw"], corners["sw"]) / 400
    anchors, points = [], []
    for index in order:
        row, col = sites[index]
        x, y = col * 600 / (w - 1), row * 400 / (h - 1)          # the mask is edge-aligned
        if any(((x - a) * mx) ** 2 + ((y - b) * my) ** 2 < 3.0 ** 2 for a, b in anchors):
            continue
        anchors.append((x, y))
        roll = rng.random()
        if roll < .38:                      # bare ground: most of a wasteland is nothing
            continue
        if roll < .80:
            kinds, count, spread = WASTE_STONES, rng.randint(3, 8), rng.choice((.35, .55, .9))
        elif roll < .90:
            kinds, count, spread = (WASTE_TWIGS,), rng.randint(1, 2), .5
        elif roll < .97:
            kinds, count, spread = (WASTE_TUSSOCK, WASTE_TUSSOCK, WASTE_TWIGS), rng.randint(2, 4), .45
        else:
            kinds, count, spread = (WASTE_BONES,), 1, .1
        for _ in range(count):
            px = round(x + rng.gauss(0, spread) / mx)
            py = round(y + rng.gauss(0, spread * .8) / my)
            if not (2 <= px < 598 and 2 <= py < 398) or not soil[round(py * (h - 1) / 400), round(px * (w - 1) / 600)]:
                continue
            if all(((px - a) * mx) ** 2 + ((py - b) * my) ** 2 > .2 ** 2 for a, b, _ in points):
                points.append([px, py, rng.choice(kinds)])
        if len(points) >= WASTE_MAX:
            break
    return points[:WASTE_MAX]


def snow_points(screen: dict, mask: np.ndarray) -> list[list[int]]:
    """Drifts, capped stones, dry tussocks and twigs on the snowfields; on the lake ice only a few small drifts the wind
    left. A drift needs snow (or ice) all around it, so none lies over a road, a rock lip or a bank."""
    h, w, _ = mask.shape
    layers = [layer["name"] for layer in screen["ground_layers"]]
    rgb = mask[:, :, :3].astype(int)
    weights = np.dstack((rgb, 255 - rgb.sum(axis=2)))
    clear = mask[:, :, 3] >= 250
    fields = [clear & (sum(weights[:, :, i] for i, name in enumerate(layers) if name in kind) >= 235)
              if any(name in kind for name in layers) else np.zeros((h, w), bool) for kind in (SNOW, ICE)]
    sites = np.argwhere(fields[0] | fields[1])
    if len(sites) < 40:
        return []
    rng = random.Random(0x5A0 + 7919 * screen["screen"])
    order = list(range(len(sites)))
    rng.shuffle(order)
    corners = screen["corners"]
    mx = math.dist(corners["nw"], corners["ne"]) / 600
    my = math.dist(corners["nw"], corners["sw"]) / 400

    def on(field, x, y, reach=0.0):
        for a, b in ((0, 0),) + (((-1, 0), (1, 0), (0, -1), (0, 1)) if reach else ()):
            px, py = x + a * reach / mx, y + b * reach / my
            if not (2 <= px < 598 and 2 <= py < 398) or not field[round(py * (h - 1) / 400), round(px * (w - 1) / 600)]:
                return False
        return True

    anchors, points = [], []
    for index in order:
        row, col = sites[index]
        x, y = col * 600 / (w - 1), row * 400 / (h - 1)          # the mask is edge-aligned
        if any(((x - a) * mx) ** 2 + ((y - b) * my) ** 2 < 3.6 ** 2 for a, b in anchors):
            continue
        anchors.append((x, y))
        roll = rng.random()
        group = []
        if fields[1][row, col]:
            if roll < .16 and on(fields[1], x, y, 1.2):
                group = [(0.0, SNOW_DRIFTS[2])]
        elif roll < .30:
            if on(fields[0], x, y, 1.9):
                group = [(0.0, rng.choice(SNOW_DRIFTS))]
        elif roll < .55:
            group = [(spread, kind) for spread, kind in zip((.1, .8, 1.1), rng.sample(SNOW_STONES, 3))][:rng.choice((1, 1, 2, 3))]
        elif roll < .74:                    # winter grass still standing out of the snow
            group = [(.55, SNOW_TUSSOCK)] * rng.randint(2, 5)
            if rng.random() < .3:
                group.append((.7, SNOW_STONES[1]))
        elif roll < .79:
            group = [(.4, SNOW_TWIGS)]
        for spread, kind in group:
            px, py = round(x + rng.gauss(0, spread) / mx), round(y + rng.gauss(0, spread * .8) / my)
            field = fields[1] if fields[1][row, col] else fields[0]
            gap = 2.6 if kind in SNOW_DRIFTS else .22
            if on(field, px, py) and all(((px - a) * mx) ** 2 + ((py - b) * my) ** 2 > max(gap, 2.2 if k in SNOW_DRIFTS else 0) ** 2 for a, b, k in points):
                points.append([px, py, kind])
        if len(points) >= SNOW_MAX:
            break
    return points[:SNOW_MAX]


def write_shores(bundle: Path, screens: list[dict], ground: dict, destination: Path) -> None:
    rows = {}
    for s in screens:
        n = str(s["screen"])
        info = ground.get(n, {})
        if s.get("indoor") or not s.get("ground_mask") or not s.get("ground_layers"):
            continue
        watered = info.get("water_surface") or info.get("water_tiles")
        wasted = WASTE in [layer["name"] for layer in s["ground_layers"]]
        snowed = any(layer["name"] in SNOW + ICE for layer in s["ground_layers"])
        if not (watered or wasted or snowed):
            continue
        with Image.open(bundle / s["ground_mask"]) as image:
            mask = np.asarray(image.convert("RGBA"))
        points = (shore_points(s, mask) if watered else []) + (wasteland_points(s, mask) if wasted else []) \
            + (snow_points(s, mask) if snowed else [])
        if points:
            rows[n] = points
    paths = ["/Game/Dink/Photoreal/" + m + "." + m.split("/")[-1] for m in MESHES]
    data = {"schema": "dink-shores/1", "meshes": paths, "screens": rows}
    text = json.dumps(data, separators=(",", ":")).replace(']],"', ']],\n"') + "\n"
    if not destination.exists() or destination.read_text() != text:
        destination.write_text(text)


if __name__ == "__main__":
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("bundle", type=Path)
    parser.add_argument("--environment", type=Path, default=Path(__file__).resolve().parents[1] / "Content/Dink/Data/Environment")
    args = parser.parse_args()
    write_shores(args.bundle, json.loads((args.bundle / "screens.json").read_text())["screens"],
                 json.loads((args.environment / "ground_classes.json").read_text())["screens"],
                 args.environment / "shore_dressing.json")
