"""Verify the exported yard planting independently with Blender ray casts."""

from pathlib import Path
import json
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_vista_pines import ART, DATA, PROJECT, TILES, bvh, place, triangles


def check_lane(rows, origin, terrain):
    """Ray-test the actual pitched kit, including between its top vertices."""
    kit = ART / "StonebrookExterior/Export/Game/Dink/Kits/StonebrookExterior/SM_Path_Earth_8m_01.fbx"
    # The second geometry in the export is the old collision box.
    faces = next(triangles(kit)).reshape(-1, 3, 3)
    top = faces[faces[:, :, 2].min(axis=1) > -0.001]
    if len(top) != 32:
        raise ValueError("Review the road surface after the kit edit")
    samples = np.array([(i, j, 10 - i - j) for i in range(11) for j in range(11 - i)]) / 10
    surface = (samples @ top).reshape(-1, 3)
    paths = [r for r in rows if r["mesh"].endswith(".SM_Path_Earth_8m_01")]
    if len(paths) != 10:
        raise ValueError("Expected ten path overlays")
    peak = 0
    for row in paths:
        pitch, yaw, roll = row["rotation_deg"]
        if roll or row["collision"] or row["camera_occluder"]:
            raise ValueError("Check render-only path " + row["name"])
        c, s = np.cos(np.radians(pitch)), np.sin(np.radians(pitch))
        tilted = (surface * row["scale"]) @ [[c, 0, s], [0, 1, 0], [-s, 0, c]]
        flat = dict(row, scale=[1, 1, 1], rotation_deg=[0, yaw, 0])
        clearances = []
        for x, y, z in place(tilted, flat, origin):
            hit = terrain.ray_cast((x, y, 1000.0), (0, 0, -1))[0]
            if hit is None:
                raise ValueError("Missing road bed under " + row["name"])
            clearances.append(z - hit.z)
        # Only the far ends of the road meet rising banks. The earthen
        # overlay is 2.5 cm deep and its base must stay below the turf.
        bank = row["name"].endswith(("Street_0", "Street_5"))
        if max(clearances) >= 1.30 or max(clearances) <= 0 or (not bank and min(clearances) <= 0):
            raise ValueError(
                f"{row['name']} road height range {min(clearances):.2f} to {max(clearances):.2f} cm"
            )
        peak = max(peak, max(clearances))
    print(f"LANE OK: {len(paths) * len(surface)} samples, maximum surface height above ground {peak:.2f} cm")


def check(path):
    rows = json.loads(path.read_text())["elements"]
    rooms = json.loads((PROJECT / "ImportData/screens.json").read_text())["screens"]
    corners = np.array([list(r["corners"].values()) for r in rooms])[:, :, :2] * 100
    # Local cm keep the BVH accurate to well under a millimetre.
    (room,) = [r for r in rooms if r["screen"] == 1]
    x, y = room["corners"]["nw"][:2]
    origin = np.array([round(x * 100) + 1495, round(y * 100) + 1215, 0])
    low = corners.min(1) - origin[:2]
    high = corners.max(1) - origin[:2]
    tiles, plants = [], []
    for row in rows:
        if "/SM_VistaGround_" in row["mesh"]:
            (tile,) = triangles(TILES / (row["mesh"].split(".")[-1] + ".fbx"))
            tiles.append(place(tile, row, origin))
        elif "/Photoreal/Vegetation/SM_Veg_" in row["mesh"]:
            plants.append(row)
    if len(tiles) != 54 or len(plants) != 192:
        raise ValueError("Expected 54 vista tiles and 192 planted patches")
    terrain = bvh(np.vstack(tiles))
    check_lane(rows, origin, terrain)
    # Keep a clear centre through the gate, a crossing along the
    # dirt road, and the neighbouring cottage entrance.
    lanes = [
        (-21, 91, 785, 2600),
        (-2600, 2750, 2658, 2798),
        (1950, 2200, -710, 1370),
        (-1977, -1749, 2785, 3120),
    ]
    models = {}
    cover = float("inf")
    tallest = 0
    errors = set()
    for row in plants:
        label = row["name"]
        name = row["mesh"].split(".")[-1]
        for lod in range(3):
            if (name, lod) not in models:
                source = ART / f"PhotorealPass/Vegetation/Export/{name}_LOD{lod}.fbx"
                (vertices,) = triangles(source)
                models[name, lod] = np.unique(vertices, axis=0)
            mesh = models[name, lod]
            xyz = place(mesh, row, origin)
            lo, hi = xyz.min(0), xyz.max(0)
            if np.any(((hi[:2] >= low) & (lo[:2] <= high)).all(axis=1)):
                errors.add(label + " enters a playable screen")
            for left, right, start, end in lanes:
                if lo[0] < right and hi[0] > left and lo[1] < end and hi[1] > start:
                    errors.add(label + " blocks the walk at " + str((left, start)))
            roots = xyz[mesh[:, 2] < 2.0]
            if len(roots) == 0:
                raise ValueError("Missing roots on " + name)
            heights = []
            for px, py, pz in roots:
                hit = terrain.ray_cast((px, py, 1000.0), (0, 0, -1))[0]
                if hit is None or hit.z - pz < 0.39:
                    errors.add(label + " has unsupported grass")
                else:
                    cover = min(cover, hit.z - pz)
                    heights.append(hit.z)
            if heights:
                tallest = max(tallest, hi[2] - min(heights))
                if hi[2] - min(heights) < 3:
                    errors.add(label + " buried at LOD" + str(lod))
    if errors:
        raise ValueError("\n".join(sorted(errors)))
    print(
        f"VERGE OK: {len(plants)} patches at 3 LODs, {len(rooms)} screens, "
        f"minimum root cover {cover:.2f} cm, tallest plant {tallest:.1f} cm"
    )


if __name__ == "__main__":
    check(
        Path(sys.argv[sys.argv.index("--") + 1])
        if "--" in sys.argv
        else DATA / "Art/stonebrook_vista_v4.json"
    )
