"""Check the thorns at each detail level and the walk into the hedge on screen 58."""
import argparse
import json
from pathlib import Path
import re

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def draws(folder,n):
    row = json.loads((folder/f'{n}.jsonl').read_text(encoding='utf-8-sig'))
    if row['screen']!=n:
        raise ValueError(f'Missed screen {n}')
    return sorted((p['o'],p['mesh'],p['t'],p['min'],p['max'],p['mats'][0]['m']) for p in row['prims']
                  if 'SM_Veg_ThornBush_' in p['mesh'])


def placements(rows, old=False):
    counts = {'SM_Veg_ThornBush_01': (7936,19056), 'SM_Veg_ThornBush_02': (4656,5160)}
    layout = []
    for origin, mesh, triangles, low, high, mat in rows:
        expected = counts[mesh.rsplit('.',1)[-1]]
        if triangles != expected[0] and not (old and triangles == expected[1]):
            raise ValueError(f'Unexpected near count {triangles} for {mesh}')
        layout.append((origin,mesh,low,high,mat))
    return sorted(layout)


def check(folder,log,before,detail=False):
    text = log.read_text(errors='replace')
    if 'Error: ' in text or 'Fatal error:' in text:
        raise ValueError('Check capture errors')
    shots = [Path(line).name for line in Path(__file__).with_name('thorn_bushes.txt').read_text().splitlines()
             if line.startswith('shot ')]
    # The combined shrub root route visits the original three sites.
    sites = [(58,10),(122,19),(124,5)]
    if detail:
        sites.append((190,10))
    else:
        shots = [name for name in shots if name not in ('dry.png','drynear.png','opencoil.png')]
    for name in shots:
        with Image.open(folder/name) as im:
            if im.format!='PNG' or min(im.size)<540:
                raise ValueError(f'Incomplete shot {name}')
            im.verify()
    if re.findall(r'r.ForceLOD = "(-?\d+)"',text)!=['0','1','2','-1']:
        raise ValueError('Missing a forced detail level or automatic restore')
    for n,count in sites:
        result = draws(folder,n)
        if len(result)!=count or any('MI_Veg_DarkBark' not in d[-1] for d in result):
            raise ValueError(f'Wrong density or material on {n}')
        layout = placements(result)
        if before and layout != placements(draws(before,n),old=True):
            raise ValueError(f'Hedge origins, high detail or coverage changed on {n}')
    life = [int(n) for n in re.findall(r'Display: life = (\d+)',text.split("dink.Goto 58 382 331")[-1])]
    if len(life)!=2 or not 0<life[1]<life[0]:
        raise ValueError(f'Missing thorn damage, life readings {life}')
    stops = re.findall(r'DINK PLAYER: screen=58 map=([.\d]+),([.\d]+)',text)
    x,y = map(float,stops[-1])
    if abs(x-382)>2 or not 294<=y<=302:
        raise ValueError(f'Hedge stop changed to {x},{y}')
    print(f'{len(shots)} views, {sum(k for _,k in sites)} hedge sections on {len(sites)} screens, health {life[0]} to {life[1]} at {x},{y}')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/ThornBushes')
    parser.add_argument('--before',type=Path,help='Pre-pass thorn_bushes.txt captures')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log,args.before,detail=True)
