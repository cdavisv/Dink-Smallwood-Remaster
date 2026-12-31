"""Compare placed crowns, glade ferns, scattered instances and nearby water plants."""
import argparse
from collections import Counter,defaultdict
from pathlib import Path
import sys

import numpy as np
from PIL import Image

QA = Path(__file__).resolve().parent
sys.path.insert(0,str(QA))
from check_shore_plants import CUSTOM,FERN_OFFSETS,MODELS,identify,read,records,require,water_sites
from check_fern_exports import FERNS

OLD = {'SM_Veg_Fern_01':208,'SM_Veg_Fern_02':144}
NEW = {'SM_Veg_Fern_01':1248,'SM_Veg_Fern_02':864}
LEVELS = {'S366_P18','S690_P01','S712_P18','S244_P45','S409_P24','S307_P05','S653_P03','S493_P03'}
WIND = {'S366_P18','S244_P45','S409_P24'}


def placed():
    return {k:p for k,p in records().items() if p['frame']==3 and k not in water_sites() and p['screen'] not in CUSTOM}


def scan(path,prior=False):
    screen = int(path.stem.split('_')[0])
    vision = int(path.stem.endswith('_v'))
    expected = {k for k,p in placed().items() if p['screen']==screen and p['vision'] in (0,vision)}
    found = set()
    scene = read(path)
    require(scene['screen']==screen,f'Wrong screen in {path}')
    rails = [r for i in scene['prims'] if 'SM_Fence_SplitRail' in i['mesh'] for r in i.get('is',[i])]
    groups = defaultdict(list)
    counts = Counter()
    for part in scene['prims']:
        name = part['mesh'].split('.')[-1]
        if name not in FERNS and name!=MODELS[3]:
            continue
        water = name==MODELS[3]
        cn = part['cn'].split('_')[0]
        material, = part['mats']
        mat = material['m'].split('.')[-1]
        if not water:
            require(part['mesh']==f'/Game/Dink/Photoreal/Vegetation/{name}.{name}',f'Wrong package on {screen}')
            require(part['t']==(OLD if prior else NEW)[name],f'Check {name} geometry on {screen}')
            require(mat=='MI_Veg_Understory' or mat.startswith('MID_MI_Veg_Understory_Scatter_'),f'Wrong fern material on {screen}')
            require(material['b'].endswith('.M_Veg_Foliage'),f'Check parent on {screen}')
        rows = part.get('is',[part])
        require(len(rows)==part.get('inst',1),f'Incomplete instances on {screen}')
        for r in rows:
            key = part['o']
            if cn=='FamilyArt' and not water:
                if part['cn'].startswith('FamilyArt_Decor_65_03_'):
                    candidates = [records()[k] for k in expected if records()[k]['representation']=='instance']
                    key = identify(r,candidates,prior)
                require(key in expected and key not in found,f'Unexpected fern at {key}')
                found.add(key)
                require(abs(r['max'][2]-r['min'][2]-100*FERNS[name][1][2])<.21,'Wrong frond height at '+key)
                if key in FERN_OFFSETS and not prior:
                    require(rails and all(np.any(np.minimum(r['max'],rail['max']) <
                            np.maximum(r['min'],rail['min'])) for rail in rails),f'Fern overlaps fence at {key}')
                    require(abs(r['surface_cm']-r['min'][2])<1.5,'Check roots at '+key)
            group = (cn,key,name,mat,part['a'])
            groups[group].append(r['min']+r['max'])
            counts['water' if water else 'placed' if cn=='FamilyArt' else 'glade' if screen==134 else 'other'] += 1
    require(found==expected,f'Missing ferns in {path.name}: {expected-found}')
    if screen==134:
        require(counts['glade']==98,'Check the pine clearing')
    return groups,counts,found


def compare(now,old):
    require(now.keys()==old.keys(),'Changed foliage groups')
    for key,boxes in now.items():
        require(len(boxes)==len(old[key]),f'Changed instance count for {key}')
        # The loader can assign a new component index to a scatter group.
        shift = np.array(FERN_OFFSETS.get(key[1],[0,0,0])*2)
        pool = [box+shift for box in old[key]]
        for box in boxes:
            distances = np.max(abs(np.asarray(pool)-box),axis=1)
            require(distances.min()<.21,f'Changed placement for {key}')
            pool.pop(distances.argmin())


def check(folder,log,before=None):
    lines = (QA/'ferns.txt').read_text().splitlines()
    audits = [Path(row.split()[-1]).name for row in lines if row.startswith('dink.SceneAudit ')]
    views = [Path(row.split()[-1]).name for row in lines if row.startswith('shot ')]
    require(len(set(audits))==len(audits)==22 and len(set(views))==len(views)==70,'Incomplete fern route')
    total = Counter()
    seen = set()
    for name in audits:
        now,counts,found = scan(folder/name)
        if before:
            old,_,_ = scan(before/name,True)
            compare(now,old)
        total.update(counts)
        seen.update(found)
    require(seen==placed().keys() and total['water'] and total['other'],'Incomplete coverage')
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
    print(len(seen),'unique ferns,',len(views),'views,',len(audits),'surveys, observations',dict(total))


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('log',type=Path)
    parser.add_argument('--before',type=Path)
    args = parser.parse_args()
    check(args.folder,args.log,args.before)
