"""Check the installed player mesh and hero_pack.txt captures on screen 438."""

import argparse
import itertools
import json
from pathlib import Path

import numpy as np
from PIL import Image

STAGES = ('early', 'middle', 'late')
FRAMES = (
    *(f'{stage}-{angle}' for stage in STAGES for angle in ('chest', 'pack', 'shoulder', 'side')),
    'face',
    'belt',
    'boots',
    *(f'{view}{i}' for i in range(4) for view in ('level', 'rear')),
    *(f'walk{i}' for i in range(6)),
)
SLOTS = {f'MI_Dink_PR_{name}' for name in ('Skin', 'Eyes', 'Hair', 'Outfit', 'Gear')}
SHAPES = ('Physique_Scrawny', 'Physique_Brawny', 'Face_Blink', 'Speech_Open', 'Speech_Wide', 'Speech_Round')
FOLDER = '/Game/Dink/Photoreal/Characters/Dink/'


def require(ok, reason):
    if not ok:
        raise ValueError(reason)


def check_import(report):
    hero = report['hero']
    require(not report['warnings'] and hero['lods'] == 4, 'incomplete import')
    require(hero['mesh'] == FOLDER + 'SK_Dink_Photoreal.SK_Dink_Photoreal', 'wrong player mesh')
    require(hero['bones'] == 89 and hero['skeleton'].endswith('/SK_Mannequin.SK_Mannequin'), 'wrong skeleton')
    require(hero['slots'] == {slot: FOLDER + slot + '.' + slot for slot in SLOTS}, 'unbound materials')
    for name in SHAPES:
        moved = hero['shape_keys'].get(name, [])
        require(len(moved) == 4 and min(moved) > 0, 'missing shape ' + name)


def check_flap(frame):
    # The first two rear cameras look squarely at the flap. Its new
    # stitched lip casts a shadow above the buckles. The old face ran
    # nearly to the bottom of the bag, with no lip here.
    profile = frame[204:220, 206:230].mean(axis=(1, 2))
    require(np.diff(profile).min() < -12, 'missing lower flap edge')
    for start, stop in [(180, 205), (230, 259)]:
        patch = frame[160:177, start:stop].astype(float)
        require((patch[:, :, 0] - patch[:, :, 2]).max() > 80, 'missing brass stud')


def check_shadows(frame):
    # The original ambient occlusion map contains both tab shadows.
    # They must end at the tabs, leaving plain leather above the studs.
    strip = frame[149:171].astype(float)
    centre = np.median(strip[:, 277:283].mean(axis=2))
    for start in (257, 305):
        shoulder = np.median(strip[:, start : start + 6].mean(axis=2))
        require(shoulder > 0.8 * centre, 'exposed tab shadow')


def check(directory, log, report):
    check_import(report)
    # SceneAudit lists the surroundings. Confirm the player's own mesh
    # from the runtime log and the visible pack details independently.
    require(json.loads((directory / 'hero.jsonl').read_text())['screen'] == 438, 'wrong screen')
    require('DINK PLAYER ART: photoreal hero active' in log, 'fallback player')
    require('DINK WALK: arrived; now on screen 438' in log, 'travel incomplete')
    require('Error:' not in log and 'Ensure condition failed' not in log, 'capture error')
    for i in range(4):
        require(f'r.SkeletalMeshLODBias = "{i}"' in log, f'missing detail level {i}')
    for v in ('0', '0.45', '1', '-1'):
        require(f'dink.HeroConfidence = "{v}"' in log, 'missing confidence ' + v)
    frames = {}
    for key in FRAMES:
        with Image.open(directory / (key + '.png')) as im:
            require(im.width >= 1280 and im.width * 9 == im.height * 16, 'wrong resolution')
            frames[key] = np.asarray(im.convert('RGB').resize((490, 276)))
            require(frames[key].std() > 13, 'blank ' + key)
    check_shadows(frames['late-pack'])
    for stage in STAGES[:2]:
        check_flap(frames[stage + '-pack'])
    for i in range(4):
        rear = frames['rear' + str(i)]
        leather = rear[130:175, 213:231].astype(float)
        r, g, b = leather.transpose(2, 0, 1)
        require(((r > b + 5) & (g < 102)).mean() > 0.6, f'missing pack at LOD{i}')
    steps = [frames[f'walk{i}'][60:230, 175:310] for i in range(6)]
    changes = [np.abs(a.astype(float) - b).mean() for a, b in itertools.pairwise(steps)]
    require(min(changes) > 4, 'frozen travel frames')
    print(f'Dink passed {len(frames)} views, four detail levels and {len(SHAPES)} shape checks')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--log', type=Path, required=True)
    parser.add_argument('--report', type=Path, required=True)
    args = parser.parse_args()
    check(args.directory, args.log.read_text(errors='replace'), json.loads(args.report.read_text()))
