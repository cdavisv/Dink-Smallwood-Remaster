"""The glacier edge, the snow relief and the winter route."""
import json
from pathlib import Path
import re
import sys
import unittest

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
QA = ROOT / 'Scripts/PhotorealQA'
TERRAIN = ROOT / 'SourceAssets/Art/PhotorealPass/Terrain'
sys.path.insert(0, str(QA))
from structure_walk_check import island_access  # noqa: E402


def read(path):
    return json.loads(path.read_text())


def channel(layer, key):
    with Image.open(TERRAIN/layer/f'T_Terrain_{layer}_{key}.png') as im:
        return np.asarray(im)


class Winter(unittest.TestCase):
    def test_tile_sets(self):
        catalogue = read(TERRAIN.parent/'Environment/terrain_layers.json')
        sets = {row['name']: row for row in read(TERRAIN/'manifest.json')['sets']}
        for layer, metres in (('Ice', 30.), ('Snow', 6.)):
            self.assertEqual(sets[layer], read(TERRAIN/layer/'set.json'))
            self.assertEqual(sets[layer]['tile_size_m'], metres)
            self.assertFalse(catalogue['layers'][layer]['drift'])
            for key in ('BC', 'N', 'H', 'ORM', 'Macro'):
                asset = ROOT/'Content/Dink/Textures/Environment'/f'T_Env_{layer}_{key}.uasset'
                self.assertGreater(asset.stat().st_size, 1024)
                with Image.open(TERRAIN/sets[layer]['files'][key]) as im:
                    size = 512 if key == 'Macro' else 2048
                    self.assertEqual(im.size, (size, size))

    def test_ice_stays_under_snow(self):
        self.assertEqual(channel('Ice', 'H').max(), 0)
        self.assertEqual(channel('Ice', 'ORM')[:, :, 2].min(), 255)
        self.assertEqual(channel('Snow', 'ORM')[:, :, 2].max(), 0)
        height = channel('Snow', 'H')
        self.assertGreater(np.ptp(height), 50000)
        self.assertLess(np.abs(np.diff(height.astype(float), axis=1)).mean(), 1200)
        normal = channel('Snow', 'N')[:, :, :2].std(axis=(0, 1))
        self.assertTrue(((normal > 5) & (normal < 24)).all(), normal)

    def test_snow_island_views(self):
        screens = read(ROOT/'ImportData/screens.json')['screens']
        coll = read(ROOT/'ImportData/collision.json')['screens']
        corners, access = island_access(screens, coll)
        stops = {int(n): (int(x), int(y)) for n, x, y in
                 re.findall(r'^dink.Goto (\d+) (\d+) (\d+)', (QA/'winter.txt').read_text(), re.M)}
        ground = read(ROOT/'Content/Dink/Data/Environment/ground_classes.json')['screens']
        self.assertEqual(ground['13']['classes'], {'ice': 96})
        self.assertEqual(set(stops), {int(n) for n, row in ground.items() if {'snow', 'ice'} & row['classes'].keys()})
        for s in screens:
            n = s['screen']
            if n in corners and s['reached']:
                x, y = corners[n]
                u, v = stops[n]
                self.assertTrue(access[y+v, x+u], n)

    def test_northern_fortification_overhangs(self):
        screens = read(ROOT/'ImportData/screens.json')['screens']
        coll = read(ROOT/'ImportData/collision.json')['screens']
        corners, access = island_access(screens, coll)
        structures = read(ROOT/'Content/Dink/Data/Art/structure_sets.json')['screens']
        # Conservative circular bounds including the offset and the capsule,
        # deliberately larger than the wall corners and all six granite shapes.
        sizes = {row['name']: row['dimensions_m'][:2] for row in
                 read(TERRAIN.parent/'Outcrops/manifest.json')['modules']}
        sizes.update(SM_Castle_Wall_8m=(8.1, 2.), SM_Castle_Tower_Round=(7., 7.))
        count = 0
        for n in (14, 15, 16, 17):
            left, top = corners[n]
            for house in structures[str(n)]['houses']:
                for mod in house['modules']:
                    mesh = mod['mesh'].split('/')[-1]
                    x, y = mod['px']
                    if y > 12:
                        continue
                    w, h = sizes[mesh]
                    sx, sy, _ = mod['scale']
                    dx, dy, _ = mod['offset_cm']
                    u = round(left + x + dx/9)
                    v = round(top + y + dy/9)
                    radius = int(np.ceil((np.hypot(w*sx, h*sy)*.5 + .30)/.09))
                    self.assertFalse(access[max(0,v-radius):v+radius+1, max(0,u-radius):u+radius+1].any(), (n, mesh))
                    count += 1
        self.assertGreaterEqual(count, 34)

    def test_frozen_shore_meets_lake(self):
        from export_landforms import installed_grids, lake_edge
        installed = installed_grids(ROOT/'Content/Dink/Data/Environment')
        fitted = dict(installed)
        lake_edge(fitted)
        for n in (14, 15, 16, 17):
            self.assertTrue(np.all(fitted[n][0] == 0))
            np.testing.assert_array_equal(np.rint(fitted[n]*1000), np.rint(installed[n]*1000))
            np.testing.assert_array_equal(fitted[n][:,-1], fitted[n+1][:,0])
