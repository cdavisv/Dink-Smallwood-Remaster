"""Offshore diagnostics must distinguish gentle lighting from a broken join."""
from pathlib import Path
import sys
import unittest

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'PhotorealQA'))
from check_water_banks import check_offshore_strip  # noqa: E402


class OffshoreWater(unittest.TestCase):
    def test_gradual_shading(self):
        strip = np.tile([30., 85., 78.], (160, 1))
        strip[:, 1] += np.linspace(-6, 2, len(strip))
        self.assertLess(check_offshore_strip('river', strip), 1.)

    def test_step_in_any_channel(self):
        for channel in range(3):
            strip = np.tile([30., 100., 78.], (160, 1))
            strip[80:, channel] += 12
            with self.assertRaisesRegex(ValueError, 'colour step 12'):
                check_offshore_strip('river', strip)

    def test_broad_shadow_and_dark_backdrop(self):
        strip = np.tile([30., 115., 78.], (160, 1))
        strip[:, 1] -= np.maximum(0, 22 - np.abs(np.arange(160) - 80))
        with self.assertRaisesRegex(ValueError, 'darkest drop'):
            check_offshore_strip('river', strip)
        strip[:, 1] = 55
        with self.assertRaisesRegex(ValueError, 'mean green'):
            check_offshore_strip('river', strip)
