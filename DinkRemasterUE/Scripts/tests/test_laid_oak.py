"""Screen 1 floor continuity, material assignment and original collision envelope."""
from collections import Counter, defaultdict
from copy import deepcopy
import json
from pathlib import Path
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import barrel_fbxparse as fbx
import lay_home_floor as floor

KIT = ROOT/'SourceAssets/Art/Stonebrook'
DIR = KIT/'Refinements/LaidOak'
MESH = floor.FLOOR+'.fbx'
SPEC = json.loads((DIR/'art_manifest.json').read_text())
HOUSE = json.loads((ROOT/'Content/Dink/Data/Art/stonebrook.json').read_text())


class LaidOak(unittest.TestCase):
    def test_stagger_and_uv_continuity(self):
        _, nodes = fbx.parse(DIR/MESH)
        objects = next(n for n in nodes if n.name=='Objects')
        mesh, = [g for g in objects.children if g.name=='Geometry' and g.props[1].startswith(floor.FLOOR)]
        xyz = mesh.first('Vertices').props[0]
        points = list(zip(*[iter(xyz)]*3))
        tri = mesh.first('PolygonVertexIndex').props[0]
        slots = mesh.first('LayerElementMaterial').first('Materials').props[0]
        self.assertEqual(Counter(slots), {0:320, 1:576})
        self.assertEqual(len(slots), SPEC['triangles'])
        self.assertLessEqual(len(slots),1000)
        uv = mesh.first('LayerElementUV')
        tex = uv.first('UV').props[0]
        ix = uv.first('UVIndex').props[0]
        edges = Counter()
        # Collect only level oak faces. The end grain and bevels have
        # separate projections that should never be compared across tiles.
        # The 2048 px V1 atlas has a gutter on every side of each board.
        # Test triangle containment, not just the continuity at tile edges.
        atlas = ((.0719,.255),(.3393,.255),(.473,.255),(.2056,.005),
                 (.3393,.505),(.473,.505),(.6067,.005),(.2056,.505))
        strips = defaultdict(set)
        joins = [set(),set()]
        for i,slot in enumerate(slots):
            a,b,t = tri[3*i:3*i+3]
            c = ~t
            edges.update(((a,b),(b,c),(c,a)))
            uv3 = [tex[j*2:j*2+2] for j in ix[3*i:3*i+3]]
            (u,v),(s,t),(l,m) = uv3
            self.assertGreater(abs((s-u)*(m-v)-(l-u)*(t-v)), 1.e-10)
            if slot or any(abs(points[j][2]+.0009)>1.e-6 for j in (a,b,c)):
                continue
            self.assertTrue(any(all(x+.001 < u < x+.0558 and y+.001 < v < y+.239 for u,v in uv3)
                                for x,y in atlas), 'Oak grain crosses atlas padding')
            for j,(u,v) in zip((a,b,c),uv3):
                x,y,z = points[j]
                strips[round(x,5)].add(round(y,5))
                for k,edge in enumerate((-.004,1.996)):
                    if abs(y-edge)<1.e-6:
                        joins[k].add(tuple(round(q,5) for q in (x,z,u,v)))
        self.assertTrue(all(n==edges[b,a]==1 for (a,b),n in edges.items()))
        self.assertEqual(joins[0],joins[1])
        self.assertEqual(len(joins[0]),16)
        cuts = []
        for x in sorted(strips)[::2]:
            start,lo,hi,stop = sorted(strips[x])
            self.assertEqual((start,stop),(-.004,1.996))
            self.assertTrue(.010 < hi-lo < .016)
            cuts.append((hi+lo)/2)
        self.assertEqual(len(set(cuts)),8)
        for a,b in zip(cuts,cuts[1:]+cuts[:1]):
            self.assertGreater(min(abs(a-b),2-abs(a-b)),.4)

    def test_collision_bounds_and_materials(self):
        name = 'UCX_'+floor.FLOOR+'_01'
        old = fbx.inspect(KIT/'Export/Game/Dink/Kits/Stonebrook'/MESH)['models'][name]
        models = fbx.inspect(DIR/MESH)['models']
        self.assertEqual(set(models),{name,floor.FLOOR})
        for key in ('min_cm','max_cm'):
            for a,b in zip(models[name][key],old[key]):
                self.assertAlmostEqual(a,b,places=4)
        self.assertAlmostEqual(models[floor.FLOOR]['max_cm'][2],0)
        installed = (ROOT/'Content'/(SPEC['content_path'][6:]+'.uasset')).read_bytes()
        for material in SPEC['materials']:
            self.assertIn(material.encode(),installed)

    def test_room_and_existing_floor_transforms(self):
        plan = json.loads((KIT/'Refinements/UnderfloorV1/underfloor_plan.json').read_text())
        # The plan predates world_scale_convert_art. Its underfloor anchor
        # went through the same similarity transform as all 56 modules.
        sheet, = json.loads((ROOT/'Content/Dink/Data/Art/stonebrook_underfloor_v1.json').read_text())['elements']
        actual = {row['name']:row for row in HOUSE['elements'] if row['mesh']==floor.NEW}
        self.assertEqual(len(plan['floor_bindings']),56)
        for row in plan['floor_bindings']:
            tile = actual[row['name']]
            self.assertEqual(tile['rotation_deg'],row['rotation_deg'])
            self.assertTrue(tile['collision'])
            for i,scale in enumerate(sheet['scale']):
                self.assertAlmostEqual(tile['scale'][i],row['scale'][i]*scale,places=6)
                offset = row['world_cm'][i]-plan['placement_world_cm'][i]
                self.assertAlmostEqual(tile['world_cm'][i],sheet['world_cm'][i]+offset*scale,places=4)
        doc = deepcopy(HOUSE)
        floor.install(doc)
        self.assertEqual(doc,HOUSE)
        self.assertEqual(sum(r['mesh']==floor.NEW for r in doc['elements']),56)
        self.assertNotIn(floor.CEILING,json.dumps(doc))
        # Simulate a V1 room and retain all placement fields, including collision.
        for r in doc['elements']+doc['assets']:
            if r['mesh']==floor.NEW:
                r['mesh']=floor.OLD
        doc['assets'].append({'mesh':floor.CEILING})
        floor.install(doc)
        self.assertEqual(doc,HOUSE)

    def test_no_flat_ceiling_removal_from_other_layouts(self):
        for missing in (True,False):
            doc = deepcopy(HOUSE)
            if missing:
                doc['elements']=[r for r in doc['elements'] if not r['mesh'].startswith(floor.PITCH)]
            else:
                doc['elements'].append({'mesh':floor.CEILING})
            with self.assertRaises(ValueError):
                floor.install(doc)
