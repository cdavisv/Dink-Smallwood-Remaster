"""Check the scripted entrance on screen 86 and the four forced reductions."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

FRAMES = ('front', 'torso', 'face', 'side', 'back', 'boots', 'level0', 'level1', 'level2', 'level3')
SLOTS = {f'MI_Seth_PR_{name}' for name in ('Skin', 'Eyes', 'Hair', 'Outfit', 'Gear')}
BODY = '/Game/Dink/Photoreal/Characters/NPC/Seth/SK_Seth_Photoreal.SK_Seth_Photoreal'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_levels(frames):
    red = []
    for i in range(4):
        # The blue shirt and sleeves pierced large sections of the red
        # coat at LOD3. Compare coat area using the same camera at LOD0.
        r, g, b = frames[f'level{i}'].astype(float).transpose(2, 0, 1)
        patch = (r - b)[110:200, 213:275]
        red.append(int(np.count_nonzero(patch > 32)))
        require(((b - r > 5) & (b - g > 1))[90:178, 211:298].sum() > 1000, f'LOD{i} lost mail sleeves')
    require(red[0] > 3000 and min(red[1:]) > 0.925 * red[0], f'broken coat {red}')
    print('Red coat pixels', red)


def check(directory, log, report):
    audit = json.loads((directory / 'seth.jsonl').read_text())
    require(audit['screen'] == 86, 'wrong screen')
    (actor,) = [p for p in audit['prims'] if p['mesh'] == BODY]
    require(actor['a'] == 'DinkScriptSpriteActor' and actor['cn'].startswith('ClassCreature'), 'wrong actor')
    require(310 < actor['max'][2] - actor['min'][2] < 335, 'wrong scale')
    require(
        not actor.get('default') and not any(m.get('badtex') or m.get('default') for m in actor['mats']),
        'unbound costume',
    )
    require({m['m'].split('.')[-1] for m in actor['mats']} == SLOTS, 'wrong outfit')
    row = report['npcs']['Seth']
    require(not report['warnings'] and row['mesh'] == BODY and row['lods'] == 4, 'Seth import')
    require(row['skeleton'].endswith('/SK_Mannequin.SK_Mannequin'), 'Seth rig')
    require({k: v.split('.')[-1] for k, v in row['slots'].items()} == {k: k for k in SLOTS}, 'Seth materials')
    require('dink.Choose: ok' in log and 'dink.Run s7-mil.talk sprite' in log, 'missing dialogue')
    require('Error:' not in log and 'Ensure condition failed' not in log, 'capture error')
    for i in range(4):
        require(f'r.SkeletalMeshLODBias = "{i}"' in log, f'missing detail level {i}')
    frames = {}
    for key in FRAMES:
        with Image.open(directory / (key + '.png')) as im:
            require(im.width >= 1280 and im.width * 9 == im.height * 16, 'wrong resolution')
            frames[key] = np.asarray(im.convert('RGB').resize((490, 276)))
            require(frames[key].std() > 13, 'blank ' + key)
    check_levels(frames)
    print(f'Seth passed {len(frames)} views')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--log', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    check(args.directory, args.log.read_text(errors='replace'), json.loads(args.report.read_text()))
