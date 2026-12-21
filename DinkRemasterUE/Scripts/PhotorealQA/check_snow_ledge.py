"""Check the assembled lodge, background guards and offscreen willow in snow_ledge.txt."""
import argparse
import json
import math
from pathlib import Path
from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[2]
ROUTE = Path(__file__).with_name('snow_ledge.txt')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def center(bounds):
    return [(a+b)/2 for a, b in zip(bounds['min'][:2], bounds['max'][:2])]


def check(folder, log):
    events = log.read_text(errors='replace')
    shots = [folder / Path(cmd).name for cmd in ROUTE.read_text().splitlines() if cmd.startswith('shot ')]
    for path in shots:
        with Image.open(path) as image:
            require(image.format == 'PNG', 'Invalid capture '+path.name)
            image.verify()
    kit = ROOT/'SourceAssets/Art/PhotorealPass/SnowLedge/manifest.json'
    models = {m['name']:m for m in json.loads(kit.read_text())['modules']}
    places = {p['id']:p for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']}
    for name in ('149','unparked','parked'):
        scene = json.loads((folder/(name+'.jsonl')).read_text(encoding='utf-8-sig').splitlines()[-1])
        require(scene['screen'] == 149, 'Unexpected screen change')
        draws = {}
        for p in scene['prims']:
            if p['mesh'].endswith('.SM_DinkCard'):
                # Old house instances remain at zero scale under the map.
                require(p['max'][2] < -1500, 'Visible card '+p['cn'])
            if '/SnowLedge/' not in p['mesh']:
                continue
            mesh = p['mesh'].split('.')[-1]
            require(mesh not in draws, 'Duplicate batch '+mesh)
            require([m['m'].split('.')[-1] for m in p['mats']] == models[mesh]['materials'], 'Material on '+mesh)
            if mesh.startswith('SM_Ledge'):
                require(p['t'] == models[mesh]['lod0_triangles'], 'Stale geometry on '+mesh)
            draws[mesh] = p['is']
        require(set(draws) == set(models), 'Missing models '+str(models.keys()-draws.keys()))
        base, = draws['SM_Snow_House_Lower_PR']
        timber, = draws['SM_Snow_House_Timber_PR']
        roof, = draws['SM_Snow_House_Roof_PR']
        snow, = draws['SM_LedgeRoof_Snow_PR']
        require(abs(base['max'][2]-timber['min'][2]) < .5 and abs(timber['max'][2]-roof['min'][2]) < .5,
                'Gap between storeys')
        require(math.dist(center(timber),center(roof)) < .5 and math.dist(center(roof),center(snow)) < .5 and
                abs(snow['min'][2]-roof['min'][2]) < 4, 'Roof and snow anchors disagree')
        south,east = sorted(draws['SM_Door_Snow_House_PR'], key=lambda d:center(d)[0])
        for door, offset in [(south,(365,510)),(east,(510,-365))]:
            position = [v+t for v,t in zip(center(timber),offset)]
            require(math.dist(center(door),position) < 1, 'Door missed its bay')
            require(abs(door['min'][2]-base['min'][2]-24) < 1, 'Threshold missed its step')
        for origin,direction in [('S149_P05','SouthEast'),('S149_P09','NorthEast')]:
            guard, = draws[f'SM_LedgeGuard_{direction}_PR']
            require(math.dist(center(guard), [100*v for v in places[origin]['world']]) < 1, 'Guard moved '+origin)
    require('script=big brain=0 map=753,128 hp=0 origin=S149_P02' in events, 'Willow origin moved')
    # The actor is outside the audit volume. Use the same camera before, during and after debug visibility.
    def difference(a,b):
        with Image.open(folder/(a+'.png')) as first, Image.open(folder/(b+'.png')) as second:
            diff = ImageChops.difference(first.convert('RGB'),second.convert('RGB'))
            return sum(ImageStat.Stat(diff).mean)/3
    shown, restored = difference('willow','unparked'), difference('willow','hidden')
    require(shown > 7 and restored < .4*shown, 'Check offscreen visibility in the three willow views')
    print(f'{len(shots)} views, two fitted doors, two guards, aligned roof and willow restored ({shown:.1f} to {restored:.1f})')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/SnowLedge')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    opts = parser.parse_args()
    check(opts.folder,opts.log)
