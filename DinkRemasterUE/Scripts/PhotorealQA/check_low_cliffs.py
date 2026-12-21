"""Verify fitted ledges, texture bindings and camera anchors across the original cliff screens."""
import argparse
from pathlib import Path
import json

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def check(folder,log,before,full=False):
    kit = 'Scarps' if full else 'LowCliffs'
    route_name = 'scarps.txt' if full else 'low_cliffs.txt'
    folder = folder or ROOT/'Saved'/kit
    events = log.read_text(errors='replace')
    require(not any(bad in events for bad in ('Error: ','Fatal error:', 'missing usage flag',
                                               'Failed to compile Material','missing mesh /Game/')),
            'Check capture errors and materials')
    if full:
        for n, count in ((184,7680),(252,5120),(275,3840),(276,11520),(277,11520)):
            name = 'woodland path' if n==184 else 'sandstone bank'
            require(f'DINK LANDFORMS: {name} {n}, {count} triangles at 5 px' in events,
                    f'Missing fitted material section on {n}')
    route = Path(__file__).with_name(route_name).read_text().splitlines()
    def path(line):
        return folder/line.split(f'/Saved/{kit}/')[1].split()[0]
    shots = [path(s) for s in route if s.startswith('shot ')]
    for file in shots:
        with Image.open(file) as im:
            require(im.format=='PNG' and min(im.size)>=540,f'Incomplete image {file.name}')
            im.verify()
    models = {}
    for source in (['LowCliffs','Scarps'] if full else ['LowCliffs']):
        manifest = ROOT/'SourceAssets/Art/PhotorealPass'/source/'manifest.json'
        for m in json.loads(manifest.read_text())['modules']:
            models.setdefault(m['screen'],[]).append(m)
    audits = [path(s) for s in route if s.startswith('dink.SceneAudit ')]
    require(len(audits)==len(models) and set(int(p.stem) for p in audits)==set(models),'Missing a cliff screen')
    for file in audits:
        n = int(file.stem)
        row = json.loads(file.read_text(encoding='utf-8-sig'))
        require(row['screen']==n, f'Unexpected map on {n}')
        for model in models[n]:
            matches = [p for p in row['prims'] if p['mesh'].endswith('.'+model['name'])]
            require(len(matches)==1, f"Expected one {model['name']} on {n}")
            bed, = matches
            require(bed['inst']==1 and bed['t']==model['lod0_triangles'], f'Unexpected geometry on {n}')
            require([m['m'].split('.')[-1] for m in bed['mats']]==model['materials'], f'Changed stone on {n}')
        if before:
            previous=json.loads((before/file.relative_to(folder)).read_text(encoding='utf-8-sig'))
            require(previous['screen']==n and max(abs(a-b) for a,b in zip(row['player'],previous['player']))<10.,
                    f'Moved camera anchor on {n}')
    print(f'{len(shots)} views, {sum(map(len,models.values()))} ledge meshes on {len(audits)} screens')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path,nargs='?')
    ap.add_argument('--all',action='store_true',help='Check scarps.txt including the snow and Darklands')
    ap.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    ap.add_argument('--before',type=Path,help='Original survey directory with low and rise subdirectories')
    args = ap.parse_args()
    check(args.folder,args.log,args.before,args.all)
