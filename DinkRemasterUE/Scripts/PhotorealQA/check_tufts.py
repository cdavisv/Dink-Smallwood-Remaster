"""Compare the meadow clumps, grass scatter and neighbouring stream plants."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys

import numpy as np
from PIL import Image

QA = Path(__file__).resolve().parent
sys.path.insert(0,str(QA))
from check_shore_plants import (CUSTOM,ENV,GRASS_OFFSETS,MODELS,OUTSIDE,groups,read,records,require,
                                sample,survey,validate_bindings,water_sites)
from check_tuft_exports import TUFTS

OLD = {'SM_Veg_Grass_Meadow_01':784,'SM_Veg_Grass_Meadow_02':908,'SM_Veg_Grass_Meadow_03':904}
NEW = {name:counts[0] for name,(_,_,counts) in TUFTS.items()}
LEVELS = {'S244_P34','S244_P39','S244_P42','S604_P05','S604_P11','S604_P13'}
WIND = {'S244_P34','S244_P39','S244_P42'}


def placed():
    return {k:p for k,p in records().items() if p['frame']==1 and k not in water_sites()
            and p['screen'] not in CUSTOM and k not in OUTSIDE}


def exposed_bank():
    # SceneAudit clamps the terrain to zero. The dry sand at this placement
    # lies below zero, outside the water mask. Read its signed height.
    p = records()['S602_P01']
    land = read(ENV/'landforms.json')
    width,height = land['grid']
    x,y = next(s['atlas'] for s in land['screens'] if s['screen']==p['screen'])
    with Image.open(ENV/land['atlas']) as im:
        grid = (np.asarray(im.crop((x,y,x+width,y+height)),dtype=float)-32768)/10
    u = p['map_x']+p['card']['offset_x_m']/p['scale_x']
    return sample(grid,u/land['grid_px'],p['map_y']/land['grid_px'])


def scan(path,visible,dry,prior=False):
    screen = int(path.stem)
    found = survey(path,screen,visible,dry)
    boxes = defaultdict(list)
    counts = Counter()
    sites = set()
    for key,(name,box) in found.items():
        if name in TUFTS:
            require(abs(box[5]-box[2]-100*TUFTS[name][0][2])<.21,'Changed height at '+key)
            sites.add(key)
        elif name!=MODELS[1]:
            continue
        boxes[key,name].append(box)
        counts['placed' if name in TUFTS else 'water'] += 1
    for part in read(path)['prims']:
        name = part['mesh'].split('.')[-1]
        if name not in TUFTS:
            continue
        require(part['mesh']==f'/Game/Dink/Photoreal/Vegetation/{name}.{name}',f'Wrong package on {screen}')
        require(part['t']==(OLD if prior else NEW)[name] and not part['nanite'],f'Check geometry on {screen}')
        material, = part['mats']
        mat = material['m'].split('.')[-1]
        require(material['b'].endswith('.M_Veg_Foliage'),f'Check foliage parent on {screen}')
        if part['cn'].startswith('FamilyArt'):
            if part['o'] in GRASS_OFFSETS and not prior:
                ground = exposed_bank() if part['o']=='S602_P01' else part['surface_cm']
                gap = part['min'][2]-ground
                require(-4.5<gap<0,'Check terrain contact at '+part['o'])
            require(mat=='MI_Veg_GroundCover',f'Wrong grass material on {screen}')
            continue
        require(mat in {'MI_Veg_GroundCover','MI_Veg_GroundCover_Scatter'}
                or mat.startswith('MID_MI_Veg_GroundCover_Scatter_'),f'Wrong scatter on {screen}')
        rows = part.get('is',[part])
        require(len(rows)==part.get('inst',1),f'Incomplete scatter on {screen}')
        boxes[name,mat,part['a']].extend(r['min']+r['max'] for r in rows)
        counts['scatter'] += len(rows)
    return boxes,counts,sites


def compare(now,old):
    require(now.keys()==old.keys(),'Changed grass groups')
    for key,boxes in now.items():
        require(len(boxes)==len(old[key]),f'Changed count for {key}')
        # Component order varies with streaming. Only search within a narrow
        # band along the X axis. Consume each matching box once.
        pool = np.asarray(old[key],dtype=float)
        if len(key)==2 and key[0] in GRASS_OFFSETS:
            pool = pool+GRASS_OFFSETS[key[0]]*2
        pool = pool[pool[:,0].argsort()]
        starts = pool[:,0].copy()
        for box in boxes:
            lo,hi = np.searchsorted(starts,[box[0]-.21,box[0]+.21])
            distances = np.max(abs(pool[lo:hi]-box),axis=1)
            require(len(distances) and distances.min()<.21,f'Changed placement for {key}')
            pool[lo+distances.argmin()] = np.inf


def check(folder,log,before=None):
    lines = (QA/'tufts.txt').read_text().splitlines()
    audits = [Path(row.split()[-1]).name for row in lines if row.startswith('dink.SceneAudit ')]
    views = [Path(row.split()[-1]).name for row in lines if row.startswith('shot ')]
    require(len(set(audits))==len(audits)==39 and len(set(views))==len(views)==94,'Incomplete route')
    dry = validate_bindings()
    visible = {n:v for n,vision,v in groups() if not vision}
    total = Counter()
    seen = set()
    for name in audits:
        expected = visible[int(Path(name).stem)]
        now,counts,found = scan(folder/name,expected,dry)
        if before:
            old,_,_ = scan(before/name,expected,dry,True)
            compare(now,old)
        total.update(counts)
        seen.update(found)
    require(seen==placed().keys() and total['water'] and total['scatter'],'Incomplete coverage')
    for name in views:
        with Image.open(folder/name) as im:
            im.load()
            require(im.width>=640 and im.convert('L').getextrema()[1]>20,'Empty view '+name)
    lines = log.read_text(errors='replace')
    for level in (0,1,2,-1):
        require(lines.count(f'r.ForceLOD = "{level}"')==len(LEVELS),'Missing detail level')
    require(lines.count('dink.World.Wind = "1"')==len(WIND),'Missing wind views')
    require('DINK CAPTURE: exec quit' in lines and 'Warning: dink.Goto:' not in lines and
            'Error:' not in lines,'Check capture log')
    print(len(seen),'unique grass clumps,',len(views),'views,',len(audits),'surveys, observations',dict(total))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('log',type=Path)
    parser.add_argument('--before',type=Path)
    args = parser.parse_args()
    check(args.folder,args.log,args.before)
