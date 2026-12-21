"""Check the last windemere_stones.txt run. Run from the Unreal project."""
import argparse
import csv
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
ROUTE = Path(__file__).with_name('windemere_stones.txt')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(folder, log):
    route = ROUTE.read_text().splitlines()
    for cmd in route:
        if cmd.startswith('shot '):
            path = folder / Path(cmd).name
            with path.open('rb') as f:
                require(f.read(8) == b'\x89PNG\r\n\x1a\n', f'Invalid capture {path}')
    manifest = ROOT / 'SourceAssets/Art/PhotorealPass/Windemere/manifest.json'
    kit = {m['name']: m for m in json.loads(manifest.read_text())['modules']}
    views = {}
    for cmd in route:
        if cmd.startswith('dink.SceneAudit '):
            path = folder / Path(cmd).name
            views[path.stem] = json.loads(path.read_text(encoding='utf-8-sig').splitlines()[-1])

    def model(view, origin, name=None):
        r = views[view]
        require(int(origin[1:4]) == r['screen'], f'{view} went to screen {r["screen"]}')
        drawn = [v for v in r['prims'] if v['o'] == origin]
        if not name:
            require(not drawn, f'{view} still shows {origin}')
            return
        require(len(drawn) == 1 and drawn[0]['mesh'].endswith('.'+name), f'{view} expected one {name} on {origin}')
        obj = drawn[0]
        if name in kit:
            require(obj['cn'] == 'FamilyArt' and obj['t'] == kit[name]['lod0_triangles'], f'{view} wrong geometry')
            slots = [m['m'].split('.')[-1] for m in obj['mats']]
            require(slots == kit[name]['materials'], f'{view} wrong material on {origin}')
            require(obj['min'][2] < 0 < obj['max'][2], f'{view} bad stone contact')
        return complex(*(sum(pair)/2 for pair in zip(obj['min'][:2], obj['max'][:2])))

    events = log.read_text(errors='replace')
    require(events.count('dink.Run dam-bom.main sprite 0: instance') == 2, 'Missing live bomb script')
    player = re.findall(r'DINK PLAYER: screen=536 map=([\d.]+),([\d.]+)', events)
    require(len(player) == 5, f'Incomplete gate walk {player}')
    closed, opened = [tuple(map(float, player[i])) for i in (1, 4)]
    require(abs(closed[0]-381) < 4 and 68 <= closed[1] <= 77, f'Gate did not stop Dink at its edge {closed}')
    require(abs(opened[0]-381) < 4 and 37 <= opened[1] <= 48, f'No path after the bomb {opened}')
    with (folder / 'gate_audit/walk_audit.csv').open() as f:
        rocks = {p['origin']: p for p in csv.DictReader(f) if p['origin'] in
                 {'S536_P02','S536_P15','S536_P34','S536_P70'}}
    require(len(rocks) == 4, 'Incomplete gate walk audit')
    for origin, obj in rocks.items():
        require(int(obj['tested']) and float(obj['depth_cm']) < 15, f'{origin} walk-in {obj["depth_cm"]} cm')
    require(re.findall(r's4-duck = (\d+)', events) == ['0','1','2'], 'Gate story states')
    for origin in ('S536_P15', 'S536_P16', 'S536_P26'):
        require(events.count('origin='+origin) == 1, f'Unexpected sprite life for {origin}')
    model('gate', 'S536_P15', 'SM_OchreFault_PR')
    for view in ('gate','open','opened','revisit'):
        model(view, 'S536_P02', 'SM_OchreBank_PR')
        for o in ('S536_P34','S536_P70'):
            model(view, o, 'SM_MarshStone_PR')
        if view != 'gate':
            model(view, 'S536_P15')
    model('monument', 'S536_P15')
    model('monument', 'S536_P02')
    model('monument', 'S536_P01', 'SM_Monument_Dink_PR')
    print(f'Gate stopped Dink at {closed} and admitted him to {opened}. Re-entry and monument checked.')

    model('slab', 'S535_P12', 'SM_HeartSlab_PR')
    for view in ('heart','gold','gone'):
        model(view, 'S535_P12')
        hearts = [p for p in views[view]['prims'] if p['mesh'].endswith('.SM_Heart_Gold_PR')]
        require(len(hearts) == int(view != 'gone'), f'{view} heart count')
        if hearts:
            width = hearts[0]['max'][0] - hearts[0]['min'][0]
            require(abs(width-82.5) < .5, f'{view} heart is {width} cm')
    require(re.findall(r'lifemax = (\d+)', events) == ['999','1009'], 'Missing pickup or duplicate reward')
    require('script=gheart brain=6 map=86,371' in events, 'Missing Windemere heart')
    print('Slab dropped one full-sized gold heart. Walking to it added 10 maximum life.')

    require(re.findall(r'rock_placement = (\d+)', events) == ['0','0','1','0'], 'Unexpected push result')
    require(re.findall(r'script=s1-roc brain=0 map=(\d+),253', events) == ['295','295','330','330','265','265'],
            'Unexpected marsh stone coordinates')
    points = [model(v, 'S601_P08', 'SM_MarshStone_PR') for v in ('marsh','heavy','push','saved','back','reset')]
    barrels = [model(v, 'S601_P14', 'SM_Barrel_Oak_01') for v in ('marsh','heavy','push','saved','back','reset')]
    require(all(abs(p-barrels[0]) < 2 for p in barrels), 'Barrel moved with stone')
    require(abs(points[0]-barrels[0]) < 55 and abs(points[2]-barrels[0]) > 300, 'Barrel cover')
    for i in (0,2,4):
        require(abs(points[i]-points[i+1]) < 2, 'Weak push or re-entry displaced stone')
    require(370 < (points[2]-points[0]).real < 390 and 700 < (points[2]-points[4]).real < 720,
            'Mesh failed to follow the two pushes')
    print('Weak push, east push, return, west push and return all matched the script.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT / 'Saved/StoneGate')
    parser.add_argument('--log', type=Path, default=ROOT / 'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder, args.log)
