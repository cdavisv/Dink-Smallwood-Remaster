"""Bind the verified dining set on screen 1, retaining actor identity and transforms."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
BASE = '/Game/Dink/Props/Stonebrook/PhotorealPropsV1/'
DEST = '/Game/Dink/Props/Stonebrook/DiningOak/'
TABLE, CHAIR = 'SM_Table_Oak_01', 'SM_Chair_Oak_01'
SIZES = {TABLE: [265, 149.8, 90], CHAIR: [65, 53.75, 100.5]}


def install(doc):
    if doc['schema'] != 'dink-art/1' or doc['screen'] != 1:
        raise ValueError('Expected screen 1')
    expected = {('assets', TABLE): TABLE, ('assets', CHAIR): CHAIR,
                ('replacements', 'S001_P22'): TABLE,
                ('elements', 'Chair1'): CHAIR, ('elements', 'Chair2'): CHAIR}
    pending = []
    for section in ('assets', 'replacements', 'elements'):
        for row in doc[section]:
            name = row['mesh'].split('.')[-1]
            if name not in SIZES:
                continue
            key = row.get('origin', row.get('name', name))
            if expected.pop((section, key), None) != name:
                raise ValueError('Unexpected dining piece ' + key)
            if row['mesh'] not in (BASE+name+'.'+name, DEST+name+'.'+name):
                raise ValueError('Unexpected mesh ' + row['mesh'])
            if section == 'assets':
                size = [round(v, 2) for v in row['expected_size_cm']]
                # The earlier manifest included 6 mm above the actual breadboard pins.
                if size != SIZES[name] and not (name == TABLE and size == [265, 149.8, 90.6]):
                    raise ValueError('Changed dimensions ' + name)
            pending.append((row, name, section))
    if expected:
        raise ValueError('Incomplete dining set')
    for row, name, section in pending:
        row['mesh'] = DEST+name+'.'+name
        if section == 'assets':
            row['expected_size_cm'] = SIZES[name][:]


def verify(root):
    source = root/'SourceAssets/Art/Stonebrook/Refinements/DiningOak'
    report = json.loads((root/'Saved/dining_oak_verify.json').read_text())
    spec = json.loads((source/'art_manifest.json').read_text())['assets']
    for name in SIZES:
        row = report[name]
        if row['mesh'] != DEST+name or row['triangles'] != spec[name]['triangles'] or row['slots'] != ['MI_Joinery_Oak']:
            raise ValueError('Recheck ' + name)
        for path in [root/'Content'/(DEST[6:]+name+'.uasset'), source/(name+'.fbx'),
                     source/'DiningOak.blend', source/'art_manifest.json']:
            if hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256'][path.name]:
                raise ValueError('Changed since verification ' + path.name)


if __name__ == '__main__':
    verify(ROOT)
    path = ROOT/'Content/Dink/Data/Art/stonebrook.json'
    data = json.loads(path.read_text())
    install(data)
    path.write_text(json.dumps(data,indent=2)+'\n')
