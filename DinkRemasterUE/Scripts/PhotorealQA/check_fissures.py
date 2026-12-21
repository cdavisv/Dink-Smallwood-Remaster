"""Check visible surfaces, damage transitions and walks from fissures.txt."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read(folder, stem):
    lines = (folder/(stem+'.jsonl')).read_text(encoding='utf-8-sig').splitlines()
    require(len(lines)>=4, 'Incomplete audit for '+stem)
    return [json.loads(line) for line in lines[-4:]]


def check(folder, log):
    events = log.read_text(errors='replace')
    shots = [folder/Path(line).name for line in Path(__file__).with_name('fissures.txt').read_text().splitlines()
             if line.startswith('shot ')]
    for path in shots:
        with path.open('rb') as image:
            require(image.read(8)==b'\x89PNG\r\n\x1a\n', 'Invalid capture '+path.name)
    places = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
    expected = [p for p in places if p['class_id']=='ground_crack' and p['id']!='S154_P44']
    require(len(expected)==8, 'Check the set of visible fissures')
    for frame, n in zip(read(folder,'floors'), (5,66,193,154)):
        require(frame['screen']==n, f'Expected screen {n}')
        seen = []
        for p in frame['prims']:
            name = p['mesh'].split('.')[-1]
            if p['o']=='S005_P19' or p['cn'] in {f'Decor_89_0{i}' for i in range(1,5)}:
                require(name != 'SM_DinkCard', f'{n} original crack still showing')
            if not name.startswith(('SM_Fissure','SM_SplitFloor')):
                continue
            surface = 'Shale' if n==154 else 'Oak'
            require([m['m'].split('.')[-1] for m in p['mats']]==['MI_Fissure_'+surface,'M_Fissure_Depth'],
                    f'{n} wrong materials on {name}')
            require(0<p['t']<=4000, f'{n} floor budget')
            for obj in p.get('is',[p]):
                middle = complex(*(sum(v)/2 for v in zip(obj['min'][:2],obj['max'][:2])))
                seen.append((name,middle))
        for place in (p for p in expected if p['screen']==n):
            label = 'SplitFloor' if n!=154 else 'Fissure'+{1:'Short',2:'Fork',3:'Deep',4:'Rift'}[place['frame']]
            target = complex(*place['world'])*100
            card = place['card']
            target += 100*complex(card['offset_x_m'], -card['offset_z_m']-card['height_m']*.5)
            match = next((s for s in seen if s[0]==f'SM_{label}_PR' and abs(s[1]-target)<5),None)
            require(match, f"{place['id']} missing or off centre")
            seen.remove(match)
        require(not seen, f'{n} duplicate {seen}')
    for frame, suffix in zip(read(folder,'house'), ('','_Burning','_Burnt','')):
        require(frame['screen']==439,'Wrong exterior')
        houses = [p for p in frame['prims'] if '/SM_Cottage_Stonebrook_PR' in p['mesh']]
        require(len(houses)==1 and houses[0]['mesh'].endswith('.SM_Cottage_Stonebrook_PR'+suffix),
                'Wrong cottage state '+suffix)
        if suffix=='_Burning':
            require(any(m['m'].endswith('.MI_Stonebrook_Embers') for m in houses[0]['mats']), 'Missing embers')
        require(not re.search(r'MI_Sprite_(154|158)_',str(frame['prims'])), 'Legacy damage artwork visible')
        marks = {p['id'] for p in places if p['screen']==439 and p['seq'] in (154,158)}
        require(len(marks)==13 and not any(p['o'] in marks for p in frame['prims']), 'Damage still drawn over roof')
    for vision, count in ((1,2),(2,11)):
        require(re.search(f'state swap screen 439 vision {vision} on: 1 visuals now .*?, {count} decal cards hidden',events),
                f'Wrong damage count for vision {vision}')
    players = [(int(n),float(x),float(y)) for n,x,y in re.findall(r'DINK PLAYER: screen=(\d+) map=([.\d]+),([.\d]+)',events)]
    # Two-pixel stripes on the original map border the pass at x=375 and 425.
    # Keep each failed approach separate from the crossing inside those lines.
    print('Player positions', players)
    require(any(n==5 and abs(x-415)<1 and 156<=y<=160 for n,x,y in players), 'Did not stop at broken floor')
    require(any(n==154 and 298<=x<=311 and 146<=y<=151 for n,x,y in players), 'Did not stop at the deep rift')
    require(any(n==154 and 429<=x<=431 and abs(y-61)<2 for n,x,y in players), 'Map boundary changed')
    # Dink can continue one stride after the walk command reaches x=383.
    require('DINK WALK: arrived; now on screen 154' in events and
            any(n==154 and 379<=x<=386 and abs(y-61)<2 for n,x,y in players), 'Walkable gap obstructed')
    print(f'{len(shots)} views, eight ground openings, four walks and four cottage views')


if __name__=='__main__':
    args = argparse.ArgumentParser(description=__doc__)
    args.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/Fissures')
    args.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    opts = args.parse_args()
    check(opts.folder,opts.log)
