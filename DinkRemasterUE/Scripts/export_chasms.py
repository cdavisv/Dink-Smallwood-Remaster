#!/usr/bin/env python3
"""Bake the Darklands cliff profile on one 5 px lattice shared by every patch.

0 leaves the terrain unchanged. 1..255 run from broken lip to shadow.
Only change a vertex when every incident cell lies wholly on the solid
fill. The atlas never replaces the gameplay height, collision or tile data.
"""
import argparse
import json
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from export_landforms import distance, gauss, value_noise

ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'Content/Dink/Data/Environment/chasm.png'
STEP = 5


def build(bundle):
    def read(name):
        return json.loads((bundle / (name + '.json')).read_text())[name if name != 'collision' else 'screens']

    collision = read('collision')
    island = {s['screen']: s for s in read('screens') if s['sheet'] == 'darklands'}
    fill = np.ones((3200, 4800), bool)
    ink = np.ones_like(fill)
    offsets = {}
    for number, screen in island.items():
        x, y = (screen['col'] - 24) * 600, screen['row'] * 400
        assert 0 <= x <= 4200 and 0 <= y <= 2800 and screen['row'] * 32 + screen['col'] + 1 == number
        offsets[number] = x, y
        tile = fill[y:y+400, x:x+600]
        tile[:] = False
        for l, t, r, b in collision[f'SCR_{number:03}']['fill_solid']:
            tile[t:b, l:r] = True
        with Image.open(bundle / screen['ground_image']) as image:
            ink[y:y+400, x:x+600] = np.asarray(image.convert('RGB')).max(2) < 24

    # Leave ground under authored decals and overhanging bushes at the lip.
    for p in read('placements'):
        if p['screen'] in offsets:
            x, y = offsets[p['screen']]
            x += p['map_x']
            y += p['map_y']
            fill[max(0,y-13):y+14, max(0,x-13):x+14] = False

    def cells(a):
        return a.reshape(640, STEP, 960, STEP)

    def corners(a):
        p = np.pad(a, 1, mode='edge')
        return p[1:, 1:] + p[:-1, 1:] + p[1:, :-1] + p[:-1, :-1]

    safe = corners(cells(fill).all((1, 3)).astype(np.uint8)) == 4
    black = gauss(corners(cells(ink).mean((1, 3))) * .25, 1.3) > .48
    # Blend distance inside the painted silhouette with the setback from
    # playable soil. Long rock spurs break into short, chipped projections.
    d = distance(~safe, 12)
    pigment = distance(~black, 8) - distance(black, 8)
    relief = .70*d + .30*(pigment + 1.5)
    for size, strength, seed in [(24, 4.4, 991), (10, 3.3, 473), (4, 1.86, 383), (1, .75, 782)]:
        relief += strength * (value_noise(d.shape, size, seed) - .5)
    profile = np.clip(np.minimum(d * 1.18, relief) - .68, 0, 6.15) / 6.15
    atlas = np.rint(np.where(safe, profile * 255, 0)).astype('uint8')
    return atlas, offsets


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--bundle', type=Path, default=ROOT / 'ImportData')
    parser.add_argument('--out', type=Path, default=OUTPUT)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    atlas, offsets = build(args.bundle)
    patches = [n for n, (x, y) in offsets.items() if atlas[y//STEP:y//STEP+81, x//STEP:x//STEP+121].any()]
    if args.check:
        if not np.array_equal(atlas, np.asarray(Image.open(args.out))):
            raise SystemExit('Darklands cliff atlas is stale')
    else:
        args.out.parent.mkdir(parents=True, exist_ok=True)
        Image.fromarray(atlas).save(args.out)
    print(len(patches), 'Darklands cliffs:', *sorted(patches))


if __name__ == '__main__':
    main()
