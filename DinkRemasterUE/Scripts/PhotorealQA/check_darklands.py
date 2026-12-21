"""Verify darklands.txt, including the real walks across the sheet and through the shaft."""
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


def check(directory, log):
    screens = dict(island=93, south=125, north=27, edge=254, down=85, below=85, above=254, coast=640)
    destinations = []
    for west in (27, 92, 124, 155):
        east = west + 1
        screens.update({f'east{west}': west, f'across{east}': east, f'west{east}': east, f'back{west}': west})
        destinations.extend((east, west))
    destinations.extend((85, 254))
    for name, number in screens.items():
        scene = json.loads((directory / (name + '.jsonl')).read_text())
        require(scene['screen'] == number, f"{name} expected {number}, saw {scene['screen']}")
        require(all(not p.get('default') for p in scene['prims']), name + ' default material')
        meshes = [p['mesh'].split('.')[-1] for p in scene['prims']]
        require(('SM_Basalt_Vault' in meshes) == (number == 85), name + ' wrong cave shell')
        if number == 254:
            require('SM_Cave_Hole_PR' in meshes, name + ' missing exit rim')

    # The trough used to be fully sunlit here. Check from the two opposite banks and above.
    for name in [*screens, 'shelf', 'pillar']:
        with Image.open(directory / (name + '.png')) as im:
            rgb = np.asarray(im.convert('RGB'))
        require(rgb.std() > 8., name + ' blank frame')
        dark = (rgb.max(2) < 24).mean()
        if name in ('shelf', 'pillar', 'south'):
            require(.06 < dark < .76, f'{name} unexpected shadow coverage {dark:.2%}')
        if name == 'coast':
            r, g, b = np.moveaxis(rgb.astype(float), -1, 0)
            require(((b-r > 27) & (g-r > 24) & (r < 95)).mean() > .07, 'ocean did not return')
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Fatal error:' not in text and 'Failed to compile Material' not in text,
            'Renderer reported an error')
    start = text.find('screenlock 1 on screen 156')
    release = text.find('screenlock 0 on screen 0', start)
    west = text.find('DINK WALK: screen changed; now on screen 155', release)
    require(0 < start < release < west, 'fight must lock and release before the westward crossing')
    for enemy in ('s7-drag', 's7-slay', 's7-bong'):
        require('dink.HurtSprite: ' + enemy + ' = sprite' in text[start:release], 'missing encounter sprite ' + enemy)
    actual = [int(v) for v in re.findall(r'DINK WALK: screen changed; now on screen (\d+)', text)]
    require(actual == destinations and 'DINK WALK: timed out' not in text, f'Unexpected crossings {actual}')
    require(re.search(r'DINK LANDFORMS AUDIT: .*?, 0 off the ground by more than 2 cm; \d+ decor instances, 0 off; '
                      r'.*visible colliding geometry lifted 0', text), 'Check the landforms audit')
    print(f'Passed {len(screens)} scene audits, {len(screens)+2} frames, eight rim crossings and both shaft warps.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, nargs='?', default=ROOT / 'Saved/Darklands')
    parser.add_argument('--log', type=Path, default=ROOT / 'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.directory, args.log)
