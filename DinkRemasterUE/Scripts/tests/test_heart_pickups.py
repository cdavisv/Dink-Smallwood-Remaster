"""Guard the three original heart picture families and the shared animated parent."""
from collections import Counter
import json
from pathlib import Path
import re
import unittest

ROOT = Path(__file__).resolve().parents[2]
KIT = ROOT/'SourceAssets/Art/PhotorealPass/Unclaimed'
ART = ROOT/'Content/Dink/Photoreal/Unclaimed'
HEARTS = {52:('heart_pickup','heart','Red',1), 53:('golden_heart','gheart','Gold',6),
          54:('small_heart','sheart','Red',8)}


def read(path):
    return json.loads(path.read_text())


class HeartPickups(unittest.TestCase):
    def test_placement_contract(self):
        placements = read(ROOT/'ImportData/placements.json')['placements']
        bindings = read(ROOT/'Content/Dink/Data/Art/families.json')['families']
        for seq,(key,script,colour,count) in HEARTS.items():
            sites = [p for p in placements if p['seq']==seq]
            self.assertEqual(Counter(p['script'] for p in sites),{script:count})
            binding, = [b for b in bindings if b['family']==key]
            self.assertEqual(binding['fit'],'footprint')
            self.assertTrue(binding['scripted'] and binding['fit_script_picture'] and binding['shrink_on_pickup'])
            self.assertTrue(binding['faces_camera'])  # seen from its side a heart is a plain ball
            self.assertTrue(binding['mesh'].endswith(f'.SM_Heart_{colour}_PR'))
            folder = 'golden_heart' if colour=='Gold' else 'heart_pickup'
            source = read(KIT/folder/('Heart_'+colour)/'manifest.json')
            self.assertCountEqual(source['origin_ids'][key],[p['id'] for p in sites])
            self.assertEqual(source['material_kind'],'heart_pulse')
            self.assertEqual(source['collision_hulls'],0)

    def test_shared_parent_and_distinct_bakes(self):
        catalog = read(KIT/'manifest.json')
        parent = 'M_Struct_Baked_HeartPulse'
        material = (ART/(parent+'.uasset')).read_bytes()
        for token in (b'MaterialExpressionTime',b'MaterialExpressionObjectRadius',b'MaterialExpressionWorldPosition',
                      b'Seconds / .60',b'width/34.0',b'height/29.0'):
            self.assertIn(token,material)
        for colour in ('Gold','Red'):
            name = f'Heart_{colour}_PR'
            mesh = (ART/('SM_'+name+'.uasset')).read_bytes()
            instance = (ART/('MI_'+name+'.uasset')).read_bytes()
            slot = 'MI_'+name
            self.assertIn(slot.encode(),mesh)
            self.assertIn(parent.encode(),instance)
            row = catalog['integration']['materials'][slot]
            self.assertEqual(row['kind'],'heart_pulse')
            self.assertEqual(set(row['files']),{'BC','N','ORM'})
            for role,file in row['files'].items():
                stem = 'T_'+name+'_'+role
                self.assertEqual(Path(file).stem,stem)
                self.assertIn(stem.encode(),instance)
        affected = [name for name,row in catalog['integration']['materials'].items()
                    if row.get('kind')=='heart_pulse']
        self.assertCountEqual(affected,['MI_Heart_Gold_PR','MI_Heart_Red_PR'])

    def test_sprite_cadence(self):
        ini = (ROOT.parent/'bin/dink/dink.ini').read_text(encoding='latin1')
        for seq in HEARTS:
            self.assertRegex(ini,rf'(?m)^load_sequence \S+ {seq} 75 ')
            reverse = re.findall(rf'(?m)^set_frame_frame {seq} ([678]) {seq} (\d+)',ini)
            self.assertEqual(reverse,[('6','4'),('7','3'),('8','2')])
            self.assertEqual(re.findall(rf'(?m)^set_frame_delay {seq} ([678]) 75\b',ini),list('678'))
