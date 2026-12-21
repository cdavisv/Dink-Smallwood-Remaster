"""Measure the gated buildings and crossing in story_structures.txt."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
ROUTE = Path(__file__).with_name('story_structures.txt')
SCREEN_STATES = {
    '489_clear': (489,0), '489_1': (489,1), '489_after': (489,0),
    '731_clear': (731,0), '731_1': (731,1), '731_after': (731,0),
    '533_clear': (533,0), '533_1': (533,1), '533_2': (533,2), '533_after': (533,0),
    'ruin': (533,1), 'repair': (533,2),
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(folder, log):
    events = log.read_text(errors='replace')
    route = ROUTE.read_text().splitlines()
    images = [folder/Path(line).name for line in route if line.startswith('shot ')]
    for path in images:
        with path.open('rb') as image:
            require(image.read(8)==b'\x89PNG\r\n\x1a\n',f'Bad capture {path.name}')
    houses = json.loads((ROOT/'Content/Dink/Data/Art/structure_sets.json').read_text())['screens']
    kit = ROOT/'SourceAssets/Art/PhotorealPass/RiverBridge/manifest.json'
    models = {row['name']:row for row in json.loads(kit.read_text())['modules']}
    for key,(screen,vision) in SCREEN_STATES.items():
        lines = (folder/(key+'.jsonl')).read_text(encoding='utf-8-sig').splitlines()
        frame = json.loads(lines[-1])
        require(frame['screen']==screen,'Wrong screen in '+key)
        required, seen = Counter(), Counter()
        owners = set()
        for group in houses[str(screen)]['houses']:
            if 'vision' not in group:
                continue
            origin, = group['hide']
            owners.add(origin)
            if group['vision']==vision:
                for module in group['modules']:
                    required[(origin,Path(module['mesh']).name)]+=1
        require(sum(required.values())==({489:13,731:26,533:2}[screen] if vision else 0),
                'Incomplete or unexpected structure list for '+key)
        spans = []
        for p in frame['prims']:
            name = p['mesh'].split('.')[-1]
            origin = p['o']
            if origin not in owners and not name.startswith(('SM_Island_Hut_Round','SM_Island_Fence_Lattice','SM_WindemereBridge_')):
                continue
            require(name!='SM_DinkCard', f'{key} still shows old artwork at {origin}')
            materials = [m['m'].split('.')[-1] for m in p['mats']]
            require(materials and not any('Default' in m or 'Sprite_' in m for m in materials),
                    f'{key} unresolved materials at {origin}')
            instances = p.get('is',[])
            seen[(origin,name)]+=len(instances)
            if name in models:
                model = models[name]
                require(materials==model['materials'], f'{key} timber or rope material is missing')
                require(p['t']==model['lod0_triangles']<=10000, f'{key} wrong geometry')
                spans.extend(instances)
            elif name=='SM_Island_Fence_Lattice_PR':
                require('MI_Island_Bamboo' in materials and 'MI_Struct_Rope' in materials, 'Missing bamboo or rope')
                for obj in instances:
                    require(170 < obj['max'][2]-obj['min'][2] < 182, f'{key} rail height')
            elif name=='SM_Island_Hut_Round_PR':
                require('MI_Island_PalmThatch' in materials, 'Missing thatch')
        require(seen==required, f'{key} wrong geometry {seen-required}, absent {required-seen}')
        if spans:
            north,south = sorted(spans,key=lambda s:s['min'][1])
            gap = south['min'][1]-north['max'][1]
            require((400<gap<510) if vision==1 else (-15<gap<=0),f'{key} bridge gap {gap:.1f} cm')
        print(key,sum(seen.values()),'modules')

    # These captures rely on s4-1st, without a manual vision command.
    story9 = events.split('exec dink.Fact story 9')[-1]
    broken, fixed = story9.split('exec dink.Fact story 10')
    require('exec dink.Vision' not in story9 and 'SCR_533 vision 1:' in broken and 'SCR_533 vision 2:' in fixed,
            'Expected story-driven bridge changes')
    def players(section):
        return [(float(x),float(y)) for x,y in re.findall(r'DINK PLAYER: screen=533 map=([.\d]+),([.\d]+)',section)]
    for section in [broken,fixed]:
        heights = re.findall(r'ground ([-.\d]+) cm, player surface ([-.\d]+) cm',section)
        require(heights and float(heights[0][0]) < -28 and abs(float(heights[0][1])-52)<1,
                'Player followed the bed instead of the deck')
        require(players(section) and players(section)[0][1]>310,'Walk did not start on the southern bank')
    require(210<players(broken)[-1][1]<214 and 'DINK WALK: timed out' in broken, 'Wrong stop at break')
    require(any(182<y<194 for x,y in players(fixed)) and players(fixed)[-1][1]<73 and
            fixed.count('DINK WALK: arrived; now on screen 533')>=2, 'Cannot cross after the repair')
    print(f'{len(images)} views and {len(SCREEN_STATES)} audits. Both bridge states and the crossing passed.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/IslandWork')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log)
