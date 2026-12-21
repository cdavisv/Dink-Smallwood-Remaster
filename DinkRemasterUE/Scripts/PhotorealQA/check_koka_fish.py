"""Check the fish sequence, splash locations, static fish and southbound walk from koka_fish.txt."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
ROUTE = Path(__file__).with_name('koka_fish.txt')


def require(test, message):
    if not test:
        raise ValueError(message)


def centre(obj):
    return complex(*(sum(pair)/2 for pair in zip(obj['min'][:2], obj['max'][:2])))


def check(folder, log):
    route = ROUTE.read_text().splitlines()
    commands = [line for line in route if line.startswith('dink.SceneAudit ')]
    events = log.read_text(errors='replace')
    placements = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
    screens = {r['screen']:r['corners'] for r in json.loads((ROOT/'ImportData/screens.json').read_text())['screens']}
    fish = defaultdict(list)
    for p in placements:
        if p['class_id'] in ('fish','fish_flopping'):
            fish[p['screen']].append(p)
    require(sum(map(len,fish.values())) == 12, 'Expected eight live and four resting fish')
    shots = [folder / Path(line).name for line in route if line.startswith('shot ')]
    for path in shots:
        with path.open('rb') as f:
            require(f.read(8) == b'\x89PNG\r\n\x1a\n', f'Bad screenshot {path.name}')
    splashes = set()
    for n, places in sorted(fish.items()):
        name = f'{n}.jsonl'
        count = sum(line.endswith('/'+name) for line in commands)
        lines = (folder/name).read_text(encoding='utf-8-sig').splitlines()
        require(count > 0 and len(lines)>=count, f'Incomplete scene log {n}')
        rows = [json.loads(l) for l in lines[-count:]]
        require(all(r['screen']==n for r in rows), f'Wrong screen in {name}')
        for r in rows:
            for p in r['prims']:
                for mat in p['mats']:
                    require(not re.search(r'MI_Sprite_(433|434|439|441)_',mat['m']), f'{n} still shows a card')
        if places[0]['class_id'] == 'fish_flopping':
            beached = [p for p in rows[-1]['prims'] if '/SM_Trout_' in p['mesh']]
            require(len(beached)==len(places), f'{n} beach mesh count')
            for placement in places:
                desired = complex(*placement['world'])*100
                prop = min(beached,key=lambda obj:abs(centre(obj)-desired))
                colour = 'Silver' if placement['seq']==439 and placement['frame']==1 else 'Gold'
                require(abs(centre(prop)-desired)<25 and prop['mesh'].endswith(f'.SM_Trout_{colour}_PR'),
                        f'{n} wrong beach fish at {desired}')
                require(prop['t']==1800 and prop['max'][2]-prop['min'][2]<16, f'{n} bad resting pose')
            print(f'{n}  {len(beached)} trout on their sides')
            continue

        def world(x,y):
            c = screens[n]
            u,v = x/600,y/400
            return 100*((1-v)*((1-u)*complex(*c['nw'])+u*complex(*c['ne']))+
                        v*((1-u)*complex(*c['sw'])+u*complex(*c['se'])))

        landings = []
        for place in places:
            origin = place['id']
            x,y = place['map_x'],place['map_y']
            start, end = world(x,y), world(x-30,y+1)
            landings.append(end)
            seen = []
            for i,r in enumerate(rows):
                actors = [p for p in r['prims'] if p['o']==origin]
                require(len(actors)<=1, f'Duplicate live fish {origin}')
                if not actors:
                    continue
                obj = actors[0]
                require(obj['mesh'].endswith('.SK_Fish_PR') and obj['mats'][0]['m'].endswith('.MI_Fish_PR'),
                        f'Wrong body on {origin}')
                u = (centre(obj)-start)/(end-start)
                require(-.03<=u.real<=1.03 and abs(u.imag)<.03, f'{origin} missed the splash line')
                z = sum((obj['min'][2],obj['max'][2]))/2
                expected = 490*.7*.7*u.real*(1-u.real)
                require(abs(z-expected)<7., f'{origin} left its arc at frame {i}: {z} vs {expected}')
                seen.append(i)
            require(0<len(seen)<len(rows) and f'script=fish1 brain=9 map={x},{y} hp=25 origin={origin}' in events,
                    f'No live jump with a hidden interval for {origin}')
            print(f'{origin}  visible frames {seen}')
        for r in rows:
            for p in r['prims']:
                if '/SM_TroutSplash_' in p['mesh']:
                    require(min(abs(centre(p)-z) for z in landings)<10, f'Splash left the scripted landing on {n}')
                    require(p['mats'][0]['m'].endswith('.M_TroutFoam_PR'), 'Missing splash material')
                    splashes.add(p['mesh'].split('.')[-1])
    require(splashes=={f'SM_TroutSplash_{i}_PR' for i in (1,2,3)}, f'Missing spray poses {splashes}')
    require('DINK WALK: screen changed; now on screen 759' in events, 'Southern crossing failed')
    print(f'{len(shots)} captures, three splash poses, causeway walk to 759')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/Trout')
    parser.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log)
