#!/usr/bin/env python3
"""Check the most recent complete captures from the art routes. Defaults to their Saved folders."""

import argparse
import json
from pathlib import Path
import sys

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
from check_room_detail import check, instances, require, scenes  # noqa: E402


def check_arrows(directory):
    shop = scenes(directory, 'shop.jsonl', [97])[97]
    counter, = [p for p in shop if p['o'] == 'S097_P22' and 'SM_Counter_Oak' in p['mesh']]
    arrows = instances(shop, 'SM_Hero_Arrow_PR')
    require(len(arrows) == 10 and {a['o'] for a in arrows} == {f'S097_P{i}' for i in range(25, 35)},
            'Missing or duplicate arrows on the shop counter')
    for arrow in arrows:
        require(all(counter['min'][i] <= arrow['min'][i] <= arrow['max'][i] <= counter['max'][i] for i in (0, 1)),
                f"Arrow overhangs counter at {arrow['o']}")
        # At -0.88 degrees the low corner of the rotated box is 1.15 cm below
        # the real contact points at the broadhead and feathers.
        require(abs(arrow['min'][2] + 1.15 - counter['max'][2]) < .25, f"Arrow off counter at {arrow['o']}")
    field = instances(scenes(directory, 'field.jsonl', [663])[663], 'SM_Hero_Arrow_PR')
    require(len(field) == 4 and all(59 < a['max'][2] - a['min'][2] < 78 for a in field),
            'Expected four inclined arrows in the field')


def check_castle(directory):
    exterior = scenes(directory, 'audit.jsonl', [80, 202, 80])[80]
    for mesh, count in [('SM_Castle_Gatehouse', 1), ('SM_Castle_Drawbridge_PR', 1), ('SM_Banner_Red_PR', 1),
                        ('SM_Castle_Tower_Round', 3), ('SM_Castle_Wall_8m', 11)]:
        require(len(instances(exterior, mesh)) == count, f'Expected {count} of {mesh} on return from the castle')


def check_guardroom(directory):
    guard = scenes(directory, 'guardroom.jsonl', [102, 402])[102]
    for mesh, count in [('SM_Bridge_Stone_PR', 1), ('SM_Wall_Dungeon_Arch', 1),
                        ('SM_Door_Church_PR', 2), ('SM_Banner_Red_PR', 2)]:
        require(len(instances(guard, mesh)) == count, f'Expected {count} of {mesh} at the guardroom exit')


def check_shafts(directory):
    shafts = scenes(directory, 'shafts.jsonl', [85, 112, 144, 182, 209, 248, 254, 483, 625, 671])
    for screen, prims in shafts.items():
        shaft, = instances(prims, 'SM_Cave_Hole_PR')
        if screen == 85:
            require(0 <= shaft['min'][2] < 5, 'The lava floor obscures the bottom of the shaft')
        else:
            require(shaft['min'][2] < 0 < shaft['max'][2], f'Shaft above ground on {screen}')
        if screen == 671:
            require(len(instances(prims, 'SM_Bridge_Wood_Deck_PR')) == 1, 'Missing boards on the disused shaft')
    scenes(directory, 'transit.jsonl', [112, 144])


def check_pits(directory):
    frames = scenes(directory, 'pits.jsonl', [132, 180, 209, 243, 277])
    for n, prims in frames.items():
        lip, = [p for p in prims if p['mesh'].endswith('.SM_Sinkhole_PR')]
        require(len(instances(prims, 'SM_Sinkhole_PR')) == 1, f'Duplicate rock opening on {n}')
        require([m['m'].split('.')[-1] for m in lip['mats']] == ['MI_Sinkhole_Shale', 'M_Sinkhole_Depth'],
                f'Wrong rock or depth material on {n}')
        if n == 180:
            require(lip['max'][2] - lip['min'][2] > 195, 'The hillside opening lost its pitch')
    lines = (directory / 'hidden.jsonl').read_text(encoding='utf-8-sig').splitlines()[-2:]
    require(len(lines) == 2, 'Missing the before or after vision on 243')
    for line in lines:
        row = json.loads(line)
        require(row['screen'] == 243 and not instances(row['prims'], 'SM_Sinkhole_PR'),
                'Sight of the secret entrance in the ordinary vision')
    moved = scenes(directory, 'push.jsonl', [277])[277]
    def boulder(frame):
        rock, = [p for p in frame if p['o'] == 'S277_P03' and 'SM_Boulder_' in p['mesh']]
        return rock

    before, after = boulder(frames[277]), boulder(moved)
    lip, = instances(frames[277], 'SM_Sinkhole_PR')
    exposed, = instances(moved, 'SM_Sinkhole_PR')
    require(exposed['min'] == lip['min'], 'The opening moved with the rock')
    require(before['min'][0] < lip['min'][0] < lip['max'][0] < before['max'][0], 'Boulder misses the pit')
    require(after['min'][0] > lip['max'][0] and 650 < after['min'][0] - before['min'][0] < 675,
            'The boulder did not roll clear')
    scenes(directory, 'transit.jsonl', [131])
    scenes(directory, 'entry.jsonl', [180, 166, 209, 198, 243, 182])


def check_caves(directory, walk):
    crosses = [(98, 99), (99, 100), (99, 131), (257, 258), (258, 259)]
    exits = [(69, 659), (164, 248), (131, 277), (257, 483), (259, 163), (229, 228)]
    scenes(walk, 'transit.jsonl', [n for pair in crosses + exits for n in pair])
    data = HERE.parents[1] / 'Content/Dink/Data'
    sets = json.loads((data / 'Art/structure_sets.json').read_text())['screens']
    ground = json.loads((data / 'Environment/ground_classes.json').read_text())['screens']
    numbers = sorted(int(n) for n, row in ground.items() if 'cave_wall' in row['classes'])
    for n, prims in scenes(directory, 'audit.jsonl', numbers).items():
        cave, = [h for h in sets[str(n)]['houses'] if h['kind'] == 'cave']
        for variant in 'ABCD':
            mesh = 'SM_Cave_Shale_' + variant
            expected = sum(m['mesh'].endswith('/' + mesh) for m in cave['modules'])
            require(len(instances(prims, mesh)) == expected, f'Wrong count of {mesh} in cave {n}')
        lamps = instances(prims, 'SM_Prop_Lantern_Hanging_01')
        require(len(lamps) >= 2, f'Missing lanterns in cave {n}')
        require(not any(p.get('default') for p in prims), f'Engine default material in cave {n}')


if __name__ == '__main__':
    saved = HERE.parents[1] / 'Saved'
    parser = argparse.ArgumentParser(description=__doc__)
    folders = {'rooms': 'RoomDetail', 'arrows': 'ArrowDetail', 'castle': 'SnowCastle', 'guard': 'Guardroom',
               'shafts': 'Shafts', 'caves': 'CaveReview', 'walk': 'CaveWalk', 'pits': 'RockPits'}
    for key, folder in folders.items():
        parser.add_argument('--' + key, type=Path, default=saved / folder)
    args = parser.parse_args()
    check(args.rooms)
    check_arrows(args.arrows)
    check_castle(args.castle)
    check_guardroom(args.guard)
    check_shafts(args.shafts)
    check_caves(args.caves, args.walk)
    check_pits(args.pits)
    print('Passed room, grove, roadblock, arrow, castle, shaft, pit and cave checks, including the rock push.')
