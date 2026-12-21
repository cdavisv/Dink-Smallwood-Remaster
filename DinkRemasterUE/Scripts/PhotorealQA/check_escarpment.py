"""Check the rendered mainland ledges, crossings and cave route in escarpment.txt."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts'))
from export_landforms import installed_grids  # noqa: E402
from export_import_bundle import label_components  # noqa: E402


def require(ok, message):
    if not ok:
        raise ValueError(message)


def compare_ground(before):
    env = ROOT/'Content/Dink/Data/Environment'
    installed, original = installed_grids(env), installed_grids(before)
    require(installed.keys()==original.keys(),'Unexpected screen set')
    meta = json.loads((env/'landforms.json').read_text())
    u,v = np.meshgrid(np.linspace(0,1,61),np.linspace(0,1,41))
    u,v = u[...,None],v[...,None]
    changed, count, worst = set(),0,0.
    for row in meta['screens']:
        n = row['screen']
        a,b = original[n],installed[n]
        if np.array_equal(a,b):
            continue
        require(not row['flat'] and np.all(b>=a) and np.all(b[a<0]==a[a<0]), f'Bed or flat ground moved on {n}')
        changed.add(n)
        count += np.count_nonzero(a!=b)
        nw,ne,sw,se = np.array(row['corners'])
        xy = (1-v)*((1-u)*nw+u*ne)+v*((1-u)*sw+u*se)
        for dy,dx in [(0,1),(1,0),(1,1),(1,-1)]:
            i = (slice(dy,None),slice(max(dx,0),min(dx,0) or None))
            j = (slice(None,-dy or None),slice(max(-dx,0),-max(dx,0) or None))
            distance = np.linalg.norm(xy[i]-xy[j],axis=2)
            now, was = abs(b[i]-b[j]),abs(a[i]-a[j])
            worst = max(worst,float(np.max(np.where(now>was+1e-6,now/distance,0))))
    require(worst<=.30001, f'Increased a grade beyond 30% ({worst:.3%})')
    require(changed == set(range(177,185)) | set(range(241,250)) | set(range(273,282)) | set(range(283,289)),
            f'Unexpected region {sorted(changed)}')
    print(f'{len(changed)} screens, {count} changed vertices, steepest increased grade {worst:.3%}')


def read(folder, stem, count=1):
    lines = (folder/(stem+'.jsonl')).read_text(encoding='utf-8-sig').splitlines()
    require(len(lines)>=count, 'Incomplete audit for '+stem)
    return [json.loads(s) for s in lines[-count:]]


def check_viewpoints(players):
    # A free pixel can still be inside a closed loop of low hardness. The
    # granite approaches and the strip on 121 connect to the screen edge.
    screens = json.loads((ROOT/'ImportData/collision.json').read_text())['screens']
    for n in (445, 510, 596, 121):
        point, = [(round(x), round(y)) for screen, x, y in players if screen == n]
        clear = np.ones((400, 600), dtype=bool)
        for kind in ('solid', 'low', 'sprite', 'warp', 'fill_solid', 'fill_water'):
            for left, top, right, bottom in screens[f'SCR_{n:03}'][kind]:
                clear[top:bottom, left:right] = False
        regions, _ = label_components(clear)
        x, y = point
        edge = np.concatenate((regions[0], regions[-1], regions[:, 0], regions[:, -1]))
        require(3 <= x < 597 and 3 <= y < 397 and clear[y-3:y+4, x-3:x+4].all()
                and regions[y, x] in edge, f'Camera inside blocked ground on {n}')


def check(folder, log):
    events = log.read_text(errors='replace')
    shots = [folder/Path(s).name for s in Path(__file__).with_name('escarpment.txt').read_text().splitlines()
             if s.startswith('shot ')]
    for path in shots:
        with Image.open(path) as im:
            require(im.format=='PNG',f'Invalid capture {path.name}')
            im.verify()
    sets = json.loads((ROOT/'Content/Dink/Data/Art/structure_sets.json').read_text())['screens']
    frames = [('south',285), ('west',278), ('pass',244), ('trees',288), ('rim',285), ('line',285), ('push',277)]
    frames += [(f'check{n}',n) for n in (178,248,445,510,596,121,16)]
    for stem,n in frames:
        scene, = read(folder,stem)
        require(scene['screen']==n, 'Unexpected screen '+stem)
        expected = Counter(m['mesh'].split('/')[-1] for h in sets.get(str(n),{}).get('houses',[])
                           if h['kind']=='escarpment' for m in h['modules'])
        seen = Counter()
        for p in scene['prims']:
            if 'SM_Escarpment_' in p['mesh']:
                require(any(m['m'].endswith('.MI_Escarpment_Sandstone') for m in p['mats']), 'Missing sandstone')
                seen[p['mesh'].split('.')[-1]] += p['inst']
        require(seen==expected,f'Wrong rock batches on {n} {seen} vs {expected}')
    players = [(int(n),float(x),float(y)) for n,x,y in re.findall(r'DINK PLAYER: screen=(\d+) map=([.\d]+),([.\d]+)',events)]
    check_viewpoints(players)
    for n,x,y in [(285,218,274),(285,208,262)]:
        require(any(k==n and abs(x-a)<4 and abs(y-b)<3 for k,a,b in players),f'Walk missed {n} at {x},{y}')
    # WalkTo ends on the screen change. Dink can finish one more stride on the far side.
    require('DINK WALK: screen changed; now on screen 286' in events and
            any(n==286 and 0<=x<=20 and abs(y-125)<2 for n,x,y in players),'Missed east crossing')
    for scene,n in zip(read(folder,'shafts',2),(182,248)):
        require(scene['screen']==n and 'SM_Cave_Hole_PR' in str(scene['prims']),f'Shaft missing on {n}')
    for scene,n in zip(read(folder,'pits',4),(180,209,243,277)):
        require(scene['screen']==n and 'SM_Sinkhole_PR' in str(scene['prims']),f'Pit missing on {n}')
    for scene in read(folder,'hidden',2):
        require(scene['screen']==243 and 'SM_Sinkhole_PR' not in str(scene['prims']),'Pit visible in vision 0')
    destination, = read(folder,'transit')
    require('rock_placement = 1' in events and destination['screen']==131, 'Boulder passage failed')
    print(f'{len(shots)} views, two stops, east crossing, two shafts, pit visibility and passage into 131')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/Cliffs')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    parser.add_argument('--before',type=Path,help='Directory containing the pre-pass landforms.json and landforms.png')
    args = parser.parse_args()
    if args.before:
        compare_ground(args.before)
    check(args.folder,args.log)
