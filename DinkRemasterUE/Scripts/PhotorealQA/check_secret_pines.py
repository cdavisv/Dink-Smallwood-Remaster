"""Validate the last secret_pines.txt run, including scripted travel and arrival."""
import argparse
import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[2]
PINES = [('S307_P13', 101), ('S659_P06', 69), ('S710_P14', 227)]


def read(folder, name, count):
    lines = (folder / name).read_text(encoding='utf-8-sig').splitlines()
    if len(lines) < count:
        raise ValueError(f'Incomplete capture in {name}')
    return [json.loads(line) for line in lines[-count:]]


def centre(p):
    return complex(*(sum(pair) / 2 for pair in zip(p['min'][:2], p['max'][:2])))


def check(folder, log):
    data = ROOT / 'Content/Dink/Data/Environment/environment.json'
    config = json.loads(data.read_text())['burnable']
    source = ROOT / 'SourceAssets/Art/PhotorealPass/SecretPassage/manifest.json'
    module, = json.loads(source.read_text())['modules']
    screens = json.loads((ROOT / 'ImportData/screens.json').read_text())['screens']
    places = json.loads((ROOT / 'ImportData/placements.json').read_text())['placements']
    states = read(folder, 'states.jsonl', 9)
    fire = read(folder, 'fire.jsonl', 3)
    rooms = read(folder, 'rooms.jsonl', 3)
    events = log.read_text(errors='replace')
    if events.count('dink.Magic: cast') != 3 or 'DINK WALK: timed out' in events:
        raise ValueError('Expected three fireballs and no blocked walks')
    walks = [int(n) for n in re.findall(r'DINK WALK: screen changed; now on screen (\d+)', events)]
    if walks != [101, 307, 69, 659, 227, 710]:
        raise ValueError(f'Unexpected round trips {walks}')
    for i, (origin, dest) in enumerate(PINES):
        placement = next(p for p in places if p['id'] == origin)
        screen = placement['screen']
        corners = next(s['corners'] for s in screens if s['screen'] == screen)

        def world(dx, dy):
            u = (placement['map_x'] + dx) / 600
            v = (placement['map_y'] + dy) / 400
            return 100 * ((complex(*corners['nw'])*(1-u) + complex(*corners['ne'])*u)*(1-v)
                          + (complex(*corners['sw'])*(1-u) + complex(*corners['se'])*u)*v)

        def require(condition, message):
            if not condition:
                raise ValueError(f'{origin} {message}')

        def stage(scene, key):
            require(scene['screen'] == screen, f'wrong screen for {key}')
            parts = [p for p in scene['prims'] if p['o'] == origin]
            require(len(parts) == 1 and parts[0]['mesh'] == config[key], f'wrong or duplicate {key}')
            part = parts[0]
            require(not part.get('default') and part['mats'], f'missing material on {key}')
            return part

        before, after, revisit = states[3*i:3*i+3]
        for tree in (stage(before, 'before_mesh'), stage(fire[i], 'burnt_mesh'), stage(revisit, 'before_mesh')):
            require(abs(centre(tree) - world(0, 0)) < 2, 'pine is off its sprite point')
        opening = stage(after, 'entrance_mesh')
        # Picture 89/10 spans [-33,13] by [-23,3]. Allow the uneven ash skirt
        # to move the visual bounds slightly from the pivot of the staircase.
        require(abs(centre(opening) - world(-10, -10)) < 15, 'mouth misses the touch rectangle')
        require(opening['t'] == module['lod0_triangles'], 'stale mesh')
        require([m['m'].split('.')[-1] for m in opening['mats']] == module['materials'], 'wrong shoring finish')
        changes = re.findall(rf'DINK ENV: burnable {origin} state (\d+)', events)
        require(changes == ['0', '1', '2', '0'], f'unexpected state order {changes}')
        require(rooms[i]['screen'] == dest, f'failed to stay in room {dest}')
        require(f'DINK WALK: screen changed; now on screen {dest} ' in events, 'missing walk into room')
        entry = events.index(f'DINK WALK: screen changed; now on screen {dest} ')
        leave = events.index('DINK CAPTURE: exec dink.WalkTo 495 399 2', entry)
        exit_line = f'Warp S{dest:03d}_P01 (exit) SCR_{dest:03d} -> SCR_{screen}'
        require(events.count(exit_line) == 1 and events.index(exit_line) > leave, 'exit fired without a walk')
        require(f'@{origin} (script_transition)' not in events, 'fallback warp used')
        for view in ('before', 'burn', 'after', 'close', 'depth', 'approach', 'inside', 'room'):
            require((folder / f'{screen}_{view}.png').is_file(), f'missing {view} view')
        print(f'{origin} stood, burned, opened, reached {dest} and returned to pine.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT / 'Saved/SecretPines')
    parser.add_argument('--log', type=Path)
    args = parser.parse_args()
    check(args.folder, args.log or ROOT / 'Saved/PhotorealPass/lighting/tools/capture.log')
