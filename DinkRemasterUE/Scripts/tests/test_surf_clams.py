"""Check the delivered sequence 92 clam geometry, family and survey coverage."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts/PhotorealQA'))
import check_surf_clams as clams


class SurfClams(unittest.TestCase):
    def test_surfaces(self):
        clams.exports()

    def test_placement_variants(self):
        families = json.loads((ROOT/'Content/Dink/Data/Art/families.json').read_text())['families']
        family, = [row for row in families if row['family']=='seashell_clam']
        self.assertEqual((family['fit'],family['scale'],family['yaw_from_sprite']),('none',1.5,False))
        meshes = [family['mesh'],*family['variants']]
        self.assertEqual([p.rsplit('.',1)[1] for p in meshes], [clams.PREFIX+k for k in 'ABC'])
        for name in meshes:
            path = ROOT/'Content'/(name.split('.')[0].removeprefix('/Game/')+'.uasset')
            self.assertIn(b'MI_Scatter_Clam',path.read_bytes())
        groups = clams.placements()
        self.assertEqual(Counter(clams.variant(row['id']) for rows in groups.values() for row in rows),
                         {'A':25,'B':26,'C':15})
        for site,letters in clams.SITES.items():
            self.assertEqual(sorted(clams.variant(p['id']) for p in groups[site]),list(letters))

    def test_route(self):
        lines = clams.survey_route().splitlines()
        self.assertEqual([s for s in lines if s.startswith('r.ForceLOD')],['r.ForceLOD 0','r.ForceLOD 1','r.ForceLOD -1']*3)
        self.assertEqual(lines[-1],'quit')
        self.assertEqual(lines.count('quit'),1)
        self.assertCountEqual([int(s.split()[1]) for s in lines if s.startswith('dink.Goto ')],clams.placements().keys())
        self.assertEqual(len({s for s in lines if s.startswith('shot ')}),66)
        for n in (352,484,487,720,743):
            self.assertNotIn(f'dink.Goto {n} 300 200', lines)
        for letter in 'ABC':
            for level in (0,1):
                self.assertIn(f'shot <PROJECT>/Saved/SurfClams/{letter}{level}.png',lines)
        self.assertEqual(len({s for s in lines if s.startswith('dink.SceneAudit ')}),48)
