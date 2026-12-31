"""Source, runtime and import contracts for the four shrub pictures."""
import ast
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
VEG = ROOT / 'SourceAssets/Art/PhotorealPass/Vegetation'
ART = ROOT / 'Content/Dink/Data/Art'


def read(path):
    return json.loads(path.read_text())


class Shrubs(unittest.TestCase):
    def setUp(self):
        self.assets = {a['name']: a for a in read(VEG / 'manifest.json')['assets']
                       if a['name'].startswith('SM_Veg_Bush_')}

    def test_prop_sizes(self):
        profiles = next(ast.literal_eval(n.value) for n in ast.parse((VEG / 'src/veg_bush.py').read_text()).body
                        if isinstance(n, ast.Assign) and any(getattr(t, 'id', '') == 'PROFILES' for t in n.targets))
        self.assertEqual(set(profiles), set(self.assets))
        self.assertEqual(len(self.assets), 4)
        for name, a in self.assets.items():
            self.assertEqual(a['dimensions_m'], list(profiles[name]))
            self.assertEqual(a['pivot'], 'base_center')
            self.assertEqual(a['materials'], ['MI_Veg_DarkBark', 'MI_Veg_Shrub'])
            self.assertEqual([l['lod'] for l in a['lods']], [0, 1, 2])
            near, middle, far = [l['triangles'] for l in a['lods']]
            self.assertEqual(a['lod0_triangles'], near)
            self.assertTrue(8000 >= near > middle > far > 0)
            for level in a['lods']:
                self.assertFalse(level['issues'])
                self.assertEqual((VEG / level['fbx']).read_bytes()[:18], b'Kaydara FBX Binary')
        sizes = {a['families'][0]: a['dimensions_m'] for a in self.assets.values()}
        self.assertLess(sizes['bush_round_medium'][2], sizes['bush_small'][2])
        self.assertEqual(max(sizes, key=lambda k: sizes[k][2]), 'bush_round_large')
        self.assertEqual(max(sizes, key=lambda k: sizes[k][0]), 'bush_wide')

    def test_all_shapes_use_the_installed_shrub_atlas(self):
        source = (ROOT / 'Scripts/import_photoreal_art.py').read_text()
        canopy = next(n.value for n in ast.parse(source).body if isinstance(n, ast.Assign)
                      and any(getattr(t, 'id', '') == 'CANOPY' for t in n.targets))
        self.assertIn('MI_Veg_Shrub', [k.value for k in canopy.keys])
        materials = read(VEG / 'manifest.json')['materials']
        self.assertEqual(materials['MI_Veg_Shrub']['maps'], ['BC', 'N', 'ORM', 'SSS'])
        self.assertIn('| `MI_Veg_Shrub` |', (ROOT / 'SourceAssets/Art/ART_STANDARD.md').read_text())
        for mat in ['MI_Veg_Shrub', *self.assets]:
            path = ROOT / 'Content/Dink/Photoreal/Vegetation' / (mat + '.uasset')
            self.assertEqual(path.read_bytes()[:4], bytes.fromhex('c1832a9e'))

    def test_family_bindings(self):
        families = read(ART / 'families.json')['families']
        for name, asset in self.assets.items():
            family, = asset['families']
            row, = [f for f in families if f['family'] == family]
            self.assertTrue(row['mesh'].endswith('/' + name + '.' + name))
            self.assertEqual(row.get('scripted', False), family != 'bush_wide')
            self.assertEqual(row['fit'], 'none')
            self.assertFalse(row['yaw_from_sprite'])
            self.assertEqual(row.get('anchor', 'card'), 'card' if family == 'bush_round_medium' else 'hardbox')

    def test_distance_budget(self):
        for name, asset in self.assets.items():
            near, middle, far = (row['triangles'] for row in asset['lods'])
            self.assertLess(middle, near / 2, name)
            self.assertLess(far, near / 7, name)

    def test_distance_views(self):
        route = (ROOT / 'Scripts/PhotorealQA/shrubs.txt').read_text()
        shots = [Path(line).name for line in route.splitlines() if line.startswith('shot ')]
        self.assertEqual(len(shots), len(set(shots)))
        for frame in range(1, 5):
            for angle in ('lod', 'east', 'south', 'ne', 'nw'):
                for level in range(3):
                    name = f'f{frame}{angle}{level}.png'
                    self.assertIn(name, shots)
                    self.assertEqual(route.split(name)[0].rsplit('r.ForceLOD ', 1)[1].split()[0], str(level))
        self.assertEqual(route.rsplit('r.ForceLOD ', 1)[1].split()[0], '-1')
