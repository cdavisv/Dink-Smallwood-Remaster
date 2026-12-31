"""The machine must keep its scripted placement, collision and animated inlays."""
from collections import Counter
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

KIT = ROOT/'SourceAssets/Art/PhotorealPass/Unclaimed'
FOLDER = KIT/'save_machine/Save_Machine'
NAME = 'SM_Save_Machine_PR'
FBX = FOLDER/(NAME+'.fbx')
ASSETS = ROOT/'Content/Dink/Photoreal/Unclaimed'


def read(path):
    return json.loads(path.read_text())


class SaveMachine(unittest.TestCase):
    def test_scripted_placements(self):
        row, = [r for r in read(ROOT/'Content/Dink/Data/Art/families.json')['families']
                if r['family']=='save_machine']
        self.assertEqual(row['mesh'],f'/Game/Dink/Photoreal/Unclaimed/{NAME}.{NAME}')
        self.assertEqual((row['anchor'],row['fit'],row['scripted'],row['yaw_from_sprite']),
                         ('hardbox','none',True,True))
        sites = [p for p in read(ROOT/'ImportData/placements.json')['placements'] if p['seq']==449]
        self.assertEqual(len(sites),10)
        self.assertEqual({(p['script'],p['kind'],p['hardness']['kind']) for p in sites},
                         {('savebot','live','solid')})
        self.assertCountEqual([p['id'] for p in sites],read(FOLDER/'manifest.json')['origin_ids']['save_machine'])

    def test_catalog_and_delivery(self):
        source = read(FOLDER/'manifest.json')
        kit = read(KIT/'manifest.json')
        asset, = [r for r in kit['assets'] if r['name']==NAME]
        self.assertEqual(asset['families'],source['families'])
        self.assertEqual(asset['materials'],['MI_Save_Machine_PR'])
        self.assertEqual(kit['integration']['materials']['MI_Save_Machine_PR']['kind'],'save_pulse')
        models = fbx.inspect(FBX)['models']
        self.assertEqual([k for k in models if k.startswith('UCX_')],['UCX_'+NAME+'_01'])
        levels = [models[f'{NAME}_LOD{i}'] for i in range(3)]
        tris = [r['tris'] for r in levels]
        self.assertEqual(tris,[source[f'lod{i}_triangles'] for i in range(3)])
        self.assertTrue(6000>=tris[0]>tris[1]>tris[2]>0)
        for level in levels:
            self.assertEqual([round(x,3) for x in level['size']],asset['dimensions_m'])
            self.assertEqual(level['translation'],[0,0,0])
            self.assertAlmostEqual(level['min'][2],0.)
        mesh = (ASSETS/(NAME+'.uasset')).read_bytes()
        material = (ASSETS/'MI_Save_Machine_PR.uasset').read_bytes()
        master = (ASSETS/'M_Struct_Baked_SavePulse.uasset').read_bytes()
        self.assertIn(b'MI_Save_Machine_PR',mesh)
        self.assertIn(b'M_Struct_Baked_SavePulse',material)
        self.assertIn(b'MaterialExpressionTime',master)
        self.assertIn(b'MaterialExpressionVertexColor',master)
        self.assertIn(b'Seconds / 1.08',master)

    def test_inlay_survives_detail_changes(self):
        _,nodes = fbx.parse(FBX)
        objects = next(n for n in nodes if n.name=='Objects')
        for level in range(3):
            with self.subTest(lod=level):
                mesh, = [g for g in objects.find('Geometry') if g.props[1].startswith(f'{NAME}_LOD{level}')]
                indices = mesh.first('PolygonVertexIndex').props[0]
                xyz = mesh.first('Vertices').props[0]
                paint = mesh.first('LayerElementColor')
                ci,colors = (paint.first(k).props[0] for k in ('ColorIndex','Colors'))
                edges, hot = Counter(),set()
                for j in range(0,len(indices),3):
                    a,b,c = indices[j:j+3]
                    for k,(v,u) in enumerate(((a,b),(b,~c),(~c,a))):
                        edges[v,u] += 1
                        if colors[4*ci[j+k]]>.95:
                            hot.add(v)
                self.assertTrue(all(n==edges[b,a]==1 for (a,b),n in edges.items()))
                self.assertGreater(len(hot),80)
                # A narrow step on each side keeps the red annulus from
                # spreading up the stone plinth when the mesh changes.
                ring = {(round(xyz[i+2],3),round(math.hypot(*xyz[i:i+2]),3))
                        for i in range(0,len(xyz),3)
                        if abs(xyz[i+1])<1e-5 and .85<math.hypot(*xyz[i:i+2])<.92 and .22<xyz[i+2]<.31}
                self.assertEqual(ring,{(.224,.874),(.24,.9),(.28,.9),(.294,.907)})
                # Each glowing edge under the crown must have a cool border
                # within 24 mm. Otherwise red interpolates across a whole strap.
                tips = {v for v in hot if xyz[3*v+2]>.62}
                border = {v for v,u in edges if v in tips and u not in hot
                          and math.dist(xyz[3*v:3*v+3],xyz[3*u:3*u+3])<.024}
                self.assertEqual(len(border),len(tips))
                # Keep the low window and the scrolls hot, never the rails or wood.
                self.assertTrue(all(xyz[3*v+2]>.2 for v in hot))
                self.assertGreater(max(xyz[3*v+2] for v in hot),.8)
                self.assertLess(min(xyz[3*v+2] for v in hot),.25)
