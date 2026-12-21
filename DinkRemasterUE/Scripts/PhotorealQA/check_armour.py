"""Verify one calibrated armour or pigpen capture and the paired mesh import."""

import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ANGLES = ('front', 'back', 'e', 'w', 'front-seam', 'back-seam', 'shoulder', 'plate', 'belt', 'boot')
FRAMES = (*ANGLES, *(f'lod{i}' for i in range(4)), *(f'move{i}' for i in range(4)))


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def wardrobe(actor):
    return {
        f'MI_Milder_PR_{k}': f'MI_{actor if k in ("Hair", "Outfit") else "Milder"}_PR_{k}'
        for k in ('Skin', 'Hair', 'Eyes', 'Outfit', 'Gear')
    }


def check_import(report):
    data = json.loads(report.read_text())
    require(not data['warnings'], 'costume import warnings')
    for actor in ('Soldier', 'Milder'):
        row = data['npcs'][actor]
        mesh = f'SK_{actor}_Photoreal'
        require(row['mesh'].endswith(f'/{actor}/{mesh}.{mesh}'), actor + ' wrong mesh')
        require(
            row['skeleton'].endswith('/SK_Mannequin.SK_Mannequin') and row['lods'] == 4,
            actor + ' wrong rig or levels',
        )
        require(
            {k: v.split('.')[-1] for k, v in row['slots'].items()} == wardrobe(actor),
            actor + ' wrong costume',
        )


def check_front(actor, frame):
    # The old baldric pierced the blue cowl on its way to the buckle.
    # In the guard view a second warm stripe crossed the steel itself.
    r, _, b = frame.astype(float).transpose(2, 0, 1)
    if actor == 'soldier':
        cloth = (b - r)[61:113, 234:263]
        steel = (r - b)[120:157, 90:161]
        require(np.mean(steel > 35) < 0.05, 'exposed arm between plates')
    else:
        cloth = (b - r)[62:153, 108:131]
    require(np.median(cloth) > 2 and np.mean(cloth < -35) < 0.16, actor + ' strap breaks through collar')


def check_framing(frame):
    # The actor moves after the camera is set. A pan across an empty
    # meadow also has a large pixel difference, so require the cowl.
    r, g, b = frame[59:144, 176:308].astype(float).transpose(2, 0, 1)
    require(np.mean((b > r + 4) & (b > g + 5)) > 0.14, 'missing blue cowl in the camera')


def check_capture(directory, actor, log):
    report = json.loads((directory / f'{actor}.jsonl').read_text())
    require(report['screen'] == (410 if actor == 'soldier' else 407), 'wrong screen')
    if actor == 'soldier':
        (body,) = [
            p for p in report['prims'] if p['o'] == 'S410_P07' and 'SK_Soldier_Photoreal.' in p['mesh']
        ]
        require(
            not body.get('default') and all(not (m.get('default') or m.get('badtex')) for m in body['mats']),
            'missing soldier material or texture',
        )
        require(
            {m['m'].split('.')[-1] for m in body['mats']} == set(wardrobe('Soldier').values()),
            'incorrect placed soldier',
        )
    else:
        # At the feed throw Milder starts outside the player's audited
        # screen. Check the script actor on every camera re-anchor.
        anchored = [
            line
            for line in log.splitlines()
            if 'DINK CAL: anchor ' in line
            and 'DinkScriptSpriteActor' in line
            and '(SK_Milder_Photoreal)' in line
        ]
        require(len(anchored) == len(FRAMES), 'lost live Milder')
    for i in range(4):
        require(f'r.SkeletalMeshLODBias = "{i}"' in log, f'missing detail setting {i}')
    require('Error:' not in log and 'Ensure condition failed' not in log, 'runtime error')
    frames = {}
    for key in FRAMES:
        with Image.open(directory / f'{actor}-{key}.png') as im:
            require(im.width >= 1280 and im.width * 9 == im.height * 16, 'unexpected capture size')
            frames[key] = np.asarray(im.convert('RGB').resize((490, 276)))
            require(frames[key].std() > 15, 'blank ' + key)
            if key.startswith(('lod', 'move')):
                check_framing(frames[key])
    check_front(actor, frames['front-seam'])
    moves = [frames[f'move{i}'][32:197, 129:357].astype(float) for i in range(4)]
    drift = max(np.abs(frame - moves[0]).mean() for frame in moves[1:])
    require(drift > 0.5, 'frozen movement samples')
    print(f'{actor} passed {len(frames)} views, movement difference {drift:.2f}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('actor', choices=['soldier', 'milder'])
    parser.add_argument('--log', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    check_import(args.report)
    check_capture(args.directory, args.actor, args.log.read_text(errors='replace'))
