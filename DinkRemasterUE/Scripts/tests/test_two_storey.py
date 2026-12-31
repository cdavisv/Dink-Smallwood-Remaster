"""The front and rear drawings in Kernsin describe a single two-storey building."""
import json
from pathlib import Path
import unittest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT / 'SourceAssets/Art/Stonebrook440'
GAME = ROOT / 'Content/Dink'
HOUSE = '/Game/Dink/Kits/Stonebrook440/SM_House_Stonebrook_TwoStorey_01'


class TwoStorey(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.screens = json.loads((GAME / 'Data/Art/structure_sets.json').read_text())['screens']
        cls.homes = [(screen, house, module)
                     for screen, row in cls.screens.items() for house in row['houses']
                     for module in house['modules'] if module['mesh'] == HOUSE]

    def test_shared_building(self):
        self.assertEqual(sorted(screen for screen, _, _ in self.homes), ['440', '500', '618'])
        for screen, _, module in self.homes:
            self.assertEqual(module['scale'], [-1 if screen == '500' else 1, 1, 1])
        rear = self.screens['586']
        drawing, = [h for h in rear['houses'] if 'S586_P04' in h['hide']]
        _, owner, _ = next(item for item in self.homes if item[0] == '618')
        self.assertEqual(drawing['modules'], [])
        self.assertEqual(drawing['twin_of'], owner['id'])
        self.assertEqual(rear['stands_for']['S586_P04'], owner['id'])
        self.assertIn('S618_P02', owner['hide'])
        self.assertEqual(owner['door'], 'S618_P11')
        self.assertEqual(self.screens['618']['stands_for'][owner['door']], owner['id'])

    def test_kernsin_threshold(self):
        _, home, body = next(item for item in self.homes if item[0] == '618')
        warps = json.loads((ROOT / 'ImportData/warps.json').read_text())['warps']
        door, = [warp for warp in warps if warp['placement'] == home['door']]
        self.assertEqual((door['src_screen'], door['dst_screen']), (618, 130))
        screens = json.loads((ROOT / 'ImportData/screens.json').read_text())['screens']
        corners = next(row['corners'] for row in screens if row['screen'] == 618)
        u, v = body['px'][0]/600, body['px'][1]/400
        weights = dict(nw=(1-u)*(1-v), ne=u*(1-v), sw=(1-u)*v, se=u*v)
        # In house440.py the centred stone sill is 1.73 m west of the pivot.
        self.assertEqual(body['yaw'], 0.)
        for i, sill in enumerate((-1.73, 4.25)):
            centre = sum(corners[key][i]*weight for key, weight in weights.items())
            step = centre + body['offset_cm'][i]/100 + sill
            a, b = door['trigger_quad'][2:]
            lip = (a[i]+b[i])/2
            if i == 0:
                self.assertLess(abs(step-lip), .06)
            else:
                self.assertTrue(.4 < lip-step < .7)

    def test_installed_surfaces(self):
        assets = json.loads((KIT / 'art_manifest.json').read_text())
        mesh = assets['assets'][HOUSE.rsplit('/', 1)[-1]]
        shared = {'Thatch': 'T_Terrain_Thatch_', 'Rubble': 'T_Terrain_FieldBoulder_',
                  'WeatheredOak': 'T_Shared_OakLonggrain2m_', 'LeadedGlass': None}
        for name, extra in shared.items():
            material = 'MI_S440_' + name
            self.assertIn(material, mesh['materials'])
            maps = assets['materials'][material]['textures']
            self.assertEqual(set(maps), {'BC', 'N', 'ORM'})
            for source in maps.values():
                self.assertTrue((KIT / source).is_file(), source)
            package = (GAME / 'Materials/Stonebrook440' / (material+'.uasset')).read_bytes()
            if package.startswith(b'version https://git-lfs.github.com'):
                self.skipTest('Material readback needs the installed LFS packages')
            for suffix in maps:
                self.assertIn(('T_S440_'+name+'_'+suffix).encode(), package)
                if extra:
                    self.assertIn((extra+suffix).encode(), package)
