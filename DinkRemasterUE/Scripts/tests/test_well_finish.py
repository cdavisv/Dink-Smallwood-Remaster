"""Look at the shipped well and the geometry actually exported by Blender."""
from collections import Counter, defaultdict
import json
import math
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

KIT = ROOT/'SourceAssets/Art/PhotorealPass/Structures/Stonebrook'
NAME = 'SM_Well_Stone_PR'
FILE = KIT/(NAME+'.fbx')


def geometry():
    _, nodes = fbx.parse(FILE)
    objects = next(n for n in nodes if n.name == 'Objects')
    for level in range(3):
        mesh, = [g for g in objects.find('Geometry') if g.props[1].startswith(f'{NAME}_LOD{level}')]
        indices = mesh.first('PolygonVertexIndex').props[0]
        xyz = mesh.first('Vertices').props[0]
        mats = mesh.first('LayerElementMaterial').first('Materials').props[0]
        triangles = []
        for j, slot in enumerate(mats):
            a, b, c = indices[3*j:3*j+3]
            triangles.append((slot, (a,b,~c)))
        yield list(zip(*[iter(xyz)]*3)), triangles


def shells(points, triangles, slot):
    links = defaultdict(set)
    for material, (a,b,c) in triangles:
        if material == slot:
            links[a].add(b)
            links[b].add(c)
            links[c].add(a)
    while links:
        stack = [next(iter(links))]
        group = []
        while stack:
            v = stack.pop()
            if v in links:
                group.append(points[v])
                stack.extend(links.pop(v))
        yield group


def on_slab(x, y, top):
    # Signed areas on the level top faces. Accept either winding and
    # points on the seams shared by the triangulated cap.
    for a,b,c in top:
        sides = [(q[0]-p[0])*(y-p[1]) - (q[1]-p[1])*(x-p[0])
                 for p,q in ((a,b),(b,c),(c,a))]
        if min(sides)>=-1e-8 or max(sides)<=1e-8:
            return True
    return False


class WellFinish(unittest.TestCase):
    def test_budget_and_import(self):
        catalog = json.loads((KIT/'manifest.json').read_text())
        index = json.loads((KIT.parent/'manifest.json').read_text())
        row, = [r for r in json.loads((KIT/'modules.json').read_text()) if r['name']==NAME]
        spec = next(r for r in catalog['modules'] if r['name']==NAME)
        self.assertEqual(row, {key:spec[key] for key in row})
        models = fbx.inspect(FILE)['models']
        self.assertEqual(sum(k.startswith('UCX_') for k in models),4)
        levels = [models[f'{NAME}_LOD{i}'] for i in range(3)]
        tris = [level['tris'] for level in levels]
        self.assertTrue(20000 >= tris[0] > tris[1] > tris[2] > 0, tris)
        self.assertEqual(tris,[row[f'lod{i}_triangles'] for i in range(3)])
        self.assertTrue(all(m['translation']==[0,0,0] and abs(m['min'][2]+3.7)<.01 for m in levels))
        for data in (catalog,index,index['kits']['Stonebrook']):
            asset = data['integration']['assets'][NAME]
            self.assertEqual(asset['lod_triangles'],tris)
            self.assertEqual(asset['material_slots'],row['materials'])
            for bound in ('min','max'):
                self.assertEqual(asset['bounds_'+bound+'_m'],[round(x,3) for x in levels[0][bound]])
        package = ROOT/'Content/Dink/Photoreal/Structures'/(NAME+'.uasset')
        installed = package.read_bytes()
        for material in row['materials']:
            self.assertIn(material.encode(),installed)

    def test_closed_surfaces(self):
        for level,(points,triangles) in enumerate(geometry()):
            with self.subTest(lod=level):
                edges = Counter((a,b) for _,face in triangles for a,b in zip(face,face[1:]+face[:1]))
                self.assertTrue(all(n==edges[b,a]==1 for (a,b),n in edges.items()))
                self.assertEqual({s for s,_ in triangles},{0,1,2,3})
                for _,(i,j,k) in triangles:
                    a,b,c = points[i],points[j],points[k]
                    u,v = [tuple(x-y for x,y in zip(p,a)) for p in (b,c)]
                    cross = [u[t-1]*v[t]-v[t-1]*u[t] for t in range(3)]
                    self.assertGreater(math.hypot(*cross),1e-10)

    def test_pail_sits_on_coping_and_line_reaches_handle(self):
        for level,(points,triangles) in enumerate(geometry()):
            with self.subTest(lod=level):
                stones = list(shells(points,triangles,3))
                self.assertEqual(len(stones),9)
                support = max(stones,key=lambda g:sum(.245*x-.674*y for x,y,z in g)/len(g))
                seat = max(p[2] for p in support)
                surface = {v for v in support if abs(v[2]-seat)<1e-5}
                top = [[points[i] for i in face] for slot,face in triangles
                       if slot==3 and all(points[i] in surface for i in face)]
                self.assertTrue(top)
                staves = [g for g in shells(points,triangles,1)
                          if min(p[2] for p in g)>0 and min(p[1] for p in g)<-.50 and .25 < max(p[2] for p in g)-min(p[2] for p in g)<.30]
                self.assertGreaterEqual(len(staves),10)
                for g in staves:
                    self.assertAlmostEqual(min(p[2] for p in g),seat,places=4)
                    for x,y,z in g:
                        if abs(z-seat)<1e-5:
                            self.assertTrue(on_slab(x,y,top), (x,y))
                ropes = list(shells(points,triangles,2))
                line, = [g for g in ropes if max(p[1] for p in g)>-.12 and min(p[1] for p in g)<-.60]
                self.assertLess(min(math.dist(p,(.245,-.674,seat+.404)) for p in line),.04)
                self.assertGreater(min(p[2] for p in line),seat+.28)
