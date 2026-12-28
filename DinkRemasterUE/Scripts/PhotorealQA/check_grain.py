"""Verify the pen's two spills and the scripted feed throw in grain.txt."""

import argparse
import json
import re
import sys
from pathlib import Path

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_dirt import check_feed, require


def warm_pixels(path):
    with Image.open(path) as frame:
        frame = frame.convert('RGB').resize((1280, 720), Image.Resampling.LANCZOS)
        r, g, b = np.asarray(frame, dtype=float)[95:645, 308:982].transpose(2, 0, 1)
    return int(((r - g > 24) & (g - b > 22) & (r > 148)).sum())


def check(directory, log):
    seen = []
    for view in ('gate', 'inside', 'feed'):
        scene = json.loads((directory / f'{view}.jsonl').read_text())
        require(scene['screen'] == 407, 'wrong pen')
        seen.append(check_feed(scene['prims'], view == 'feed'))
    require(seen[0] == seen[1] == seen[2], 'fixed feed moved')
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Failed to compile Material' not in text, 'check renderer log')
    for marker in (
        'dink.Arm item-pig: armed',
        'DINK WALK: arrived; now on screen 407 ',
        'dink.Attack: used the armed item',
        'DINK SCRIPT CHARACTER ART OK: s1-bul ',
    ):
        require(marker in text, marker)
    require(re.search(r'(?im)\bstory = 1$', text), 'wrong story stage')
    require(
        re.findall(r'r\.ForceLOD = "(-?\d+)"', text)[-3:] == ['1', '2', '-1'],
        'missing LOD comparison or restore',
    )
    for frame in [
        'gate',
        'kernels',
        'rake',
        'top',
        'mid',
        'far',
        'north',
        'sack',
        'outside',
        'inside',
        'feed',
        'milder',
    ]:
        with Image.open(directory / f'{frame}.png') as im:
            require(
                im.width >= 1280 and im.width * 9 == im.height * 16 and np.asarray(im.convert('L')).std() > 8,
                frame,
            )
    levels = [warm_pixels(directory / f'{name}.png') for name in ('top', 'mid', 'far')]
    require(
        levels[0] > 1.25 * levels[1] and levels[1] > 1.25 * levels[2] and levels[2] > 500,
        f'check grain coverage {levels}',
    )
    print(f'Two meadow spills, one throw, gate and Milder checked. Warm pixels by level {levels}.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--log', type=Path)
    args = parser.parse_args()
    check(args.directory, args.log or args.directory / 'run.log')
