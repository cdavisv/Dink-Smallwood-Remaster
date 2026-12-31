"""Stonebrook 439 needs the same house and a readable fire at all distances."""
from collections import Counter
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

KIT = ROOT/'SourceAssets/Art/PhotorealPass/Structures/Stonebrook'
HOME = 'SM_Cottage_Stonebrook_PR'
STATES = ('', '_Burning', '_Burnt')


def earth_height(x, y, bed):
    """Vertical intersection with the top of the exported dirt apron in metres."""
    hits = []
    for (ax, ay, az), (bx, by, bz), (cx, cy, cz) in bed:
        area = (by-cy)*(ax-cx) + (cx-bx)*(ay-cy)
        if abs(area) < 1e-10:
            continue
        a = ((by-cy)*(x-cx) + (cx-bx)*(y-cy)) / area
        b = ((cy-ay)*(x-cx) + (ax-cx)*(y-cy)) / area
        c = 1-a-b
        if min(a, b, c) >= -1e-6:
            hits.append(a*az + b*bz + c*cz)
    return max(hits, default=None)


class HomeThatch(unittest.TestCase):
    def test_kit_and_import(self):
        catalog = json.loads((KIT/'manifest.json').read_text())
        index = json.loads((KIT.parent/'manifest.json').read_text())
        for suffix in STATES:
            name = HOME+suffix
            spec, = [r for r in catalog['modules'] if r['name']==name]
            source = json.loads((KIT/('modules'+suffix.lower()+'.json')).read_text())
            row, = [r for r in source if r['name']==name]
            self.assertEqual(row, {k:spec[k] for k in row})
            models = fbx.inspect(KIT/spec['fbx'])['models']
            count = 4 if suffix=='_Burnt' else 5
            self.assertEqual(sum(k.startswith('UCX_') for k in models), count)
            levels = [models[f'{name}_LOD{i}'] for i in range(3)]
            tris = [level['tris'] for level in levels]
            self.assertTrue(60000 >= tris[0] > tris[1] > tris[2] > 0, tris)
            self.assertTrue(all(level['translation']==[0,0,0] for level in levels))
            self.assertEqual(tris, [row[f'lod{i}_triangles'] for i in range(3)])
            self.assertEqual(row['materials'][2], 'MI_Struct_Thatch')
            self.assertEqual(row['slot_override'], {'MI_Struct_Thatch':'MI_S440_Thatch'})
            for data in (catalog,index,index['kits']['Stonebrook']):
                assets = data['integration']['assets']
                if suffix=='_Burning' and data is not catalog and name not in assets:
                    continue  # Vision 1 ships in the standalone kit.
                self.assertEqual(assets[name]['lod_triangles'], tris)
                self.assertEqual(assets[name]['slot_override'], row['slot_override'])
            installed = (ROOT/'Content/Dink/Photoreal/Structures'/(name+'.uasset')).read_bytes()
            self.assertIn(b'/Game/Dink/Materials/Stonebrook440/MI_S440_Thatch', installed)
            if suffix == '_Burning':
                self.assertIn(b'MI_Stonebrook_Embers', installed)

    def test_flagstones_stay_put_through_fire_and_distance_changes(self):
        # Inspect the actual geometry and material assignments, including the
        # ruined mesh where the missing door shifts the remaining slot numbers.
        reference = {}
        for suffix in STATES:
            name = HOME + suffix
            _, nodes = fbx.parse(KIT/(name+'.fbx'))
            objects = next(n for n in nodes if n.name == 'Objects')
            row, = [r for r in json.loads((KIT/'manifest.json').read_text())['modules'] if r['name'] == name]
            slot = row['materials'].index('MI_Struct_FieldBoulder')
            earth = row['materials'].index('MI_Struct_Earth')
            package = ROOT/'Content/Dink/Photoreal/Structures'/(name+'.uasset')
            self.assertIn(b'/Game/Dink/Photoreal/Structures/MI_Struct_FieldBoulder', package.read_bytes())
            for level in range(3):
                with self.subTest(state=name, lod=level):
                    mesh, = [g for g in objects.find('Geometry') if g.props[1].startswith(f'{name}_LOD{level}')]
                    indices = mesh.first('PolygonVertexIndex').props[0]
                    xyz = mesh.first('Vertices').props[0]
                    mats = mesh.first('LayerElementMaterial').first('Materials').props[0]
                    paint = mesh.first('LayerElementColor')
                    ci, colors = (paint.first(k).props[0] for k in ('ColorIndex', 'Colors'))
                    dirt = []
                    links = {}
                    edges = Counter()
                    bed = []
                    for j, material in enumerate(mats):
                        if material not in (slot, earth):
                            continue
                        a, b, c = indices[3*j:3*j+3]
                        if material == earth:
                            bed.append([xyz[3*k:3*k+3] for k in (a, b, ~c)])
                            continue
                        dirt.extend(colors[4*k] for k in ci[3*j:3*j+3])
                        for u, v in ((a,b), (b,~c), (~c,a)):
                            links.setdefault(u, set()).add(v)
                            edges[u,v] += 1
                    self.assertTrue(dirt)
                    self.assertEqual(sum(dirt)/len(dirt) > .7, suffix == '_Burnt')
                    self.assertTrue(all(n == edges[b,a] == 1 for (a,b),n in edges.items()))
                    groups = []
                    while links:
                        stack = [next(iter(links))]
                        points = []
                        while stack:
                            v = stack.pop()
                            if v in links:
                                stack.extend(links.pop(v))
                                points.append(tuple(xyz[3*v:3*v+3]))
                        groups.append(sorted(points))
                    self.assertEqual(len(groups), 8)
                    groups.sort()
                    self.assertEqual(groups, reference.setdefault(level, groups))
                    for part in groups:
                        x,y,z = zip(*part)
                        self.assertTrue(0 <= min(z) < .01 and .04 < max(z) < .09)
                        for u, v, h in part:
                            if h >= .01:
                                continue
                            surface = earth_height(u, v, bed)
                            self.assertIsNotNone(surface)
                            # Allow 1 mm of decimation error on distant ground.
                            self.assertLessEqual(h, surface + (.001 if level else 0))
                        self.assertTrue(min(y) > -6.76 and max(y) < -4.94)
                        # The west grass clumps start just beyond the first course.
                        self.assertTrue(min(x) > 4.90 or min(y) > -5.42)
                        self.assertTrue(max(x) < 6.32)

    def test_closed_and_scorched(self):
        for suffix in STATES:
            _,nodes = fbx.parse(KIT/(HOME+suffix+'.fbx'))
            objects = next(n for n in nodes if n.name=='Objects')
            levels = [g for g in objects.children if g.name=='Geometry'
                      and g.props[1].startswith(HOME+suffix+'_LOD')]
            self.assertEqual(len(levels), 3)
            for g in levels:
                with self.subTest(model=g.props[1]):
                    self.check_pitch(g, suffix)

    def check_pitch(self, g, suffix):
        for attr in ('Normal','Tangent','Binormal'):
            values = g.first('LayerElement'+attr).first(attr+'s').props[0]
            self.assertTrue(values and all(.99 < x*x+y*y+z*z < 1.01
                                           for x,y,z in zip(*[iter(values)]*3)), attr)
        xyz = g.first('Vertices').props[0]
        slots = g.first('LayerElementMaterial').first('Materials').props[0]
        tri = g.first('PolygonVertexIndex').props[0]
        uv = g.first('LayerElementUV')
        idx,tex = (uv.first(k).props[0] for k in ('UVIndex','UV'))
        col = g.first('LayerElementColor')
        ci,colors = (col.first(k).props[0] for k in ('ColorIndex','Colors'))
        edges, roof = Counter(), {}
        for i,slot in enumerate(slots):
            if slot != 2:
                continue
            a,b,end = tri[3*i:3*i+3]
            c = ~end
            edges.update(((a,b),(b,c),(c,a)))
            (x,y),(u,v),(s,t) = [tex[j*2:j*2+2] for j in idx[3*i:3*i+3]]
            self.assertGreater(abs((u-x)*(t-y)-(s-x)*(v-y)), 1.e-9)
            for offset,j in enumerate((a,b,c)):
                point = tuple(xyz[3*j:3*j+3])
                if point[2]>2:  # The ruined room also has straw piles at grade.
                    roof[point] = colors[4*ci[3*i+offset]+3]
        self.assertTrue(edges and all(n==edges[b,a]==1 for (a,b),n in edges.items()))
        self.assertTrue(any(z>7.2 and x < -3 for x,y,z in roof))
        self.assertEqual(any(abs(x-1.9)<1 and abs(y+2.8)<.6 for x,y,z in roof), suffix=='')
        self.assertEqual(any(x>9 for x,y,z in roof), suffix!='_Burnt')
        if suffix=='_Burnt':
            self.assertTrue(-3 < max(x for x,y,z in roof) < -2)
        if suffix=='_Burning':
            self.assertIn(5, slots)
            self.assertTrue(any(abs(x-1.9)<1 and abs(y)<.6 and z>7 for x,y,z in roof))
        self.assertEqual(min(roof.values())<.05, bool(suffix))
        self.assertGreater(max(roof.values()), .8)
