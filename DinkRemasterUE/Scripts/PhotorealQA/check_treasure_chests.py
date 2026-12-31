"""Check the chest survey and the three scripted opening sequences."""
import argparse
import json
from pathlib import Path
import re

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ACTIONS = {
    'S536_P31': (175, 'SM_Potion_Flask_Mega_PR', ('front', 'lock', 'back', 'side')),
    'S395_P03': (175, 'SM_Potion_Flask_Mega_PR', ('handle', 'shade')),
    'S284_P04': (177, 'SM_Heart_Gold_PR', ('room', 'quarter')),
}
ANGLES = [13, 44, 74, 96, 110]


def require(ok, detail):
    if not ok:
        raise ValueError(detail)


def picture(path):
    with Image.open(path) as image:
        image.load()
        require(image.width >= 640 and image.convert('L').getextrema()[1] > 20, f'Check {path}')


def check_chest(part, opened):
    site = part['o']
    name = 'SM_Chest_Small_Lid110_PR' if opened else 'SM_Chest_Small_PR'
    instance = 'MI_Chest_Small_Open' if opened else 'MI_Chest_Small'
    require(part['mesh'].endswith('.'+name), f'Wrong lid at {site}')
    slot, = part['mats']
    require(slot['m'].endswith('.'+instance) and slot['b'].endswith('.M_Struct_Baked_ChestIron'),
            f'Wrong iron or cavity map at {site}')
    height = part['max'][2]-part['min'][2]
    require(abs(height-(108.9 if opened else 66.3)) < 0.5, f'Check height at {site}: {height}')
    require(part['g'] and abs(part['g'][0][0]) < .5, f'Check contact at {site}')


def read_view(folder, key, site, opened=False):
    picture(folder/(key+'.png'))
    data = json.loads((folder/(key+'.jsonl')).read_text(encoding='utf-8-sig'))
    require(data['screen'] == int(site[1:4]), f'Wrong screen for {key}')
    chest, = [item for item in data['prims'] if item['o'] == site and 'SM_Chest_Small' in item['mesh']]
    check_chest(chest, opened)
    return data['prims'], chest


def check_animation(events, site, sequence):
    frames = re.findall(r'Family art: '+site+r' follows its animation to (\d+)/([2-6]) \([^)]*\.SM_Chest_Small_Lid(\d+)_PR\)', events)
    expected = [(str(sequence), str(frame), f'{angle:03d}') for frame, angle in enumerate(ANGLES, 2)]
    require(frames == expected, f'Check opening at {site}: {frames}')


def check(folder, log):
    placements = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
    sites = {p['id'] for p in placements if p['seq'] in (175, 176, 177)}
    require(len(sites) == 18, 'Review the chest route against the current placements')
    events = log.read_text(errors='replace')
    for site, (sequence, reward, views) in ACTIONS.items():
        check_animation(events, site, sequence)
        for key in views:
            before, shut = read_view(folder, key+'_closed', site)
            after, opened = read_view(folder, key+'_open', site, True)
            for parts, count in [(before, 0), (after, 1)]:
                drops = [p for p in parts if not p['o'] and p['mesh'].endswith('.'+reward)]
                require(len(drops) == count, f'Wrong reward at {key}')
            require(abs(shut['min'][2]-opened['min'][2]) < .2, f'Chest lifted at {key}')
            require(abs(shut['max'][1]-opened['max'][1]) < 1, f'Chest slid at {key}')
    for site in sorted(sites):
        picture(folder/(site+'_play.png'))
        # Goto with screen scripts off revisits the live actors. The three
        # struck chests still show frame 6. This is not a save/load test.
        read_view(folder, site, site, site in ACTIONS)
    print(f'{len(sites)} placements, {len(ACTIONS)} openings, two megapotions and one gold heart verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    check(args.folder, args.log)
