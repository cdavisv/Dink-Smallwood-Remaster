"""Inspect the starting cottage joinery, apertures, fire damage and reset."""
import argparse
from collections import Counter
import json
from pathlib import Path

from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[2]
PREFIX = '/Game/Dink/Kits/Stonebrook/Refinements/HewnFrame/'


def require(ok, message):
    if not ok:
        raise ValueError(message)


def inspect_bays(path):
    scene = json.loads(path.read_text(encoding='utf-8-sig').splitlines()[-1])
    require(scene['screen']==1, 'Expected the starting room')
    rows = [r for r in scene['prims'] if r['mesh'].startswith(PREFIX)]
    require(Counter(r['mesh'].split('.')[-1] for r in rows)=={
        'SM_Wall_Limewash_2m_01':22,'SM_Window_Limewash_2m_01':6,'SM_Doorway_Limewash_4m_01':1},
        'Missing or duplicated wall bays in '+path.stem)
    boxes = set()
    for row in rows:
        require(row['a']=='StaticMeshActor' and not row.get('default') and row['nanite']==0,
                'Unexpected draw path for '+row['mesh'])
        require([m['m'].split('.')[-1] for m in row['mats']]==[
            'MI_Shared_LimePlaster2m','MI_Shared_OakLonggrain2m','MI_Shared_OakEndgrain2m'],
            'Missing lime or oak on '+row['mesh'])
        require(abs(row['min'][2])<.1 and abs(row['max'][2]-350)<.1, 'Bay off the floor or roof')
        boxes.add((row['mesh'],tuple(row['min']),tuple(row['max'])))
    require(len(boxes)==29, 'Coincident wall modules')
    return boxes


def check(folder, log):
    trace = log.read_text(errors='replace')
    for problem in ('Error: ', 'Fatal error:', 'Failed to compile Material', 'missing usage flag',
                    'Default Material will be used', "Can't find file for asset"):
        require(problem not in trace,'Check log for '+problem)
    initial = inspect_bays(folder/'start.jsonl')
    for name in ('burnt','reset'):
        require(inspect_bays(folder/(name+'.jsonl'))==initial,'Walls moved in '+name)
    route = Path(__file__).with_name('cottage_frame.txt').read_text().splitlines()
    shots = [Path(line).name for line in route if line.startswith('shot ')]
    for name in shots:
        with Image.open(folder/name) as shot:
            lo,hi = shot.convert('L').getextrema()
            require(shot.format=='PNG' and min(shot.size)>=540 and hi-lo>50,'Check '+name)

    def upper_wall(name):
        with Image.open(folder/(name+'.png')) as shot:
            area = shot.convert('L').resize((100,100)).crop((34,6,80,30))
            return ImageStat.Stat(area).mean[0]

    clear = upper_wall('corner')
    require(upper_wall('ash')<.90*clear,'No smoke above the window')
    require(abs(upper_wall('clean')-clear)<.10*clear,'Smoke persisted through reset')
    print(f'{len(shots)} views and all 29 wall bays passed before the fire, after the fire and on reset')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/CottageFrame')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log)
