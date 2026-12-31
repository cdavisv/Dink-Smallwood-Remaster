"""Update only the screen 1 floor bindings after native package verification."""
from pathlib import Path
import json
import hashlib

ROOT = Path(__file__).resolve().parents[1]
BASE = '/Game/Dink/Kits/Stonebrook/'
FLOOR = 'SM_Floor_Oak_2m_01'
OLD = BASE+'Refinements/FloorOakV1/'+FLOOR+'.'+FLOOR
NEW = BASE+'Refinements/LaidOak/'+FLOOR+'.'+FLOOR
CEILING = BASE+'SM_Ceiling_Oak_2m_01.SM_Ceiling_Oak_2m_01'
PITCH = '/Game/Dink/Refinements/InteriorRoofSharedV1/Meshes/SM_IndoorRoof_'


def install(doc):
    if doc['schema']!='dink-art/1' or doc['screen']!=1:
        raise ValueError('Expected the screen 1 house')
    rows = [row for row in doc['elements'] if row['mesh'] in (OLD,NEW)]
    specs = [row for row in doc['assets'] if row['mesh'] in (OLD,NEW)]
    if len(rows)!=56 or len(specs)!=1 or {x['name'] for x in rows}!={f'Floor_{x}_{y}' for x in range(8) for y in range(7)}:
        raise ValueError('Expected the full 8 by 7 oak grid')
    # The flat ceiling only belonged to the pre-truss room. Never retire a
    # live mesh, or drop the size check on any of the remaining modules.
    if len({r['mesh'] for r in doc['elements'] if r['mesh'].startswith(PITCH)})!=8:
        raise ValueError('Missing pitched roof')
    if CEILING in json.dumps({k:v for k,v in doc.items() if k!='assets'}):
        raise ValueError('Flat ceiling still in use')
    for row in rows+specs:
        row['mesh'] = NEW
    specs[0]['expected_size_cm'] = [199.4,200.,11.]
    doc['assets'] = [x for x in doc['assets'] if x['mesh']!=CEILING]


if __name__=='__main__':
    package = NEW.split('.')[0]
    report = json.loads((ROOT/'Saved/laid_oak_verify.json').read_text())
    if report['mesh']!=package or report['triangles']!=896 or not (ROOT/'Content'/(package[6:]+'.uasset')).is_file():
        raise ValueError('Run import_laid_oak.py in verification mode first')
    source = ROOT/'SourceAssets/Art/Stonebrook/Refinements/LaidOak'
    for p in (ROOT/'Content'/(package[6:]+'.uasset'),source/(FLOOR+'.fbx'),source/'art_manifest.json'):
        if hashlib.sha256(p.read_bytes()).hexdigest()!=report['sha256'][p.name]:
            raise ValueError('File changed since native verification '+p.name)
    path = ROOT/'Content/Dink/Data/Art/stonebrook.json'
    data = json.loads(path.read_text())
    install(data)
    path.write_text(json.dumps(data,indent=2)+'\n')
