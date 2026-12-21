"""Compare the visible bases of hardbox-anchored shrubs with the terrain under each piece."""
import argparse
import json
from pathlib import Path

from PIL import Image
import sys
sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_thorn_bushes import check as check_damage

ROOT = Path(__file__).resolve().parents[2]
SITES = {154,182,192,243,254}


def pieces(folder, stem, n):
    row = json.loads((folder/(stem+'.jsonl')).read_text(encoding='utf-8-sig'))
    if row['screen'] != n:
        raise ValueError(f'Wrong map for {stem}')
    shrubs = {}
    for p in row['prims']:
        if not p['cn'].startswith('FamilyArt'):
            continue
        if not any(name in p['mesh'] for name in ('SM_Veg_ThornBush_', 'SM_Veg_Bush_Small_')):
            continue
        if not p['o']:
            continue
        key = p['o'], p['cn']
        if key in shrubs:
            raise ValueError(f'Repeated hedge segment {key}')
        shrubs[key] = p
    if not shrubs:
        raise ValueError(f'No shrubs on {n}')
    return shrubs


def shape(rows):
    return {key:(p['mesh'], p['min'][:2], p['max'][:2], p['t']) for key,p in rows.items()}


def check(folder, log, before=None):
    check_damage(folder,log,None)
    route = Path(__file__).with_name('shrub_roots.txt').read_text().splitlines()
    for line in route:
        if line.startswith('shot '):
            with Image.open(folder/Path(line).name) as im:
                im.verify()
    total = 0
    for n in sorted(SITES):
        rows = pieces(folder,f'site{n}',n)
        total += len(rows)
        for key,p in rows.items():
            gap = p['min'][2] - p['surface_cm']
            if abs(gap)>1.:
                raise ValueError(f'{key}: root clearance {gap:.1f} cm')
        if n == 154:
            flat = pieces(folder,'state0',154)
            restored = pieces(folder,'state1',154)
            if shape(rows) != shape(flat) or shape(rows) != shape(restored):
                raise ValueError('Changed mesh or footprint during terrain toggle')
            for key,p in rows.items():
                if abs(flat[key]['min'][2])>1. or abs(p['min'][2]-restored[key]['min'][2])>.25:
                    raise ValueError(f'{key}: height drift after terrain toggle')
    if before:
        for n,stem in ((154,'hedge'),(154,'last'),(154,'north'),(154,'hollow'),(182,'sprig'),(254,'ridge')):
            if shape(pieces(folder,stem,n)) != shape(pieces(before,stem,n)):
                raise ValueError(f'Changed mesh or footprint for {stem}')
    print(f'{total} shrub segments on {len(SITES)} slopes, terrain off and back on at 154')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/ShrubRoots')
    ap.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    ap.add_argument('--before', type=Path)
    args = ap.parse_args()
    check(args.folder, args.log, args.before)
