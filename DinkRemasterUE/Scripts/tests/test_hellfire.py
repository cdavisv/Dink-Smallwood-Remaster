"""Source and map checks for Hellfire and the recessed Stonebrook dragon."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
DATA = ROOT/'Content/Dink/Data'
KITS = ROOT/'SourceAssets/Art/PhotorealPass'
ROOMS = json.loads((DATA/'Art/structure_sets.json').read_text())['screens']
LIGHT = json.loads((DATA/'Environment/environment.json').read_text())['indoor']['dungeon']


def modules(room, kind):
    house, = (h for h in ROOMS[str(room)]['houses'] if h['kind']==kind)
    return house['modules']


class HellfireTests(unittest.TestCase):
    def test_production_kit(self):
        paths = {m['mesh'] for n in (85,86) for m in modules(n,'basalt')}
        for kit in ('Basalt','Lava'):
            folder = KITS / kit
            spec = json.loads((folder/'manifest.json').read_text())
            self.assertEqual(len(spec['modules']), 6 if kit=='Basalt' else 2)
            for row in spec['modules']:
                name = row['name']
                self.assertIn('/Game/Dink/Photoreal/Structures/'+name, paths)
                self.assertTrue((folder/row['fbx']).is_file())
                self.assertTrue((folder/row['source_blend']).is_file())
                self.assertTrue((ROOT/'Content/Dink/Photoreal/Structures'/(name+'.uasset')).is_file())
                self.assertEqual(row['open_edges'], 0)
                self.assertEqual(row['collision_hulls'], 0)
                self.assertEqual(row.get('camera_hull', False), name.startswith(('SM_Basalt_Wall_', 'SM_Basalt_Stack')))
                a,b,c = [row[f'lod{i}_triangles'] for i in range(3)]
                self.assertTrue((20000 if kit=='Lava' else 8000) >= a > b > c > 0, name)
                mat, = row['materials']
                self.assertIn(mat, spec['integration']['materials'])

    def test_no_placement_or_warp_replacement(self):
        self.assertEqual(ROOMS['85']['stands_for'], {'S085_P01':'S85_shaft1'})
        self.assertFalse(ROOMS['86']['stands_for'])
        for n in (85,86):
            mods = modules(n,'basalt')
            counts = Counter(m['mesh'].split('/')[-1] for m in mods)
            self.assertEqual(counts[f'SM_Lava_Flow_{n}'], 1)
            self.assertEqual(counts['SM_Basalt_Vault'], 6)
            self.assertEqual(sum(v for k,v in counts.items() if k.startswith('SM_Basalt_Wall')), 21)
            self.assertGreater(counts['SM_Veg_GrassPatch_Dry_01'], 0)
            self.assertEqual(len(LIGHT['lava_px'][str(n)]), 7)
            for m in mods:
                if 'Basalt_Wall' in m['mesh']:
                    self.assertLess(m['offset_cm'][2]+980*m['scale'][2], LIGHT['lava_roof_cm'])
                if n==86 and 'GrassPatch' in m['mesh']:
                    x,y = m['px']
                    self.assertGreaterEqual((x-325)**2+(y-223)**2, 34**2)

    @unittest.skipUnless((ROOT/'ImportData/collision.json').is_file(), 'Map bundle unavailable')
    def test_full_rock_bounds_clear_reachable_ground(self):
        from PhotorealQA import structure_walk_check as walk
        bundle = ROOT/'ImportData'
        screens = json.loads((bundle/'screens.json').read_text())['screens']
        collision = json.loads((bundle/'collision.json').read_text())['screens']
        origins, reached = walk.island_access(screens, collision, 'interior:INT_085')
        for n in (85,86):
            x,y = origins[n]
            # Flood from the actual warp, including the passage between the rooms.
            stand = reached[y:y+400,x:x+600]
            for m in modules(n, 'basalt'):
                if 'GrassPatch' in m['mesh'] or 'Vault' in m['mesh'] or 'Lava_Flow' in m['mesh']:
                    continue
                footprint = walk.footprint(m,.0675,.0675,0.)
                self.assertIsNotNone(footprint)
                self.assertFalse(np.any(stand & footprint), (n,m))
            for u,v in LIGHT['lava_px'][str(n)]:
                self.assertFalse(stand[v,u], (n,u,v))

        blocked = np.zeros((400,600),bool)
        for k in walk.BLOCKING:
            for a,b,c,d in collision['SCR_100'][k]:
                blocked[b:d,a:c] = True
        labels,_ = walk.label_components(walk.erode(~blocked,4))
        self.assertNotEqual(labels[160,235], 0)
        for m in modules(100,'cave'):
            if 'Stalactites' in m['mesh']:
                continue            # they hang from the ceiling
            footprint = walk.footprint(m,.0675,.0675,0.)
            self.assertIsNotNone(footprint)
            self.assertFalse(np.any(footprint & (labels==labels[160,235])), m)
