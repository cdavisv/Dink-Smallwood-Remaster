"""Check the cottage roof, original fire placements, interior smoke deposits and vision reset."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[2]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(folder, log):
    events = log.read_text(errors='replace')
    for error in ('Error: ', 'Fatal error:', 'Failed to compile Material', 'Warning: dink.Goto:',
                  'missing usage flag', "Can't find file for asset"):
        require(error not in events, 'Check capture log for ' + error)
    route = Path(__file__).with_name('cottage_fire.txt').read_text().splitlines()
    shots = [Path(line).name for line in route if line.startswith('shot ')]
    for name in shots:
        with Image.open(folder/name) as image:
            require(image.format == 'PNG' and min(image.size) >= 540, 'Check ' + name)
            image.verify()

    def scene(name, screen):
        row = json.loads((folder/(name+'.jsonl')).read_text(encoding='utf-8-sig'))
        require(row['screen'] == screen, f'Wrong screen in {name}')
        return row['prims']

    flames = {f'S439_P{i:02d}' for i in (5,9,11,21)}
    for i, suffix in enumerate(('', '_Burning', '_Burnt')):
        prims = scene(f'ex{i}', 439)
        roofs = [p for p in prims if 'SM_Cottage_Stonebrook_PR' in p['mesh']]
        require(len(roofs) == 1 and roofs[0]['mesh'].endswith('.SM_Cottage_Stonebrook_PR'+suffix),
                f'Incorrect roof in vision {i}')
        roof = roofs[0]
        cards = [p for p in prims if p['o'] in flames and p['cn'] == 'Card']
        require(len(cards) == (4 if i == 1 else 0), f'Incorrect fire count in vision {i}')
        if i == 1:
            require({p['o'] for p in cards} == flames, 'Missing original flame')
            # Stay inside the eaves even when the card turns to face the player.
            for p in cards:
                require(all(roof['min'][j] < p['min'][j] < p['max'][j] < roof['max'][j] for j in (0,1)),
                        'Fire outside the eaves at ' + p['o'])
                require(270 < p['min'][2] < 580 and p['max'][2] > 680, 'Check flame height at ' + p['o'])
        inside = scene(f'in{i}', 1)
        pieces = [p for p in inside if 'SM_Burn_Hole_' in p['mesh']]
        require(all(p.get('decals') is False for p in pieces), 'Soot projected onto a burn hole')
        marks = {p['o'] for p in pieces}
        require(marks == ({f'S001_P{j}' for j in range(44,50)} if i == 2 else set()),
                f'Wrong interior damage marks in vision {i}')
    require(not any('SM_Burn_Hole_' in p['mesh'] for p in scene('reset',1)), 'Damage remains on reset')

    def light(name, rect):
        with Image.open(folder/(name+'.png')) as im:
            return ImageStat.Stat(im.convert('L').resize((100,100)).crop(rect)).mean[0]

    wall = (47,20,61,39)
    corner = (67,5,74,19)
    intact = light('in0', wall)
    require(light('in2', wall) < .88*intact, 'No soot on west wall')
    require(light('east2', corner) < .8*light('east0', corner), 'No smoke above the window')
    require(abs(light('reset', wall)-intact) < .12*intact, 'Intact wall did not return')
    print(f'{len(shots)} views, three cottage states, four roof fires, six interior marks and clean reset')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/CottageFire')
    ap.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = ap.parse_args()
    check(args.folder, args.log)
