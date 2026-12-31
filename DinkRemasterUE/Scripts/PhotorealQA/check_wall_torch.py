"""Check dressed wall torch traces against the 18 scene audits from wall_torch.txt."""
import argparse
from collections import Counter
from itertools import combinations
import json
from math import dist, hypot
from pathlib import Path
import re

from PIL import Image, ImageChops

# The original origin hash chooses these fixtures. Room 609 is the unlit control.
COUNTS = {73: 5, 74: 7, 105: 3, 106: 1, 137: 5, 138: 4, 169: 4, 170: 2, 202: 4,
          514: 4, 515: 6, 546: 2, 547: 3, 577: 4, 578: 4, 579: 6, 609: 0, 610: 5}
TRACE = re.compile(r'Wall torch (S\d+_P\d+) (\S+) at X=(\S+) Y=(\S+) Z=(\S+) axis X=(\S+) Y=(\S+)')


def motion_check(folder):
    # At the fixed 34-degree camera, 1280 x 720, compare the region around
    # the flame to an equally sized region of masonry on the left.
    low = high = None
    for i in range(9):
        with Image.open(folder/f't{i}.png') as image:
            if image.size != (1280, 720):
                raise ValueError('Unexpected close-up resolution')
            rgb = image.convert('RGB')
        low = rgb if low is None else ImageChops.darker(low, rgb)
        high = rgb if high is None else ImageChops.lighter(high, rgb)
    r, g, b = ImageChops.subtract(high, low).split()
    delta = ImageChops.lighter(r, ImageChops.lighter(g, b))
    def motion(left):
        region = delta.crop((left, 30, left+345, 570))
        return sum(region.histogram()[71:]) / (345 * 540)
    flame, wall = motion(475), motion(0)
    if flame < .04 or wall > .01:
        raise ValueError(f'Unexpected high contrast motion near wick {flame:.3f}, wall {wall:.3f}')
    return dict(wick=round(flame, 4), wall=round(wall, 4))


def check(folder, log):
    poses = {}
    for origin, mesh, *numbers in TRACE.findall(log.read_text(errors='replace')):
        if int(origin[1:4]) in COUNTS:
            poses[origin] = (mesh, *map(float, numbers))
    counts = Counter(int(key[1:4]) for key in poses)
    if counts != Counter(COUNTS):
        raise ValueError(f'Wrong torch coverage {counts}. Capture with -LogCmds="LogDink Verbose".')

    centers, bulbs, flames, fills = {}, {}, {}, {}
    for origin, (mesh, x, y, z, a, b) in poses.items():
        if not mesh.startswith('SM_Wall_Dungeon_') or abs(hypot(a, b)-1) > .001 or z != 145:
            raise ValueError(f'{origin} missing or invalid wall seat {poses[origin]}')
        # Midpoint between the studs (-0.85 cm) and linen (35.89 cm). Emitter 18 cm beyond the wick, 12 cm above it.
        centers[origin] = (x+17.52*a, y+17.52*b, z+47.55)
        bulbs[origin] = (x+50.9*a, y+50.9*b, z+88.8)
        wick = x+32.9*a, y+32.9*b
        flames[origin] = (*wick, z+76.8+32*.42)
        fills[origin] = (*wick, z+76.8+6)
    for first, second in combinations(centers, 2):
        if dist(centers[first], centers[second]) < 36:
            raise ValueError(f'Overlapping torches {first}, {second}')

    def match(table, xyz, room):
        gap, key = min((dist(pos, xyz), key) for key, pos in table.items())
        if gap > .4:
            raise ValueError(f'Room {room}, {xyz} misses nearest fixture {key} by {gap:.2f} cm')
        return key

    seen, lit, burning, reflected = set(), set(), set(), set()
    blocks = set()
    for room in COUNTS:
        data = json.loads((folder/f'r{room}.jsonl').read_text().splitlines()[-1])
        if data['screen'] != room:
            raise ValueError(f'Wrong player screen for {room}')
        for p in data['prims']:
            name = p['mesh'].split('.')[-1]
            if name.startswith(('SM_Wall_Dungeon_Straight_', 'SM_Wall_Dungeon_Half')):
                for box in p.get('is') or [p]:
                    blocks.add((tuple(box['min']), tuple(box['max'])))
        props = [p for p in data['prims'] if p['mesh'].endswith('.SM_Torch_Wall_Iron')]
        for prop in props:
            if [m['m'].split('.')[-1] for m in prop['mats']] != ['MI_Prop_Torch_Wall_01', 'MI_S440_WornIron']:
                raise ValueError(f'Room {room} has a missing torch finish')
        here = [match(centers, [(x+y)/2 for x, y in zip(p['min'], p['max'])], room) for p in props]
        lights = [match(bulbs, l['at'], room) for l in data['lights'] if l['r'] == 1000]
        sheets = [p for p in data['prims'] if any(m['m'].endswith('.M_Env_WallTorch') for m in p['mats'])]
        fire = [match(flames, [(x+y)/2 for x, y in zip(p['min'], p['max'])], room) for p in sheets]
        rim = [match(fills, l['at'], room) for l in data['lights'] if l['r'] == 148 and not l['shadow']]
        if len(set(fire)) != len(fire) or len(set(rim)) != len(rim):
            raise ValueError(f'Room {room} has duplicate flames or fixture lights')
        burning.update(fire)
        reflected.update(rim)
        # Audits include props up to two metres past the screen edge but only in-room lights.
        if len(set(here)) != len(here) or len(set(lights)) != len(lights) or set(lights)-set(here):
            raise ValueError(f'Room {room} has duplicate fixtures or orphaned lights')
        seen.update(here)
        lit.update(lights)
    # Only straight runs have box-shaped footprints. Include the closing walls,
    # whose instance batches can be listed under neighbouring screens.
    for origin, (_, x, y, z, a, b) in poses.items():
        for distance in (13, 33, 51):
            point = (x+distance*a, y+distance*b, z+77)
            if any(all(lo+4 < v < hi-4 for lo, hi, v in zip(low, high, point)) for low, high in blocks):
                raise ValueError(f'{origin} enters a wall at {distance} cm')
    if seen != poses.keys() or lit != poses.keys():
        raise ValueError(f'Missing mounts {sorted(poses.keys()-seen)}, lights {sorted(poses.keys()-lit)}')
    if burning != poses.keys() or reflected != poses.keys():
        raise ValueError(f'Missing flames {sorted(poses.keys()-burning)}, fixture lights {sorted(poses.keys()-reflected)}')
    control = json.loads((folder/'r038.jsonl').read_text().splitlines()[-1])
    lamps = [p for p in control['prims'] if p['mesh'].endswith('.SM_Prop_Lantern_Hanging_01')]
    mats = Counter(m['m'].split('.')[-1] for p in control['prims'] for m in p['mats'])
    if control['screen'] != 38 or not lamps or mats['M_Env_Flame'] != 2*len(lamps) or mats['M_Env_WallTorch']:
        raise ValueError('Room 38 should retain the crossed lantern flames')
    return dict(motion=motion_check(folder), rooms=len(COUNTS), lantern_control=len(lamps), seats=len(poses), visible=len(seen), lights=len(lit),
                flames=len(burning), reflections=len(reflected),
                by_mesh=Counter(row[0] for row in poses.values()))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    print(json.dumps(check(args.folder, args.log), indent=2))
