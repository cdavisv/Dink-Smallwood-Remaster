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


def check(folder,log,before):
    text = log.read_text(errors='replace')
    if 'Error: ' in text or 'Fatal error:' in text:
        raise ValueError('Check capture errors')
    shots = [Path(line).name for line in Path(__file__).with_name('thorn_bushes.txt').read_text().splitlines()
             if line.startswith('shot ')]
    for name in shots:
        with Image.open(folder/name) as im:
            if im.format!='PNG' or min(im.size)<540:
                raise ValueError(f'Incomplete shot {name}')
            im.verify()
    if re.findall(r'r.ForceLOD = "(-?\d+)"',text)!=['0','1','2','-1']:
        raise ValueError('Missing a forced detail level or automatic restore')
    for n,count in ((58,10),(122,19),(124,5)):
        result = draws(folder,n)
        if len(result)!=count or any('MI_Veg_DarkBark' not in d[-1] for d in result):
            raise ValueError(f'Wrong density or material on {n}')
        if before and result!=draws(before,n):
            raise ValueError(f'Hedge origins, high detail or coverage changed on {n}')
    life = [int(n) for n in re.findall(r'Display: life = (\d+)',text.split("dink.Goto 58 382 331")[-1])]
    if len(life)!=2 or not 0<life[1]<life[0]:
        raise ValueError(f'Missing thorn damage, life readings {life}')
    stops = re.findall(r'DINK PLAYER: screen=58 map=([.\d]+),([.\d]+)',text)
    x,y = map(float,stops[-1])
    if abs(x-382)>2 or not 294<=y<=302:
        raise ValueError(f'Hedge stop changed to {x},{y}')
    print(f'{len(shots)} views, 34 hedge sections on three screens, health {life[0]} to {life[1]} at {x},{y}')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/ThornBushes')
    parser.add_argument('--before',type=Path,help='Pre-pass rock_beds.txt captures')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log,args.before)
