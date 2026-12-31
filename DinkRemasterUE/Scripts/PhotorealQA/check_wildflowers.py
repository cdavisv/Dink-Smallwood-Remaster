"""Verify sequence 66 models, materials, wind and camera coverage in Unreal."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

QA = Path(__file__).resolve().parent
ROOT = QA.parents[1]
sys.path.insert(0,str(QA))
from check_flower_exports import DAISIES, MIXED, BED, SIZE

OFFSETS = {'S306_P05':-3,'S309_P02':-16,'S396_P04':-5,'S523_P04':-4}
BANKS = {'S347_P09':[552,220,0], 'S507_P09':[-1350,-245,0], 'S628_P01':[-625,-134,0]}
OLD = {DAISIES:862, MIXED:726, BED:1428}
NEW = {DAISIES:2574, MIXED:1904, BED:4992}
LEVELS = {'S320_P06','S320_P08','S437_P03','S683_P04','S343_P03','S507_P09'}
WIND = {'S320_P06','S320_P08','S437_P03'}


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def survey():
    sites = defaultdict(list)
    for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']:
        if p['class_id'] in ('flower_small','flower_bed_row'):
            bed = p['class_id']=='flower_bed_row'
            require(p['seq']==66 and (p['frame']==1)==bed and p['vision']==0,'Check family assignments')
            sites[p['screen']].append(p)
    require(len(sites)==18 and sum(map(len,sites.values()))==25,'Refresh sequence 66 survey')
    return sites


def read(path,screen,sites,prior=False):
    scene = json.loads(path.read_text(encoding='utf-8-sig'))
    require(scene['screen']==screen,f'Wrong destination at {path.name}')
    actual,scatter = Counter(),Counter()
    bounds = {}
    for item in scene['prims']:
        model = item['mesh'].split('.')[-1]
        if model not in NEW:
            continue
        cn = item['cn']
        require(item['t']==NEW[model] or (prior and item['t']==OLD[model]),f'Stale {model} at {screen}')
        foliage,*others = item['mats']
        require(foliage['b'].endswith('.M_Veg_Foliage'),f'Foliage parent on {screen}')
        require(len(others)==int(model==BED),f'Wrong sections on {screen}')
        if cn.startswith('InstancedStaticMeshComponent_'):
            require(model!=BED and 'MID_MI_Veg_GroundCover_Scatter_' in foliage['m'],
                    f'Scatter material on {screen}')
            scatter[model] += item['inst']
            continue
        require(foliage['m'].endswith('.MI_Veg_GroundCover'),f'Check flower material on {screen}')
        if model==BED:
            soil, = others
            require(soil['m'].endswith('.MI_Terrain_TransitionDirt_Tilled') and
                    soil['b'].endswith('.M_Veg_Bark'),f'Soil material on {screen}')
            require(cn.startswith('FamilyArt_Decor_66_01_'),f'Unexpected bed component {cn}')
            instances = item['is']
            require(len(instances)==item['inst'],f'Incomplete bed survey on {screen}')
            site = 'bed'
        else:
            require(cn=='FamilyArt',f'Unexpected component {cn}')
            instances = [item]
            site = item['o']
        actual[site] += len(instances)
        for j,instance in enumerate(instances):
            box = np.array(instance['min']+instance['max'])
            require(abs(box[5]-box[2]-SIZE[model][2]*100)<.21,f'Check height at {site}')
            if not prior and site in (OFFSETS | BANKS):
                require(-9<box[2]-instance['surface_cm']<.5,f'Check ground contact at {site}')
            bounds[site,j,model] = box
    wanted = Counter('bed' if p['frame']==1 else p['id'] for p in sites)
    require(wanted==actual,f'Check {path.name}, missing {wanted-actual}, extra {actual-wanted}')
    return bounds,scatter


def views():
    shots = [line.split('/')[-1] for line in (QA/'wildflowers.txt').read_text().splitlines()
             if line.startswith('shot ')]
    sites = survey()
    expected = {f'play{n}.png' for n in sites}
    expected.update(p['id']+'.png' for group in sites.values() for p in group)
    expected.update(f'{k}_L{level}.png' for k in LEVELS for level in range(3))
    expected.update(k+'_gust.png' for k in WIND)
    require(len(shots)==len(expected) and set(shots)==expected,'Incomplete camera route')
    return shots


def check(folder,log,before=None):
    total = scattered = 0
    for n,ps in survey().items():
        path = f'{n}.jsonl'
        bounds,scatter = read(folder/path,n,ps)
        total += len(bounds)
        scattered += sum(scatter.values())
        if before:
            previous,old_scatter = read(before/path,n,ps,prior=True)
            require(old_scatter==scatter,f'Changed scatter totals on {n}')
            require(previous.keys()==bounds.keys(),f'Changed flower assignment on {n}')
            for key,box in bounds.items():
                delta = box-previous[key]
                move = BANKS.get(key[0],[0,0,OFFSETS.get(key[0],0)])*2
                require(min(np.max(abs(delta)),np.max(abs(delta-move)))<.21,
                        f'Moved {key} on {n}')
    shots = views()
    for key in shots:
        with Image.open(folder/key) as im:
            im.load()
            require(im.width>=640 and im.convert('L').getextrema()[1]>20,'Bad view '+key)
    events = log.read_text(errors='replace')
    for level in (0,1,2,-1):
        require(events.count(f'r.ForceLOD = "{level}"')==len(LEVELS),f'Check forced LOD {level}')
    require('DINK CAPTURE: exec quit' in events and 'Warning: dink.Goto:' not in events,'Incomplete route')
    require(events.count('dink.World.Wind = "1"')==len(WIND),'Check wind captures')
    require(total==25 and scattered>0,'Incomplete placement survey')
    print(f'{len(shots)} views on 18 screens, {total} placements and {scattered} scatter observations')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('log',type=Path)
    parser.add_argument('--before',type=Path)
    args = parser.parse_args()
    check(args.folder,args.log,args.before)
