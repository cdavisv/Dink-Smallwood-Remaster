"""Compare the six boulder cameras and the installed positions of Field A."""
import argparse
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def stones(path, screen):
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    require(data['screen'] == screen, f'Unexpected map in {path.name}')
    rows = []
    for prim in data['prims']:
        if not prim['mesh'].endswith('.SM_Boulder_Field_A_PR'):
            continue
        require(prim['t']==5600 and not prim.get('default'), 'Unexpected boulder geometry')
        require(any(m['m'].endswith('.MI_Boulder_Field_A_PR') for m in prim['mats']), 'Missing boulder bake')
        rows.append((prim['o'], prim['min'], prim['max']))
    require(rows, f'No field stone in {path.name}')
    if screen == 277:
        require(any(o=='S277_P03' and hi[2]-lo[2]>300 for o,lo,hi in rows), 'Missing enlarged stone')
    return sorted(rows)


def check(folder, log, before):
    events = log.read_text(errors='replace')
    for error in ('Error: ', 'Fatal error:', 'Failed to compile Material', 'Warning: dink.Goto:', 'missing usage flag'):
        require(error not in events, 'Check capture log for ' + error)
    for stem, screen in (('west',439), ('east',439), ('hill',244), ('push',277), ('moss',277), ('dark',122)):
        with Image.open(folder/(stem+'.png')) as im:
            require(im.format=='PNG' and min(im.size)>=540, 'Incomplete capture of '+stem)
            im.verify()
        name = stem+'.jsonl'
        rows = stones(folder/name, screen)
        if before:
            require(stones(before/name, screen)==rows, 'Boulder moved in '+stem)
    print('Six views on four screens including the enlarged S277_P03')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/FieldStone')
    ap.add_argument('--before', type=Path)
    ap.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = ap.parse_args()
    check(args.folder, args.log, args.before)
