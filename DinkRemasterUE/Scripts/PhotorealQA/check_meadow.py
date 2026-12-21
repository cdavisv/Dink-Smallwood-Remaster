"""Check the fixed meadow cameras, grass density, materials, and the walk in meadow.txt."""

import argparse
import json
import re
from collections import Counter
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

VIEWS = [
    'horizon',
    'house',
    'side',
    'farm',
    'meadow',
    'feet',
    'walk',
    'revisit',
    'near',
    'middle',
    'far',
    'return',
]
CROPS = {'house': (130, 540, 477, 717), 'farm': (806, 354, 1211, 701)}
VEGETATION = Path(__file__).resolve().parents[2] / 'SourceAssets/Art/PhotorealPass/Vegetation'


def grass_counts(path, budgets):
    scene = json.loads(path.read_text())
    if scene['screen'] != 439:
        raise ValueError(f'{path} is outside the cottage yard')
    counts = Counter()
    for item in scene['prims']:
        name = item.get('mesh', '').split('.')[-1]
        if not name.startswith('SM_Veg_GrassPatch_'):
            continue
        mats = item['mats']
        if (
            len(mats) != 1
            or mats[0]['m'].split('.')[-1] != 'MI_Veg_MeadowGrass_Scatter'
            or (mats[0]['b'].split('.')[-1] != 'M_Veg_Foliage' or mats[0].get('badtex'))
        ):
            raise ValueError(f'Missing grass material on {name}')
        if budgets is not None and item['t'] != budgets.get(name):
            raise ValueError(f'Outdated {name} in {path}')
        counts[name] += item['inst']
    return counts


def turf(path):
    # Compare broad clump contrast after removing individual blades and AA differences.
    with Image.open(path) as image:
        roi = image.convert('L').resize((1280, 720), Image.Resampling.LANCZOS).crop(CROPS[path.stem])
    return np.std(roi), np.std(roi.filter(ImageFilter.GaussianBlur(6)))


def clear_turf(detail, bands):
    return detail >= 23 and bands <= 19


def check(folder, log, before=None):
    rows = json.loads((VEGETATION / 'manifest.json').read_text())['assets']
    budgets = {
        row['name']: row['lod0_triangles'] for row in rows if row['source_blend'] == 'Blend/VEG_meadow.blend'
    }
    counts = grass_counts(folder / 'yard.jsonl', budgets)
    if len(budgets) != 6 or set(counts) != set(budgets) or min(counts.values()) <= 0:
        raise ValueError('Missing grass variants')
    if counts != grass_counts(folder / 'revisit.jsonl', budgets):
        raise ValueError('Yard density changed on return')
    if before and counts != grass_counts(before / 'yard.jsonl', None):
        raise ValueError('Changed the number of grass instances')
    print(f'{sum(counts.values())} instances across {len(counts)} variants on arrival and return')
    sizes = set()
    for name in VIEWS:
        with Image.open(folder / f'{name}.png') as image:
            image.load()
            sizes.add(image.size)
    if len(sizes) != 1 or any(w * 9 != h * 16 or w < 1280 for w, h in sizes):
        raise ValueError(f'Expected consistent 16:9 frames, got {sizes}')
    for name in CROPS:
        detail, bands = turf(folder / f'{name}.png')
        print(f'{name} detail {detail:.1f}, broad contrast {bands:.1f}')
        if not clear_turf(detail, bands):
            raise ValueError(f'Flat turf or excessive dark strips in {name}')
        if before:
            print(f'Previous broad contrast {turf(before / (name + ".png"))[1]:.1f}')
    text = log.read_text(errors='replace')
    if re.findall(r'r\.ForceLOD = "(-?\d+)"', text)[-4:] != ['0', '1', '2', '-1']:
        raise ValueError('Missing near, middle, far or restored camera check')
    samples = re.findall(r'DINK PLAYER: screen=439 map=([\d.]+),([\d.]+)', text)
    if not any(abs(float(x) - 52) < 2 and abs(float(y) - 253) < 2 for x, y in samples):
        raise ValueError('Walk failed to reach the end of the yard')
    times = re.findall(r'DINK CAPTURE: fps (\w+) [\d.]+ .*?gpu ([\d.]+) ms', text)
    if [label for label, _ in times] != ['yard', 'side', 'farm', 'meadow']:
        raise ValueError('Missing grass timing samples')
    print('GPU ms', dict(times))


if __name__ == '__main__':
    cli = argparse.ArgumentParser(description=__doc__)
    cli.add_argument('folder', type=Path)
    cli.add_argument('--log', type=Path)
    cli.add_argument('--before', type=Path)
    args = cli.parse_args()
    check(args.folder, args.log or args.folder / 'run.log', args.before)
