"""Firebox support at all distances, surface channels and physical fit on screen 1."""
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys
import unittest

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

KIT = ROOT/'SourceAssets/Art/Stonebrook/Refinements/Embers'
ART = ROOT/'Content/Dink/Data/Art'
SPEC = json.loads((KIT/'art_manifest.json').read_text())
NAME, = SPEC['assets']
ROW = SPEC['assets'][NAME]


def geometry(path):
    _,items = fbx.parse(path)
    body = next(n for n in items if n.name=='Objects')
    mesh = next(item for item in body.find('Geometry') if item.first('LayerElementMaterial'))
    xyz = mesh.first('Vertices').props[0]
    pts = [tuple(100*v for v in p) for p in zip(*[iter(xyz)]*3)]
    ids = mesh.first('PolygonVertexIndex').props[0]
    tris = [(a,b,~c) for a,b,c in zip(*[iter(ids)]*3)]
    # Work with connected parts rather than FBX polygon order.
    links = list(range(len(pts)))
    def root(i):
        while links[i]!=i:
            i = links[i]
        return i
    edges = Counter()
    for a,b,c in tris:
        links[root(a)] = root(b)
        links[root(c)] = root(b)
        edges.update(((a,b),(b,c),(c,a)))
    parts = defaultdict(list)
    for a,b,c in tris:
        parts[root(a)].append((pts[a],pts[b],pts[c]))
    return parts.values(),edges,mesh


def supported(point,tri):
    x,y,z = point
    (a,b,c),(d,e,f),(g,h,i) = tri
    det = (e-h)*(a-g)+(g-d)*(b-h)
    if abs(det)<1e-6:
        return False
    u = ((e-h)*(x-g)+(g-d)*(y-h))/det
    v = ((h-b)*(x-g)+(a-g)*(y-h))/det
    w = 1-u-v
    return min(u,v,w)>=-1e-6 and u*c+v*f+w*i>=z


class Hearth(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        # The assembly and insert switch levels independently. Test every
        # pair, including the far bark against the original near logs.
        base = KIT.parent/'FireplaceFiredClayV4'
        source = json.loads((base/'source_manifest.json').read_text())
        cls.originals = [geometry(base/row['fbx'])[0] for row in source['assets']
                         if row.get('origin_identity',{}).get('origin')==ROW['origin']]

    def test_original_coals_have_support(self):
        self.assertEqual(len(self.originals),3)
        stones = []
        for parts in self.originals:
            coals = [{p for tri in part for p in tri} for part in parts
                     if len(part)==20 and all(18<p[2]<32 for tri in part for p in tri)]
            self.assertEqual(len(coals),52)
            stones.extend(coals)
        for lod in ROW['lod_fbx']:
            parts,_,_ = geometry(KIT/lod)
            bed, = [part for part in parts if len(part)>100 and max(p[2] for tri in part for p in tri)<29]
            missing = [min(stone,key=lambda p:p[2]) for stone in stones
                       if not any(supported(p,t) for p in stone for t in bed)]
            self.assertEqual(missing,[],lod)
            chips = [part for part in parts if len(part)==16]
            self.assertEqual(len(chips),[85,44,20][ROW['lod_fbx'].index(lod)])
            for chip in chips:
                points = {p for face in chip for p in face}
                self.assertTrue(any(p[2]<17.9 or any(supported(p,t) for t in bed) for p in points),lod)

    def test_char_covers_original_logs_and_keeps_throat_open(self):
        def average_height(points):
            return sum(p[2] for p in points)/len(points)

        self.assertEqual(len(self.originals),3)
        logs = [set(),set(),set()]
        for parts in self.originals:
            cores = [{p for face in part for p in face} for part in parts
                     if len(part)>120 and max(p[2] for face in part for p in face)<60]
            self.assertEqual(len(cores),3)
            for log,core in zip(logs,sorted(cores,key=average_height)):
                log.update(core)
        for lod in ROW['lod_fbx']:
            parts,_,_ = geometry(KIT/lod)
            bark = [part for part in parts if len(part)>60 and max(p[2] for t in part for p in t)>30]
            self.assertEqual(len(bark),3)
            bark.sort(key=lambda part: average_height([p for t in part for p in t]))
            # An upward ray crosses a sealed shell an odd number of times
            # when it starts inside the shell. Check every original log vertex.
            for wood, shell in zip(logs,bark):
                for p in wood:
                    self.assertEqual(sum(supported(p,t) for t in shell)%2,1,(lod,p))
            for x in (-29,0,29):
                for y in (2,12,23):
                    self.assertFalse(any(supported((x,y,100),t) for part in parts for t in part))

    def test_sealed_levels(self):
        last = 3001
        for file,n in zip(ROW['lod_fbx'],ROW['triangles_per_lod'],strict=True):
            parts,edges,mesh = geometry(KIT/file)
            self.assertEqual(n,sum(map(len,parts)))
            self.assertLess(n,last)
            last = n
            self.assertTrue(all(c==edges[b,a]==1 for (a,b),c in edges.items()))
            self.assertEqual(set(mesh.first('LayerElementMaterial').first('Materials').props[0]),{0})
            uv = mesh.first('LayerElementUV').first('UV').props[0]
            self.assertTrue(0<=min(uv)<max(uv)<=1)
        self.assertEqual(len(ROW['lod_fbx']),3)
        self.assertEqual((ROW['collision_mode'],ROW['collision_hulls']),('visual',0))

    def test_heat_stays_off_bricks(self):
        mat = SPEC['materials']['MI_Embers_BankedFire']
        maps = mat['textures']
        self.assertEqual(set(maps),{'BC','N','ORM'})
        for k,file in maps.items():
            with Image.open(KIT/file) as im:
                self.assertEqual(im.size,(2048,2048))
                self.assertEqual(im.mode,'RGBA' if k=='ORM' else 'RGB')
                if k=='ORM':
                    mask = im.getchannel('A')
                    self.assertEqual(mask.crop((0,1024,2048,2048)).getextrema(),(0,0))
                    self.assertEqual(mask.crop((0,420,2048,950)).getextrema(),(0,255))
                    self.assertEqual(mask.crop((0,60,2048,340)).getextrema(),(0,0))

    def test_follows_the_placed_hearth(self):
        import world_scale_convert_art as scale
        room = json.loads((ART/'stonebrook.json').read_text())
        body, = json.loads((ART/'stonebrook_refinement_fireplace_v2.json').read_text())['replacements']
        self.assertEqual(body['origin'],ROW['origin'])
        self.assertEqual(ROW['families'],['fireplace_brick'])
        screen, = [s for s in json.loads((ROOT/'ImportData/screens.json').read_text())['screens']
                   if s['screen']==1]
        def fit(corners):
            item, = [e for e in room['elements'] if e['name']=='Firebox_01']
            self.assertEqual(item['mesh'],ROW['content_path']+'.'+NAME)
            self.assertEqual(item['scale'],body['scale'])
            self.assertEqual(item['rotation_deg'],body['rotation_deg'])
            for key in ('collision','camera_occluder','can_affect_navigation'):
                self.assertIs(item[key],False)
            origin = scale.generator_world(corners,scale.HEARTH_PIXEL,0)
            for a,b,c in zip(item['world_cm'],origin,body['offset_cm']):
                self.assertAlmostEqual(a,b+c,places=4)
        fit(screen['corners'])
        other = {'nw':[40,50],'ne':[66.25,50],'se':[66.25,67.5],'sw':[40,67.5]}
        report = dict(space=0,object=0,lights=0,warp_overrides=0,postprocess=0,ratio=[])
        scale.convert_manifest(room,{1:screen},{1:{'corners':other}},report)
        fit(other)


if __name__=='__main__':
    unittest.main()
