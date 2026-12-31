"""Check two fist attacks, their saved pictures and the sack beside the Stonebrook cottage."""
import argparse
import json
from pathlib import Path
import re

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
# Authored world bounds in cm, measured before fitting the separate visuals.
BOUNDS = {
    'S439_P06': [122210.1, 48474.5, 0., 122294.4, 48559.3, 100.8],
    'S439_P22': [122812.3, 49710.7, 0., 122896.7, 49795.5, 100.8],
    'S439_P45': [123474.2, 49305.4, 0., 123546.7, 49361.2, 75.],
}


def require(ok, why):
    if not ok:
        raise ValueError(why)


def check(folder, log):
    events = log.read_text(errors='replace')
    for error in ('Error: ', 'Fatal error:', 'Failed to compile Material', 'missing usage flag'):
        require(error not in events, f'Check the capture log for {error}')
    require(events.count('dink.Attack: used the armed item') == 2 and
            events.count('audio cue sound:37 ') == 2, 'Expected both scripted impacts')
    stops = re.findall(r'DINK PLAYER: screen=(\d+) map=([0-9.]+),([0-9.]+)', events)
    require([s[0] for s in stops] == ['439','407','439','407'], 'Check the two visits to the pig pen')
    # Sliding tangentially over a stave can move Dink a few cm between
    # frames. Measure the distance to the body and the side of contact.
    distances = re.findall(r'DINK WALK: .*?screen 439 .*?, (\d+) cm from the target', events)
    require(len(distances)==2 and all(69<=int(d)<=72 for d in distances), 'Changed barrel contact distance')
    require(float(stops[0][2])>247 and float(stops[2][1])>104, 'Unexpected side of a barrel')
    for name in ('cask6','cask22','feed45','near','one','back','near2','two','both','chips0','chips1','settled0','settled1'):
        with Image.open(folder/(name+'.png')) as im:
            require(im.format=='PNG' and min(im.size)>=540, 'Incomplete capture of '+name)
            im.verify()
    for name, states in [('yard','ww'), ('one','-w'), ('back','bw'), ('two','b-'), ('both','bb')]:
        data = json.loads((folder/(name+'.jsonl')).read_text(encoding='utf-8-sig'))
        require(data['screen']==439, 'Wrong screen for '+name)
        for origin, state in zip(BOUNDS, states+'w'):
            rows = [p for p in data['prims'] if p.get('o')==origin]
            label = name+' '+origin
            require(len(rows)==int(state!='-'), 'Unexpected visible prop count for '+label)
            if not rows:
                continue
            p, = rows
            require(not p.get('default') and p['mats'], 'Missing material on '+label)
            if state=='b':
                require(p['mesh'].endswith('.SM_Barrel_Staves') and p['t']==5770 and
                        {m['m'].split('.')[-1] for m in p['mats']} ==
                        {'MI_Shared_OakLonggrain2m','MI_Shared_OakEndgrain2m','MI_Stonebrook_WroughtIron'},
                        'Missing broken staves or hoops on '+label)
                require(abs(p['min'][2])<.5 and 20<p['max'][2]<22, 'Broken pieces moved vertically on '+label)
                continue
            sack = origin=='S439_P45'
            require(('/FarmWeave/SM_FeedSack_Jute_01.' if sack else '/PhotorealBarrelV1/') in p['mesh'] and
                    p['cn']=='EnvSwapVisual', 'Check visual on '+label)
            if sack:
                require([m['m'].split('.')[-1] for m in p['mats']] ==
                        ['MI_Prop_Hessian', 'MI_Prop_Hessian_Red', 'MI_Struct_Rope'] and
                        not any(m.get('default') or m.get('badtex') for m in p['mats']),
                        'Check the jute, border and cord on '+label)
            require(max(abs(a-b) for a,b in zip(p['min']+p['max'], BOUNDS[origin]))<.25,
                    'Visual bounds changed for '+label)
            require(p['g'] and p['g'][0][1:3]==['DinkPlaceholderActor','Card'], 'Lost original collision on '+label)
    print('13 views, two original contact points, both fist hits and saved broken barrels, sack retained')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/StonebrookYard')
    ap.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = ap.parse_args()
    check(args.folder, args.log)
