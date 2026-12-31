"""Check the water and dry-land variants of sequence 65 in the exported world."""
import argparse
from collections import Counter, defaultdict
from functools import lru_cache
import json
from pathlib import Path

import numpy as np
from PIL import Image

QA = Path(__file__).resolve().parent
ROOT = QA.parents[1]
ENV = ROOT/'Content/Dink/Data/Environment'
ART = ROOT/'Content/Dink/Data/Art'
KIT = ROOT/'SourceAssets/Art/StonebrookFields'
FAMILIES = {1:'grass_tall', 2:'weed_sprig', 3:'fern', 4:'weed_small', 5:'weed_small', 6:'weed_small'}
MODELS = {f: f'SM_StreamPlant_{f:02}' for f in FAMILIES}
CUSTOM = {407:'pigpen',439:'stonebrook_exterior',471:'stonebrook_fields_471'}
OUTSIDE = {'S440_P05','S469_P24'}
LEVELS = {'S308_P02','S308_P03','S308_P05','S308_P01','S315_P08','S315_P06'}
# World-space clearance from the three split rails. Preserve the original
# comparison against the pre-shore survey, which predates these offsets.
FERN_OFFSETS = {'S274_P09':[0,144,-6.8], 'S409_P24':[0,160,0], 'S617_P10':[0,147,0]}
# Visual Z only. Correct the root height on sloping terrain.
GRASS_OFFSETS = {'S244_P34':[0,0,-6.5], 'S244_P40':[0,0,-3], 'S413_P02':[0,0,-3],
                 'S572_P01':[0,0,6], 'S598_P01':[0,0,11], 'S602_P01':[0,0,-26.5], 'S604_P06':[0,0,8],
                 'S604_P09':[0,0,-6.5], 'S604_P11':[0,0,-10], 'S604_P12':[0,0,9],
                 'S604_P13':[0,0,-4], 'S630_P02':[0,0,-4], 'S652_P05':[0,0,-4],
                 'S668_P01':[0,0,7], 'S671_P02':[0,0,-4], 'S700_P15':[0,0,6]}
GUST = {'S308_P01','S308_P03','S308_P05'}


def require(condition,message):
    if not condition:
        raise ValueError(message)


def read(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


@lru_cache(maxsize=1)
def stream_assets():
    return {name:record for folder in ['WaterPlants','ShorePlants']
            for name,record in read(KIT/folder/'art_manifest.json')['assets'].items()}


@lru_cache(maxsize=1)
def records():
    rows = read(ROOT/'ImportData/placements.json')['placements']
    return {p['id']:p for p in rows if p['seq']==65}


def sample(grid,x,y):
    """Bilinear interpolation with a clamped border."""
    x = min(max(x,0),grid.shape[1]-1)
    y = min(max(y,0),grid.shape[0]-1)
    i,j = min(int(x),grid.shape[1]-2),min(int(y),grid.shape[0]-2)
    u,v = x-i,y-j
    return np.array([1.-v,v]) @ grid[j:j+2,i:i+2] @ [1.-u,u]


@lru_cache(maxsize=1)
def water_sites():
    """Find open water at the visible card centre, excluding exposed banks."""
    land = read(ENV/'landforms.json')
    classes = read(ENV/'ground_classes.json')['screens']
    screens = {s['screen']:s for s in land['screens']}
    with Image.open(ENV/land['atlas']) as im:
        cm = (np.asarray(im,dtype=float)-32768)/10
    masks = {}
    result = {}
    for key,p in records().items():
        n = p['screen']
        if n in CUSTOM or key in OUTSIDE or not classes[str(n)].get('water_surface'):
            continue
        if n not in masks:
            with Image.open(ROOT/f'ImportData/ground_mask/SCR_{n:03}.png') as im:
                masks[n] = np.asarray(im.getchannel('A'))
        mask = masks[n]
        x = p['map_x']+p['card']['offset_x_m']/p['scale_x']
        y = p['map_y']
        alpha = sample(mask,x/600*mask.shape[1]-.5,y/400*mask.shape[0]-.5)
        # Keep a buffer of 0.1 on the water side of the 0.5 shoreline.
        # Raised land can still pierce the water sheet at +3 cm.
        if alpha>=.4*255:
            continue
        i,j = screens[n]['atlas']
        width,height = land['grid']
        step = land['grid_px']
        if sample(cm[j:j+height,i:i+width],x/step,y/step)>=3:
            continue
        require(not p['script'],f'Check scripted plant {key} before dressing it')
        result[key] = MODELS[p['frame']]
    return result


def binding_paths():
    grouped = defaultdict(lambda:defaultdict(dict))
    for k,model in water_sites().items():
        p = records()[k]
        group = p['representation']+'_meshes'
        grouped[p['class_id']][group][k] = f'/Game/Dink/Foliage/StonebrookFields/{model}.{model}'
    return grouped


def render_key(p,original=False):
    """An instanced component may reorder when split across two models."""
    angle = np.deg2rad(p['rot_deg'])
    xy = 100*(np.asarray(p['world'])+p['card']['offset_x_m']*np.array([np.cos(angle),np.sin(angle)]))
    if not original and p['id'] in FERN_OFFSETS:
        xy += FERN_OFFSETS[p['id']][:2]
    return xy


def identify(instance,candidates,original=False):
    xy = (np.asarray(instance['min'])+instance['max'])[:2]/2
    distances = [(np.linalg.norm(render_key(p,original)-xy),p['id']) for p in candidates]
    gap,key = min(distances)
    require(gap<1.,f'Instance at {xy} too far from {key} ({gap:.2f} cm)')
    return key


def validate_bindings():
    rows = {r['family']: r for r in read(ART/'families.json')['families'] if r.get('family') in FAMILIES.values()}
    require(rows['grass_tall'].get('offset_cm')==GRASS_OFFSETS,'Check meadow grass heights')
    require(rows['fern'].get('offset_cm')==FERN_OFFSETS,'Check fern fence offsets')
    for family,parts in binding_paths().items():
        row = rows[family]
        for field in ('actor_meshes','instance_meshes'):
            require(row[field]==parts[field],f'Check {family} {field}')
    for k,p in records().items():
        require(FAMILIES[p['frame']]==p['class_id'],f'Unexpected class at {k}')
        if p['screen'] in CUSTOM:
            hidden = read(ART/(CUSTOM[p['screen']]+'.json'))['hide_origins']
            require(k in hidden,f'Check authored screen at {k}')
        if k in OUTSIDE:
            require(not 0<=p['map_x']<600,f'Check off-screen plant {k}')
    return {family:{path.split('.')[-1] for path in [r['mesh']]+r.get('variants',[])} for family,r in rows.items()}


def groups():
    sites = defaultdict(list)
    for k,p in records().items():
        sites[p['screen']].append(p)
    for screen,group in sites.items():
        for vision in sorted({0}|{p['vision'] for p in group}):
            visible = {p['id']:p for p in group if p['vision'] in (0,vision)
                       and screen not in CUSTOM and p['id'] not in OUTSIDE}
            yield screen,vision,visible


def survey(path,screen,visible,dry,original=False):
    scene = read(path)
    require(scene['screen']==screen,f'Wrong screen in {path.name}')
    found = {}
    plants = set().union(*dry.values(),MODELS.values())
    for item in scene['prims']:
        model = item['mesh'].split('.')[-1]
        if model not in plants:
            continue
        cn = item['cn']
        if not cn.startswith('FamilyArt'):
            continue
        if cn=='FamilyArt':
            instances = [item]
        else:
            require(cn.startswith('FamilyArt_Decor_65_'),f'Unexpected component {cn}')
            frame = int(cn.split('_')[3])
            candidates = [p for p in visible.values() if p['frame']==frame and p['representation']=='instance']
            instances = item['is']
            require(len(instances)==item['inst'],f'Incomplete instance list on {screen}')
        for r in instances:
            k = item['o'] if cn=='FamilyArt' else identify(r,candidates,original)
            require(k in visible and k not in found,f'Misplaced or duplicate plant {k}')
            p = visible[k]
            require((cn=='FamilyArt')==(p['representation']=='actor'),f'Wrong component at {k}')
            box = np.array(r['min']+r['max'])
            xy = (box[:2]+box[3:5])/2
            anchor = render_key(p,original)+([19,-50] if k=='S244_P35' else np.zeros(2))
            require(np.max(abs(xy-anchor))<.21,f'Changed location of {k}')
            if k in water_sites() and not original:
                require(model==water_sites()[k],f'Wrong stream plant at {k}')
                verify_stream(item,model,box,k)
                require(-.05<=box[2]<3 and r['surface_cm']<3,f'Check root against waterline at {k}')
            else:
                require(model in dry[p['class_id']],f'Check land variant at {k}')
            found[k] = model,box
    require(found.keys()==visible.keys(),f'Missing plants on {screen}: {visible.keys()-found.keys()}')
    return found


def verify_stream(item,model,box,key):
    asset = stream_assets()[model]
    require(item['mesh'].split('.')[0]==asset['content_path'],f'Unexpected package at {key}')
    require(item['t']==asset['triangles'],f'Stale {model} at {key}')
    require(abs(box[5]-box[2]-100*asset['dimensions_m'][2])<.21,f'Check plant height at {key}')
    material, = item['mats']
    require(material['m'].endswith('.MI_Veg_GroundCover') and material['b'].endswith('.M_Veg_Foliage'),
            f'Unexpected material at {key}')


def expected_root(key,old):
    # Grouped stream plants now follow the same riverbed rule as actors.
    if key in water_sites() and records()[key]['representation']=='instance':
        return max(0.,old)
    return old


def check_survey(folder,before=None):
    dry = validate_bindings()
    changes,seen = Counter(),set()
    for n,vision,visible in groups():
        name = str(n)+('_v' if vision else '')+'.jsonl'
        found = survey(folder/name,n,visible,dry)
        if before:
            old = survey(before/name,n,visible,dry,original=True)
            for key,(model,box) in found.items():
                previous,original = old[key]
                if key in water_sites():
                    require(abs(box[2]-expected_root(key,original[2]))<.21,f'Unexpected root height on {key}')
                else:
                    shift = FERN_OFFSETS.get(key,GRASS_OFFSETS.get(key,[0,0,0]))*2
                    require(model==previous and np.max(abs(box-original-shift))<.21,f'Changed dry plant {key}')
        for k,(model,box) in found.items():
            if k not in seen and k in water_sites():
                changes[model] += 1
            seen.add(k)
    require(water_sites().keys()<=seen,'Not all stream plants were observed')
    print(f'{len(seen)} visible placements, {sum(changes.values())} water plants, '
          f'{len(seen)-sum(changes.values())} dry plants')
    print(dict(sorted(changes.items())))


def check_views(folder,log):
    keys = [line.split('/')[-1] for line in (QA/'shore_detail.txt').read_text().splitlines()
            if line.startswith('shot ')]
    require(len(set(keys))==len(keys)==109,'Incomplete camera list')
    for k in keys:
        with Image.open(folder/k) as im:
            im.load()
            require(im.width>=640 and im.convert('L').getextrema()[1]>20,'Bad view '+k)
    events = log.read_text(errors='replace')
    for level in (0,1,2,-1):
        require(events.count(f'r.ForceLOD = "{level}"')==len(LEVELS),f'Check forced LOD {level}')
    require(events.count('dink.World.Wind = "1"')==len(GUST),'Missing wind views')
    require('DINK CAPTURE: exec quit' in events and 'Warning: dink.Goto:' not in events,'Incomplete route')
    print(f'{len(keys)} views, {len(LEVELS)} detail sequences and {len(GUST)} wind views')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--before',type=Path)
    parser.add_argument('--detail-log',type=Path)
    args = parser.parse_args()
    check_survey(args.folder,args.before)
    if args.detail_log:
        check_views(args.folder,args.detail_log)
