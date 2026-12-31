"""Walking time and PSO checks must include the camera reversal on the bank."""
import importlib.util
from pathlib import Path
import unittest

SPEC = importlib.util.spec_from_file_location(
    "scenery", Path(__file__).resolve().parents[1] / "perf" / "check_scenery.py")
scenery = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(scenery)


class WalkBudget(unittest.TestCase):
    def setUp(self):
        self.rows = [dict(segment="north", frame="1", frame_ms="110", pso_hitches="3"),
                     dict(segment="turn_walk", frame="2", frame_ms="16.67", pso_hitches="0")]

    def test_excludes_cold_landing_and_includes_boundary(self):
        self.assertEqual(scenery.check_walk_budget(self.rows, 16.67, True), [])

    def test_turn_hitch_and_frame_limit_are_independent(self):
        self.rows[1].update(frame_ms="82.63", pso_hitches="1")
        errors = scenery.check_walk_budget(self.rows, 16.67, True)
        self.assertEqual(len(errors), 2)
        self.assertIn("turn_walk", errors[0])
        self.assertIn("frame 2", errors[1])

    def test_bad_data_cannot_pass(self):
        self.assertTrue(scenery.check_walk_budget(self.rows[:1], 16.67, True))
        self.rows[1].update(frame_ms="nan", pso_hitches="")
        self.assertEqual(len(scenery.check_walk_budget(self.rows, 16.67, True)), 2)


class CollisionBudget(unittest.TestCase):
    def test_includes_returns_and_detects_the_original_stall(self):
        scopes = {key: dict(calls_per_frame=.02, max_frame_ms=.45)
                  for key in ("Dink_Hard_Begin", "Dink_Hard_LoadSource", "Dink_Hard_VerifyInputs")}
        segments = {"return": {"scopes": scopes}}
        self.assertEqual(scenery.check_collision_budget(segments, .45), [])
        scopes["Dink_Hard_VerifyInputs"]["max_frame_ms"] = 100.6
        errors = scenery.check_collision_budget(segments, 10.)
        self.assertIn("return Dink_Hard_VerifyInputs", errors[0])

    def test_missing_or_invalid_collision_measurements(self):
        self.assertTrue(scenery.check_collision_budget({}, 10.))
        scopes = {"Dink_Hard_Acquire": {}, "Dink_Hard_Begin": {"calls_per_frame": 1, "max_frame_ms": float("nan")}}
        self.assertEqual(len(scenery.check_collision_budget({"cut": {"scopes": scopes}}, 10.)), 3)
