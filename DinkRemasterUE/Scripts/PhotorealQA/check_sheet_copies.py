"""Check the snow coast, its return trip and all three Darklands originals."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def check(folder, log):
    events = log.read_text(errors='replace')
    require(not any(bad in events for bad in ('Error: ', 'Fatal error:', 'missing usage flag',
                                               'Failed to compile Material', 'missing mesh /Game/')),
            'Check capture errors and materials')
    owners = {'S153_P01':'S154_P15', 'S153_P02':'S154_P23', 'S153_P03':'S154_P01'}
    matches = re.findall(r'DINK FAMILY DUPLICATES: detached (\w+) owned by (\w+)',events)
    require(sorted(matches)==sorted(owners.items()), f'Unexpected separated copies {matches}')
    expected = Counter({('S154_P15','SM_Veg_ThornBush_02'):2, ('S154_P23','SM_Shrine_Glass_PR'):1,
                        ('S154_P01','SM_Dragon_Statue_PR'):1})
    for name in ('before','before_sea','statues','shrine','overhead','after','after_sea'):
        with Image.open(folder/(name+'.png')) as image:
            require(image.format=='PNG' and min(image.size)>=540,f'Incomplete image {name}')
            image.verify()
    for name,screen in [('before',153),('statues',154),('shrine',154),('after',153)]:
        row = json.loads((folder/(name+'.jsonl')).read_text(encoding='utf-8-sig'))
        require(row['screen']==screen,f'Unexpected map in {name}')
        require(not any(p.get('o') in owners for p in row['prims']), f'Offshore duplicate in {name}')
        if screen==154:
            visible = Counter((p['o'],p['mesh'].split('.')[-1]) for p in row['prims'] if p.get('o') in owners.values())
            require(visible==expected, f'Changed owner meshes in {name} {visible}')
    print('7 views, 3 detached copies suppressed, both Darklands audits retain all three owners')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/SheetCopies')
    ap.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = ap.parse_args()
    check(args.folder,args.log)
