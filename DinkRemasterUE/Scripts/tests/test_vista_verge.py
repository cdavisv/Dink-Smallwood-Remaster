"""The cosmetic vista foliage must fit its terrain in all three LODs."""

from pathlib import Path
import sys
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import vista_verge as verge


class YardTest(unittest.TestCase):
    def test_ray_hits_upper_surface_and_accepts_edges(self):
        surface = verge.Surface()
        for z in (6, -20):
            surface.add((0, -100, z), (0, 200, z), (300, -100, z + 30))
        self.assertAlmostEqual(surface.height(150, 0), 21)
        self.assertAlmostEqual(surface.height(0, -100), 6)
        self.assertAlmostEqual(surface.height(300, -100), 36)
        with self.assertRaisesRegex(ValueError, "outside"):
            surface.height(250, 120)

    def test_axis_scale_and_yaw(self):
        row = dict(rotation_deg=[0, 90, 0], world_cm=[21, -30, 80], scale=[2, 3, 4])
        (point,) = verge.placed([(4, 1, 3)], row)
        for a, b in zip(point, (18, -22, 92)):
            self.assertAlmostEqual(a, b)

    def test_lower_detail_root_can_determine_depth(self):
        # LOD2 is wider and reaches farther downhill than either nearer mesh.
        def geometry(path):
            if "VistaGround" in path.name:
                return [((-3000, -3000, -300), (14000, -3000, 1400), (-3000, 14000, -300))]
            spread = 20 if "LOD2" in path.name else 2
            return [((-spread, 0, 0), (spread, 0, 0), (0, 0, 50))]

        tile = dict(
            mesh="/SM_VistaGround_Test.SM_VistaGround_Test",
            world_cm=[0, 0, 0],
            rotation_deg=[0, 0, 0],
            scale=[1, 1, 1],
        )
        rows = [dict(name=str(i), mesh=verge.OLD, collision=False) for i in range(192)]
        room = {"corners": {"nw": [0, 0]}}
        with patch.object(verge, "triangles", side_effect=geometry):
            verge.fit_verge(Path("/test"), [tile] + rows, room)
        self.assertEqual(len(set(r["mesh"] for r in rows)), 4)
        for index, row in enumerate(rows):
            self.assertEqual(row["name"], str(index))
            self.assertFalse(row["collision"])
            feet = verge.placed([(-20, 0, 0), (20, 0, 0)], row)
            depth = min(x / 10 - z for x, _, z in feet)
            self.assertGreaterEqual(depth, 0.3999)
            self.assertLessEqual(depth, 0.5001)

    def test_missing_source_patch_rejected(self):
        with self.assertRaisesRegex(ValueError, "192"):
            verge.fit_verge(Path("/test"), [], {})
