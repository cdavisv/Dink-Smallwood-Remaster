"""Geometry, material and original placement contract for sequence 178."""
from collections import Counter, defaultdict
from itertools import combinations
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

KIT = ROOT/'SourceAssets/Art/PhotorealPass/Unclaimed'
ASSETS = ROOT/'Content/Dink/Photoreal/Unclaimed'
CASES = [('gold_pile/Gold_Pile',4,'lgold','none',1500,25,110),
         ('gold_coins_small/Gold_Coins_Few',2,'sgold','footprint',1408,11,11)]


def read(path):
    return json.loads(path.read_text())


class CoinHeaps(unittest.TestCase):
    def test_art_and_placements(self):
        catalog = read(KIT/'manifest.json')
        slots = catalog['integration']['materials']
        stamp = read(KIT/'gold_coin/Gold_Coin/manifest.json')
        families = read(ROOT/'Content/Dink/Data/Art/families.json')['families']
        sites = read(ROOT/'ImportData/placements.json')['placements']
        for folder,frame,script,fit,tris,_,count in CASES:
            data = read(KIT/folder/'manifest.json')
            name = data['name']
            family = data['families'][0]
            row, = [f for f in families if f['family']==family]
            self.assertEqual(row['mesh'],f'/Game/Dink/Photoreal/Unclaimed/{name}.{name}')
            self.assertEqual((row['fit'],row['scripted'],row['shrink_on_pickup']),(fit,True,True))
            origins = [p for p in sites if p['seq']==178 and p['frame']==frame]
            self.assertEqual({p['script'] for p in origins},{script})
            self.assertCountEqual([p['id'] for p in origins],data['origin_ids'][family])
            asset, = [a for a in catalog['assets'] if a['name']==name]
            slot, = asset['materials']
            self.assertEqual(slots[slot]['kind'],'coin_edges')
            self.assertEqual(slots[slot]['files'],slots['MI_Gold_Coin_PR']['files'])
            self.assertEqual(data['textures'],stamp['textures'])
            self.assertEqual(data['coin_count'],count)
            models = fbx.inspect(KIT/folder/(name+'.fbx'))['models']
            self.assertEqual(list(models),[name])
            self.assertEqual(models[name]['tris'],tris)
            self.assertEqual(data['lod0_triangles'],tris)
            self.assertLessEqual(tris,data['triangle_budget']['soft'])
            self.assertEqual([round(x,3) for x in models[name]['size']],asset['dimensions_m'])
            self.assertIn(slot.encode(),(ASSETS/(name+'.uasset')).read_bytes())
            self.assertIn(b'M_Struct_Baked_CoinEdges',(ASSETS/(slot+'.uasset')).read_bytes())
        master = (ASSETS/'M_Struct_Baked_CoinEdges.uasset').read_bytes()
        self.assertIn(b'MaterialExpressionTextureCoordinate',master)
        self.assertIn(b'fwidth(Band.y)',master)

    def test_coin_support_and_edge_uvs(self):
        for folder,_,_,_,_,shells,count in CASES:
            data = read(KIT/folder/'manifest.json')
            _,nodes = fbx.parse(KIT/folder/(data['name']+'.fbx'))
            objects = next(n for n in nodes if n.name=='Objects')
            mesh, = objects.find('Geometry')
            xyz = mesh.first('Vertices').props[0]
            indices = mesh.first('PolygonVertexIndex').props[0]
            _,band = mesh.find('LayerElementUV')
            uv,ui = (band.first(k).props[0] for k in ('UV','UVIndex'))
            edges,links,heights = Counter(),defaultdict(set),defaultdict(set)
            for j in range(0,len(indices),3):
                a,b,c = indices[j:j+3]
                for k,(v,u) in enumerate(((a,b),(b,~c),(~c,a))):
                    edges[v,u] += 1
                    links[v].add(u)
                    i = 2*ui[j+k]
                    if uv[i]>1.5:
                        heights[v].add(uv[i+1])
            self.assertTrue(all(n==edges[b,a]==1 for (a,b),n in edges.items()))
            # Recover each closed disc or stack from the FBX connectivity.
            remaining = set(links)
            discs = []
            layers = 0
            while remaining:
                todo = [next(iter(remaining))]
                group = set()
                while todo:
                    v = todo.pop()
                    if v in remaining:
                        group.add(v)
                        remaining.remove(v)
                        todo.extend(links[v])
                levels = set().union(*(heights[v] for v in group))
                layers += round(max(levels)-min(levels))
                points = [xyz[3*v:3*v+3] for v in group]
                x,y,z = zip(*points)
                center = (sum(x)/len(x),sum(y)/len(y))
                radius = max(math.dist(center,p[:2]) for p in points)
                discs.append((center,radius,min(z),max(z)))
            self.assertEqual((len(discs),layers),(shells,count))
            for center,r,lo,hi in discs:
                if abs(lo)>1e-6:
                    self.assertTrue(any(abs(top-lo)<1e-6 and math.dist(center,c)<radius
                                        for c,radius,_,top in discs),center)
            for (a,r,lo,hi),(b,s,bottom,top) in combinations(discs,2):
                if min(hi,top)-max(lo,bottom)>1e-6:
                    self.assertGreaterEqual(math.dist(a,b)+1e-6,r+s,(a,b))
