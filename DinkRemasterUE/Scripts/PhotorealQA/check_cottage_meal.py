"""Check the table setting, flame close-ups and scripted pickup in cottage_meal.txt."""
import argparse
import json
from pathlib import Path
import re

from PIL import Image


def require(condition, message):
    if not condition:
        raise ValueError(message)


def scene(path, screen=1):
    data = json.loads(path.read_text(encoding='utf-8-sig').splitlines()[-1])
    require(data['screen'] == screen, f'Expected screen {screen}')
    return data['prims']


def dish(prims):
    pie, = [p for p in prims if p['mesh'].endswith('.SM_Pie_Rustic_PR')]
    require(pie['mesh'] == '/Game/Dink/Kits/Bakery/SM_Pie_Rustic_PR.SM_Pie_Rustic_PR', 'Old pie mesh')
    require([m['m'].split('.')[-1] for m in pie['mats']] == ['MI_Kiln_Cobalt', 'MI_Bakery_Pastry'],
            'Wrong ceramic or pastry material')
    require(not pie['nanite'] and 0 < pie['t'] <= 5000, 'Unexpected dish geometry')
    return pie


def check_counter(prims):
    pie = dish(prims)
    require(pie['c'] == 'InstancedStaticMeshComponent' and pie['cn'].startswith('FamilyArt_Decor_421_11'),
            'Expected the castle family instances')
    # The screen audit reports the combined bounds of both counters' pies.
    for actual, expected in zip(pie['min'] + pie['max'],
                                [-73904.2,406695.5,100.8,-71844.2,406785.5,115.3]):
        require(abs(actual-expected) < .3, 'Castle dish moved or missing')


def check_meal(prims):
    table, = [p for p in prims if p['o'] == 'S001_P22' and p['mesh'].endswith('.SM_Table_Oak_01')]
    pie = dish(prims)
    require(pie['o'] == 'S001_P51', 'Pie lost its original pickup')
    candle, mantel = sorted((p for p in prims if p['mesh'].endswith('.SM_Candle_Iron_PR')),
                            key=lambda p: p['min'][2])
    for stick, base in ((candle, 89.82), (mantel, 166.5)):
        require(stick['mesh'] == '/Game/Dink/Kits/Chandler/SM_Candle_Iron_PR.SM_Candle_Iron_PR',
                'Old candlestick mesh')
        require([m['m'].split('.')[-1] for m in stick['mats']] ==
                ['MI_S440_WornIron', 'MI_Chandler_Tallow'], 'Missing iron or tallow')
        require(abs(stick['min'][2] - base) < .1 and abs(stick['max'][2] - base - 45.0254) < .1,
                'Candlestick moved')
    require(not any(p['mesh'].endswith('.Plane') and p['n'] == mantel['n'] for p in prims),
            'Unlit mantel candle gained a flame')
    for prop in (pie, candle):
        name = prop['mesh'].split('.')[-1]
        for i in (0, 1):
            require(table['min'][i] + 7 <= prop['min'][i] < prop['max'][i] <= table['max'][i] - 7,
                    f'{name} too close to the table edge')
        support, = [hit for hit in prop['g'] if hit[3] == 'MI_Joinery_Oak']
        require(abs(support[0] - prop['min'][2]) < .35, f'{name} off the table')
    require(any(pie['min'][i] > candle['max'][i] or pie['max'][i] < candle['min'][i] for i in (0, 1)),
            'Pie intersects candlestick')
    flames = [p for p in prims if p['mesh'].endswith('.Plane') and p['n'] == candle['n']]
    require(len(flames) == 1, 'Expected one flame on the table candle')
    flame, = flames
    require(0 < candle['max'][2] - flame['min'][2] < 1, 'Flame disconnected from wick')
    require(4 < flame['max'][2] - candle['max'][2] < 6, 'Flame too large or small')


def check_flame(image, name):
    # Two S001_P22 cameras isolate the flame above the wax, looking
    # first towards the fireplace and then across the room.
    w, h = image.size
    require(abs(w/h - 16/9) < .01, 'Use the 16:9 table cameras')
    box = (605, 253, 680, 344) if name == 'side' else (628, 208, 704, 308)
    region = image.crop([round(x*s) for x, s in zip(box, (w/1280, h/720)*2)]).convert('L')
    require(sum(region.histogram()[190:]) > .12 * region.width * region.height, 'No visible flame in ' + name)


def check(folder, log):
    check_meal(scene(folder / 'house.jsonl'))
    check_counter(scene(folder / 'castle.jsonl', 70))
    after = scene(folder / 'afterMeal.jsonl')
    require(not any(p['o'] == 'S001_P51' for p in after), 'Dish still visible after pickup')
    require(any(p['o'] == 'S001_P22' for p in after), 'Table vanished with the dish')
    trace = log.read_text(errors='replace')
    require('DINK CAL: no actor' not in trace, 'Missing camera anchor')
    require('DINK WALK: arrived' in trace, 'Player did not reach the table')
    require(re.findall(r'DINK ORIGIN: S001_P51 .*?hidden=(\d)', trace) == ['0', '1'], 'Wrong pie visibility')
    require(re.findall(r'\blife (\d+)/10\b', trace) == ['5', '8'], 'Expected 5 health before the walk and 8 after')
    for name in ('meal', 'north', 'edge', 'tray', 'wick', 'wick2', 'side', 'top', 'supper', 'eaten',
                 'lod0', 'lod1', 'lod2', 'hall', 'left', 'right',
                 'holder', 'holderLOD1', 'holderLOD2', 'wax', 'iron', 'pool', 'back', 'mantel', 'mantelSide'):
        with Image.open(folder / (name + '.png')) as frame:
            require(frame.format == 'PNG' and min(frame.size) >= 540, 'Incomplete frame ' + name)
            low, high = frame.convert('L').getextrema()
            require(high - low > 32, 'Blank frame ' + name)
            if name in ('wick', 'wick2', 'side'):
                check_flame(frame, name)
    print('Castle counters and table passed with a supported dish, lit wick and a single three-point heal')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('log', type=Path, help='Capture log for this run')
    args = parser.parse_args()
    check(args.folder, args.log)
