#!/usr/bin/env python3
"""Verify the signs and the two warehouse corners in a shop_signs.txt capture."""
import argparse
import cmath
import json
import math
from pathlib import Path

PROJECT = Path(__file__).resolve().parents[2]
EXPECTED = [(498, 'S498_P14', 'Ale'), (498, 'S498_P13', 'Trade'), (499, 'S499_P13', 'Healer'),
            (504, 'S504_P17', 'Trade'), (506, 'S506_P16', 'Healer'), (539, 'S539_P05', 'Trade'),
            (538, 'S538_P22', 'Fish'), (585, 'S585_P17', 'Healer')]


def check_yard(prims, name, row, corners):
    """Compare the rendered bounds of the props with the real gable end."""
    origin = sum(complex(*corner) for corner in corners.values()) * 25
    prop, = [p for p in prims if p['o'] == name]
    for footprint in row['footprints']:
        if footprint['px'] != [300, 200]:
            raise ValueError('Recalculate the reference point for the warehouse')
        axis = cmath.exp(1j * math.radians(footprint['yaw']))
        box = [(complex(x, y) - origin) / axis for x in (prop['min'][0], prop['max'][0])
               for y in (prop['min'][1], prop['max'][1])]
        l, t, r, b = footprint['rect_cm']
        if (min(v.real for v in box) < r and max(v.real for v in box) > l
                and min(v.imag for v in box) < b and max(v.imag for v in box) > t):
            raise ValueError(f'{name} overlaps {footprint["house"]}')


def check(folder):
    screens = json.loads((PROJECT / 'ImportData/screens.json').read_text())['screens']
    corners = next(r['corners'] for r in screens if r['screen'] == 538)
    warehouse = json.loads((PROJECT / 'Content/Dink/Data/Art/town_houses.json').read_text())['screens']['538']
    lines = (folder / 'signs.jsonl').read_text(encoding='utf-8-sig').splitlines()[-len(EXPECTED):]
    for line, (n, origin, kind) in zip(lines, EXPECTED, strict=True):
        scene = json.loads(line)
        if scene['screen'] != n:
            raise ValueError(f'Expected {n}, reached {scene["screen"]}')
        for suffix in ('.png', '_close.png', '_back.png'):
            if not (folder / (origin + suffix)).is_file():
                raise ValueError('Missing sign view ' + origin + suffix)
        prims = scene['prims']
        sign, = [p for p in prims if p['mesh'].endswith('.SM_ShopSign_' + kind)]
        if [m['m'].split('.')[-1] for m in sign['mats']] != ['MI_ShopSign_Oak', 'MI_ShopSign_' + kind]:
            raise ValueError(f'Missing finish or emblem on {origin}')
        if sign['min'][2] < 205 or sign['inst'] != 1:
            raise ValueError(f'Insufficient clearance or duplicate sign at {origin}')
        if any('SM_Sign_Healer_PR' in p['mesh'] or (p['o'] == origin and 'SM_DinkCard' in p['mesh']
                                                   and p['max'][2] > 0) for p in prims):
            raise ValueError(f'Old sign still visible at {origin}')
        if n == 538:
            check_yard(prims, 'S538_P17', warehouse, corners)
        if n == 539:
            for i in range(6, 10):
                check_yard(prims, f'S539_P{i:02}', warehouse, corners)
    print('Checked eight hanging signs, their materials and clearance, four sacks and the breakable crate.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=PROJECT / 'Saved/ShopSigns')
    check(parser.parse_args().folder)
