"""Validate the screen and detail-level captures from shrubs.txt."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
EXPECTED = {
    183: {1: 4, 2: 2, 3: 1},
    372: {3: 4},
    427: {3: 2, 4: 4, 5: 4, 6: 1},
    446: {5: 1, 6: 2, 7: 4},
    599: {1: 4, 2: 2, 3: 1, 4: 3},
}
SHAPES = {1: 'Round_Large', 2: 'Round_Medium', 3: 'Wide', 4: 'Small'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


ANGLES = ('lod', 'east', 'south', 'ne', 'nw')


def silhouette(path, front):
    # At 45 m the plant is against sky. The front view also shows a
    # landscape below the root. Exclude it and airborne orange leaves.
    with Image.open(path) as image:
        require(image.size == (1280, 720), f'{path} needs the 1280 × 720 capture preset')
        rgb = np.array(image.convert('RGB').crop((80, 0, 1200, 510 if front else 720)), dtype=np.int16)
    r, g, b = rgb.transpose(2, 0, 1)
    mask = (b < 75) & (g < 170) & (g + 12 >= r)
    require(30000 < mask.sum() < 260000, f'{path} missing or obscured crown')
    return mask


def coverage_error(near, other):
    """Relative area change and normalized difference in local coverage."""
    def blocks(mask):
        # Average at distance scale so subpixel leaf edges carry less weight.
        return mask[:len(mask) // 8 * 8].reshape(-1, 8, mask.shape[1] // 8, 8).mean(axis=(1, 3))

    a, b = blocks(near), blocks(other)
    return abs(other.sum() / near.sum() - 1), np.abs(a - b).sum() / (a + b).sum()


def check_coverage(folder):
    for level in (1, 2):
        scores = []
        for frame, shape in SHAPES.items():
            for angle in ANGLES:
                prefix = f'f{frame}{angle}'
                near, other = [silhouette(folder / f'{prefix}{lod}.png', angle == 'lod')
                               for lod in (0, level)]
                area, shift = coverage_error(near, other)
                scores.append((area, shift))
                require(area < .12 and shift < .16,
                        f'{shape} {angle} LOD{level} area {area:.1%}, local change {shift:.1%}')
        area, shift = np.mean(scores, axis=0)
        print(f'LOD{level} across {len(scores)} views, mean area error {area:.1%}, local change {shift:.1%}')
        require(area < .05 and shift < .12, f'LOD{level} silhouette drift')


def check(folder):
    manifest = ROOT / 'SourceAssets/Art/PhotorealPass/Vegetation/manifest.json'
    assets = {a['name']: a for a in json.loads(manifest.read_text())['assets']}
    for screen, expected in EXPECTED.items():
        file = folder / f'{screen}.jsonl'
        scene = json.loads(file.read_text(encoding='utf-8-sig').splitlines()[-1])
        require(scene['screen'] == screen, f"Wrong screen in {file}")
        rows = [p for p in scene['prims'] if 'SM_Veg_Bush_' in p['mesh']]
        ids = {f'S{screen}_P{i:02}' for i in expected}
        require(len(rows) == len(ids) and {p['o'] for p in rows} == ids, f"Unexpected shrubs on {screen}")
        for p in rows:
            origin = p['o']
            name = 'SM_Veg_Bush_' + SHAPES[expected[int(origin.split('_P')[1])]] + '_01'
            asset = assets[name]
            require(p['mesh'].endswith('.' + name) and p['cn'] == 'FamilyArt', origin)
            require(p['t'] == asset['lod0_triangles'] and not p['nanite'], f'{origin} geometry')
            require([m['m'].split('.')[-1] for m in p['mats']] == asset['materials'], f'{origin} materials')
            height = p['max'][2] - p['min'][2]
            require(abs(height - asset['dimensions_m'][2] * 100) < .25, f'{origin} height {height}')
            gap = p['min'][2] - max(0, p['surface_cm'])
            require(abs(gap) < .25, f'{origin} base is {gap:.1f} cm off the ground')
    route = Path(__file__).with_name('shrubs.txt')
    for line in route.read_text().splitlines():
        if line.startswith('shot '):
            path = folder / Path(line).name
            require(path.is_file() and path.stat().st_size > 1024, f'Missing {path}')
    check_coverage(folder)
    print('15 shrubs on five screens. All original placements, materials, heights and ground contacts verified.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT / 'Saved/Hedgerow')
    check(parser.parse_args().folder)
