"""Natural ground-layer outlines (Scripts/ground_layer_fields.py, VS-09): outlines leave the 1997 tile edges, never by
more than half a tile, run on across screen borders, keep a lone 1997 tile patch, and only blend layers that meet."""
from pathlib import Path
import math
import sys
import unittest

PROJECT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(PROJECT / 'Scripts'))
try:
    import numpy as np
    import ground_layer_fields as G  # noqa: E402
    from export_import_bundle import fold_terrain_layers, world_neighbours  # noqa: E402
except ImportError as error:    # the world export needs numpy; a machine without it cannot run it either
    raise unittest.SkipTest('ground layer fields need numpy: %s' % error)

H, W = G.MASK_H, G.MASK_W
CELLS_PER_TILE = W // 12          # 8 mask cells per 50 px tile


def tiles(pattern):
    """pattern: 8 strings of 12 characters, one per tile ('.' grass, any other letter a layer) -> layer -> 64 x 96."""
    names = {'.': 'MeadowTurf', 'r': 'RockyGrass', 'd': 'EarthPath', 's': 'DrySand', 'c': 'CobbleStreet'}
    out = {}
    for r, line in enumerate(pattern):
        for c, ch in enumerate(line):
            a = out.setdefault(names[ch], np.zeros((H, W)))
            a[r * CELLS_PER_TILE:(r + 1) * CELLS_PER_TILE, c * CELLS_PER_TILE:(c + 1) * CELLS_PER_TILE] = 1.0
    return out


def winner(weights):
    names = sorted(weights)
    return np.array(names)[np.argmax(np.stack([weights[k] for k in names]), axis=0)]


def boundary_px_of_tiles(raw):
    """Map px from each cell centre to the nearest 1997 tile boundary between two layers."""
    names = sorted(raw)
    labels = np.argmax(np.stack([raw[k] for k in names]), axis=0)
    return G.boundary_distance_px(labels, 12)


STAIRS = ['s.........  '.replace(' ', '.'), 'ss..........', 'sss.........', 'ssss........',
          'sssss.......', 'ssssss......', 'sssssss.....', 'ssssssss....']
PATCHES = ['............', '..r.........', '............', '......dd....', '.......d....', '............', '..rr........', '..rr........']


class SmoothScreenTests(unittest.TestCase):
    def single(self, pattern, n=245):
        raw = {n: tiles(pattern)}
        return raw[n], G.smooth_screen_layers(n, raw, {})

    def test_weights_are_a_partition_of_one(self):
        _, out = self.single(PATCHES)
        total = sum(out.values())
        self.assertTrue(np.allclose(total, 1.0, atol=1e-6))
        for v in out.values():
            self.assertGreaterEqual(float(v.min()), 0.0)

    def test_no_outline_moves_more_than_half_a_tile(self):
        for pattern in (PATCHES, STAIRS):
            raw, out = self.single(pattern)
            # the new winner differs from the 1997 tile only within half a tile (+ half a cell of sampling) of a boundary
            edge = G.edge_aligned(np.pad(boundary_px_of_tiles(raw), 1, mode='edge'), 1)
            changed = winner(out) != winner(G.edge_aligned_own(raw))
            self.assertTrue(changed.any(), 'the outline must leave the tile edges')
            self.assertLessEqual(float(edge[changed].max()), G.MAX_SHIFT_PX + G.CELL_PX)

    def test_a_lone_tile_patch_keeps_its_layer(self):
        _, out = self.single(PATCHES)
        self.assertIn('RockyGrass', out)
        # the single rocky tile at row 1, col 2 still wins round its centre
        cy, cx = int(1.5 * CELLS_PER_TILE), int(2.5 * CELLS_PER_TILE)
        self.assertGreater(float(out['RockyGrass'][cy - 1:cy + 2, cx - 1:cx + 2].mean()), 0.5)

    def test_corners_are_rounded_and_stairs_follow_the_diagonal(self):
        raw, out = self.single(STAIRS)
        sand = out['DrySand'] > 0.5
        # the stair outline of the tiles lies up to 25 px off the diagonal; the natural one lies closer to it on average
        ys, xs = np.mgrid[0:H, 0:W]
        px_x, px_y = xs * (600.0 / (W - 1)), ys * (400.0 / (H - 1))
        diag = (px_y - (px_x - 25.0)) / math.sqrt(2.0)      # the tile staircase's mean line: y = x - 25 px
        tile_sand = G.edge_aligned_own(raw)['DrySand'] > 0.5

        def off_line(mask):
            band = np.abs(diag) < 60
            edge = mask & ~np.roll(mask, 1, axis=1)
            return float(np.abs(diag[edge & band]).mean())
        self.assertLess(off_line(sand), off_line(tile_sand))

    def test_blending_only_between_layers_that_meet(self):
        # sand and a path never meet on this screen: no texel holds both
        _, out = self.single(['ss..........', 'ss..........', 'ss..........', 'ss..........',
                              '..........dd', '..........dd', '..........dd', '..........dd'])
        self.assertFalse(((out['DrySand'] > 0.01) & (out['EarthPath'] > 0.01)).any())

    def test_laid_patterns_bend_less(self):
        street = ['............', '............', 'cccccccccccc', 'cccccccccccc', '............', '............', '............', '............']
        raw = {300: tiles(street)}
        wavy = G.smooth_screen_layers(300, raw, {})
        straight = G.smooth_screen_layers(300, raw, {}, bend={'CobbleStreet': G.STRUCTURED_BEND})

        def wobble(w):
            m = w['CobbleStreet'] > 0.5
            top = np.argmax(m, axis=0).astype(float)
            return float(top[8:-8].std())
        self.assertLess(wobble(straight), wobble(wavy))

    def test_same_input_same_output(self):
        _, a = self.single(PATCHES)
        _, b = self.single(PATCHES)
        for k in a:
            self.assertTrue(np.array_equal(a[k], b[k]))


class AcrossBordersTests(unittest.TestCase):
    """Two screens side by side on the 1997 map (245 west of 246), one path running east across their border."""

    def setUp(self):
        west = ['............', '............', '............', 'dddddddddddd', 'dddddddddddd', '............', '............', '............']
        east = ['............', '............', '............', 'ddd.........', 'dddd........', 'd..dd.......', '....dd......', '.....d......']
        self.raw = {245: tiles(west), 246: tiles(east)}
        corners = {245: {'nw': (0, 0), 'ne': (10, 0), 'sw': (0, 7), 'se': (10, 7)},
                   246: {'nw': (10, 0), 'ne': (20, 0), 'sw': (10, 7), 'se': (20, 7)}}
        self.nb = {n: world_neighbours(n, corners) for n in (245, 246)}

    def test_neighbours_by_shared_corners_only(self):
        self.assertEqual(self.nb[245], {(1, 0): 246})
        self.assertEqual(self.nb[246], {(-1, 0): 245})
        self.assertEqual(world_neighbours(245, {245: {'nw': (0, 0), 'ne': (10, 0), 'sw': (0, 7), 'se': (10, 7)},
                                                246: {'nw': (50, 0), 'ne': (60, 0), 'sw': (50, 7), 'se': (60, 7)}}), {})
        # never across a row end: screen 32 ends its row, 33 starts the next one
        self.assertEqual(world_neighbours(32, {32: {'nw': (0, 0), 'ne': (1, 0), 'sw': (0, 1), 'se': (1, 1)},
                                               33: {'nw': (1, 0), 'ne': (2, 0), 'sw': (1, 1), 'se': (2, 1)}}), {})

    def test_the_shared_edge_holds_the_same_weights_on_both_sides(self):
        west = G.smooth_screen_layers(245, self.raw, self.nb[245])
        east = G.smooth_screen_layers(246, self.raw, self.nb[246])
        for k in set(west) | set(east):
            a = west.get(k, np.zeros((H, W)))[:, -1]
            b = east.get(k, np.zeros((H, W)))[:, 0]
            self.assertLess(float(np.abs(a - b).max()), 1e-6, k)

    def test_without_the_neighbour_the_edge_differs(self):
        # proof that the test above tests something: each screen on its own does not meet the other at the edge
        west = G.smooth_screen_layers(245, self.raw, {})
        east = G.smooth_screen_layers(246, self.raw, {})
        self.assertGreater(float(np.abs(west['EarthPath'][:, -1] - east['EarthPath'][:, 0]).max()), 0.05)

    def test_the_noise_is_the_same_at_the_same_world_point(self):
        gx, gy = np.array([599.0, 600.0, 1234.5]), np.array([10.0, 10.0, 77.0])
        a = G.value_noise(gx, gy, 36.0, 7)
        b = G.value_noise(gx.copy(), gy.copy(), 36.0, 7)
        self.assertTrue(np.array_equal(a, b))
        self.assertLess(abs(a[0] - a[1]), 0.2)        # smooth: 1 px apart, nearly the same value
        self.assertTrue(np.all(np.abs(G.value_noise(np.arange(0, 5000, 7.0), np.arange(0, 5000, 7.0), 36.0, 3)) <= 1.0))


class FoldAndWindowTests(unittest.TestCase):
    def test_a_neighbours_sliver_folds_before_the_screens_own_layer(self):
        big, small = np.full((4, 4), 10.0), np.full((4, 4), 1.0)
        w = {'MeadowTurf': big, 'RockyGrass': small, 'DrySand': big, 'CliffRock': big, 'WetSand': np.full((4, 4), 3.0)}
        # by size RockyGrass (own, small) would merge into meadow; with priorities the neighbour's wet sand goes
        out, merged, dropped = fold_terrain_layers(w, keep={'MeadowTurf': 2, 'RockyGrass': 2, 'DrySand': 2, 'CliffRock': 2, 'WetSand': 0})
        self.assertIn('RockyGrass', out)
        self.assertNotIn('WetSand', out)
        self.assertEqual(dict(merged, **dropped), {'WetSand': 'DrySand'})

    def test_a_shared_corner_is_filled_the_same_from_both_screens(self):
        # 245 and 246 side by side, no screens above them: the window corner above their border must match
        west = tiles(PATCHES)
        east = tiles(['dddddddddddd'] + ['............'] * 7)
        raw = {245: west, 246: east}
        m = G.MARGIN_CELLS
        a = G.screen_window(245, raw, {(1, 0): 246}, m)
        b = G.screen_window(246, raw, {(-1, 0): 245}, m)
        # the band above the screens, the last m columns of 245's window = the first m columns of 246's own part
        for k in set(a) | set(b):
            za = a.get(k, np.zeros_like(a['MeadowTurf']))[:m, m + W:]
            zb = b.get(k, np.zeros_like(b['MeadowTurf']))[:m, m:2 * m]
            self.assertTrue(np.array_equal(za, zb), k)


class OwnLayersKeptTests(unittest.TestCase):
    def test_an_own_layer_with_a_relative_is_not_merged_before_a_neighbours_sliver(self):
        # 452: DrySand (own, has WetSand as family) must not merge while the neighbour-only CobbleStreet sliver exists
        big, small = np.full((4, 4), 10.0), np.full((4, 4), 0.5)
        w = {'MeadowTurf': big, 'DrySand': np.full((4, 4), 2.0), 'WetSand': big, 'ShingleBeach': big, 'CobbleStreet': small}
        out, merged, dropped = fold_terrain_layers(w, keep={'MeadowTurf': 3, 'DrySand': 2, 'WetSand': 3, 'ShingleBeach': 3, 'CobbleStreet': 1})
        self.assertIn('DrySand', out)
        self.assertEqual(set(dict(merged, **dropped)), {'CobbleStreet'})

    def test_no_screen_loses_an_own_layer_it_had_room_for(self):
        """Over every screen of the committed ground_classes.json: a screen whose own tile classes map to four layers or
        fewer draws every one of them (none merged or dropped), and its layers include all of them. (A layer that only
        comes from the colour split of a transition tile may fold.)"""
        import json
        facts = json.loads((PROJECT / 'Content/Dink/Data/Environment/ground_classes.json').read_text())['screens']
        checked = 0
        for n, f in facts.items():
            if f.get('outline') != 'natural':
                continue
            own = {f['layer_of'][c] for c, k in f.get('classes', {}).items() if k and c in f.get('layer_of', {}) and f['layer_of'][c] != '@surroundings'}
            own |= set(f.get('surroundings') or {})
            if len(own) > 4:
                continue
            checked += 1
            lost = set(f.get('merged') or {}) | set(f.get('dropped') or {})
            self.assertFalse(own & lost, (n, f.get('merged'), f.get('dropped')))
            self.assertTrue(own <= set(f['layers']), (n, sorted(own - set(f['layers']))))
        self.assertGreater(checked, 400)


class EdgeAlignedTests(unittest.TestCase):
    def test_edge_texels_sit_on_the_screen_edge(self):
        # each cell holds the position of its centre, in cells from the screen's west edge (3 cells of margin)
        window = np.tile(np.arange(W + 6, dtype=float) - 3 + 0.5, (H + 6, 1))
        out = G.edge_aligned(window, 3)
        self.assertAlmostEqual(float(out[0, 0]), 0.0, places=6)
        self.assertAlmostEqual(float(out[0, -1]), float(W), places=6)

    def test_an_unsmoothed_screen_keeps_its_layers(self):
        raw = tiles(PATCHES)
        out = G.edge_aligned_own(raw)
        self.assertEqual(set(out), set(raw))
        self.assertTrue(np.allclose(sum(out.values()), 1.0))


if __name__ == '__main__':
    unittest.main()


L_TURN = ['............', '..d.........', '..d.........', '..d.........', '..dddddd....', '............', '............', '............']
S_TURN = ['............', '.ddd........', '...d........', '...d........', '...ddddd....', '.......d....', '.......ddd..', '............']
TWO_PATHS = ['............', '..d.d.......', '..d.d.......', '..d.d.......', '..d.d.......', '............', '............', '............']


class ConnectivityTests(unittest.TestCase):
    """Owner review of 16 Nov 2026: a one-tile path that turns must stay one path; two kept apart stay apart."""

    def path_parts(self, pattern, n):
        out = G.smooth_screen_layers(n, {n: tiles(pattern)}, {})
        return G.components(winner(out) == 'EarthPath')

    def test_one_tile_l_and_s_turns_stay_one_path(self):
        for pattern in (L_TURN, S_TURN):
            for n in (245, 341, 430, 694):        # several noise positions on the global map
                lab = self.path_parts(pattern, n)
                self.assertEqual(len(np.unique(lab[lab >= 0])), 1, (pattern, n))

    def test_two_paths_one_tile_apart_stay_two(self):
        for n in (245, 341, 430, 694):
            lab = self.path_parts(TWO_PATHS, n)
            self.assertEqual(len(np.unique(lab[lab >= 0])), 2, n)

    def test_report_counts_faults_before_and_after(self):
        report = {}
        for n in range(240, 260):
            G.smooth_screen_layers(n, {n: tiles(S_TURN)}, {}, report=report)
        self.assertEqual(report.get('split', 0), 0)
        self.assertEqual(report.get('merged', 0), 0)
        self.assertIn('split_before', report)

    def test_neck_stays_inside_the_1997_path(self):
        raw = tiles(S_TURN)
        src = raw['EarthPath'] > 0.5
        neck = G.dilate(G.skeleton(src), G.NECK_RADIUS_CELLS) & src
        self.assertTrue(neck.any())
        self.assertEqual(len(np.unique(G.components(neck)[neck])), 1)

    def test_path_on_transition_tiles_stays_one_path(self):
        # 341: the 1997 path is drawn on transition tiles whose colour split gives the path only 40 % of the tile
        raw = tiles(L_TURN)
        path = raw['EarthPath'] * 0.4
        raw = {'EarthPath': path, 'MeadowTurf': 1.0 - path}
        for n in (245, 341):
            lab = G.components(winner(G.smooth_screen_layers(n, {n: raw}, {})) == 'EarthPath')
            self.assertEqual(len(np.unique(lab[lab >= 0])), 1, n)


class SharedMaskTests(unittest.TestCase):
    def test_different_channels_preserve_both_winners_and_all_shore_alpha(self):
        names = {1: ['grass', 'earth'], 2: ['rock', 'grass', 'sand', 'earth']}
        a = np.full((4, 4, 4), (255, 0, 0, 88), dtype=np.uint8)
        b = np.full((4, 4, 4), (0, 0, 0, 172), dtype=np.uint8)
        changes = G.share_mask_borders({1: a, 2: b}, names, {1: {(1, 0): 2}, 2: {}})
        self.assertEqual(changes, 4)
        self.assertTrue(np.all(a[:, -1, 0] > a[:, -1, 1]))
        self.assertTrue(np.all(b[:, 0, 1] < 255 - b[:, 0, 1]))
        self.assertTrue(np.all(np.abs(a[:, -1, 0].astype(int) - b[:, 0, 1]) <= 3))
        self.assertTrue(np.all(a[:, :-1, 0] == 255))
        self.assertTrue(np.all(a[:, :, 3] == 88) and np.all(b[:, :, 3] == 172))

    def test_four_way_corner_is_order_independent(self):
        neighbours = {1: {(1, 0): 2, (0, 1): 33}, 2: {(0, 1): 34}, 33: {(1, 0): 34}, 34: {}}
        names = {n: ['soil', 'grass'] for n in neighbours}

        def run(order):
            masks = {n: np.full((3, 3, 4), (n * 5, 255 - n * 5, 0, 255), np.uint8) for n in order}
            G.share_mask_borders(masks, names, neighbours)
            return [int(masks[n][y, x, 0]) for n, y, x in [(1, 2, 2), (2, 2, 0), (33, 0, 2), (34, 0, 0)]]

        result = run(neighbours)
        self.assertEqual(result, run(reversed(neighbours)))
        self.assertLessEqual(max(result) - min(result), 3)
        self.assertLess(result[0], 128)
        self.assertGreater(result[-1], 127)

    def test_unrepresentable_layer_or_separated_screens_leave_mask_alone(self):
        for edge, right in (({(1, 0): 2}, 'ice'), ({}, 'rock')):
            a = np.full((4, 4, 4), (255, 0, 0, 0), dtype=np.uint8)
            b = np.full((4, 4, 4), (0, 255, 0, 0), dtype=np.uint8)
            self.assertEqual(G.share_mask_borders({1: a, 2: b}, {1: ['grass', 'rock'], 2: ['grass', right]},
                                                  {1: edge, 2: {}}), 0)

    def test_shore_can_use_a_free_channel_but_never_evict_a_layer(self):
        for count in (1, 2, 3, 4):
            names = {1: ['grass', 'sand'], 2: ['grass', 'path', 'rock', 'snow'][:count]}
            a = np.full((4, 4, 4), (0, 255, 0, 0), np.uint8)
            b = np.full((4, 4, 4), (255, 0, 0, 190), np.uint8)
            original = b.copy()
            changes = G.share_mask_borders({1: a, 2: b}, names, {1: {(0, 1): 2}, 2: {}}, bed='sand')
            if count == 4:
                self.assertEqual(changes, 0)
                self.assertNotIn('sand', names[2])
                np.testing.assert_array_equal(original, b)
                continue
            self.assertEqual(changes, 4)
            self.assertEqual(names[2][count], 'sand')
            self.assertTrue(np.all(a[-1, :, 1] == 129))
            self.assertTrue(np.all(b[0, :, 0] == 129))
            self.assertTrue(np.all(b[:, :, 3] == 190))
            np.testing.assert_array_equal(original[1:], b[1:])
            self.assertEqual(G.share_mask_borders({1: a, 2: b}, names, {1: {(0, 1): 2}, 2: {}}, bed='sand'), 0)

    def test_forest_cover_uses_implicit_layer_and_excludes_water(self):
        import base64
        from export_import_bundle import ground_cover

        def forest_floor_cover(pixels, names, water=None):
            return ground_cover(pixels, names, 'ForestFloor', water, minimum=96)

        pixels = np.full((4, 4, 4), (0, 0, 0, 137), np.uint8)
        pixels[2:, :, :3] = (80, 100, 75)
        water = np.zeros((4, 4), bool)
        water[0, 2:] = True
        order = ['rock', 'grass', 'path', 'ForestFloor']
        self.assertEqual(list(base64.b64decode(forest_floor_cover(pixels, order, water))), [255, 128, 0, 0])
        self.assertIsNone(forest_floor_cover(pixels, order, np.ones_like(water)))
        pixels[:, :, 0] = 5
        self.assertIsNone(forest_floor_cover(pixels, ['ForestFloor', 'grass']))

    def test_shipped_woodland_matches_terrain_and_uses_installed_assets(self):
        import base64
        import json
        content = PROJECT / 'Content'
        env = content / 'Dink/Data/Environment'
        cover = json.loads((env / 'layer_cover.json').read_text())
        classes = json.loads((env / 'ground_classes.json').read_text())['screens']
        self.assertIn('312', cover['woodland'])
        self.assertNotIn('471', cover['woodland'])
        for n, encoded in cover['woodland'].items():
            self.assertIn('ForestFloor', classes[n]['layers'])
            self.assertEqual(len(base64.b64decode(encoded, validate=True)), cover['w'] * cover['h'])
        forest = json.loads((env / 'environment.json').read_text())['forest']
        for role in ('ferns', 'mushrooms', 'litter', 'herbs'):
            self.assertTrue(forest[role])
            for path in forest[role]:
                asset = path.split('.')[0].removeprefix('/Game/') + '.uasset'
                self.assertTrue((content / asset).is_file(), path)

    def test_full_palettes_feather_on_own_side_and_leave_interior_intact(self):
        names = {1: ['path', 'cliff', 'forest', 'meadow'], 2: ['meadow', 'rocky', 'wet', 'cliff']}
        masks = {1: np.full((24, 16, 4), (0, 0, 0, 99), np.uint8),
                 2: np.full((24, 16, 4), (0, 255, 0, 197), np.uint8)}
        masks[2][8, 1] = (0, 0, 255, 77)  # a stream bed crossing the blend
        before = masks[2].copy()
        neighbours = {1: {(1, 0): 2}, 2: {}}
        changes = G.share_mask_borders(masks, names, neighbours, bed='wet', meadow='meadow')
        self.assertEqual(changes, 24)
        self.assertEqual(names[2], ['meadow', 'rocky', 'wet', 'cliff'])
        self.assertTrue(np.all(masks[2][:, 0, 0] == 255))
        self.assertTrue(np.all(masks[1][:, -1, :3] == 0))
        self.assertGreater(len(np.unique(masks[2][1:-1, 1, 0])), 3)
        np.testing.assert_array_equal(masks[2][8, 1:], before[8, 1:])
        np.testing.assert_array_equal(masks[2][:, 4:], before[:, 4:])
        np.testing.assert_array_equal(masks[2][:, :, 3], before[:, :, 3])
        self.assertEqual(G.share_mask_borders(masks, names, neighbours, bed='wet', meadow='meadow'), 0)

    def test_incompatible_corner_never_paints_a_new_road(self):
        names = {1: ['stone', 'meadow', 'road', 'snow'], 2: ['forest', 'meadow', 'rock', 'road'],
                 33: ['cliff', 'meadow', 'road', 'rock'], 34: ['wet', 'rock', 'road', 'meadow']}
        neighbours = {1: {(1, 0): 2, (0, 1): 33}, 2: {(0, 1): 34}, 33: {(1, 0): 34}, 34: {}}
        def run(order):
            masks = {n: np.full((10, 12, 4), (255, 0, 0, n), np.uint8) for n in order}
            G.share_mask_borders(masks, names, neighbours, meadow='meadow')
            for n, y, x in [(1, -1, -1), (2, -1, 0), (33, 0, -1), (34, 0, 0)]:
                pixel = masks[n][y, x]
                self.assertEqual(int(pixel[3]), n)
                self.assertEqual(int(pixel[1] if n != 34 else 255 - int(pixel[:3].sum())), 255)
                rgb = masks[n][:, :, :3].astype(int)
                weights = np.dstack((rgb, 255 - rgb.sum(axis=2)))
                self.assertFalse(weights[:, :, names[n].index('road')].any())
            return np.stack([masks[n] for n in sorted(masks)])
        np.testing.assert_array_equal(run(names), run(reversed(names)))

    def test_shore_distance_keeps_wet_dry_decisions_and_unpaired_edges(self):
        names = {n: ['meadow'] for n in (1, 2, 33, 34)}
        neighbours = {1: {(1, 0): 2, (0, 1): 33}, 2: {(0, 1): 34}, 33: {(1, 0): 34}, 34: {}}
        masks = {n: np.full((4, 4, 4), (255, 0, 0, a), np.uint8)
                 for n, a in zip(names, (0, 100, 171, 255))}
        old = {n: m.copy() for n, m in masks.items()}
        G.share_mask_borders(masks, names, neighbours, align_shore=True)
        for n, m in masks.items():
            np.testing.assert_array_equal(old[n][:, :, 3] >= 128, m[:, :, 3] >= 128)
            np.testing.assert_array_equal(old[n][1:-1, 1:-1], m[1:-1, 1:-1])
            np.testing.assert_array_equal(old[n][:, :, :3], m[:, :, :3])
        self.assertEqual(masks[1][1, -1, 3], 50)
        self.assertEqual(masks[2][1, 0, 3], 50)
        self.assertEqual(masks[1][0, 0, 3], 0)
        self.assertEqual([masks[n][y, x, 3] for n, y, x in [(1, -1, -1), (2, -1, 0), (33, 0, -1), (34, 0, 0)]],
                         [127, 127, 128, 128])


class ScreeTests(unittest.TestCase):
    corners = dict(nw=[0,0],ne=[60,0],sw=[1,40],se=[59,40])
    piece = dict(px=[300,200],yaw=0.,scale=[2.,.45,.65])

    def test_falloff_respects_rotated_footprint(self):
        for angle,across,along in [(0,(36,48),(32,52)),(90,(32,52),(36,48))]:
            layers = dict(Snow=np.zeros((H,W)),GraniteScree=np.full((H,W),.9),Ice=np.full((H,W),.1))
            G.settle_scree(layers,112,self.corners,[dict(self.piece,yaw=angle)])
            np.testing.assert_allclose(sum(layers.values()),1.)
            np.testing.assert_array_equal(layers['Ice'],np.full((H,W),.1))
            self.assertGreater(layers['Snow'][across],.25)
            self.assertLess(layers['Snow'][along],.03)
            self.assertEqual(layers['GraniteScree'][32,48],.9)

    def test_unchanged_without_visible_stone_and_away_from_scree(self):
        layers = dict(RockyGrass=np.full((H,W),.25),GraniteScree=np.full((H,W),.75))
        layers['GraniteScree'][:5,:] = 0.
        G.settle_scree(layers,496,self.corners,[])
        self.assertTrue((layers['RockyGrass']==.25).all())
        G.settle_scree(layers,496,self.corners,[self.piece])
        self.assertTrue((layers['RockyGrass'][:5,:]==.25).all())
        self.assertGreater(layers['RockyGrass'][15,26],.4)
        np.testing.assert_allclose(sum(layers.values())[5:],1.)

    def test_scree_folds_into_rock_when_four_channels_full(self):
        weights = {k:np.full((H,W),i+1.) for i,k in enumerate(
            ('GraniteScree','EarthPath','CliffRock','WetSand','MeadowTurf'))}
        out,merged,dropped = fold_terrain_layers(weights)
        self.assertEqual(merged,{'GraniteScree':'CliffRock'})
        self.assertFalse(dropped)
        self.assertEqual(set(out),set(weights)-{'GraniteScree'})

    def test_two_kinds_of_rock_can_share_a_four_layer_map(self):
        # Cliff on the short bank versus one extending across a third of the map.
        for size,fold in ((.06,{'CliffRock':'GraniteScree'}),(.36,{'RockyGrass':'MeadowTurf'})):
            raw = dict(GraniteScree=.02,RockyGrass=.14,CliffRock=size,EarthPath=.11,MeadowTurf=.73-size)
            weights = {k:np.full((H,W),v) for k,v in raw.items()}
            out,merged,dropped = fold_terrain_layers(weights,keep={k:3 for k in raw})
            self.assertEqual(merged,fold)
            self.assertFalse(dropped)
            self.assertIn('GraniteScree',out)
            np.testing.assert_allclose(sum(out.values()),1.)

    def test_neighbour_bleed_cannot_steal_a_channel(self):
        weights = {k:np.full((H,W),v) for k,v in dict(GraniteScree=.02,RockyGrass=.14,CliffRock=.07,
                                                       EarthPath=.11,MeadowTurf=.66).items()}
        priority = {k:3 for k in weights}
        priority['GraniteScree'] = 1
        out,merged,dropped = fold_terrain_layers(weights,keep=priority)
        self.assertEqual(merged,{'GraniteScree':'CliffRock'})
        self.assertIn('CliffRock',out)
        self.assertFalse(dropped)

    def test_bank_and_meadow_boundaries_are_preserved(self):
        shore = np.ones((H,W))
        shore[:12,:] = 207/255
        for turf in ('RockyGrass','MeadowTurf'):
            layers = {turf:np.full((H,W),.25),'GraniteScree':np.full((H,W),.75)}
            G.settle_scree(layers,596,self.corners,[self.piece],shore)
            self.assertTrue((layers[turf][:12]==.25).all())
            self.assertTrue((layers[turf][12:]>.25).any())
            if turf=='MeadowTurf':
                self.assertTrue((layers['GraniteScree']>layers[turf]).all())
