"""Keep full GPU captures when Unreal discovers new stats mid-run."""
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "perf"))
from gpu_breakdown import mean_columns


class GpuBreakdownTests(unittest.TestCase):
    def read_profile(self, text):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "Profile.csv"
            path.write_text(text, encoding="utf-8")
            return mean_columns(path)

    def test_late_counters_keep_previous_and_later_frames(self):
        means, count = self.read_profile(
            "EVENTS,GPUTime\n"
            ",10\n"
            "[warp],40,6\n"
            ",13,3,9\n"
            "EVENTS,GPUTime,GPU/ShadowDepths,GPU/MorphTargets\n"
            "[HasHeaderRowAtEnd],1\n"
        )
        self.assertEqual(count, 3)
        self.assertEqual(means, {"GPUTime": 21, "GPU/ShadowDepths": 3, "GPU/MorphTargets": 3})

    def test_fixed_columns_ignore_repeated_header_and_metadata(self):
        means, count = self.read_profile(
            "EVENTS,GPUTime\n,10\n,12\nEVENTS,GPUTime\n[HasHeaderRowAtEnd],1\n"
        )
        self.assertEqual(count, 2)
        self.assertEqual(means, {"GPUTime": 11})
