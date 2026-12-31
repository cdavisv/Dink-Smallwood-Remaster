"""Check the shared family mesh, original cadence, variant slots and actual pickup bindings."""
from collections import Counter
import json
from pathlib import Path
import re
import sys
import unittest

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import barrel_fbxparse as fbx  # noqa: E402

PROPS = ROOT/'SourceAssets/Art/PhotorealPass/Props'
CONTENT = ROOT/'Content/Dink/Photoreal/Props'
BASE = 'SM_Potion_Flask_PR'
COLOURS = {55: 'Blue', 56: 'Red', 57: 'Purple', 75: 'Mega'}


def read(path):
    return json.loads(path.read_text())


class PotionFlasks(unittest.TestCase):
    def test_bindings_and_rewards(self):
        bindings = read(ROOT/'Content/Dink/Data/Art/families.json')['families']
        sites = [p for p in read(ROOT/'ImportData/placements.json')['placements'] if p['seq'] in COLOURS]
        self.assertEqual(Counter(p['script'] for p in sites),
                         {'rpotion':14, 'ppotion':10, 'bpotion':6, 'apotion':4, '':1})
        classes = {b['family']:b for b in bindings if b['family'].startswith('potion_')}
        pictures = {b['frame']:b for b in bindings if b['family'].startswith('75 ')}
        self.assertEqual(set(pictures), set(range(1,15)))
        for row in [*classes.values(), *pictures.values()]:
            self.assertEqual((row['fit'],row['scale']), ('none',1.3))
            self.assertTrue(row['scripted'] and row['shrink_on_pickup'])
        for row in pictures.values():
            self.assertTrue(row['mesh'].endswith('.SM_Potion_Flask_Mega_PR'))
        for p in sites:
            row = pictures[p['frame']] if p['seq']==75 else classes[p['class_id']]
            mesh = row.get('actor_meshes',{}).get(p['id'],row['mesh'])
            colour = 'Mega' if p['script']=='apotion' else COLOURS[p['seq']]
            suffix = '' if colour=='Red' else '_'+colour
            self.assertTrue(mesh.endswith('.SM_Potion_Flask'+suffix+'_PR'), p['id'])

    def test_shared_geometry_and_four_surfaces(self):
        catalog = read(PROPS/'manifest.json')
        notes = read(PROPS/'tools/notes.json')
        base = read(PROPS/'Potion_Flask/manifest.json')
        rows = [a for a in catalog['assets'] if a['name'].startswith('SM_Potion_Flask')]
        self.assertEqual(len(rows),4)
        self.assertIn(base,rows)
        for row in rows:
            self.assertEqual(row['fbx'],base['fbx'])
            self.assertEqual(row['dimensions_m'],[.159,.159,.36])
            self.assertEqual([row[f'lod{i}_triangles'] for i in range(3)],[1490,744,326])
            name = row['name']
            slot, = row['materials']
            self.assertEqual(row.get('slot_override',{}).get(base['materials'][0],base['materials'][0]),slot)
            self.assertEqual(catalog['integration']['assets'][name]['material_slots'],[slot])
            spec = catalog['integration']['materials'][slot]
            self.assertEqual(notes['potion_glass'][slot],spec)
            self.assertEqual(spec['procedural'],'potion')
            self.assertEqual(spec['cycle'],name.endswith('_Mega_PR'))
            self.assertEqual(spec['files'],{})
            self.assertIn(('/Game/Dink/Photoreal/Props/'+slot).encode(),(CONTENT/(name+'.uasset')).read_bytes())
            self.assertIn(b'/Game/Dink/Photoreal/Props/M_Potion_Flask',(CONTENT/(slot+'.uasset')).read_bytes())

    def test_exported_levels(self):
        source = PROPS/'Potion_Flask/SM_Potion_Flask_PR.fbx'
        self.assertEqual(source.read_bytes(), (PROPS/'_build'/source.name).read_bytes())
        _, nodes = fbx.parse(source)
        objects = next(n for n in nodes if n.name == 'Objects')
        levels = [m for m in objects.children
                  if m.name == 'Geometry' and m.props[1].startswith(BASE+'_LOD')]
        self.assertEqual(len(levels),3)
        for i,mesh in enumerate(sorted(levels,key=lambda m:m.props[1])):
            raw = mesh.first('Vertices').props[0]
            z = raw[2::3]
            self.assertAlmostEqual(min(z), 0., delta=.001)
            self.assertAlmostEqual(max(z), .36, delta=.001)
            indices = mesh.first('PolygonVertexIndex').props[0]
            self.assertEqual(len(indices), [1490,744,326][i]*3)
            edges = Counter()
            for a,b,c in zip(*[iter(indices)]*3):
                self.assertTrue(min(a,b)>=0 and c<0)
                edges.update(((a,b),(b,~c),(~c,a)))
            self.assertTrue(all(n==1 and edges[b,a]==1 for (a,b),n in edges.items()))
            colours = mesh.first('LayerElementColor').first('Colors').props[0]
            self.assertEqual(set(colours[3::4]), {0.,1.})

    def test_sprite_cycle(self):
        ini = (ROOT.parent/'bin/dink/dink.ini').read_text(encoding='latin1')
        for seq in COLOURS:
            self.assertRegex(ini,rf'(?m)^load_sequence \S+ {seq} 75 ')
        frames = re.findall(r'(?m)^set_frame_frame 75 (\d+) (\d+) (\d+)',ini)
        self.assertEqual({int(i):int(seq) for i,seq,j in frames if i==j},
                         {2:56,3:57,5:56,6:57,8:56,9:57,11:56,12:57,14:57})
        self.assertEqual(len(list((ROOT/'ImportData/sprites').glob('56_*.png'))),14)
        master = (CONTENT/'M_Potion_Flask.uasset').read_bytes()
        for term in (b'MaterialExpressionTime', b'Seconds/1.05', b'meniscus', b'AllStats'):
            self.assertIn(term,master)
