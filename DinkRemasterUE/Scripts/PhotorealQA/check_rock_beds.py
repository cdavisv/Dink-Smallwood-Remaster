"""Inspect the open granite routes, reverse cameras and boulder passage."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

import numpy as np

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def compare(before):
    """The scoped pass may only raise granite away from actors and landing points."""
    sys.path.insert(0,str(ROOT/'Scripts'))
    from export_landforms import installed_grids
    from rock_beds import SCREENS, protected, sample_mask
    bundle = ROOT/'ImportData'
    rows = {s['screen']:s for s in json.loads((bundle/'screens.json').read_text())['screens']}
    actors = json.loads((bundle/'placements.json').read_text())['placements']
    warps = json.loads((bundle/'warps.json').read_text())['warps']
    old = installed_grids(before)
    new = installed_grids(ROOT/'Content/Dink/Data/Environment')
    require(old.keys()==new.keys(),'Landform coverage changed')
    changed = set()
    for n,z in new.items():
        d = np.rint((z-old[n])*1000)
        if not d.any():
            continue
        require(n in SCREENS and d.min()>=0, f'Unexpected height change on {n}')
        changed.add(n)
        y,x = np.nonzero(d)
        y,x = y*10,x*10
        stone, dry = sample_mask(bundle,rows[n],x,y)
        require((stone>.18).all() and (dry>.96).all(), f'Changed ground outside granite on {n}')
        for i,j,r in protected((n,),actors,warps):
            require(((x-i)**2+(y-j)**2>r*r).all(), f'Changed actor ground on {n}')
        for axis in (0,1):
            delta = abs(np.diff(z,axis=axis))
            limit = np.maximum(.177,abs(np.diff(old[n],axis=axis)))
            require((delta<=limit+.00001).all(), f'Steepened a bank on {n}')
    print(f'{len(changed)} raised screens, dry granite only, actor and warp heights unchanged')


def scene(folder, key, screen):
    rows = (folder/f'{key}.jsonl').read_text(encoding='utf-8-sig').splitlines()
    require(len(rows)==1, f'Expected a single scene for {key}')
    data = json.loads(rows[0])
    require(data['screen']==screen, f'Wrong map for {key}')
    return data['prims']


def check(folder, log):
    events = log.read_text(errors='replace')
    require('Error: ' not in events and 'Fatal error:' not in events, 'Check the capture log')
    route = Path(__file__).with_name('rock_beds.txt').read_text().splitlines()
    shots = [folder/Path(s).name for s in route if s.startswith('shot ')]
    for path in shots:
        with Image.open(path) as im:
            require(im.format=='PNG' and min(im.size)>=540, 'Incomplete capture '+path.name)
            im.verify()

    def models(kit):
        return json.loads((ROOT/f'SourceAssets/Art/PhotorealPass/{kit}/manifest.json').read_text())['modules']

    beds = models('RockBeds')
    for bed in beds:
        n = bed['screen']
        rock, = [p for p in scene(folder,n,n) if p['mesh'].endswith('.'+bed['name'])]
        require(rock['t']==bed['lod0_triangles'] and rock['inst']==1, f'Unexpected granite draw on {n}')
        require([m['m'].split('.')[-1] for m in rock['mats']]==bed['materials'], f'Lost rock material on {n}')

    for key,active in [('off',False),('on',True)]:
        shown = any('SM_RockBed_122' in p['mesh'] for p in scene(folder,key,122))
        require(shown==active, 'Rock bed visibility did not follow dink.Landforms')

    # On 719 this cluster is additional to the 33 assembled pieces.
    # On 765 the collision is open and the original red boulder remains.
    clusters = {719:dict(Heel=1,Shelf=3,Rubble=1), 735:dict(Crown=2,Spur=2,Tor=2,Heel=1,Shelf=1),
                765:{}, 766:dict(Crown=3,Tor=3,Heel=2)}
    materials = {m['name']:m['materials'] for m in models('Outcrops')}
    for n,expected in clusters.items():
        seen = Counter()
        prims = scene(folder,'granite'+str(n),n)
        for p in prims:
            if not p['cn'].startswith('Relief_'):
                continue
            name = p['mesh'].split('.')[-1]
            require(name in materials and p['cn']=='Relief_'+name, f'Unknown granite on {n}')
            require([m['m'].split('.')[-1] for m in p['mats']]==materials[name], f'Material on {n}')
            seen[name] += p['inst']
        require(seen=={f'SM_Outcrop_{k}_PR':v for k,v in expected.items()}, f'Wrong cluster on {n} {seen}')
        if n==765:
            require(any('SM_Boulder_Red_PR' in p['mesh'] for p in prims), 'Red boulder missing')
    require(events.count('DINK CAMERA PROBE: target arm 400.0')==6 and
            'start-penetrating 1' not in events and 'body hidden 1' not in events, 'Reverse camera failed')
    hits = re.findall(r'DINK CAMERA PROBE: hit \w+ / Relief_SM_Outcrop_\w+ .*? at ([.\d]+) cm, .*blocking 1',events)
    require(len(hits)>=2 and all(100.<float(d)<400. for d in hits),'Missing or overcompressed camera contact')
    walks = re.findall(r'DINK WALK: arrived; now on screen (\d+)',events)
    require(walks==['122','124'], 'Missed a granite crossing')
    before,after = [scene(folder,k,277) for k in ('pits','push')]
    def single(prims, name):
        p, = [v for v in prims if name in v['mesh']]
        return p
    lip = single(before,'SM_Sinkhole_PR')
    require(lip['min']==single(after,'SM_Sinkhole_PR')['min'], 'Pit moved')
    closed,opened = [single(frame,'SM_Boulder_Field_A_PR') for frame in (before,after)]
    require(closed['o']==opened['o']=='S277_P03' and
            closed['min'][0]<lip['min'][0]<lip['max'][0]<closed['max'][0]<opened['min'][0],
            'Boulder did not uncover the passage')
    require('rock_placement = 1' in events and 'DINK WALK: screen changed; now on screen 131 ' in events,
            'Boulder passage failed')
    scene(folder,'transit',131)
    print(f'{len(shots)} views, {len(beds)} beds, six reverse cameras, two walks and passage to 131')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/RockBeds')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    parser.add_argument('--before',type=Path,help='Directory with pre-pass landforms.json and landforms.png')
    args = parser.parse_args()
    if args.before:
        compare(args.before)
    check(args.folder,args.log)
