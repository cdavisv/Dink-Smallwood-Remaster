"""Check the cottage roof, original fire placements, interior smoke deposits and vision reset."""
import argparse
from collections import Counter
import json
import re
from pathlib import Path

from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[2]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_mantel(events, rooms):
    # These play views look away from the hearth. At 64 degrees the stock probe
    # missed the masonry, at 75 it hit a recessed hull behind the mantel.
    expected = {'bed0': ('in0', 64), 'mantelEdge': ('in0', 75), 'bed1': ('in1', 64), 'bed2': ('in2', 64)}
    probe = status = None
    for line in events.splitlines():
        if 'DINK CAMERA PROBE: target arm' in line:
            probe = re.search(r', eye V\(X=([.\d-]+), Y=([.\d-]+), Z=([.\d-]+)\).*?'
                              r'control R\(P=([.\d-]+), Y=([.\d-]+)\)', line)
            status = None
        if 'DINK CAMERA PROBE: interior ' in line:
            status = line
        if 'DINK CAPTURE: shot ' not in line:
            continue
        key = Path(line.split('DINK CAPTURE: shot ')[1]).stem
        if key in expected:
            require(probe and status and 'interior 1,' in status and 'body hidden 0,' in status,
                    f'Missing camera or hidden hero in {key}')
            x, y, z, pitch, yaw = map(float, probe.groups())
            room, angle = expected.pop(key)
            require((pitch, yaw) == (-3, angle), f'Wrong angle in {key}')
            hearth, = [p for p in rooms[room] if p['o'] == 'S001_P19' and 'SM_Fireplace_' in p['mesh']]
            # World Y points out of this hearth. Compare with the rendered front,
            # independent of the replacement box or the cottage's world location.
            require(hearth['min'][0] < x < hearth['max'][0] and 149 < z < 167 and
                    8 <= y - hearth['max'][1] <= 20, f'Check mantel clearance in {key}')
        probe = status = None
    require(not expected, f'Missing mantel views {list(expected)}')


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

    env = json.loads((ROOT/'Content/Dink/Data/Environment/environment.json').read_text())
    swaps = env['state_swaps']
    yard, = [s for s in swaps if (s['screen'], s['vision']) == (439, 2)]
    expected = Counter(d['mesh'] for d in yard['details'])
    require(len(expected) == 7 and sum(expected.values()) == 16, 'Incomplete burnt yard')
    for name, state in [('ex0', 0), ('ex1', 1), ('ex2', 2), ('exReset', 0),
                        ('repeat2', 2), ('repeat1', 1), ('repeat0', 0)]:
        prims = scene(name, 439)
        roofs = [p for p in prims if 'SM_Cottage_Stonebrook_PR' in p['mesh']]
        suffix = ('', '_Burning', '_Burnt')[state]
        require(len(roofs) == 1 and roofs[0]['mesh'].endswith('.SM_Cottage_Stonebrook_PR'+suffix),
                f'Incorrect roof in {name}')
        flags = '/Game/Dink/Photoreal/Structures/MI_Struct_FieldBoulder.MI_Struct_FieldBoulder'
        require(sum(m['m'] == flags for m in roofs[0]['mats']) == 1,
                f'Missing or duplicated flagstone material in {name}')
        parts = [p for p in prims if '/StonebrookRuins/' in p['mesh']]
        require(Counter(p['mesh'] for p in parts) == (expected if state == 2 else Counter()),
                f'Missing, duplicated or stale ruin components in {name}')
        if state == 2:
            door, = [p for p in parts if 'SM_Door_Cottage_Fallen' in p['mesh']]
            require(-1 < door['min'][2] - roofs[0]['min'][2] < 2 and door['max'][2] - door['min'][2] < 12,
                    f'Fallen door is not flat at grade in {name}')
            require(all(p['n'] == roofs[0]['n'] and p['mats'] and
                        all('/Materials/StonebrookRuins/' in m['m'] for m in p['mats']) for p in parts),
                    f'Wrong owner or material in {name}')

    rooms = {f'in{i}': scene(f'in{i}', 1) for i in range(3)}
    check_mantel(events, rooms)
    flames = {f'S439_P{i:02d}' for i in (5,9,11,21)}
    for i in range(3):
        prims = scene(f'ex{i}', 439)
        roofs = [p for p in prims if 'SM_Cottage_Stonebrook_PR' in p['mesh']]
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
        inside = rooms[f'in{i}']
        pieces = [p for p in inside if 'SM_Burn_Hole_' in p['mesh']]
        require(all(p.get('decals') is False for p in pieces), 'Soot projected onto a burn hole')
    expected_wood = Counter(part['mesh'] for part in env['cottage_fire']['details'])
    require(len(expected_wood) == 3 and sum(expected_wood.values()) == 15, 'Incomplete interior debris')
    for name in ('in0', 'in1', 'in2', 'reset', 'return2', 'return0'):
        prims = rooms[name] if name in rooms else scene(name, 1)
        burnt = name in ('in2', 'return2')
        parts = [p for p in prims if '/CottageDebris/' in p['mesh']]
        require(Counter(p['mesh'] for p in parts) == (expected_wood if burnt else Counter()),
                f'Missing, duplicated or stale room fragments in {name}')
        require(all(p['o'] == 'S001_P44' and p.get('decals') is False and
                    abs(p['min'][2]) < .5 and p['max'][2] < 16 and
                    len(p['mats']) == 1 and p['mats'][0]['m'].endswith('.MI_Ruin_Timber') for p in parts),
                f'Check debris placement or finish in {name}')
        marks = [p['o'] for p in prims if 'SM_Burn_Hole_' in p['mesh']]
        require(sorted(marks) == ([f'S001_P{j}' for j in range(44,50)] if burnt else []),
                f'Wrong damage marks in {name}')

    def light(name, rect):
        with Image.open(folder/(name+'.png')) as im:
            return ImageStat.Stat(im.convert('L').resize((100,100)).crop(rect)).mean[0]

    # In a cold capture, grey fallback surfaces can masquerade as extra soot.
    # The red brick above the hearth stays visible through every vision.
    for key in ('in0', 'in1', 'in2', 'reset'):
        with Image.open(folder/(key+'.png')) as im:
            brick = im.convert('RGB').resize((100,100)).crop((79,14,93,35))
            red, green, blue = ImageStat.Stat(brick).mean
        require(red > 1.35*max(green, blue), f'Check for unloaded hearth materials in {key}')

    wall = (47,20,61,39)
    corner = (67,5,74,19)
    intact = light('in0', wall)
    require(light('in2', wall) < .88*intact, 'No soot on west wall')
    require(light('east2', corner) < .8*light('east0', corner), 'No smoke above the window')
    require(abs(light('reset', wall)-intact) < .12*intact, 'Intact wall did not return')
    for key, area in (('door', (4,9,96,47)), ('rafters', (16,8,87,39))):
        clean = light(key+'0', area)
        require(light(key+'2', area) < .85*clean, f'Insufficient smoke deposits in {key}')
        require(abs(light(key+'Reset', area)-clean) < .12*clean, f'Soot persisted in {key}')
    require(light('wall2', (18,8,80,43)) < .72*light('wall0', (18,8,80,43)),
            'Missing plume above the wall hole')
    print(f'{len(shots)} views, four mantel checks, three cottage states, two yard cycles, four roof fires, six marks, 15 room fragments and clean resets')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/CottageFire')
    ap.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = ap.parse_args()
    check(args.folder, args.log)
