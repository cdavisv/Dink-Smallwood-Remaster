"""Check the cottage soot projection against the actual floor layout."""
import ast
import json
from pathlib import Path
import re
import unittest
import sys

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT/'Scripts/PhotorealQA'
SHADER = ROOT/'Scripts/import_house_soot.py'
sys.path.insert(0, str(QA))
from check_ash_floor import cross_board_step  # noqa: E402


def layout(path):
    # Both source scripts have editor side effects on import.
    return {node.targets[0].id: ast.literal_eval(node.value)
            for node in ast.parse(path.read_text()).body
            if isinstance(node, ast.Assign) and isinstance(node.targets[0], ast.Name)
            and node.targets[0].id in ('SIDES', 'ENDS')}


class AshFloor(unittest.TestCase):
    def test_courses_match_laid_oak(self):
        oak = ROOT/'SourceAssets/Art/Stonebrook/Refinements/LaidOak/build.py'
        courses = layout(SHADER)
        self.assertEqual(len(courses['ENDS']), 8)
        self.assertEqual(len(courses['SIDES']), 9)
        self.assertEqual(courses, layout(oak))

    def test_projection_covers_room(self):
        config = json.loads((ROOT/'Content/Dink/Data/Art/stonebrook.json').read_text())
        tiles = [t for t in config['elements'] if '/LaidOak/' in t.get('mesh', '')]
        # The imported local +Y axis points north. Each origin is at
        # the south-west corner and the joints run towards decreasing Y.
        cx, cy = -185014.97, 406728.74
        cells = []
        for tile in tiles:
            self.assertEqual(tile['rotation_deg'], [0, 0, 0])
            sx, sy, _ = tile['scale']
            self.assertAlmostEqual(200*sx, 1700/8)
            self.assertAlmostEqual(200*sy, 1500/7)
            x, y, z = tile['world_cm']
            self.assertEqual(z, 0)
            cells.append((round((x-cx+850)*8/1700, 4), round((cy+750-y)*7/1500, 4)))
        self.assertCountEqual(cells, [(i, j) for i in range(8) for j in range(7)])

    def test_texture_wrap_and_board_end(self):
        smooth = [[80] * 16 for _ in range(32)]
        for row in smooth[16:]:
            row[9] = 25
        self.assertEqual(cross_board_step(smooth), 0)
        for row in smooth[16:]:
            row[11:] = [60] * 5
        self.assertEqual(cross_board_step(smooth), 20)

    def test_comparison_cameras(self):
        camera = None
        views = {}
        for line in (QA/'ash_floor.txt').read_text().splitlines():
            if line.startswith('dink.CalCam '):
                camera = line
            if line.startswith('shot '):
                key, state = re.fullmatch(r'([a-z]+?)([012]|reset|return)', Path(line).stem).groups()
                self.assertNotIn(state, views.setdefault(key, {}))
                views[key][state] = camera
        self.assertEqual(len(views), 13)
        for key, pairs in views.items():
            states = {'0', '1', '2'}
            if key in ('entry', 'grain', 'west', 'east'):
                states.update(('reset', 'return'))
            self.assertEqual(set(pairs), states)
            self.assertEqual(len(set(pairs.values())), 1)
            self.assertEqual(len(pairs['0'].split()), 8)
