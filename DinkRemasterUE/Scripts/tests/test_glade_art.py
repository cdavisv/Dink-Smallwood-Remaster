"""Check the high-crown pines, glade perimeter and bramble mesh contracts."""
import json
from pathlib import Path
import unittest
import sys


ROOT = Path(__file__).resolve().parents[2]
ART = ROOT/'Content/Dink/Data/Art'
ENV = ART.parent/'Environment'
SOURCE = ROOT/'SourceAssets/Art/PhotorealPass'
ASSETS = ROOT/'Content/Dink/Photoreal/Vegetation'


def read(path):
    return json.loads(path.read_text())


class ForestArt(unittest.TestCase):
    def test_material_catalogue_does_not_allow_unlisted_finishes(self):
        sys.path.insert(0,str(ROOT/'Scripts'))
        self.addCleanup(sys.path.remove,str(ROOT/'Scripts'))
        import art_standard_check as standard
        library,_,_ = standard.read_standard(standard.STANDARD)
        self.assertIn('MI_Env_Terrain_ForestFloor',library)
        self.assertIn('MI_Env_Terrain_MeadowTurf',library)
        self.assertNotIn('MI_Env_Terrain_FakeLayer',library)

    def test_hedge_detail_levels(self):
        source = SOURCE/'Vegetation'
        meshes = {m['name']:m for m in read(source/'manifest.json')['assets']}
        for i,counts in enumerate(((7936,4032,2276),(4656,1596,724)),1):
            near = counts[0]
            self.assertLessEqual(near,8000)
            name = f'SM_Veg_ThornBush_{i:02}'
            m = meshes[name]
            self.assertEqual(m['materials'],['MI_Veg_DarkBark'])
            self.assertEqual(m['lod0_triangles'],near)
            a,b,c = (entry['triangles'] for entry in m['lods'])
            self.assertEqual((a,b,c), counts)
            self.assertTrue(a==near and a>b>c>0)
            for entry in m['lods']:
                self.assertFalse(entry['issues'])
                self.assertTrue((source/entry['fbx']).is_file())
            self.assertIn(b'MI_Veg_DarkBark',(ASSETS/(name+'.uasset')).read_bytes())

    def test_hedge_export_geometry(self):
        sys.path.insert(0, str(ROOT/'Scripts/PhotorealQA'))
        import check_bramble_exports as bramble
        meshes = {m['name']:m for m in read(SOURCE/'Vegetation/manifest.json')['assets']}
        for i in bramble.BUSHES:
            name = f'SM_Veg_ThornBush_{i:02}'
            for row in meshes[name]['lods']:
                path = SOURCE/'Vegetation'/row['fbx']
                with self.subTest(file=path.name):
                    self.assertEqual(bramble.check(path,i,row['lod']), row['triangles'])
            bramble.check_coverage(i)

    def test_pines_keep_their_original_actors(self):
        actors = read(ROOT/'ImportData/placements.json')['placements']
        pines = {p['id'] for p in actors if p['screen']==134 and p['class_id']=='tree_pine_large'}
        self.assertEqual(len(pines),43)
        family, = [f for f in read(ART/'families.json')['families'] if f['family']=='tree_pine_large']
        replacements = {k:v for k,v in family['actor_meshes'].items() if 'SM_Glade_Pine_' in v}
        self.assertEqual(set(replacements),pines)
        self.assertEqual(len(set(replacements.values())),2)
        settings = read(ENV/'environment.json')['indoor']
        self.assertIn(134,settings['open_air_rooms'])
        self.assertNotIn(134,settings['skip_screens'])

    def test_glade_modules(self):
        row = read(ART/'structure_sets.json')['screens']['134']
        glade, = [h for h in row['houses'] if h['kind']=='pine-clearing']
        self.assertFalse(glade['hide'])
        self.assertFalse(row['footprints'])
        bank, = [m for m in glade['modules'] if m['mesh'].endswith('/SM_Glade_Bank')]
        self.assertEqual(bank['px'],[300,200])
        self.assertEqual(bank['scale'],[1,1,1])
        self.assertEqual(bank['offset_cm'],[0,0,0])
        for m in glade['modules']:
            if 'PineForestEdge' in m['mesh']:
                x,y,z = m['offset_cm']
                self.assertTrue(abs(x)>1800 or abs(y)>1300)
        for module in read(SOURCE/'Glade/manifest.json')['modules']:
            self.assertEqual(module['collision_hulls'],0)
            self.assertTrue(module['lod0_triangles']>module['lod1_triangles']>module['lod2_triangles']>0)
            asset = (ASSETS/(module['name']+'.uasset')).read_bytes()
            for mat in module['materials']:
                self.assertIn(mat.encode(),asset)

    def test_glade_capture_matches_every_actor_once(self):
        sys.path.insert(0,str(ROOT/'Scripts/PhotorealQA'))
        self.addCleanup(sys.path.remove,str(ROOT/'Scripts/PhotorealQA'))
        import check_glade
        layout = check_glade.pine_layout()
        self.assertEqual(len(layout),41)
        trees = [{'o':key,'mesh':value,'min':[1,2,3],'max':[4,5,6]} for key,value in layout.items()]
        # The other mesh can also appear inside the player's normal audit area.
        groups = [[p for p in trees if p['mesh'].endswith(f'_{i:02}')] for i in (1,2)]
        first, second = groups
        self.assertEqual(set(check_glade.check_pines(layout,[first+second,second])),set(layout))
        for case,rows in (
            ('missing',first[1:]),
            ('duplicate',first+first[:1]),
            ('wrong origin',first[1:]+[dict(first[0],o=second[0]['o'])]),
            ('fallback',first[1:]+[dict(first[0],default=True)]),
        ):
            with self.subTest(case=case), self.assertRaises(ValueError):
                check_glade.check_pines(layout,[rows,second])
