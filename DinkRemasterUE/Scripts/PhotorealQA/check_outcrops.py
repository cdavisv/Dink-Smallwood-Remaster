"""Compare the installed rock batches, play camera contacts, stops and crossing with outcrops.txt."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
STOPS = {445:(242.76,263.79),510:(170.39,281.83),596:(258.55,280.11)}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(folder, log, survey=None):
    events = log.read_text(errors='replace')
    route = Path(__file__).with_name('outcrops.txt').read_text().splitlines()
    shots = [folder/Path(s).name for s in route if s.startswith('shot ')]
    for path in shots:
        with Image.open(path) as im:
            require(im.format=='PNG',f'Invalid capture {path.name}')
            im.verify()
    sets = json.loads((ROOT/'Content/Dink/Data/Art/structure_sets.json').read_text())['screens']
    models = json.loads((ROOT/'SourceAssets/Art/PhotorealPass/Outcrops/manifest.json').read_text())['modules']
    materials = {m['name']:m['materials'] for m in models}
    expected = {int(k):Counter(m['mesh'].split('/')[-1] for m in h['modules'])
                for k,row in sets.items() for h in row['houses'] if h['kind']=='outcrops'}
    folders = {int(Path(line).stem):folder for line in route if line.startswith('dink.SceneAudit ')}
    if survey:
        for n in expected:
            folders.setdefault(n,survey)
    components = {}
    count = 0
    for n,source in folders.items():
        rows = (source/f'{n}.jsonl').read_text(encoding='utf-8-sig').splitlines()
        scene = json.loads(rows[-1])
        require(scene['screen']==n,f'Wrong map on {n}')
        got = Counter()
        for p in scene['prims']:
            name = p['mesh'].split('.')[-1]
            if not name.startswith('SM_Outcrop_'):
                continue
            require([m['m'].split('.')[-1] for m in p['mats']]==materials[name],f'Missing stone material on {n}')
            # The blocked pocket on 719 also takes a separate relief
            # cluster. Its draws are checked by check_rock_beds.py.
            if p['cn'].startswith('Relief_'):
                require(n==719 and p['cn']=='Relief_'+name, f'Unexpected relief on {n}')
                continue
            got[name] += p['inst']
            if source==folder:
                components[p['n'],p['cn']] = n
        require(got==expected[n],f'Wrong batches on {n} {got} vs {expected[n]}')
        count += sum(got.values())
    players = [(int(n),float(x),float(y)) for n,x,y in re.findall(r'DINK PLAYER: screen=(\d+) map=([.\d]+),([.\d]+)',events)]
    for n,(x,y) in STOPS.items():
        require(any(k==n and abs(x-a)<1 and abs(y-b)<1 for k,a,b in players), f'Stop moved on {n}')
    require('DINK WALK: screen changed; now on screen 563' in events and
            any(n==563 and 0<=x<20 and abs(y-86)<2 for n,x,y in players),'Missed east crossing')
    require(events.count('DINK CAMERA PROBE: target arm 400.0')==6 and
            'start-penetrating 1' not in events and 'body hidden 1' not in events,'Check the reverse play cameras')
    contacts = set()
    for actor,component,distance in re.findall(
            r'DINK CAMERA PROBE: hit (\w+) / (\w+) .*? at ([.\d]+) cm, .*start-penetrating 0, blocking 1',events):
        require(100<float(distance)<400,f'Camera compressed to {distance} cm')
        contacts.add(components.get((actor,component)))
    require({445,596}<=contacts,'Expected camera contact on 445 and 596')
    print(f'{len(shots)} views, {count} stones on {len(folders)} screens, three stops, six camera probes, east crossing')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/Outcrops')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    parser.add_argument('--survey',type=Path,help='Additional scene audits by screen number for the complete set')
    args = parser.parse_args()
    check(args.folder,args.log,args.survey)
