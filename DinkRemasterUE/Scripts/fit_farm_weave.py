"""Fit the saved woven props without changing either map's scripts or positions."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BASE = '/Game/Dink/Props/Stonebrook/'
DEST = BASE + 'FarmWeave/'
SACK = 'SM_FeedSack_Jute_01'
BASKET = 'SM_Basket_Wicker_01'
PREVIOUS = {SACK: 'PhotorealFeedSackV1', BASKET: 'PhotorealBasketV1'}
SIZES = {SACK: [72.28,55.47,75], BASKET: [114.4,94.2,67.2]}


def install(home, yard):
    if any(room['schema'] != 'dink-art/1' or room['screen'] != n
           for room,n in ((home,1),(yard,439))):
        raise ValueError('Expected the cottage and its yard')
    pending = []
    expected = {('assets', SACK): SACK, ('assets', BASKET): BASKET,
                ('replacements', 'S001_P52'): SACK, ('elements', 'WickerBasket'): BASKET}
    for section in ('assets','replacements','elements'):
        for row in home[section]:
            name = row['mesh'].split('.')[-1]
            if name not in PREVIOUS:
                continue
            key = row.get('origin',row.get('name',name))
            if expected.pop((section,key), None) != name:
                raise ValueError('Unexpected woven prop ' + key)
            if section == 'assets' and [round(v,2) for v in row['expected_size_cm']] != SIZES[name]:
                raise ValueError('Changed prop dimensions')
            pending.append((row,'mesh',name))
    outside = [row for row in yard['replacements'] if row['origin']=='S439_P45']
    if expected or len(outside)!=1:
        raise ValueError('Missing woven prop')
    visual, = outside
    if visual['mesh'] != '/Game/Dink/Kits/Stonebrook/'+SACK+'.'+SACK:
        raise ValueError('Changed yard blocker')
    pending.append((visual,'visual_mesh',SACK))
    for row,key,name in pending:
        obj = name+'.'+name
        if row.get(key) not in (BASE+PREVIOUS[name]+'/'+obj, DEST+obj):
            raise ValueError('Unexpected package for '+name)
    for row,key,name in pending:
        row[key] = DEST+name+'.'+name


def verify(root):
    kit = root / 'SourceAssets/Art/Stonebrook/Refinements/FarmWeave'
    report = json.loads((root/'Saved/farm_weave_verify.json').read_text())
    spec = json.loads((kit/'art_manifest.json').read_text())['assets']
    for name in PREVIOUS:
        row = report[name]
        if (row['mesh'] != DEST+name or spec[name]['content_path'] != row['mesh']
                or row['triangles'] != row['render_triangles']
                or row['triangles'] != spec[name]['triangles']
                or sorted(row['slots']) != sorted(spec[name]['materials'])):
            raise ValueError('Recheck '+name)
        for path in [root/'Content'/(DEST[6:]+name+'.uasset'), kit/(name+'.fbx'),
                     kit/'FarmWeave.blend', kit/'art_manifest.json']:
            if hashlib.sha256(path.read_bytes()).hexdigest() != row['sha256'][path.name]:
                raise ValueError('Changed since verification '+path.name)


if __name__ == '__main__':
    verify(ROOT)
    paths = [ROOT/'Content/Dink/Data/Art'/f for f in ('stonebrook.json','stonebrook_exterior.json')]
    rooms = [json.loads(p.read_text()) for p in paths]
    install(*rooms)
    for p,room in zip(paths,rooms):
        p.write_text(json.dumps(room,indent=2)+'\n')
