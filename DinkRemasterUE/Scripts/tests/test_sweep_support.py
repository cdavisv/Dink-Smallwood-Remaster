"""The review compares rendered stone and plants with the surface they stand on."""
from pathlib import Path
import sys
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'PhotorealQA'))
from visual_sweep_report import support_gap

FLOOR = [0.,'DinkGreyboxScreen','Floor','Earth']


class Support(unittest.TestCase):
    def test_legacy_trace_and_rendered_hill(self):
        trace = [FLOOR]
        self.assertEqual(support_gap(120.,150.,trace), (120.,0.))
        self.assertEqual(support_gap(120.,150.,trace,120.), (0.,0.))
        self.assertEqual(support_gap(130.,160.,trace,120.), (10.,0.))
        self.assertEqual(support_gap(100.,160.,trace,120.), (0.,20.))
        self.assertEqual(trace,[FLOOR])

    def test_visible_props_above_hill_still_support_other_props(self):
        table = [149., 'StaticMeshActor','Board','Oak']
        self.assertEqual(support_gap(149.,177.,[table,FLOOR],118.),(0.,0.))
        self.assertEqual(support_gap(175.,215.,[table,FLOOR],118.),(26.,0.))

    def test_unreachable_prism_and_empty_trace(self):
        prism = [300.,'DinkGreyboxScreen','Prism','Earth']
        self.assertEqual(support_gap(110.,180.,[prism,FLOOR],104.),(6.,0.))
        self.assertIsNone(support_gap(110.,180.,[]))
        self.assertEqual(support_gap(110.,180.,[],104.),(6.,0.))
