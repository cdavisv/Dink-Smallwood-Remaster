"""Check offscreen copies against the rendered pen. Enter the Koka arena by script."""
import argparse
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def require(condition, reason):
    if not condition:
        raise ValueError(reason)


def check(folder, log):
    def read(key, screen):
        text = (folder/(key+'.jsonl')).read_text(encoding='utf-8-sig').splitlines()
        frame = json.loads(text[-1])
        require(frame['screen']==screen, f'Expected screen {screen}')
        return frame['prims']

    places = {p['id']:p for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']}
    north = read('north',375)
    pen = read('pigpen',407)
    arena = read('match',731)
    for line in Path(__file__).with_name('stonebrook_pen.txt').read_text().splitlines():
        if line.startswith('shot '):
            with (folder/Path(line).name).open('rb') as image:
                require(image.read(8)==b'\x89PNG\r\n\x1a\n', f'Capture failed {line}')
    rails = [p for p in pen if p['mesh'].endswith('.SM_Fence_SplitRail_4m_PR')]
    for origin,owner in [('S375_P02','S407_P12'),('S375_P03','S407_P19')]:
        require(not any(p['o'] in (origin,owner) for p in north+pen),f'Duplicate rail at {origin}')
        x,y = (v*100. for v in places[owner]['world'])
        require(abs(complex(x,y)-complex(*places[origin]['world'])*100)<60, f'{origin} shifted')
        hits = [m for m in rails if m['min'][1]<=y<=m['max'][1] and
                abs((m['min'][0]+m['max'][0])*.5-x)<45 and m['max'][2]-m['min'][2]>100]
        require(len(hits)==1, f'{owner} expected a single rail crossing, saw {len(hits)}')
        require(hits[0]['cn']=='EnvSwapVisual', 'Photoreal fence missing')
        print(f'{owner} covered by {hits[0]["mesh"].split(".")[-1]}')
    events = log.read_text(errors='replace')
    require('duckgame = 1' in events and 'SCR_731 vision 1: 6 gated placements shown' in events,
            'Koka arena script did not run')
    require(sum(p.get('inst',0) for p in arena if 'Island_Fence_Lattice' in p['mesh'])==26,
            'Koka arena incomplete')
    print('Two duplicate rails suppressed, all six arena placements active from s8-da')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/IslandWork')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log)
