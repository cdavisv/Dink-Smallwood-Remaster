"""Audit the three common hearths after running brick_hearth.txt."""
import argparse
import json
from pathlib import Path

from PIL import Image

# World bounds recorded before replacing the stone prop. Map positions differ
# between the two cold interiors despite their identical footprint scale.
BOUNDS = {
    'S038_P16': (-115805., 405945.6, 0., -115319.9, 406136.8, 503.3),
    'S129_P24': (-129700., 413915.6, 0., -129214.9, 414106.9, 503.3),
    'S163_P23': (-70217.7, 414068.6, 0., -69562.9, 414326.7, 679.5),
}


def require(test, message):
    if not test:
        raise ValueError(message)


def check(folder):
    for name, bounds in BOUNDS.items():
        scene = json.loads((folder/(name+'.jsonl')).read_text().splitlines()[-1])
        require(scene['screen'] == int(name[1:4]), name+' wrong room')
        hearth, = [p for p in scene['prims'] if p['o'] == name and
                   p['mesh'].endswith('.SM_Hearth_Common_01')]
        actual = hearth['min'] + hearth['max']
        require(all(abs(a-b) < .3 for a, b in zip(actual, bounds, strict=True)), name+' shifted')
        require(not hearth['nanite'] and 0 < hearth['t'] <= 20000, name+' mesh budget')
        require({m['m'].split('.')[-1] for m in hearth['mats']} ==
                {'MI_Hearth_Russet', 'MI_Hearth_Lime', 'MI_Hearth_Coal', 'MI_S440_WornIron'},
                name+' surface fallback')
        lit = name == 'S163_P23'
        lights = [l for l in scene['lights'] if l['r'] == 1200 and l['col'] == [1., .48, .18]]
        flames = [p for p in scene['prims'] if any(m['m'].endswith('.MI_FX_Hearth') for m in p['mats'])]
        require(len(lights) == len(flames) == int(lit), name+' incorrect hearth light or flame count')
        if lit:
            flame, = flames
            require(flame['o'] == 'S163_P24', 'Wrong burning sprite')
            require(16 < flame['min'][2] < 48 and 165 < flame['max'][2] < 212,
                    'Flame outside the firebox')
            require(abs(sum(flame[k][0]-hearth[k][0] for k in ('min', 'max'))) < 6,
                    'Flame off centre')
        views = 'player front side stack close reverse high'.split()
        if name != 'S129_P24':
            views.extend(['lod0', 'lod1', 'lod2'])
        for view in views:
            with Image.open(folder/(name+view+'.png')) as image:
                require(image.width*9 == image.height*16, 'Use 16:9 cameras')
                low, high = image.convert('L').getextrema()
                require(high-low > 40, name+view+' empty capture')
        print(name, len(views), 'views verified,', len(lights), 'fire lights')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    check(parser.parse_args().folder)
