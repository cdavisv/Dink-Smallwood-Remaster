"""The vista lane follows the existing road UVs without changing the outdoor kit."""

import sys
from pathlib import Path
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import lane_weights
from vista_verge import fit_lane


class LaneTest(unittest.TestCase):
    def test_track_strength_and_grassy_edges(self):
        for index in range(101):
            v = index / 100
            for u in (0.0, 0.25, 0.5, 1.0):
                self.assertEqual(lane_weights.soil(u, v), 0.0)
            for u in (0.095, 0.155):
                self.assertGreater(lane_weights.soil(u, v), 0.69)

    def test_encoded_layer_balance_and_repeat(self):
        with tempfile.TemporaryDirectory() as folder:
            file = Path(folder) / "mask.tga"
            lane_weights.write_mask(file)
            data = file.read_bytes()
        stride = 3 * lane_weights.SIZE
        self.assertEqual(len(data), 18 + stride * lane_weights.SIZE)
        self.assertEqual(data[18 : 18 + stride], data[-stride:])
        self.assertTrue(all(a + b == 255 and c == 0 for c, b, a in zip(*[iter(data[18:])] * 3, strict=True)))

    @staticmethod
    def kit():
        labels = ["DirtPath0", "DirtPath1", "Neighbor_Access"] + [f"Street_{i}" for i in range(7)]
        return [
            dict(
                name=f"Vista_{i}_Vista_{key}",
                mesh="Kit.SM_Path_Earth_8m_01",
                world_cm=[20 * i, 100 * i, 0],
                rotation_deg=[0, 0, 0],
                scale=[1, 1, 1],
                collision=False,
                camera_occluder=False,
            )
            for i, key in enumerate(labels)
        ]

    def test_both_approaches_and_all_street_joins(self):
        rows = self.kit()
        names = [r["name"] for r in rows]
        rows[1]["world_cm"][1] = 916
        rows[2]["rotation_deg"][1] = 90
        fit_lane(rows)
        self.assertEqual([r["name"] for r in rows], names)
        first, second, access, *street, turn = rows
        self.assertEqual(first["world_cm"][0], second["world_cm"][0])
        for left, right in zip(street, street[1:]):
            self.assertAlmostEqual(left["world_cm"][0] + 800 * left["scale"][0], right["world_cm"][0])
        for left, right in [(first, second), (turn, access)]:
            overlap = left["world_cm"][1] + 800 * left["scale"][0] - right["world_cm"][1]
            self.assertGreater(overlap, 0)
            self.assertLess(overlap, 5)
        self.assertEqual(turn["rotation_deg"], [0, 90, 0])
        self.assertGreater(access["rotation_deg"][0], 0)
        self.assertTrue(all(not r["collision"] and not r["camera_occluder"] for r in rows))

    def test_incomplete_or_duplicate_kit_fails(self):
        rows = self.kit()
        for bad in (rows[:-1], rows + [rows[-1]], rows[:-1] + [rows[1]]):
            with self.assertRaisesRegex(ValueError, "seven street lengths"):
                fit_lane(bad)
