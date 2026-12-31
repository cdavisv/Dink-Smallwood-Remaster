"""Inspect the full 32/11–13 stump survey, including instanced scenery."""
import argparse
from collections import defaultdict
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
COUNTS = {'SM_Veg_Stump_01':5472, 'SM_Veg_Stump_02':4976}
OLD = {'SM_Veg_Stump_01':3725, 'SM_Veg_Stump_02':3111}
INSTANCES = {'S184_P08', 'S184_P09', 'S523_P02', 'S523_P03', 'S654_P02'}
SLOPES = {'S181_P03','S184_P27','S246_P01','S242_P06','S180_P09','S180_P10'}
LEVELS = {'S179_P04','S179_P05','S180_P02','S180_P09','S180_P10','S181_P03',
          'S181_P05','S184_P27','S503_P01','S503_P02','S503_P03'}


def require(condition, detail):
    if not condition:
        raise ValueError(detail)


def survey():
    rows = defaultdict(dict)
    for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']:
        if p['class_id'] != 'tree_stump':
            continue
        # The old editor record beyond the east edge never enters play.
        if p['id']=='S215_P10':
            require(p['map_x']==694, 'Review the parked stump on 215')
            continue
        rows[p['screen']][p['id']] = p['frame']
    require(len(rows)==25 and sum(map(len,rows.values()))==46, 'Update the stump route')
    return rows


def read(folder, screen, sites, before=False):
    scene = json.loads((folder/f'{screen}.jsonl').read_text(encoding='utf-8-sig'))
    require(scene['screen']==screen, f'Wrong screen at {screen}')
    result = {}
    for item in scene['prims']:
        model = item['mesh'].split('.')[-1]
        if not model.startswith('SM_Veg_Stump'):
            continue
        site = item['o']
        if not site:
            require(item.get('inst')==1, f'Check instance count at {screen}')
            site, = [k for k,frame in sites.items() if k in INSTANCES and item['cn']==f'FamilyArt_Decor_32_{frame}_0']
        require(site in sites and site not in result, f'Unexpected stump at {site}')
        require(model in COUNTS and (item['t']==COUNTS[model] or (before and item['t']==OLD[model])),
                f'Check stump mesh at {site}')
        require([m['m'].split('.')[-1] for m in item['mats']]==['MI_Veg_Deadwood','MI_Veg_DeadwoodEnd']
                and all(m['b'].endswith('.M_Veg_Bark') for m in item['mats']), f'Check bark at {site}')
        require(item['g'] and abs(item['g'][0][0]) < .5, f'Check support at {site}')
        depth = 18 if item['t']==OLD[model] else 52
        require(abs(item['max'][2]-item['min'][2]-depth-(56.66 if model.endswith('01') else 40.88))<.2,
                f'Check stump height at {site}')
        # Compare the standing pivot and the top. The extra 34 cm are buried.
        pivot = item['min'][2]+depth
        result[site] = (model,item['cn'],item['min'][:2]+[pivot]+item['max'])
    require(set(result)==set(sites), f'Missing stumps on {screen}: {set(sites)-set(result)}')
    return result


def terrain(atlas, screen, x, y):
    """Invert the screen quadrilateral, then sample the same 4x4 grid as DinkLandforms."""
    a,b,c,d = np.asarray(screen['corners'])*100
    local = np.stack([x,y],-1)-a
    inverse = np.linalg.inv([b-a,c-a])
    uv = local @ inverse
    for _ in range(6):
        uv = (local-np.prod(uv,axis=-1,keepdims=True)*(d-c-b+a)) @ inverse
    require(uv.min()>=0 and uv.max()<=1, 'Root survey crossed a screen boundary')
    gx,gy = np.moveaxis(uv*[60,40],-1,0)
    i,j = np.minimum(gx.astype(int),59),np.minimum(gy.astype(int),39)
    ax,ay = screen['atlas']

    def cubic(t,a,b,c,d):
        return b+.5*t*(c-a+t*(2*a-5*b+4*c-d+t*(3*(b-c)+d-a)))

    rows = []
    for v in range(-1,3):
        sy = ay+np.clip(j+v,0,40)
        samples = [atlas[sy,ax+np.clip(i+u,0,60)] for u in range(-1,3)]
        rows.append(cubic(gx-i,*samples))
    return cubic(gy-j,*rows)


def check_depth(scenes):
    """Conservative slope check around each observed pivot, independent of tree yaw."""
    env = ROOT/'Content/Dink/Data/Environment'
    meta = json.loads((env/'landforms.json').read_text())
    require(meta['grid']==[61,41], 'Review the landform grid')
    rows = {row['screen']:row for row in meta['screens']}
    atlas = (np.asarray(Image.open(env/meta['atlas']),float)-32768)*.1
    angles = np.arange(64)*np.pi/32
    worst = 0
    for screen,models in scenes.items():
        for site,(model,_,bounds) in models.items():
            x,y,pivot,east,south,_ = bounds
            if screen not in rows:
                require(abs(pivot)<.2, f'Unexpected relief at {site}')
                continue
            # The FBX check limits the radius of the root ends at every LOD.
            r = np.linspace(0,135 if model.endswith('01') else 88,16)[:,None]
            surface = terrain(atlas,rows[screen],(x+east)/2+r*np.cos(angles),(y+south)/2+r*np.sin(angles))
            drop = pivot-surface.min()
            require(drop<47, f'Check downhill root ends at {site}: {drop:.1f} cm')
            worst = max(worst,drop)
    print(f'Maximum sampled downhill drop {worst:.1f} cm')


def check(folder, before, log):
    views = []
    scenes = {}
    for screen,sites in survey().items():
        scenes[screen] = current = read(folder,screen,sites)
        if before:
            prior = read(before,screen,sites,True)
            for site,(model,component,bounds) in current.items():
                old_model,old_component,old_bounds = prior[site]
                require((model,component)==(old_model,old_component), f'Changed stump assignment at {site}')
                require(max(abs(x-y) for x,y in zip(bounds,old_bounds))<.2, f'Changed bounds at {site}')
        views.append('play'+str(screen))
        views.extend(sites)
    check_depth(scenes)
    for site in SLOPES:
        views.extend(site+'_'+suffix for suffix in ('toe','away'))
    for site in LEVELS:
        views.extend(site+'_'+suffix for suffix in ('L0','L1','L2','cap'))
    for name in views:
        with Image.open(folder/(name+'.png')) as image:
            image.load()
            require(image.width>=640 and image.convert('L').getextrema()[1]>20, f'Check capture {name}')
    events = log.read_text(errors='replace')
    require('DINK CAL: no actor' not in events, 'A failed anchor can repeat the previous viewpoint')
    for level in (0,1,2,-1):
        require(events.count(f'r.ForceLOD = "{level}"')==len(LEVELS), f'Check forced level {level}')
    print(f'{len(views)} views on 25 screens, 41 actors and 5 instances verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('log', type=Path)
    parser.add_argument('--before',type=Path)
    args = parser.parse_args()
    check(args.folder,args.before,args.log)
