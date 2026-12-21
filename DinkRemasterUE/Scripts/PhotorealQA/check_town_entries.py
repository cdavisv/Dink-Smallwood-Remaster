#!/usr/bin/env python3
"""Check the last town_entries.txt capture and its link to the original door rectangles."""
import argparse
import cmath
import json
import math
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
ROUTE = ['S219_P10', 'S418_P16', 'S419_P02', 'S498_P10', 'S498_P11', 'S499_P07',
         'S504_P15', 'S506_P20', 'S505_P01', 'S538_P21', 'S539_P12', 'S585_P13', 'S585_P14', 'S587_P12', 'S497_P15']


def check_fit():
    data = json.loads((ROOT / 'Content/Dink/Data/Art/town_houses.json').read_text())
    corners = {r['screen']: r['corners'] for r in json.loads((ROOT / 'ImportData/screens.json').read_text())['screens']}
    places = {r['id']: r for r in json.loads((ROOT / 'ImportData/placements.json').read_text())['placements']}

    def xy(screen, x, y):
        a = corners[screen]
        u, v = x / 600, y / 400
        return 100 * ((complex(*a['nw'])*(1-u) + complex(*a['ne'])*u)*(1-v)
                      + (complex(*a['sw'])*(1-u) + complex(*a['se'])*u)*v)

    targets = {}
    for n, row in data['screens'].items():
        for h in row['houses']:
            for m in h['modules']:
                if m['mesh'] != 'SM_Town_Door_Studded':
                    continue
                facing = cmath.exp(1j * math.radians(m['yaw']))
                hinge = xy(int(n), *m['px']) + complex(*m['offset_cm'][:2])
                half_width = 52 * m['scale'][0]
                for origin in m['origins']:
                    place = places[origin]
                    l, t, r, b = place['hardness']['rect']
                    # Project the full trigger on the face of the opening.
                    points = [(xy(place['screen'], x, y) - hinge) / facing - half_width
                              for x in (l, r) for y in (t, b)]
                    if not min(p.real for p in points) < -half_width < half_width < max(p.real for p in points):
                        raise ValueError(f'{origin} opening outside the trigger width')
                    if min(p.imag for p in points) > 0 or max(p.imag for p in points) < -30:
                        raise ValueError(f'{origin} trigger does not meet the door')
                    if origin in targets or data['screens'][str(place['screen'])]['stands_for'][origin] != h['id']:
                        raise ValueError(f'Wrong owner or duplicate door for {origin}')
                    targets[origin] = place['screen']
    if set(targets) != set(ROUTE) | {'S497_P13'}:
        raise ValueError('Unexpected set of town doors')
    return targets


def check_route(folder, story=None, log=None):
    targets = check_fit()
    warps = json.loads((ROOT / 'ImportData/warps.json').read_text())['warps']
    dest = {w['placement']: w['dst_screen'] for w in warps if w['dst_valid']}

    def samples(name, expected, root=folder):
        lines = (root / name).read_text(encoding='utf-8-sig').splitlines()
        views = [json.loads(line) for line in lines[-len(expected):]]
        screens = [view['screen'] for view in views]
        if screens != expected:
            raise ValueError(f'{name} recorded {screens}, expected {expected}')
        return views

    views = samples('doors.jsonl', [targets[i] for i in ROUTE])
    for origin, view in zip(ROUTE, views):
        for p in view['prims']:
            if 'SM_Town_' in p['mesh'] and p.get('default'):
                raise ValueError(f'Default town material at {origin}')
            if p['o'] in targets and 'SM_DinkCard' in p['mesh'] and p['max'][2] > 0:
                raise ValueError(f'Old door sprite still visible at {origin}')
        for suffix in ('.png', '_close.png'):
            if not (folder / (origin + suffix)).is_file():
                raise ValueError(f'Missing capture {origin + suffix}')
    # Windemere's mother speaks behind a closed door. There is no warp.
    samples('transit.jsonl', [dest[i] for i in ROUTE if i != 'S505_P01'])
    if not (folder / 'S497_P15_inside.png').is_file():
        raise ValueError('Missing the story entrance to room 68')
    if story:
        samples('story.jsonl', [497, 497, 505, 505], story)
        samples('transit.jsonl', [35, 225], story)
        events = (log or story / 'run.log').read_text(errors='replace')
        # The two intentionally closed doors stop movement. Require the
        # original script responses as well as the correct screen sequence.
        for text in ("It's locked.", 'Thank you for feeding us Dink,'):
            if not any('LogDinkNarrative:' in line and 'text ' in line and text in line for line in events.splitlines()):
                raise ValueError(f'Missing response at closed door: {text}')
        print('Checked the Terris lock and Windemere reply, then the two adjusted thresholds.')
    print('Checked 16 original placements, 15 entrances and 14 walks into interiors.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT / 'Saved/TownEntries')
    parser.add_argument('--story', type=Path, help='Also verify the town_story.txt pass')
    parser.add_argument('--log', type=Path, help='Capture log of the town_story.txt pass')
    args = parser.parse_args()
    check_route(args.folder, args.story, args.log)
