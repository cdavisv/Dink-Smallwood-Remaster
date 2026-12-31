"""Switch just the starting beds after fresh saved-package verification."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NAME = 'SM_Bed_Oak_01'
BASE = '/Game/Dink/Props/Stonebrook/'
PREVIOUS = BASE + 'PhotorealPropsV1/' + NAME + '.' + NAME
TARGET = BASE + 'CottageBeds/' + NAME
BINDING = TARGET + '.' + NAME


def install(room):
    if room['schema'] != 'dink-art/1' or room['screen'] != 1:
        raise ValueError('Expected screen 1')
    pending = []
    expected = {('assets', None), ('replacements', 'S001_P23'), ('replacements', 'S001_P24')}
    for section in ('assets', 'replacements', 'elements'):
        for row in room[section]:
            if row['mesh'].split('.')[-1] != NAME:
                continue
            key = section, row.get('origin')
            if key not in expected or row['mesh'] not in (PREVIOUS, BINDING):
                raise ValueError('Unexpected bed binding')
            if section == 'assets' and [round(x, 2) for x in row['expected_size_cm']] != [251, 137, 112]:
                raise ValueError('Changed bed dimensions')
            expected.remove(key)
            pending.append(row)
    if expected or len({row['mesh'] for row in pending}) != 1:
        raise ValueError('Incomplete bed set')
    for row in pending:
        row['mesh'] = BINDING


def verify(root):
    kit = root / 'SourceAssets/Art/Stonebrook/Refinements/CottageBeds'
    record = json.loads((root / 'Saved/cottage_beds_verify.json').read_text())[NAME]
    spec = json.loads((kit / 'art_manifest.json').read_text())['assets'][NAME]
    if (record['mesh'] != TARGET or spec['content_path'] != TARGET
            or record['triangles'] != record['render_triangles']
            or record['triangles'] != spec['triangles']
            or sorted(record['slots']) != sorted(spec['materials'])):
        raise ValueError('Recheck the bed in Unreal')
    for file in [root / 'Content' / (TARGET[6:] + '.uasset'), kit / (NAME + '.fbx'),
                 kit / 'CottageBeds.blend', kit / 'art_manifest.json']:
        if hashlib.sha256(file.read_bytes()).hexdigest() != record['sha256'][file.name]:
            raise ValueError('Changed since verification ' + file.name)


if __name__ == '__main__':
    verify(ROOT)
    path = ROOT / 'Content/Dink/Data/Art/stonebrook.json'
    data = json.loads(path.read_text())
    install(data)
    path.write_text(json.dumps(data, indent=2) + '\n')
