"""Read back Stonebrook yard surfaces, plants and the return through the front door."""

import argparse
from itertools import product
import json
import math
import re
from pathlib import Path
import sys

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / "Scripts"))
from vista_verge import placed, triangles

PLANTS = {
    "GrassPatch_Short_01": "MI_Veg_MeadowGrass",
    "GrassPatch_Tall_01": "MI_Veg_MeadowGrass",
    "Grass_Meadow_01": "MI_Veg_GroundCover",
    "Flowers_01": "MI_Veg_GroundCover",
}
SURFACES = {
    "SM_VistaGround_8m_XP0_YN8": "MI_Env_Terrain_MeadowTurf",
    "SM_VistaGround_8m_XN8_YN16": "MI_Env_Terrain_MeadowTurf",
    "SM_Path_Earth_8m_01": "MI_Env_Terrain_EarthLane",
}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def audit(folder, label, screen):
    path = folder / (label + ".jsonl")
    scene = json.loads(path.read_text(encoding="utf-8-sig").splitlines()[-1])
    require(scene["screen"] == screen, f"Unexpected screen for {label}")
    if label.endswith("-SM_Path_Earth_8m_01"):
        # This mesh is shared. The vista must not take over the pig pen or outdoor tracks.
        other = [
            slot["m"].split(".")[-1]
            for p in scene["prims"]
            if p["a"] != "DinkArtContextActor" and p["mesh"].endswith(".SM_Path_Earth_8m_01")
            for slot in p["mats"]
        ]
        require(other.count("M_Env_Terrain_EarthPen") == 31, f"{label}: pen soil changed")
        worn = sum(
            bool(re.fullmatch(r"(?:MI_Env_Terrain_EarthWorn|MID_MI_Env_Terrain_EarthWorn_\d+)", m))
            for m in other
        )
        require(worn == 2 and len(other) == 33, f"{label}: outdoor path material changed")
    return [p for p in scene["prims"] if p["a"] == "DinkArtContextActor"]


def bounds(points):
    axes = list(zip(*points))
    return tuple(min(axis) for axis in axes) + tuple(max(axis) for axis in axes)


def lane_bounds(row):
    # Unreal rotates the 8 x 2 metre road and its 2.5 cm skirt around the corner.
    pitch, yaw, roll = row["rotation_deg"]
    require(not roll, "Unexpected camber in road kit")
    c, s = math.cos(math.radians(pitch)), math.sin(math.radians(pitch))
    sx, sy, sz = row["scale"]
    corners = (
        (x * c - z * s, y, x * s + z * c)
        for x, y, z in product((0, 800 * sx), (0, -200 * sy), (0, -2.5 * sz))
    )
    return bounds(placed(corners, dict(row, rotation_deg=[0, yaw, 0], scale=[1, 1, 1])))


def check_scene(folder, tag, rows):
    result = []
    for label, material in {**PLANTS, **SURFACES}.items():
        name = "SM_Veg_" + label if label in PLANTS else label
        expected = [r for r in rows if r["mesh"].endswith("." + name)]
        seen = [p for p in audit(folder, tag + "-" + label, 1) if p["mesh"].endswith("." + name)]
        require(len(seen) == len(expected) > 0, f"{tag}: count differs for {name}")
        boxes = []
        if label in PLANTS:
            file = ROOT / "SourceAssets/Art/PhotorealPass/Vegetation/Export" / (name + "_LOD0.fbx")
            faces = list(triangles(file))
            local = bounds(p for tri in faces for p in tri)
            corners = list(product(*zip(local[:3], local[3:])))
            boxes = [bounds(placed(corners, row)) for row in expected]
        elif name == "SM_Path_Earth_8m_01":
            boxes = [lane_bounds(row) for row in expected]
        for item in seen:
            # Meadow tint wraps each terrain instance in a per-scene dynamic material.
            # Verify the master as well as the instance, ignoring only its serial.
            mats = set()
            for slot in item["mats"]:
                instance = slot["m"].split(".")[-1]
                if label in SURFACES:
                    require(
                        slot["b"] == "/Game/Dink/Materials/Environment/M_Env_Terrain.M_Env_Terrain",
                        f"{tag}: wrong terrain shader on {name}",
                    )
                    if re.fullmatch(rf"MID_{material}_[0-9]+", instance):
                        instance = material
                mats.add(instance)
            require(
                not item.get("default") and not item["o"] and mats == {material},
                f"{tag}: {name} uses {mats}, expected {material}",
            )
            box = tuple(item["min"] + item["max"])
            if label in PLANTS:
                require(item["t"] == len(faces), f"Unexpected LOD0 on {name}")

            if boxes:

                def error(candidate):
                    return max(abs(a - b) for a, b in zip(candidate, box))

                closest = min(boxes, key=error)
                require(error(closest) < 1, f"{tag}: misplaced {name} near {box[:3]}")
                boxes.remove(closest)
            result.append((name, box))
    return sorted(result)


def verify(folder, manifest):
    rows = json.loads(manifest.read_text())["elements"]
    home = check_scene(folder, "home", rows)
    require(len(home) == 204, "Expected 192 plant patches, two sampled tiles and ten paths")
    require(not audit(folder, "outside", 439), "Interior scenery leaked into the playable yard")
    require(home == check_scene(folder, "return", rows), "Verge changed after returning home")
    route = Path(__file__).with_name("stonebrook_verge.txt").read_text().splitlines()
    views = [Path(line).name for line in route if line.startswith("shot ")]
    for name in views:
        with Image.open(folder / name) as frame:
            require(frame.format == "PNG" and min(frame.size) >= 540, "Invalid screenshot " + name)
            low, high = frame.convert("L").getextrema()
            require(high - low > 32, "Blank frame " + name)
    print(f"{len(views)} views, 192 foliage meshes, ten earth paths and two turf samples verified on return")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("folder", type=Path, nargs="?", default=ROOT / "Saved/StonebrookVerge")
    parser.add_argument(
        "--manifest", type=Path, default=ROOT / "Content/Dink/Data/Art/stonebrook_vista_v4.json"
    )
    args = parser.parse_args()
    verify(args.folder, args.manifest)
