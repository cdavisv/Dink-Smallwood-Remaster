"""Shoreline authoring and the shipped set of instanced ground details."""
import json
import math
from pathlib import Path
import sys
import tempfile
import unittest

import numpy as np
try:
    from PIL import Image
except ImportError as error:
    raise unittest.SkipTest("Pillow is not installed") from error

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / "Scripts"))
import shore_dressing as shores  # noqa: E402


class ShoreDressingTests(unittest.TestCase):
    def setUp(self):
        self.screen = {"screen": 471, "ground_mask": "test.png",
                       "corners": {"nw": [0, 0], "ne": [64, 1], "sw": [6, 38], "se": [67, 35]},
                       "ground_layers": [{"name": x} for x in ("WetSand", "MeadowTurf", "EarthPath", "Snow")]}
        self.mask = np.zeros((64, 96, 4), dtype=np.uint8)
        self.mask[:, :, 3] = np.clip(128 + (np.arange(96) - 38) * 16, 0, 255)
        self.mask[:20, :, 0] = 255
        self.mask[20:40, :, 1] = 255
        self.mask[40:50, :, 2] = 255

    def test_cluster_locations(self):
        points = shores.shore_points(self.screen, self.mask)
        self.assertEqual(points, shores.shore_points(self.screen, self.mask))
        self.assertGreater(len(points), 10)
        self.assertTrue(any(kind >= 3 for _, _, kind in points))
        for n, (x, y, kind) in enumerate(points):
            row, col = y * 64 // 400, x * 96 // 600
            self.assertLess(row, 40)  # neither path nor the implicit fourth layer
            self.assertIn(self.mask[row, col, 3], range(144, 232))
            if row < 20:
                self.assertLess(kind, 3)
            for a, b, _ in points[:n]:
                self.assertGreater(math.hypot((x - a) * math.hypot(64, 1) / 600,
                                              (y - b) * math.hypot(6, 38) / 400), .32)

    def test_no_shore_on_open_ocean_or_dry_ground(self):
        for alpha in (0, 255):
            self.mask[:, :, 3] = alpha
            self.assertFalse(shores.shore_points(self.screen, self.mask))

    def test_export_skips_interiors_and_handles_a_ford(self):
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            Image.fromarray(self.mask).save(folder / "test.png")
            output = folder / "out.json"
            info = {str(n): {"water_tiles": [[0, 0, 50, 100]]} for n in (471, 472)}
            screens = [self.screen, dict(self.screen, screen=472, indoor=True), dict(self.screen, screen=473)]
            shores.write_shores(folder, screens, info, output)
            data = json.loads(output.read_text())
            self.assertEqual(list(data["screens"]), ["471", "473"])      # 473 has no water, only its strip of snow
            snow = shores.snow_points(self.screen, self.mask)
            self.assertEqual(data["screens"]["471"], shores.shore_points(self.screen, self.mask) + snow)

    def test_snow_dressing_stays_on_the_snow(self):
        self.mask[:, :, 3] = 255
        self.mask[50:, :, 0] = 255
        self.mask[:, 48:, :3] = 0                                        # the eastern half is snow from edge to edge
        points = shores.snow_points(self.screen, self.mask)
        self.assertEqual(points, shores.snow_points(self.screen, self.mask))
        self.assertGreater(len(points), 10)
        self.assertLessEqual(len(points), shores.SNOW_MAX)
        self.assertTrue({kind for _, _, kind in points} & set(shores.SNOW_DRIFTS))
        for x, y, kind in points:
            row, col = round(y * 63 / 400), round(x * 95 / 600)
            self.assertFalse(self.mask[row, col, :3].any())
            if kind in shores.SNOW_DRIFTS:
                self.assertGreater((x - 300) * 64 / 600, 1.0)            # no drift hangs over the turf
        self.screen["ground_layers"][3]["name"] = "EarthPath"
        self.assertFalse(shores.snow_points(self.screen, self.mask))

    def test_shipped_data(self):
        env = PROJECT / "Content/Dink/Data/Environment"
        data = json.loads((env / "shore_dressing.json").read_text())
        ground = json.loads((env / "ground_classes.json").read_text())["screens"]
        self.assertEqual(data["schema"], "dink-shores/1")
        for path in data["meshes"]:
            asset = path.split(".")[0].removeprefix("/Game/") + ".uasset"
            self.assertTrue((PROJECT / "Content" / asset).is_file(), asset)
        for n in ("438", "471"):
            self.assertIn(n, data["screens"])
        wasted = snowed = 0
        for n, points in data["screens"].items():
            watered = ground[n].get("water_surface") or ground[n].get("water_tiles")
            waste = shores.WASTE in ground[n].get("layers", [])
            snow = set(shores.SNOW + shores.ICE) & set(ground[n].get("layers", []))
            self.assertTrue(watered or waste or snow)
            shore = [p for p in points if p[2] < 6]
            litter = [p for p in points if p[2] >= 6]
            if snow and not waste:
                self.assertLessEqual(len(litter), shores.SNOW_MAX)
                snowed += any(p[2] >= 12 for p in litter)
                litter = []
            # Shore pieces only by water, wasteland litter only on scorched ground, each within its own budget.
            self.assertTrue(watered or not shore)
            self.assertTrue(waste or not litter)
            self.assertLessEqual(len(shore), 100)
            self.assertLessEqual(len(litter), shores.WASTE_MAX)
            wasted += bool(litter)
            for x, y, k in points:
                self.assertTrue(0 <= x < 600 and 0 <= y < 400 and 0 <= k < len(data["meshes"]))
        self.assertGreaterEqual(wasted, 40)
        self.assertGreaterEqual(snowed, 25)

    def test_wasteland_litter_stays_on_scorched_soil(self):
        mask = np.zeros((64, 96, 4), np.uint8)
        mask[:, :, 3] = 255
        mask[:, :48, 0] = 255                      # west half scorched soil, east half the second layer
        screen = dict(self.screen, screen=27, ground_layers=[{"name": "ScorchedSoil"}, {"name": "CliffRock"}])
        points = shores.wasteland_points(screen, mask)
        self.assertGreater(len(points), 20)
        self.assertLessEqual(len(points), shores.WASTE_MAX)
        self.assertEqual(points, shores.wasteland_points(screen, mask))
        for x, y, k in points:
            self.assertLessEqual(x, 300)
            self.assertIn(k, range(6, len(shores.MESHES)))
        self.assertEqual(shores.wasteland_points(dict(screen, ground_layers=[{"name": "MeadowTurf"}]), mask), [])
