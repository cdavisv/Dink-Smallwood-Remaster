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
          "Vegetation/SM_Veg_Fern_02")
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


def write_shores(bundle: Path, screens: list[dict], ground: dict, destination: Path) -> None:
    rows = {}
    for s in screens:
        n = str(s["screen"])
        info = ground.get(n, {})
        if s.get("indoor") or not s.get("ground_mask") or not s.get("ground_layers"):
            continue
        if not (info.get("water_surface") or info.get("water_tiles")):
            continue
        with Image.open(bundle / s["ground_mask"]) as image:
            points = shore_points(s, np.asarray(image.convert("RGBA")))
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
