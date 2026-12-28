"""Mainland sandstone, seam continuity and clearances on the imported map."""
import json
from pathlib import Path
import sys
import unittest

import numpy as np

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
from escarpment import STRATUM_RISE, traces  # noqa: E402
import export_landforms as lf  # noqa: E402

ART = ROOT/'Content/Dink/Data/Art'
KIT = ROOT/'SourceAssets/Art/PhotorealPass/Escarpment'


class Escarpment(unittest.TestCase):
    def test_foot_trace_stops_at_break_and_at_script(self):
        tiles = [dict(num=700,col=x,row=0) for x in range(4)]
        runs = list(traces(tiles,[(0,7,60,10),(82,8,200,11)],[(146,9,19)]))
        self.assertEqual(len(runs),3)
        self.assertEqual([p[0] for p in runs[0]],list(range(60)))
        self.assertTrue(all(82<=x<200 and abs(x-146)>=19 for run in runs[1:] for x,y in run))

    def test_grade_preserves_old_peak_and_original_margins(self):
        h = np.zeros((95,125),np.float32)
        h[12,18]=4.6
        mask = np.zeros_like(h,bool)
        mask[4:94,1:120]=True
        mask[45:53,58:68]=False
        top = lf.escarpment_height(h,mask,np.full_like(h,.47))
        np.testing.assert_array_equal(h[~mask],top[~mask])
        self.assertTrue(np.all(top>=h))
        self.assertGreater((top-h).max(),2.)
        for axis in (0,1):
            self.assertTrue(np.all(abs(np.diff(top,axis=axis))<=np.maximum(abs(np.diff(h,axis=axis)),.285*.47+1e-5)))

    def test_world_grade_uses_shorter_north_edge_and_shared_rim(self):
        screens = {i+1:dict(col=i,row=0,corners=dict(nw=[60*i,0],ne=[60*(i+1),0],
                      sw=[60*i+1,24],se=[60*(i+1)+1,24])) for i in (0,1)}
        floors = {n:np.zeros((41,61)) for n in screens}
        grids = {n:g.copy() for n,g in floors.items()}
        grids[1][20,60]=grids[2][20,0]=2.
        lf.grade_escarpment(grids,screens,floors)
        np.testing.assert_array_equal(grids[1][:,-1],grids[2][:,0])
        self.assertAlmostEqual(grids[2][20,0],.18,places=3)

    def test_installed_ridge_and_passage(self):
        g = lf.installed_grids(ROOT/'Content/Dink/Data/Environment')
        self.assertGreater(g[285][15,20],2.)
        self.assertGreater(g[278][5,32],1.)
        for n in (245,246,277,278,279,280,284,285,286,287):
            np.testing.assert_array_equal(g[n][:,-1],g[n+1][:,0])
        np.testing.assert_array_equal(g[245][-1,:],g[277][0,:])

    def test_all_rock_pivots_on_solid_pixels(self):
        rows = json.loads((ART/'structure_sets.json').read_text())['screens']
        collision = json.loads((ROOT/'ImportData/collision.json').read_text())['screens']
        actors = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
        models = {m['name']:m for m in json.loads((KIT/'manifest.json').read_text())['modules']}
        used, screens, strata = set(),set(),0
        for key,row in rows.items():
            n = int(key)
            for group in row['houses']:
                if group['kind'] != 'escarpment':
                    continue
                screens.add(n)
                self.assertEqual(group['hide'],[])
                hard = collision[f'SCR_{n:03d}']['solid']
                for piece in group['modules']:
                    x,y = piece['px']
                    used.add(piece['mesh'].split('/')[-1])
                    # the strata above the trace are flat beds, a hand high at most; everything taller stands on the solid line
                    if 'Talus' in piece['mesh'] or piece['scale'][2] > STRATUM_RISE:
                        self.assertTrue(any(l<=x<r and t<=y<b for l,t,r,b in hard), (n,x,y))
                    else:
                        strata += 1
                    for p in actors:
                        if p['screen']==n and (p['is_warp'] or p['script']):
                            self.assertGreaterEqual((x-p['map_x'])**2+(y-p['map_y'])**2,34**2,p['id'])
        self.assertEqual(used,set(models))
        self.assertEqual(len(screens),27)
        self.assertTrue(0 < strata < 200, strata)
        for name,m in models.items():
            self.assertTrue((ROOT/'Content/Dink/Photoreal/Structures'/f'{name}.uasset').is_file())
            self.assertEqual((m['collision_hulls'],m['open_edges']),(0,0))
            a,b,c = (m[f'lod{i}_triangles'] for i in range(3))
            self.assertTrue(4000>=a>b>c>0, name)       # beds of up to 4 m since 23 Dec 2026; the standard caps a kit piece at 10,000
