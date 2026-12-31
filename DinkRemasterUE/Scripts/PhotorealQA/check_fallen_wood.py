"""Verify rendered sequence 91, including the cross-screen branch and submerged log."""
import argparse
from collections import defaultdict
import json
from pathlib import Path
import sys

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_fallen_wood_exports import LOG, BRANCH, TWIG, BOUNDS

ROOT = Path(__file__).resolve().parents[2]
COUNTS = {LOG:5536, BRANCH:2648, TWIG:1474}
OLD = {LOG:2518, BRANCH:929, TWIG:236}
FRAMES = {1:TWIG,2:LOG,3:LOG,4:BRANCH,5:TWIG}
ACTORS = {'S244_P06','S244_P07','S244_P11','S470_P04','S691_P03','S728_P08','S765_P02'}
LEVELS = {'S244_P06','S244_P07','S244_P11','S502_P16','S618_P04','S650_P03','S752_P01','S765_P02'}
DETAILS = ('mouth','break','peel','twig','spur')


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def survey():
    rows = defaultdict(dict)
    for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']:
        if p['seq']!=91:
            continue
        sites = rows[p['screen']]
        if p['id']=='S470_P04':
            require(p['map_y']==433,'Check cross-screen placement')
            sites = rows[502]
        sites[p['id']] = p['frame']
    require(len(rows)==13 and sum(map(len,rows.values()))==22, 'Review the route')
    return rows


def read(folder, screen, sites, before):
    scene = json.loads((folder/f'{screen}.jsonl').read_text(encoding='utf-8-sig'))
    require(scene['screen']==screen, f'Wrong screen at {screen}')
    result = {}
    scatter = []
    for item in scene['prims']:
        model = item['mesh'].split('.')[-1]
        if model not in COUNTS:
            continue
        require(item['t']==COUNTS[model] or (before and item['t']==OLD[model]),
                f'Check {model} on screen {screen}')
        slots = ['MI_Veg_Deadwood','MI_Veg_DeadwoodEnd']
        if item['t']==OLD[model] and model!=LOG:
            slots.pop()
        names = [m['m'].split('.')[-1] for m in item['mats']]
        if item['cn'].startswith('InstancedStaticMeshComponent_'):
            names = [s[4:].rsplit('_',1)[0] if s.startswith('MID_') else s for s in names]
        require(names==slots and
                all(m['b'].endswith('.M_Veg_Bark') for m in item['mats']), f'Check bark at {screen}')
        site = item['o']
        if not site:
            if item['cn'].startswith('InstancedStaticMeshComponent_'):
                scatter.append((model,item['inst']))
                continue
            require(item['inst']==1, f'Check grouped sites on {screen}')
            site, = [k for k,v in sites.items() if k not in ACTORS and item['cn']==f'FamilyArt_Decor_91_{v:02d}_0']
        else:
            require(site in ACTORS and item['cn']=='FamilyArt',f'Unexpected actor {site}')
        require(site in sites and site not in result and model==FRAMES[sites[site]], f'Unexpected site {site}')
        require(abs(item['max'][2]-item['min'][2]-100*BOUNDS[model][2])<.2, f'Height at {site}')
        if site=='S671_P64':
            require(item['max'][2]<0,'Check underwater log')
        result[site] = item['min']+item['max']
    require(set(result)==set(sites),f'Missing placements at {screen}')
    if screen==320:
        require(sorted(scatter)==sorted([(BRANCH,6),(BRANCH,5),(TWIG,10)]),'Review screen 320 scatter')
    return result


def check(folder,before,log):
    views = list(DETAILS)
    for screen,sites in survey().items():
        bounds = read(folder,screen,sites,False)
        if before:
            prior = read(before,screen,sites,True)
            for site in sites:
                require(max(abs(x-y) for x,y in zip(bounds[site],prior[site]))<.2, f'Moved {site}')
        views.append('play'+str(screen))
        views.extend(sites)
    for site in LEVELS:
        views.extend(f'{site}_L{i}' for i in range(3))
    for key in views:
        with Image.open(folder/(key+'.png')) as image:
            image.load()
            require(image.width>=640 and image.convert('L').getextrema()[1]>20,f'Check capture {key}')
    events = log.read_text(errors='replace')
    for level in (0,1,2,-1):
        require(events.count(f'r.ForceLOD = "{level}"')==len(LEVELS), f'Check forced level {level}')
    require('DINK CAL: no actor' not in events and 'DINK CAPTURE: exec quit' in events,'Check route completion')
    print(f'{len(views)} captures on 13 screens, 22 placements and 21 additional scatter instances')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('log', type=Path)
    parser.add_argument('--before',type=Path)
    args = parser.parse_args()
    check(args.folder,args.before,args.log)
