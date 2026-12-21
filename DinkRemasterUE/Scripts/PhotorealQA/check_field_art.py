"""Check the visible art, contact and damage from field_art.txt."""
import argparse
import json
import math
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def frame(folder, name, expected):
    lines = (folder/f'{name}.jsonl').read_text(encoding='utf-8-sig').splitlines()
    result = json.loads(lines[-1])
    require(result['screen'] == expected, f'Expected screen {expected} in {name}')
    return result


def center(bounds):
    return [(a+b)/2 for a, b in zip(bounds['min'][:2], bounds['max'][:2])]


def check_gate(scene):
    lights = [light['at'] for light in scene['lights'] if light['c'] == 'DinkFlickerLightComponent'
              and light['r'] == 330 and light['i'] > 0]
    require(len(lights) == 2, 'Expected two lit torches')
    require(not any(p['o'] == 'S366_P15' for p in scene['prims']), 'Invisible gate trigger showing')
    for pole_id, fire_id in [('S366_P07', 'S366_P14'), ('S366_P08', 'S366_P09')]:
        pole, = [p for p in scene['prims'] if p['o'] == pole_id]
        require(pole['mesh'].endswith('.SM_Island_TorchPole_PR'), f'Wrong pole at {pole_id}')
        flames = [p for p in scene['prims'] if p['o'] == fire_id]
        require(len(flames) == 3 and {p['cn'] for p in flames} == {'Card', 'FamilyEffectLayer_0', 'FamilyEffectLayer_1'},
                f'Unexpected flame layers at {fire_id}')
        require(all(any('MI_FX_Hearth' in m['m'] for m in p['mats']) for p in flames), f'Wrong effect at {fire_id}')
        body, = [p for p in flames if p['cn'] == 'Card']
        require(math.dist(center(pole), center(body)) < 3 and 20 < pole['max'][2]-body['min'][2] < 40,
                f'Fire missed the socket at {pole_id}')
        require(any(math.dist(light[:2], center(body)) < 20 and body['min'][2] < light[2] < body['max'][2]
                    for light in lights), f'Light missed the fire at {fire_id}')


def check(folder, log):
    events = log.read_text(errors='replace')
    shots = [folder/Path(line).name for line in Path(__file__).with_name('field_art.txt').read_text().splitlines()
             if line.startswith('shot ')]
    for path in shots:
        with path.open('rb') as image:
            require(image.read(8) == b'\x89PNG\r\n\x1a\n', 'Invalid capture '+path.name)
    places = {p['id']: p for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']}
    room = frame(folder, '66', 66)
    walls = [part for p in room['prims'] if 'SM_Wall_Plaster' in p['mesh'] for part in p.get('is', [p])]
    for origin, variant in [('S066_P23', 0), ('S066_P24', 2)]:
        # SceneAudit retains the hidden card component. Compare the projection with individual wall instances.
        mark, = re.findall(rf'DINK PLACED DECAL: {origin} MI_Decal_BurnHole_{variant} at ([-.\d ]+) towards north', events)
        x, y, z = map(float, mark.split())
        require(any(w['min'][0] < x < w['max'][0] and 0 <= w['max'][1]-y <= 10 and
                    w['min'][2] < z < w['max'][2] for w in walls), 'Scorch missed wall at '+origin)

    for origin in ('S100_P27', 'S521_P05'):
        source = places[origin]
        n = source['screen']
        scene = frame(folder, str(n), n)
        if n == 100:
            require(sum(p['mesh'].endswith('.SM_Prop_Lantern_Hanging_01') for p in scene['prims']) == 4,
                    'Expected three gallery lights and the dragon recess lantern')
        head, = [p for p in scene['prims'] if p['mesh'].endswith('.SM_Duck_Head_PR')]
        require(any('MI_Duck_Feather_Bloody_PR' in m['m'] for m in head['mats']), 'Wrong feathers on '+origin)
        part, = head['is']
        require(math.dist(center(part), [100*v for v in source['world']]) < 1 and abs(part['min'][2]) <= 1,
                'Head off the ground or out of place at '+origin)
    stops = re.findall(r'DINK PLAYER: screen=100 map=([.\d]+),([.\d]+)', events)
    require(any(abs(float(x)-501) < 4 and 251 < float(y) < 258 for x, y in stops), 'Cave wall stop changed')

    field = frame(folder, '192', 192)
    briar, = [p for p in field['prims'] if p['o'] == 'S192_P05']
    require(briar['mesh'].endswith('.SM_Darklands_Briar_PR') and briar['min'][2] < 30 < briar['max'][2],
            'Briar missing or ungrounded')
    require(any('Decor_90_13' in p['cn'] and p['mesh'].endswith('.SM_Veg_ThornBranch_01') for p in field['prims']),
            'Ordinary thorn branch changed')
    sprite, = re.findall(r'DINK SPRITE: (\d+) script=thorn .*origin=S192_P05', events)
    require(f'DINK PHYSICAL TOUCH: damage 15 from sprite {sprite} ' in events, 'No thorn contact')
    for name in ('366', 'relit', 'contact'):
        check_gate(frame(folder, name, 366))
    gate = events.split('script=s2-fgate')[-1]
    hp = [int(v) for v in re.findall(r'life = (\d+)', gate)]
    require('origin=S366_P15' in gate and len(hp) >= 2 and hp[0] == 999 and hp[-1] < hp[0] and
            hp[0]-hp[-1] == 5*gate.count('audio cue sound:42 '), 'Gate damage did not match contacts')
    y, = re.findall(r'DINK PLAYER: screen=366 map=[.\d]+,([.\d]+)', gate)
    require(float(y) > 120, 'Gate failed to repel Dink')
    print(f'{len(shots)} views, two wall marks, two grounded heads, cave stop, thorn damage and two lit poles')
    print(f'Gate stopped Dink at y={y}, health {hp[0]} to {hp[-1]}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/FieldArt')
    parser.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder, args.log)
