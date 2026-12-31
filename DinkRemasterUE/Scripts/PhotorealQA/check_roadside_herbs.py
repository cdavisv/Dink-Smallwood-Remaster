"""Validate plantain, dock and nettles in both sequence 65 and environment scatter."""
import argparse
from collections import Counter,defaultdict
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

QA = Path(__file__).resolve().parent
ROOT = QA.parents[1]
sys.path.insert(0,str(QA))
from check_shore_plants import MODELS, expected_root, identify, verify_stream, water_sites
from check_herb_exports import PLANTAIN,DOCK,NETTLE,SIZE

STREAM = {MODELS[i] for i in (2,4,5,6)}
OLD = {PLANTAIN:228, DOCK:132, NETTLE:504}
NEW = {PLANTAIN:1504, DOCK:768, NETTLE:918}
CUSTOM = {407:'pigpen',439:'stonebrook_exterior',471:'stonebrook_fields_471'}
LEVELS = {'S244_P35','S533_P10','S533_P06','S765_P36','S184_P23','S693_P21'}
WIND = {'S244_P35','S533_P10','S533_P06'}


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def survey():
    sites = defaultdict(list)
    for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']:
        if p['class_id'] in ('weed_small','weed_sprig'):
            require(p['seq']==65 and p['frame'] in (2,4,5,6),'Check family assignments')
            sites[p['screen']].append(p)
    require(len(sites)==113 and sum(map(len,sites.values()))==428,'Refresh sequence 65 survey')
    for screen,scene in CUSTOM.items():
        hidden = json.loads((ROOT/f'Content/Dink/Data/Art/{scene}.json').read_text())['hide_origins']
        require(all(p['id'] in hidden for p in sites[screen]),f'Check authored replacements on {screen}')
    return sites


def expected(screen,sites,vision):
    wanted = Counter()
    if screen not in CUSTOM:
        for p in sites:
            if p['id'] in ('S440_P05','S469_P24'):
                require(p['map_x']<0 or p['map_x']>=600,'Check offscreen records')
                continue
            if p['vision'] in (0,vision):
                wanted[p['id'] if p['representation']=='actor' else p['frame']] += 1
    return wanted


def read(path,screen,sites,vision=0,prior=False):
    scene = json.loads(path.read_text(encoding='utf-8-sig'))
    require(scene['screen']==screen,f'Wrong destination at {path.name}')
    actual,scatter,custom = Counter(),Counter(),Counter()
    bounds = {}
    frames = {p['id']:p['frame'] for p in sites}
    for item in scene['prims']:
        model = item['mesh'].split('.')[-1]
        if model not in NEW and model not in STREAM:
            continue
        cn = item['cn']
        if model in NEW:
            require(item['t']==NEW[model] or (prior and item['t']==OLD[model]),f'Stale {model} at {screen}')
        material, = item['mats']
        require(material['b'].endswith('.M_Veg_Foliage'),f'Foliage parent on {screen}')
        if model in STREAM:
            if item["a"]=="StaticMeshActor":  # Field 471 has its own authored stream.
                continue
            require(cn.startswith('FamilyArt'),f'Unexpected stream placement on {screen}')
        if cn.startswith('InstancedStaticMeshComponent_'):
            require('MID_MI_Veg_GroundCover_Scatter_' in material['m'],f'Scatter material on {screen}')
            scatter[model] += item['inst']
            continue
        require(material['m'].endswith('.MI_Veg_GroundCover'),f'Check herb material on {screen}')
        if cn=='EnvSwapVisual':
            custom[model]+=1
            continue
        if cn=='FamilyArt':
            site = item['o']
            frame = frames[site]
            actual[site] += 1
            instances = [item]
        else:
            require(cn.startswith('FamilyArt_Decor_65_'),f'Unexpected component {cn}')
            frame = int(cn.split('_')[3])
            site = cn
            instances = item['is']
            require(len(instances)==item['inst'],f'Incomplete instance audit on {screen}')
            actual[frame] += len(instances)
        for instance in instances:
            box = np.array(instance['min']+instance['max'])
            if cn!='FamilyArt':
                candidates = [p for p in sites if p['frame']==frame and p['representation']=='instance']
                site = identify(instance,candidates)
            require(site not in bounds,f'Duplicate herb at {site}')
            if model in STREAM:
                require(water_sites().get(site)==model,f'Unexpected stream plant at {site}')
                verify_stream(item,model,box,site)
            else:
                require(prior or site not in water_sites(),f'Missing stream plant at {site}')
                require((frame==2)==(model==NETTLE),f'Unexpected leaf type at {site}')
                require(abs(box[5]-box[2]-SIZE[model][2]*100)<.21,f'Check height at {site}')
            bounds[site] = (model,box)
    wanted = expected(screen,sites,vision)
    require(wanted==actual,f'Check {path.name}, missing {wanted-actual}, extra {actual-wanted}')
    if screen in CUSTOM:
        require(sum(custom.values())>0,f'Check custom ground cover at {screen}')
    return bounds,scatter,custom


def compare(site,current,previous,original=True):
    expected_move = [19,-50,0]*2 if original and site=='S244_P35' else np.zeros(6)
    require(np.max(abs(current-previous-expected_move))<.21,f'Unexpected movement at {site}')


def check(folder,log,before=None):
    total = gated = scattered = custom_count = 0
    for n,ps in survey().items():
        for vision in sorted({0}|{p['vision'] for p in ps}):
            key = str(n)+('_v' if vision else '')+'.jsonl'
            bounds,scatter,custom = read(folder/key,n,ps,vision)
            if vision:
                gated += len(bounds)-len(expected_normal)
            else:
                expected_normal = bounds
                total += len(bounds)
                scattered += sum(scatter.values())
                custom_count += sum(custom.values())
            if before:
                old,prior_scatter,prior_custom = read(before/key,n,ps,vision,True)
                original = False
                if n==244:
                    records = json.loads((before/key).read_text(encoding='utf-8-sig'))['prims']
                    original = any(i['o']=='S244_P35' and i['t']==OLD[DOCK] for i in records)
                require(prior_scatter==scatter,
                        f'Changed scatter totals on {n}. Check screen entry and streaming before the audit.')
                require(old.keys()==bounds.keys() and prior_custom==custom,f'Changed herb assignment at {n}')
                for k in old:
                    model,box = bounds[k]
                    prior_model,prior_box = old[k]
                    if model in STREAM and prior_model in NEW:
                        xy = (box[:2]+box[3:5])/2
                        old_xy = (prior_box[:2]+prior_box[3:5])/2
                        require(np.max(abs(xy-old_xy))<.21,f'Moved stream plant at {k}')
                        require(abs(box[2]-expected_root(k,prior_box[2]))<.21,f'Unexpected root height at {k}')
                    else:
                        require(model==prior_model,f'Changed herb variant at {k}')
                        compare(k,box,prior_box,original)
    views = []
    for script in ('roadside_herbs','roadside_details'):
        for row in (QA/(script+'.txt')).read_text().splitlines():
            if row.startswith('shot '):
                views.append(row.split('/')[-1])
    for key in views:
        with Image.open(folder/key) as im:
            im.load()
            require(im.width>=640 and im.convert('L').getextrema()[1]>20,'Bad view '+key)
    events = log.read_text(errors='replace')
    for level in (0,1,2,-1):
        require(events.count(f'r.ForceLOD = "{level}"')==len(LEVELS),f'Check forced LOD {level}')
    require('DINK CAPTURE: exec quit' in events and 'Warning: dink.Goto:' not in events,'Incomplete route')
    require(events.count('dink.World.Wind = "1"')==len(WIND),'Check wind captures')
    require(total==402 and gated==8,'Incomplete placement survey')
    print(f'{len(views)} views on 113 screens, {total} standard placements, {gated} vision placements, '
          f'{custom_count} environment replacements and {scattered} scatter observations')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('log',type=Path)
    parser.add_argument('--before',type=Path)
    args = parser.parse_args()
    check(args.folder,args.log,args.before)
