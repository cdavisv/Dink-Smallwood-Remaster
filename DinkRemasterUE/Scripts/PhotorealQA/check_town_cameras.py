"""Check the Windemere lane, including the back of the timber cross-brace."""
import argparse
import json
from pathlib import Path
import re

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def check(folder, log):
    events = log.read_text(errors='replace')
    route = Path(__file__).with_name('town_cameras.txt').read_text()
    shots = [Path(s).stem for s in route.splitlines() if s.startswith('shot ')]
    probes = events.split('DINK CAMERA PROBE: target arm ')[1:]
    if len(probes)<len(shots) or 'Error: ' in events or 'Fatal error:' in events:
        raise ValueError('Incomplete camera route')
    hits = []
    for name, block in zip(shots,probes):
        with Image.open(folder/(name+'.png')) as im:
            if im.format!='PNG' or min(im.size)<540:
                raise ValueError('Incomplete image '+name)
            im.verify()
        scene = json.loads((folder/(name+'.jsonl')).read_text(encoding='utf-8-sig'))
        if scene['screen']!=505 or not any('SM_Town_Wall_Plain' in p['mesh'] for p in scene['prims']):
            raise ValueError('Missing the back wall in '+name)
        probe = block.split('DINK CAPTURE: shot',1)[0]
        if 'body hidden 0' not in probe or 'start-penetrating 1' in probe:
            raise ValueError('Blocked view in '+name)
        contact = re.search(r'DINK CAMERA PROBE: hit (\w+) / (\w+) .*? at ([.\d]+) cm, .*blocking 1',probe)
        if contact:
            actor,component,depth = contact.groups()
            meshes = [p['mesh'].split('.')[-1] for p in scene['prims']
                      if (p['n'],p['cn'])==(actor,component)]
            if not 80.<float(depth)<400.:
                raise ValueError(f'Camera compressed to {depth} cm in {name}')
            hits.append((name,meshes,depth))
    if not any(name=='back0' and 'SM_Town_Wall_Plain' in meshes for name,meshes,d in hits):
        raise ValueError('Camera passed through the rear cross-brace')
    print(f'{len(shots)} reverse views in Windemere. Camera contacts {hits}')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/TownCameras')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log)
