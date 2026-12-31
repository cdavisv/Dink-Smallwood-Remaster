"""Check the live pond swap, nearby trees and scripted nut tree after willow.txt."""
import argparse
import json
from pathlib import Path


def require(ok, message):
    if not ok:
        raise ValueError(message)


def scene(folder, key, screen):
    lines = (folder / (key + '.jsonl')).read_text(encoding='utf-8-sig').splitlines()
    data = json.loads(lines[-1])
    require(data['screen'] == screen, f"{key} landed on screen {data['screen']}")
    return data


def willows(data, allow_fade=False):
    result = [p for p in data['prims'] if 'SM_Veg_Willow_' in p.get('mesh', '')]
    for p in result:
        mats = {m['m'].split('.')[-1] for m in p['mats']}
        parents = {m['b'].split('.')[-1] for m in p['mats']}
        faded = parents == {'M_CameraFade_VegBark_v1', 'M_CameraFade_VegFoliage_v1'}
        require({'MI_Veg_WillowBark', 'MI_Veg_WillowLeaves'} <= mats or (allow_fade and faded),
                f"Unexpected materials {mats}")
    return result


def check(folder):
    first = None
    for key in ('pond', 'near', 'return'):
        data = scene(folder, key, 438)
        trees = willows(data, allow_fade=key == 'near')
        require(len(trees) == 1, f'{key} has {len(trees)} willows')
        tree = trees[0]
        require(tree['cn'] == 'EnvSwapVisual' and tree['mesh'].endswith('.SM_Veg_Willow_01'),
                'Missing authored willow')
        bounds = tree['min'], tree['max']
        require(first is None or first == bounds, 'Tree moved between visits')
        first = bounds
        require(all(lo < pos < hi for lo, pos, hi in zip(bounds[0], (117508.63, 47915.91), bounds[1])),
                'Crown misses the source tree')
        active = {p['o'] for p in data['prims'] if 'SK_Pillbug_' in p.get('mesh', '')}
        require(active == {'S438_P03', 'S438_P04', 'S438_P07'}, f'Unexpected pond actors {active}')
    scene(folder, 'field', 471)
    for screen, expected in [(342, {1, 3, 5}), (372, {1, 2}), (474, {1})]:
        data = scene(folder, str(screen), screen)
        origins = sorted(p['o'] for p in willows(data))
        require(origins == sorted(f'S{screen}_P{i:02}' for i in expected), f'{screen} trees {origins}')
    # 421/23 at y=412 has origin_y 11, so its top is at row 401.
    # A13 hides this one entire picture beyond screen 442 in normal play.
    families = Path(__file__).resolve().parents[2] / 'Content/Dink/Data/Art/families.json'
    binding, = [r for r in json.loads(families.read_text())['families']
                if r.get('mesh', '').endswith('.SM_Acorn_Hanging_PR')]
    all_nuts = set(binding['offset_cm'])
    require(len(all_nuts) == 34 and 'S442_P18' in all_nuts, 'Original nut placement list changed')
    for key in ('474', 'branches', 'unparked', 'restored'):
        data = scene(folder, key, 474)
        nuts = [item for p in data['prims'] if p['mesh'].endswith('.SM_Acorn_Hanging_PR')
                for item in p.get('is', [p])]
        expected = all_nuts if key == 'unparked' else all_nuts - {'S442_P18'}
        origins = {p['o'] for p in nuts}
        require(origins == expected and len(nuts) == len(expected),
                f'{key} has {len(nuts)} nuts, differing origins {origins ^ expected}')
        require(all(550 < p['min'][2] < p['max'][2] < 850 for p in nuts), 'Nut outside crown')
    print('Pond willow stable on return, three active pillbugs, six family trees, 33 visible nuts and one parked.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=Path(__file__).resolve().parents[2] / 'Saved/Willow')
    check(parser.parse_args().folder)
