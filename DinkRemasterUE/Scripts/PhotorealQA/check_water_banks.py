"""Check the six shoreline sheets added over water tiles and the separately authored Stonebrook pond."""
import argparse
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_offshore_strip(name, strip):
    # A seam can be either a sharp step or a broad shadow. Keep the
    # absolute brightness check on the whole strip, and also catch a
    # gradual trough even if the lighting keeps the water bright overall.
    jump = np.abs(np.diff(strip, axis=0)).max()
    green = strip[:, 1]
    mean = green.mean()
    dip = mean - green.min()
    require(jump < 12 and mean > 80 and dip < 12,
            f'{name} offshore seam, largest colour step {jump:.1f}, '
            f'mean green {mean:.1f}, darkest drop {dip:.1f}')
    return jump


def check(directory, log):
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Fatal error:' not in text and 'shore water cannot be drawn' not in text,
            'Check the renderer and shore mask warnings')
    env = ROOT / 'Content/Dink/Data/Environment'
    screens = json.loads((env / 'ground_classes.json').read_text())['screens']
    sheets = {int(k) for k, s in screens.items() if s.get('water_tiles')} - {438}
    registered = {int(v) for v in re.findall(r'relief on screen (\d+): .*?, 1 water sheets', text)}
    require(sheets == registered, f'Expected one sheet each on {sorted(sheets)}, found {sorted(registered)}')
    route = Path(__file__).with_name('water_banks.txt').read_text()
    views = re.findall(r'^dink.SceneAudit .*/(b\d+_\d+)\.jsonl$', route, re.M)
    seen = set()
    for name in views:
        number = int(name[1:].split('_')[0])
        seen.add(number)
        scene = json.loads((directory / (name + '.jsonl')).read_text())
        require(scene['screen'] == number, name + ' wrong screen')
        require(all(not p.get('default') for p in scene['prims']), name + ' default material')
        for suffix in ('', 'h'):
            with Image.open(directory / (name + suffix + '.png')) as im:
                rgb = np.asarray(im.convert('RGB'))
            require(rgb.std() > 12., name + ' blank frame')
    require(seen == sheets | {276, 438, 464, 665}, 'Missing shore or view from the adjoining bank')
    # Use the same strips of open water on both sides of each map edge.
    # The low backdrop used to leave a near-black shadow across the whole strip.
    for name in ('line', 'beach', 'east', 'gate', 'oblique'):
        for suffix in ('_play', ''):
            frame = directory / f'o_{name}{suffix}.png'
            with Image.open(frame) as im:
                rgb = np.asarray(im.convert('RGB').resize((1280, 720)))
            require(rgb.std() > 12., frame.name + ' blank frame')
        if name in ('gate', 'oblique'):
            continue
        strip = (rgb[300:460, 135:1140].mean(axis=1) if name == 'line'
                 else rgb[340:584, 466:713].mean(axis=0))
        jump = check_offshore_strip(name, strip)
        print(f'{name} largest offshore colour step {jump:.1f}')
    print(f'Passed {len(views)} scene audits and {len(views)*2+10} water views. Six shoreline sheets and Stonebrook pond.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, nargs='?', default=ROOT / 'Saved/WaterBanks')
    parser.add_argument('--log', type=Path, default=ROOT / 'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.directory, args.log)
