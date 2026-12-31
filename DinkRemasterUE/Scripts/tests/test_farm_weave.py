"""Inspect both FBXs and the actual FarmWeave bindings on screens 1 and 439."""
from copy import deepcopy
import json
from pathlib import Path
import struct
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path[:0] = [str(ROOT / 'Scripts'), str(ROOT / 'Scripts/tests')]
from test_dining_oak import geometry, vertices
import fit_farm_weave as weave

KIT = ROOT / 'SourceAssets/Art/Stonebrook/Refinements/FarmWeave'
ART = ROOT / 'Content/Dink/Data/Art'
SACK, BASKET = weave.SACK, weave.BASKET


class FarmWeave(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.spec = json.loads((KIT/'art_manifest.json').read_text())['assets']
        cls.meshes = {name: geometry(KIT/row['fbx']) for name, row in cls.spec.items()}
        cls.home = json.loads((ART/'stonebrook.json').read_text())
        cls.yard = json.loads((ART/'stonebrook_exterior.json').read_text())

    def test_reference_bounds_and_hulls(self):
        self.assertEqual(set(self.meshes), {SACK, BASKET})
        for name, current in self.meshes.items():
            source = weave.PREVIOUS[name]
            directory = KIT.parent / source
            if name == SACK:
                directory /= 'ExportIteration'
            old = geometry(directory/'Export/Game/Dink/Props/Stonebrook'/source/(name+'.fbx'))
            self.assertEqual(old.keys(), current.keys())
            self.assertEqual(len(old), 2)
            for key, g in current.items():
                if key == name:
                    for op in [np.min, np.max]:
                        np.testing.assert_allclose(op(vertices(g), 0), op(vertices(old[key]), 0), atol=1e-6)
                    self.assertAlmostEqual(vertices(g)[:, 2].min(), 0)
                else:
                    self.assertTrue(key.startswith('UCX_'+name))
                    np.testing.assert_array_equal(vertices(g), vertices(old[key]))

    def test_cloth_and_cane(self):
        for name, meshes in self.meshes.items():
            g = meshes[name]
            idx = np.array(g.first('PolygonVertexIndex').props[0]).reshape(-1, 3)
            self.assertEqual(len(idx), self.spec[name]['triangles'])
            self.assertLess(len(idx), 20000)
            self.assertTrue((idx[:, :2] >= 0).all() and (idx[:, 2] < 0).all())
            idx[:, 2] = ~idx[:, 2]
            points = vertices(g)[idx] * 1000
            a, b = points[:, 1]-points[:, 0], points[:, 2]-points[:, 0]
            self.assertGreater(np.linalg.norm(np.cross(a, b), axis=1).min(), .02)
            layer = g.first('LayerElementUV')
            uv = np.asarray(layer.first('UV').props[0]).reshape(-1, 2)
            coords = uv[np.asarray(layer.first('UVIndex').props[0]).reshape(-1, 3)]
            self.assertEqual(len(coords), len(points))
            self.assertGreater(np.abs(np.linalg.det(coords[:, 1:]-coords[:, :1])).min(), 1e-9)
            colors = np.asarray(g.first('LayerElementColor').first('Colors').props[0]).reshape(-1,4)
            self.assertTrue((colors[:, 1] == 0).all() and (colors[:, 3] == 1).all())
            self.assertGreater(np.ptp(colors[:, 0]), .3)
            slots = np.asarray(g.first('LayerElementMaterial').first('Materials').props[0])
            self.assertEqual(set(slots), set(range(len(self.spec[name]['materials']))))
            if name == SACK:
                stripes = points[slots == 1, :, 2]
                self.assertGreater(stripes.max(), 700)
                self.assertLess(stripes.min(), 130)
            else:
                # The fibres run in V. Edges following the upper and lower
                # margins of the broad picks must follow V, never cross it.
                edges = np.roll(points, -1, axis=1)-points
                delta = np.roll(coords, -1, axis=1)-coords
                z = points[:, :, 2]
                picks = ((slots[:, None] == 0) & (np.ptp(z, axis=1)[:, None] > 20) &
                         (z > 70) & (z < 390) &
                         (np.abs(edges[:, :, 2]) < 3) & (np.linalg.norm(edges, axis=2) > 20))
                self.assertGreater(picks.sum(), 1000)
                self.assertLess(np.abs(delta[picks][:,0]).max(), 1e-5)

    def test_packages_and_map_sets(self):
        self.assertEqual(self.spec[SACK]['families'], ['422 items/paper/paper-'])
        self.assertEqual(self.spec[SACK]['reference_frames'], [12])
        self.assertEqual(self.spec[BASKET]['families'], ['basket_wicker'])
        for name,row in self.spec.items():
            self.assertEqual(row['content_path'], weave.DEST+name)
            package = ROOT/'Content'/(row['content_path'][6:]+'.uasset')
            data = package.read_bytes()
            for slot in row['materials']:
                self.assertIn(('/Game/Dink/Photoreal/Props/'+slot).encode(), data)
            sets = ['Thatch','Hessian'] if name == SACK else ['Thatch']
            for group in sets:
                for suffix in ('BC','N','ORM'):
                    key = f'T_Terrain_{group}_{suffix}'
                    tile = KIT / row['textures'][key]
                    self.assertEqual(tile.stem, key)
                    with tile.open('rb') as f:
                        self.assertEqual(struct.unpack('>II', f.read(24)[16:]), (2048,2048))

    def test_only_the_five_bindings(self):
        source = json.dumps([self.home, self.yard])
        self.assertEqual(source.count(weave.DEST), 5)
        for name, kit in weave.PREVIOUS.items():
            source = source.replace(weave.DEST+name, weave.BASE+kit+'/'+name)
        previous = json.loads(source)
        for _ in range(2):
            weave.install(*previous)
            self.assertEqual(previous, [self.home, self.yard])

    def test_invalid_fit_leaves_both_maps_untouched(self):
        for case in ('origin','blocker','duplicate','mesh','dimensions','screen'):
            home, yard = deepcopy([self.home, self.yard])
            outside = next(r for r in yard['replacements'] if r['origin']=='S439_P45')
            # Exercise validation from the prior state, including failures on the second map.
            for row in home['assets'] + home['replacements']:
                row['mesh'] = row['mesh'].replace(weave.DEST+SACK, weave.BASE+weave.PREVIOUS[SACK]+'/'+SACK)
            if case == 'origin':
                outside['origin'] = 'S439_P46'
            elif case == 'blocker':
                outside['mesh'] = outside['visual_mesh']
            elif case == 'duplicate':
                yard['replacements'].append(dict(outside))
            elif case == 'mesh':
                outside['visual_mesh'] = '/Game/Other.'+SACK
            elif case == 'dimensions':
                next(r for r in home['assets'] if r['mesh'].endswith('.'+SACK))['expected_size_cm'][2] += 1
            else:
                home['screen'] = 2
            before = deepcopy([home, yard])
            with self.subTest(case=case), self.assertRaises(ValueError):
                weave.install(home, yard)
            self.assertEqual([home, yard], before)
