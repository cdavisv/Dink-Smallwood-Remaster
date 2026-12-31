#!/usr/bin/env python3
"""Move hand-authored screen dressing to a new layout scale (doc/remaster/WORLD_SCALE.md).

  python3 -I Scripts/world_scale_convert_art.py --old <bundle at the old scale> --new <bundle at the new scale> [--write]

The dink-art/1 manifests in Content/Dink/Data/Art that hold ABSOLUTE positions (`world_cm` of elements, lights,
warp_overrides, postprocess; stonebrook.json, stonebrook_exterior.json, pigpen.json, stonebrook_fields_438/471.json and
the render-only context of screen 1: vista, perimeter skirt, underfloor) were laid out on their screen at the old
metres per pixel. Every position goes through the 1997 pixel it stood on: old corners -> map pixel (inverse bilinear,
Newton) -> new corners. So everything keeps its place relative to the 1997 hardness, the warps and the other dressing.

Size rule (WORLD_SCALE.md, "per-family size rule"):
  - SPACE pieces: the floor, roofs, ground and field tiles, banks, paths, the vista ground, the skirt and underfloor:
    their local X and Y scale times the layout's stretch along that axis at that point (|A d|, A = the new layout's
    Jacobian times the inverse of the old one's, d the piece's local axis in the world). RUNS (walls, windows, the
    doorway, split-rail fences: modules along their local X): X only (length follows, thickness and height stay).
    (Until 25 Nov 2026 both used one ratio, sqrt(det A). At the approved per-kind ratios the layout is not a similarity:
    on SCR_471 A = [[1.16, -0.11], [0, 1.35]], so field tiles grown 1.25 both ways left 60 cm cracks between their rows.) They are the room, the ground or a run that must close against the 1997 hardness; on authored-collision
    screens they ARE Dink's collision, so they still meet and close every passage exactly as before. The authored cottage
    of 439 (its own collision, with a camera portal that needs a uniform scale) grows as a whole.
  - OBJECTS: furniture, barrels, candles, baskets, chimneys, boulders, trees, grass clumps, feed: real size, moved only.
Postprocess volumes grow in X/Y with the ratio (they cover the room); light radii and warp trigger extents are kept.
Without --write it prints what would change. Replacement offsets stay relative to their origins, except for the
pie on the physical tabletop and the beds aligned with the side windows.
"""
import argparse, json, math, sys
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[1]
SPACE = ("SM_Floor_", "SM_IndoorRoof_", "SM_Ground_", "SM_Fields_", "SM_Path_", "SM_VistaGround_",
         "SM_Stonebrook_PerimeterSkirt", "SM_Underfloor_")
# runs: modules along their local X (walls, windows, the doorway, split-rail fences): the length follows, thickness and
# height stay real
RUNS = ("SM_Wall_", "SM_Window_", "SM_Doorway_", "SM_Fence_SplitRail")
UNIFORM = ("SM_Cottage_Stonebrook",)
# The hearth stays full size. Its chimney pivot is at the old room centre,
# hundreds of cm from the brickwork, and the candle stands on the mantel.
# Move all fitted parts with S001_P19, preserving their physical fit.
HEARTH_PIXEL = (288, 120)
HEARTH_PARTS = {"Firebox_01", "Chimney_Stonebrook_V8", "Chimney_Flashing_01", "Candle2"}
TABLE_PIXEL = (299, 243)
PIE_PIXEL = (302, 207)
BED_PIXELS = {"S001_P23": (215, 298), "S001_P24": (428, 297)}
TABLE_PARTS = {"Chair1", "Chair2", "Candle1"}


def bilinear(c, u, v):
    nw, ne, sw, se = c["nw"], c["ne"], c["sw"], c["se"]
    return [(1 - u) * (1 - v) * nw[i] + u * (1 - v) * ne[i] + (1 - u) * v * sw[i] + u * v * se[i] for i in (0, 1)]


def jac(c, u, v):
    nw, ne, sw, se = c["nw"], c["ne"], c["sw"], c["se"]
    du = [(1 - v) * (ne[i] - nw[i]) + v * (se[i] - sw[i]) for i in (0, 1)]
    dv = [(1 - u) * (sw[i] - nw[i]) + u * (se[i] - ne[i]) for i in (0, 1)]
    return du, dv


def inverse(c, x, y):
    u, v = 0.5, 0.5
    for _ in range(40):
        p = bilinear(c, u, v)
        du, dv = jac(c, u, v)
        det = du[0] * dv[1] - du[1] * dv[0]
        ex, ey = x - p[0], y - p[1]
        su = (ex * dv[1] - ey * dv[0]) / det
        sv = (du[0] * ey - du[1] * ex) / det
        u, v = u + su, v + sv
        if abs(su) < 1e-12 and abs(sv) < 1e-12:
            break
    return u, v


def linear_ratio(co, cn, u, v):
    def area(c):
        du, dv = jac(c, u, v)
        return abs(du[0] * dv[1] - du[1] * dv[0])
    return math.sqrt(area(cn) / area(co))


def layout_map(co, cn, u, v):
    """A: old world -> new world near (u, v) (2x2, row-major), the new Jacobian times the inverse of the old one."""
    duo, dvo = jac(co, u, v)
    dun, dvn = jac(cn, u, v)
    det = duo[0] * dvo[1] - dvo[0] * duo[1]
    inv = [[dvo[1] / det, -dvo[0] / det], [-duo[1] / det, duo[0] / det]]
    jn = [[dun[0], dvn[0]], [dun[1], dvn[1]]]
    return [[jn[i][0] * inv[0][j] + jn[i][1] * inv[1][j] for j in (0, 1)] for i in (0, 1)]


def axis_stretch(a, yaw_deg):
    """How much the layout lengthens a piece's local X and Y axes (yaw in degrees, X east, Y south)."""
    c, s = math.cos(math.radians(yaw_deg)), math.sin(math.radians(yaw_deg))
    out = []
    for dx, dy in ((c, s), (-s, c)):
        out.append(math.hypot(a[0][0] * dx + a[0][1] * dy, a[1][0] * dx + a[1][1] * dy))
    return out


def convert_point(co, cn, world_cm):
    u, v = inverse(co, world_cm[0] / 100.0, world_cm[1] / 100.0)
    x, y = bilinear(cn, u, v)
    return [x * 100.0, y * 100.0] + list(world_cm[2:]), linear_ratio(co, cn, u, v), (u * 600.0, v * 400.0)


def is_space(mesh):
    name = mesh.rsplit("/", 1)[-1]
    return name.startswith(SPACE)


def rescale(e, r, a=None):
    """The size rule; True when the element is a space piece (its scale changed). a: layout_map at the piece (None: r both ways)."""
    name = e.get("mesh", "").rsplit("/", 1)[-1]
    sc = list(e.get("scale", [1, 1, 1]))
    rot = e.get("rotation_deg", [0, 0, 0])
    sx, sy = axis_stretch(a, rot[1] if len(rot) > 1 else 0.0) if a is not None else (r, r)
    if abs(sx - r) < 1e-9 and abs(sy - r) < 1e-9:
        sx = sy = r  # a similarity there (the interiors): the one ratio, bit for bit
    if name.startswith(UNIFORM):
        # one authored building that is its own collision and carries a camera portal (camera_exteriors.json,
        # DinkCameraPortal::Limit needs a uniform scale): it grows as a whole, its door stays on its warp
        e["scale"] = [v * r for v in sc]
    elif name.startswith(RUNS):
        e["scale"] = [sc[0] * sx] + sc[1:]
    elif name.startswith(SPACE):
        e["scale"] = [sc[0] * sx, sc[1] * sy] + sc[2:]
    else:
        return False
    return True


def generator_world(corners, pixel, height_cm):
    """Scripts/import_stonebrook_art.py world_pixel(), same operations in the same order (bit-identical rows)."""
    x, y = pixel[0] / 600, pixel[1] / 400
    nw, ne, se, sw = [corners[k] for k in ('nw', 'ne', 'se', 'sw')]
    out = [(nw[i]*(1-x)*(1-y) + ne[i]*x*(1-y) + se[i]*x*y + sw[i]*(1-x)*y) * 100 for i in range(2)]
    return out + [height_cm / 100 * 100]


# The source layouts the Stonebrook generator reads (pixels + scale): their scales follow the same rule, so a fresh
# import_stonebrook_art.py run at the new ImportData gives the same space pieces; the starting house's six windows are
# written exactly as the generator computes them (Scripts/house_lighting.py pins them byte for byte).
SOURCE_LAYOUTS = {1: "SourceAssets/Art/Stonebrook/room_layout.json", 439: "SourceAssets/Art/StonebrookExterior/exterior_layout.json"}
EXACT_ROWS = {1: {"NorthWall_1", "NorthWall_6", "WestWall_2", "WestWall_4", "EastWall_2", "EastWall_4"}}


def convert_layout(lay, co, cn):
    n = 0
    for e in lay.get("elements", []):
        if "source_pixel" not in e:
            continue
        u, v = e["source_pixel"][0] / 600.0, e["source_pixel"][1] / 400.0
        if rescale(e, linear_ratio(co, cn, u, v), layout_map(co, cn, u, v)):
            n += 1
    return n


def convert_manifest(d, old_sc, new_sc, report):
    screen = d.get("screen")
    co, cn = old_sc[screen]["corners"], new_sc[screen]["corners"]
    if co == cn:
        return False

    def movement(pixel):
        old = generator_world(co, pixel, 0)
        new = generator_world(cn, pixel, 0)
        return [b - a for a, b in zip(old, new)]

    replacements = {e.get("origin"): e for e in d.get("replacements", [])}
    table = screen == 1 and "S001_P22" in replacements
    if table and "S001_P51" in replacements:
        # S001_P51 stays a scripted pickup. Compensate for the change in
        # distance between its actor and the table as the room changes size.
        pie = replacements["S001_P51"]
        pie["offset_cm"] = [o + (t - p) for o, t, p in zip(
            pie["offset_cm"], movement(TABLE_PIXEL), movement(PIE_PIXEL))]

    # Keep the bed centres on the same row of planks by the side windows.
    # The original sprite origins are several pixels south of the beds.
    if screen == 1:
        for origin, pixel in BED_PIXELS.items():
            bed = replacements.get(origin)
            if bed and bed.get("mesh", "").endswith(".SM_Bed_Oak_01"):
                old = generator_world(co, pixel, 0)
                center = [a + b for a, b in zip(old, bed["offset_cm"])]
                moved, _, _ = convert_point(co, cn, center)
                new = generator_world(cn, pixel, 0)
                bed["offset_cm"] = [a - b for a, b in zip(moved, new)]

    candle_xy = None
    for e in d.get("elements", []):
        if "world_cm" not in e:
            continue
        anchor = None
        if screen == 1 and e.get("name") in HEARTH_PARTS:
            anchor = HEARTH_PIXEL
        elif table and e.get("name") in TABLE_PARTS:
            anchor = TABLE_PIXEL
            if e["name"] == "Candle1":
                candle_xy = e["world_cm"][:2]
        if anchor:
            e["world_cm"] = [p + delta for p, delta in zip(e["world_cm"], movement(anchor))]
            report["object"] += 1
            report["ratio"].append(linear_ratio(co, cn, anchor[0] / 600, anchor[1] / 400))
            continue
        e["world_cm"], r, px = convert_point(co, cn, e["world_cm"])
        if rescale(e, r, layout_map(co, cn, px[0] / 600.0, px[1] / 400.0)):
            report["space"] += 1
        else:
            report["object"] += 1
        report["ratio"].append(r)
    for key in ("lights", "warp_overrides"):
        for e in d.get(key, []):
            if key == "lights" and e["world_cm"][:2] == candle_xy:
                e["world_cm"] = [p + delta for p, delta in zip(e["world_cm"], movement(TABLE_PIXEL))]
                report[key] += 1
                continue
            e["world_cm"], r, _ = convert_point(co, cn, e["world_cm"])
            if key == "warp_overrides" and "extent_cm" in e:
                # a warp trigger is a 1997 pixel box: it follows the layout in X/Y (its height stays)
                e["extent_cm"] = [e["extent_cm"][0] * r, e["extent_cm"][1] * r] + list(e["extent_cm"][2:])
            report[key] += 1
    pp = d.get("postprocess")
    for e in (pp if isinstance(pp, list) else [pp] if isinstance(pp, dict) else []):
        e["world_cm"], r, _ = convert_point(co, cn, e["world_cm"])
        if "extent_cm" in e:
            e["extent_cm"] = [e["extent_cm"][0] * r, e["extent_cm"][1] * r] + list(e["extent_cm"][2:])
        report["postprocess"] += 1
    return True


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--old", required=True)
    ap.add_argument("--new", required=True)
    ap.add_argument("--project", default=str(PROJECT))
    ap.add_argument("--write", action="store_true")
    a = ap.parse_args(argv)
    load = lambda p: json.loads(Path(p).read_text(encoding="utf-8"))
    old_sc = {s["screen"]: s for s in load(Path(a.old) / "screens.json")["screens"]}
    new_sc = {s["screen"]: s for s in load(Path(a.new) / "screens.json")["screens"]}
    art = Path(a.project) / "Content/Dink/Data/Art"
    changed = 0
    for path in sorted(art.glob("*.json")):
        text = path.read_text(encoding="utf-8")
        if '"world_cm"' not in text:
            continue
        d = json.loads(text)
        if d.get("schema") != "dink-art/1" or d.get("screen") not in old_sc:
            print(f"SKIP {path.name}: world_cm but not a dink-art/1 screen manifest")
            continue
        report = {"space": 0, "object": 0, "lights": 0, "warp_overrides": 0, "postprocess": 0, "ratio": []}
        # run once per scale change, on manifests laid out at --old: a point already at the new scale is refused
        probe = next((e["world_cm"] for e in d.get("elements", []) if "world_cm" in e), None)
        if probe is not None and d.get("screen") in old_sc:
            u, v = inverse(old_sc[d["screen"]]["corners"], probe[0] / 100.0, probe[1] / 100.0)
            un, vn = inverse(new_sc[d["screen"]]["corners"], probe[0] / 100.0, probe[1] / 100.0)
            if old_sc[d["screen"]]["corners"] != new_sc[d["screen"]]["corners"] and abs(un - 0.5) + abs(vn - 0.5) < abs(u - 0.5) + abs(v - 0.5) - 0.05:
                print(f"SKIP {path.name}: looks converted already (its first element sits nearer the new screen's middle)")
                continue
        if not convert_manifest(d, old_sc, new_sc, report):
            continue
        lay_rel = SOURCE_LAYOUTS.get(d["screen"]) if path.name in ("stonebrook.json", "stonebrook_exterior.json") else None
        if lay_rel and (Path(a.project) / lay_rel).exists():
            lay_path = Path(a.project) / lay_rel
            lay_text = lay_path.read_text(encoding="utf-8")
            lay = json.loads(lay_text)
            co, cn = old_sc[d["screen"]]["corners"], new_sc[d["screen"]]["corners"]
            nl = convert_layout(lay, co, cn)
            src = {e["name"]: e for e in lay.get("elements", [])}
            for e in d.get("elements", []):
                if e.get("name") in EXACT_ROWS.get(d["screen"], ()) and e["name"] in src:
                    row = src[e["name"]]
                    e["world_cm"] = generator_world(cn, row["source_pixel"], row.get("height_cm", 0))
                    e["scale"] = list(row["scale"])
            print(f"{lay_path.name}: {nl} source scales follow the rule")
            if a.write:
                lay_path.write_text(json.dumps(lay, indent=2 if lay_text.startswith("{\n  ") else None) + ("\n" if lay_text.endswith("\n") else ""), encoding="utf-8")
        rs = report.pop("ratio")
        print(f"{path.name} (screen {d['screen']}): {report}, linear ratio {min(rs or [1]):.4f}..{max(rs or [1]):.4f}")
        changed += 1
        if a.write:
            indent = 2 if text.startswith("{\n  ") else None
            path.write_text(json.dumps(d, indent=indent) + ("\n" if text.endswith("\n") else ""), encoding="utf-8")
    print(f"{changed} manifests {'written' if a.write else 'to convert'}")
    # The interior camera's floor framing (camera_materials.json "floor_framing": per screen a room rectangle in absolute world cm,
    # UDinkInteriorCameraComponent::CalculateFraming) follows the layout like the room's floor tiles (25 Nov 2026: left at the old
    # scale it lay 14 km from house 1 and the camera never panned at the returned door).
    cam_path = art / "camera_materials.json"
    if cam_path.exists():
        cam_text = cam_path.read_text(encoding="utf-8")
        cam = json.loads(cam_text)
        moved = 0
        for key, room in (cam.get("floor_framing") or {}).items():
            scr = int(key)
            if scr not in old_sc or old_sc[scr]["corners"] == new_sc[scr]["corners"]:
                continue
            pts = room.get("polygon_cm") or []
            cx = sum(p[0] for p in pts) / max(len(pts), 1) / 100.0
            cy = sum(p[1] for p in pts) / max(len(pts), 1) / 100.0
            uo, vo = inverse(old_sc[scr]["corners"], cx, cy)
            if not (-0.1 <= uo <= 1.1 and -0.1 <= vo <= 1.1):
                print(f"SKIP camera_materials.json floor_framing {key}: not on the old screen (converted already?)")
                continue
            room["polygon_cm"] = [[round(q, 4) for q in convert_point(old_sc[scr]["corners"], new_sc[scr]["corners"], p)[0][:2]] for p in pts]
            moved += 1
        print(f"camera_materials.json: {moved} floor framing rooms moved")
        if moved and a.write:
            cam_path.write_text(json.dumps(cam, indent=2 if cam_text.startswith("{\n  ") else None) + ("\n" if cam_text.endswith("\n") else ""), encoding="utf-8")
    # The starting house's lighting profile (Scripts/house_lighting.py) pins the six runtime window rows of stonebrook.json
    # and holds absolute practical-light points: take the converted window rows, move the points, then let
    # `python3 -I Scripts/house_lighting.py --apply` derive the daylight rows of the manifest again.
    prof_path = Path(a.project) / "SourceAssets/Art/Stonebrook/LightingV1/lighting.json"
    if prof_path.exists():
        prof_text = prof_path.read_text(encoding="utf-8")
        prof = json.loads(prof_text)
        man = json.loads((art / prof["owner_manifest"]).read_text(encoding="utf-8"))
        co, cn = old_sc[prof["screen"]]["corners"], new_sc[prof["screen"]]["corners"]
        rows = {e["name"]: e for e in man["elements"]}
        moved = 0
        lay_src = {}
        lp = Path(a.project) / SOURCE_LAYOUTS.get(prof["screen"], "")
        if lp.is_file():
            lay_src = {e["name"]: e for e in json.loads(lp.read_text(encoding="utf-8")).get("elements", [])}
        for b in prof["windows"]:
            src_row = lay_src.get(b["expected_source"]["name"])
            if src_row is not None:
                b["expected_source"]["scale"] = list(src_row["scale"])
            new_row = rows[b["expected_runtime"]["name"]]
            if b["expected_runtime"] != new_row:
                b["expected_runtime"] = new_row
                moved += 1
        if moved:
            for key in ("practical_points", "legacy_lights"):
                for e in prof.get(key, []):
                    e["world_cm"], _, _ = convert_point(co, cn, e["world_cm"])
            print(f"{prof_path.name}: {moved} window rows re-pinned, practical and legacy light points moved")
            if a.write:
                prof_path.write_text(json.dumps(prof, indent=2) + ("\n" if prof_text.endswith("\n") else ""), encoding="utf-8")
        else:
            print(f"{prof_path.name}: window rows already match the manifest (nothing moved)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
