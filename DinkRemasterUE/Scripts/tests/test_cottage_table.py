"""Starting house meal, original pickup identity and table-relative placement."""
import json
from pathlib import Path
import sys
import unittest

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'Scripts'))
import world_scale_convert_art as scale


def read(name):
    return json.loads((PROJECT / name).read_text())


class CottageTable(unittest.TestCase):
    def setUp(self):
        self.room = read('Content/Dink/Data/Art/stonebrook.json')
        self.items = {r['name']: r for r in self.room['elements']}
        self.replacements = {r['origin']: r for r in self.room['replacements']}

    def test_one_lit_candle_and_no_extra_lights(self):
        candle = self.items['Candle1']
        self.assertEqual([r['name'] for r in self.room['elements'] if 'wick_cm' in r], ['Candle1'])
        self.assertTrue(candle['mesh'].endswith('.SM_Candle_Iron_PR'))
        self.assertEqual(candle['scale'], [1, 1, 1])
        source = read('SourceAssets/Art/PhotorealPass/Props/Candle_Iron/manifest.json')
        # The flame starts inside the charred wick. The three exported tips
        # are at 44.94 to 45.03 cm, just below the nominal flame position.
        for cm, metres in zip(candle['wick_cm'], source['emissive']['position_m']):
            self.assertAlmostEqual(cm, metres * 100, delta=1)
        self.assertLess(candle['wick_cm'][2], source['bounds_max_m'][2] * 100)
        self.assertEqual(len(self.room['lights']), 8)

    def test_meal_stays_on_table_when_room_resizes(self):
        placements = {r['id']: r for r in read('ImportData/placements.json')['placements'] if r['screen'] == 1}
        self.assertEqual(placements['S001_P51']['script'], 'sfood')
        for key, pixel in [('S001_P22', scale.TABLE_PIXEL), ('S001_P51', scale.PIE_PIXEL)]:
            self.assertEqual((placements[key]['map_x'], placements[key]['map_y']), pixel)
        self.assertTrue(self.replacements['S001_P51']['mesh'].endswith('.SM_Pie_Rustic_PR'))
        self.assertTrue(self.replacements['S001_P22']['mesh'].endswith('.SM_Table_Oak_01'))

        def offsets(screen):
            def center(origin, pixel):
                point = scale.generator_world(screen['corners'], pixel, 0)
                return [v + d for v, d in zip(point, self.replacements[origin]['offset_cm'])]

            table = center('S001_P22', scale.TABLE_PIXEL)
            pie = center('S001_P51', scale.PIE_PIXEL)
            candle = self.items['Candle1']['world_cm']
            light, = [r for r in self.room['lights'] if r['world_cm'][:2] == candle[:2]]
            self.assertTrue(0 < light['world_cm'][2] - candle[2] - self.items['Candle1']['wick_cm'][2] < 18)
            # Dish radius 25.12 cm, half widths of tabletop 132.5 and 74.9 cm.
            for i, half in enumerate((132.5, 74.9)):
                self.assertGreater(half - abs(table[i] - pie[i]) - 25.12, 7)
            self.assertGreater(sum((candle[i] - pie[i])**2 for i in range(2)), (25.12 + 10.2 + 8)**2)
            positions = [pie, candle, light['world_cm']] + [self.items[k]['world_cm'] for k in ('Chair1', 'Chair2')]
            return [round(p - t, 4) for pos in positions for p, t in zip(pos, table)]

        start, = [r for r in read('ImportData/screens.json')['screens'] if r['screen'] == 1]
        small = {'corners': {'nw': [40, 50], 'ne': [66.25, 50], 'se': [66.25, 67.5], 'sw': [40, 67.5]}}
        expected = offsets(start)
        for old, new in [(start, small), (small, start)]:
            report = dict(space=0, object=0, lights=0, warp_overrides=0, postprocess=0, ratio=[])
            scale.convert_manifest(self.room, {1: old}, {1: new}, report)
            self.assertEqual(offsets(new), expected)
