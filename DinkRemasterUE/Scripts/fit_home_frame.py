"""Fit the three verified screen 1 bays without changing transforms, collision or triggers."""
from pathlib import Path
import hashlib
import json

ROOT = Path(__file__).resolve().parents[1]
BASE = '/Game/Dink/Kits/Stonebrook/'
DEST = BASE+'Refinements/HewnFrame/'
WALL, WINDOW, DOOR = ('SM_Wall_Limewash_2m_01','SM_Window_Limewash_2m_01','SM_Doorway_Limewash_4m_01')
SIZES = {WALL:[200,38,350], WINDOW:[200,42,350], DOOR:[400,32,350]}


def layout():
    expected = {'SouthDoor':DOOR}
    for side,count,windows in [('North',8,(1,6)),('West',7,(2,4)),('East',7,(2,4))]:
        for i in range(count):
            expected[f'{side}Wall_{i}'] = WINDOW if i in windows else WALL
    for side in ('Left','Right'):
        for i in range(3):
            expected[f'SouthWall_{side}{i}'] = WALL
    return expected


def install(doc):
    if doc['schema']!='dink-art/1' or doc['screen']!=1:
        raise ValueError('Expected screen 1')
    pending = layout()
    specs = set(SIZES)
    replacements = []
    for section in ('assets','elements'):
        for item in doc[section]:
            name = item['mesh'].split('.')[-1]
            if name not in SIZES:
                continue
            if item['mesh'] not in [root+name+'.'+name for root in (BASE,DEST)]:
                raise ValueError('Unreviewed bay '+name)
            if section=='elements':
                if pending.pop(item['name'],None)!=name or not item['collision'] or not item['camera_occluder']:
                    raise ValueError('Check placement '+item['name'])
            else:
                if name not in specs or [round(v,3) for v in item['expected_size_cm']]!=SIZES[name]:
                    raise ValueError('Check dimensions '+name)
                specs.remove(name)
            replacements.append((item,DEST+name+'.'+name))
    if pending or specs:
        raise ValueError('Expected all 29 placements and three size checks')
    for item,path in replacements:
        item['mesh'] = path


def verify(root):
    source = root/'SourceAssets/Art/Stonebrook/Refinements/HewnFrame'
    report = json.loads((root/'Saved/hewn_frame_verify.json').read_text())
    spec = json.loads((source/'art_manifest.json').read_text())['assets']
    for name in SIZES:
        row = report[name]
        if row['mesh']!=DEST+name or row['triangles']!=spec[name]['triangles']:
            raise ValueError('Recheck '+name)
        for path in [root/'Content'/(DEST[6:]+name+'.uasset'),source/(name+'.fbx'),
                     source/'HewnFrame.blend',source/'art_manifest.json']:
            if hashlib.sha256(path.read_bytes()).hexdigest()!=row['sha256'][path.name]:
                raise ValueError('Changed since verification '+path.name)


if __name__=='__main__':
    verify(ROOT)
    path = ROOT/'Content/Dink/Data/Art/stonebrook.json'
    data = json.loads(path.read_text())
    install(data)
    path.write_text(json.dumps(data,indent=2)+'\n')
