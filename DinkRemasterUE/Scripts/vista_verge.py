"""Place the window and doorway meadow on the actual exported vista tiles.

Coordinates are centimetres from the starting room's map pixel (299, 243).
The original source composition supplies the names and render-only policy.
"""

import math
import random
from collections import defaultdict

import barrel_fbxparse as fbx

OLD = "/Game/Dink/Kits/StonebrookExterior/SM_Grass_Meadow_01.SM_Grass_Meadow_01"
PLANTS = "/Game/Dink/Photoreal/Vegetation/"


def triangles(path):
    _, nodes = fbx.parse(path)
    objects = next(node for node in nodes if node.name == "Objects")
    (geom,) = [
        g for g in objects.find("Geometry") if g.first("Vertices") and not g.props[1].startswith("UCX_")
    ]
    raw = geom.first("Vertices").props[0]
    points = [(100 * x, -100 * y, 100 * z) for x, y, z in zip(*[iter(raw)] * 3, strict=True)]
    indices = geom.first("PolygonVertexIndex").props[0]
    for a, b, c in zip(*[iter(indices)] * 3, strict=True):
        if a < 0 or b < 0 or c >= 0:
            raise ValueError(f"Expected triangles in {path.name}")
        yield points[a], points[b], points[-1 - c]


def placed(vertices, row):
    pitch, yaw, roll = row["rotation_deg"]
    if pitch or roll:
        raise ValueError("Expected upright placement " + row["name"])
    c, s = math.cos(math.radians(yaw)), math.sin(math.radians(yaw))
    dx, dy, dz = row["world_cm"]
    sx, sy, sz = row["scale"]
    for x, y, z in vertices:
        yield dx + c * x * sx - s * y * sy, dy + s * x * sx + c * y * sy, dz + z * sz


class Surface:
    """Index the ground triangles in metre cells and intersect vertically."""

    def __init__(self):
        self.grid = defaultdict(list)

    def add(self, a, b, c):
        x, y, z = a
        ux, uy, uz = b[0] - x, b[1] - y, b[2] - z
        vx, vy, vz = c[0] - x, c[1] - y, c[2] - z
        det = ux * vy - uy * vx
        if abs(det) < 1e-7:
            return

        def cells(values):
            return range(math.floor(min(values) / 100), math.floor(max(values) / 100) + 1)

        for i in cells((x, b[0], c[0])):
            for j in cells((y, b[1], c[1])):
                self.grid[i, j].append((x, y, z, ux, uy, uz, vx, vy, vz, det))

    def height(self, x, y):
        top = -math.inf
        for ax, ay, az, ux, uy, uz, vx, vy, vz, det in self.grid[math.floor(x / 100), math.floor(y / 100)]:
            dx, dy = x - ax, y - ay
            u, v = (dx * vy - dy * vx) / det, (dy * ux - dx * uy) / det
            if min(u, v, 1 - u - v) >= -1e-7:
                top = max(top, az + u * uz + v * vz)
        if not math.isfinite(top):
            raise ValueError(f"Grass outside the terrain at {x:.1f}, {y:.1f}")
        return top


def planting():
    rng = random.Random(43901)
    plots = []

    def strip(x, y, end_x, end_y, n, width, size, lift, *, edge=False):
        # Lay out small groups along each bank, with gaps at crossings.
        direction = math.atan2(end_y - y, end_x - x)
        for i in range(n):
            t = (i + rng.uniform(0.1, 0.9)) / n
            d = rng.uniform(-width, width)
            xx = x + (end_x - x) * t - d * math.sin(direction)
            yy = y + (end_y - y) * t + d * math.cos(direction)
            h = lift * rng.uniform(0.62, 1.23)
            yaw = math.degrees(direction) + rng.uniform(-37, 37) + rng.choice([0, 180])
            plots.append(
                (
                    zone,
                    edge,
                    round(xx),
                    round(yy),
                    round(yaw, 1),
                    round(size * rng.uniform(0.85, 1.24), 2),
                    round(size * rng.uniform(0.54, 0.85), 2),
                    round(h, 2),
                )
            )

    # Lane verges and fence, clear of the gate.
    zone = "lane"
    for sign in [-1, 1]:
        x = 35 + sign * 172
        strip(x, 940, x + 5, 1480, 7, 19, 1.37, 0.37, edge=True)
        strip(x + 7, 1735, x + 29, 2460, 8, 26, 1.46, 0.42, edge=True)
        strip(x + sign * 86, 1050, x + sign * 94, 1360, 4, 26, 1.72, 0.31)
        strip(x + sign * 89, 1860, x + sign * 108, 2150, 4, 25, 1.67, 0.28)
    zone = "fence"
    strip(-2020, 1570, -292, 1585, 18, 48, 1.81, 0.52)
    strip(-1515, 1665, -585, 1630, 10, 31, 1.58, 0.36)
    strip(384, 1630, 1850, 1610, 15, 48, 1.85, 0.51)
    strip(740, 1520, 1332, 1565, 6, 31, 1.57, 0.33)
    # Yard between the split rails, doorstep and oak.
    zone = "yard"
    strip(-1340, 971, -920, 1080, 5, 65, 1.67, 0.27)
    strip(-892, 1320, -342, 1350, 6, 41, 1.66, 0.28)
    strip(-506, 2106, -224, 2380, 6, 48, 1.72, 0.46)
    strip(-620, 2512, -380, 2238, 5, 40, 1.5, 0.29)
    strip(826, 1303, 1220, 1265, 5, 43, 1.64, 0.32)
    strip(855, 1090, 1436, 950, 6, 44, 1.62, 0.33)
    # The east windows look down a narrow strip between two houses.
    zone = "window"
    strip(1645, -970, 1645, 674, 18, 41, 1.67, 0.42)
    strip(1785, -742, 1781, -110, 8, 33, 1.48, 0.34)
    strip(1876, -227, 1867, 261, 6, 22, 1.42, 0.27)
    strip(1793, 537, 1788, 1115, 7, 27, 1.61, 0.41)
    # Low grass along the street and by the stone foundations.
    zone = "street"
    strip(-2200, 2505, -562, 2516, 13, 23, 1.68, 0.31)
    strip(-1546, 2987, -538, 2994, 10, 35, 1.69, 0.39)
    strip(-2248, 2978, -2077, 2960, 2, 14, 1.18, 0.53)
    return plots


def variants(pts):
    # Indices in the seeded planting plan, chosen for small, separated clumps.
    flowers = {2, 12, 20, 24, 35, 43, 50, 52, 53, 64, 74, 85, 99, 102, 117, 140, 145, 147, 152, 176, 186, 189}
    rng = random.Random(4471)
    for n, (zone, edge, x, y, angle, sx, sy, sz) in enumerate(pts):
        kind = rng.random()
        if n in flowers:
            key = "Flowers_01"
            sx, sy, sz = sx * 0.8, sy * 0.94, sz * 3.15
        elif kind < 0.30 or (zone == "fence" and kind < 0.58):
            key = "GrassPatch_Tall_01"
            sx, sy, sz = sx * 0.79, sy * 0.93, sz * 1.31
        elif kind < 0.65:
            key = "Grass_Meadow_01"
            sx, sy, sz = sx * 1.05, sy * 1.21, sz * 1.74
        else:
            key = "GrassPatch_Short_01"
            sx, sy, sz = sx * 0.84, sy * 1.05, sz * 2.55
        if edge:
            # Keep the narrow path border close to the soil while leaving the gate open.
            x += 21 if x < 0 else -21
            x = min(-104, x) if x < 0 else max(174, x)
            sy *= 0.8
        if zone == "window":
            # clearance at window and eastern door
            x = min(1825, max(1658, x))
        # Pull the wide patch on the north bank back from the crossing.
        if n == 173:
            y -= 61
        yield "SM_Veg_" + key, x, y, angle, round(sx, 2), round(sy, 2), round(sz, 2)


def fit_verge(project, rows, room):
    grass = [row for row in rows if row["mesh"] == OLD]
    if len(grass) != 192:
        raise ValueError("Expected the 192 original meadow placements")
    x0, y0 = (round(100 * m) for m in room["corners"]["nw"][:2])
    art = project / "SourceAssets/Art"
    tiles = art / "Stonebrook/InteriorVistaV3/Export/Game/Dink/Kits/Stonebrook/InteriorVista"
    exports = art / "PhotorealPass/Vegetation/Export"
    surface = Surface()
    for row in rows:
        if "/SM_VistaGround_" in row["mesh"]:
            for tri in triangles(tiles / (row["mesh"].split(".")[-1] + ".fbx")):
                surface.add(*placed(tri, row))

    roots = {}
    for row, (name, x, y, yaw, sx, sy, sz) in zip(grass, variants(planting()), strict=True):
        if name not in roots:
            roots[name] = set()
            for lod in range(3):
                faces = triangles(exports / f"{name}_LOD{lod}.fbx")
                feet = {point for tri in faces for point in tri if point[2] < 2.0}
                if not feet:
                    raise ValueError(f"Missing low vertices for {name} LOD{lod}")
                roots[name].update(feet)
        row["world_cm"] = [x0 + 1495 + x, y0 + 1215 + y, 0]
        row["mesh"] = PLANTS + name + "." + name
        row["rotation_deg"] = [0, yaw, 0]
        row["scale"] = [sx, sy, sz]
        # All three LODs share one pivot. Bury the highest downhill root by
        # at least four millimetres, rounding down to the next millimetre.
        ground = min(surface.height(x, y) - z for x, y, z in placed(roots[name], row))
        row["world_cm"][2] = math.floor(10 * (ground - 0.4)) / 10


def fit_lane(rows):
    """Fit the road to the exported ground without changing the kit or collisions."""
    paths = [row for row in rows if row["mesh"].endswith(".SM_Path_Earth_8m_01")]
    strips = {row["name"].split("_Vista_")[-1]: row for row in paths}
    if len(paths) != 10 or set(strips) != {
        "DirtPath0",
        "DirtPath1",
        "Neighbor_Access",
        *(f"Street_{n}" for n in range(7)),
    }:
        raise ValueError("Expected two paths, seven street lengths and the cottage approach")

    # Close the 1.6 cm break at the gate. Meet the worn edge of the lane,
    # across the grassy lip of the junction.
    first, second = strips["DirtPath0"], strips["DirtPath1"]
    first["scale"][0] = 1.15
    second["scale"][0] = 1.22
    second["world_cm"][0] = first["world_cm"][0]

    # Six lengths can reach the point where the road disappears into the
    # eastern bank. The seventh used to float on top of that bank.
    start = strips["Street_0"]["world_cm"][0]
    for n in range(6):
        row = strips[f"Street_{n}"]
        row["world_cm"][0] = start + 972 * n
        row["scale"][0] = 972 / 800

    # Use the spare length on the flat between the street and the foot
    # of the slope. A single tilted strip would hover at the bend.
    access = strips["Neighbor_Access"]
    turn = strips["Street_6"]
    turn["world_cm"] = [*access["world_cm"][:2], -2.69]
    turn["rotation_deg"] = [0, 90, 0]
    turn["scale"] = [0.074, access["scale"][1], 1]
    access["world_cm"][1] += 57
    access["world_cm"][2] = -2.71
    access["rotation_deg"][0] = 1.72
    access["scale"][0] = 0.307
