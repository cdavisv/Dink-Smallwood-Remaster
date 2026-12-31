#!/usr/bin/env python3
"""Check the last room_detail.txt pass in a capture directory. SceneAudit appends on each run."""

import argparse
import json
from pathlib import Path


def scenes(directory, filename, screens):
    lines = (directory / filename).read_text(encoding="utf-8-sig").splitlines()
    rows = [json.loads(line) for line in lines[-len(screens):]]
    reached = [row['screen'] for row in rows]
    if reached != screens:
        raise ValueError(f"{filename} recorded {reached}, expected {screens}")
    return {row['screen']: row['prims'] for row in rows}


def instances(prims, mesh):
    return [item for p in prims if p['mesh'].endswith('.' + mesh) for item in p.get('is', [p])]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(directory):
    hall = scenes(directory, 'hall.jsonl', [70])[70]
    counters = instances(hall, 'SM_Counter_Oak_PR')
    food = [item for p in hall if p['cn'].startswith('FamilyArt_Decor_421_') for item in p['is']]
    require(len(counters) == 4 and len(food) == 15, f"Hall has {len(counters)} counters and {len(food)} food items")
    for item in food:
        require(any(abs(item['min'][2] - top['max'][2]) < 0.5 and
                    all(top['min'][i] <= item['min'][i] <= item['max'][i] <= top['max'][i] for i in (0, 1))
                    for top in counters), f"Food off counter at {item['min']}")
    require(len(instances(hall, 'SM_Wall_Dungeon_Arch')) == 1, 'Missing throne arch')
    for item in instances(hall, 'SM_DinkCard'):
        if item['o'] in ('S070_P01', 'S070_P02', 'S070_P04', 'S070_P23', 'S070_P24', 'S070_P25'):
            require(item['max'][2] < 0, f"Old card still visible at {item['o']}")

    grove = scenes(directory, 'grove.jsonl', [474, 442, 693, 446, 590])
    for screen, origins, owner in ((474, ('S474_P01', 'S442_P13'), 'S474_P01'),
                                   (446, ('S446_P02', 'S414_P02'), 'S446_P02')):
        drawn = [p['o'] for p in grove[screen] if p['o'] in origins and 'SM_Veg_Willow' in p['mesh']]
        require(drawn == [owner], f"Willow at {screen} drawn by {drawn}")
    nuts = instances(grove[474], 'SM_Acorn_Hanging_PR')
    # S442_P18 begins at y=401, outside its playfield. check_willow.py also
    # verifies all 34 with parking off, then checks normal visibility again.
    expected = {f'S442_P{i:02}' for i in range(2, 24) if i not in (3, 13, 14, 18)}
    expected.update(f'S474_P{i:02}' for i in range(2, 18) if i != 14)
    require({p['o'] for p in nuts} == expected and len(nuts) == len(expected), f"Found {len(nuts)} AlkTree nuts")
    for p in nuts:
        require(550 < p['min'][2] < p['max'][2] < 850, f"Nut outside crown at {p['o']}")
    require(any(p['o'] == 'S693_P06' and 'SM_Veg_Oak' in p['mesh'] for p in grove[693]), 'Missing talking oak')
    rocks = [p for p in grove[590] if p['o'] in {f'S590_P{i:02d}' for i in (1, 2, 3, 4, 9, 10, 11)}]
    require(len(rocks) == 7 and all('SM_Boulder' in p['mesh'] or 'SM_Ore_Rock_Blue' in p['mesh'] for p in rocks),
            'Incomplete roadblock in vision 1')

    scenes(directory, 'doors.jsonl', [260, 6])
    exterior = scenes(directory, 'exterior.jsonl', [188, 251, 270])
    for mesh, count in [('SM_Church_PR', 1), ('SM_Door_Church_PR', 1), ('SM_Window_Stained_Twin_PR', 1),
                        ('SM_Window_Stained_Lancet_PR', 8)]:
        require(len(instances(exterior[188], mesh)) == count, f"Expected {count} of {mesh}")
    for screen in (251, 270):
        for mesh in ('SM_Log_Cabin_PR', 'SM_Door_Cabin_PR', 'SM_Cabin_Window_PR'):
            require(len(instances(exterior[screen], mesh)) == 1, f"Expected one {mesh} on {screen}")


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    check(parser.parse_args().directory)
    print('Passed hall, grove, roadblock, church and cabin scene checks')
