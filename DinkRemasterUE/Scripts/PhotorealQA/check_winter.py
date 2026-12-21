"""Verify every snowy and frozen screen, including the ice outside the original play area."""
import argparse
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ROUTE = Path(__file__).with_name('winter.txt')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def ice_repeat(rgb):
    """Peak horizontal correlation of the fracture lines at the old 12 m repeat distance."""
    y = rgb[108:590, 210:1050] @ [.299, .587, .114]
    # Remove broad lighting and cloud reflections before comparing the cracks.
    y -= sum(np.roll(y, delta, axis=(0, 1)) for delta in ((-9, 0), (9, 0), (0, -9), (0, 9))) * .25
    y -= y.mean()
    require(y.std() > 4., 'No fine detail on the lake')
    peak = 0.
    for shift in range(215, 255):
        left, right = y[:, :-shift], y[:, shift:]
        scale = max(1e-6, left.std() * right.std())
        peak = max(peak, (left*right).mean()/scale)
    return peak


def check(folder, log):
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Fatal error:' not in text, 'Check the capture log')
    ground = json.loads((ROOT/'Content/Dink/Data/Environment/ground_classes.json').read_text())['screens']
    all_screens = {int(n) for n, row in ground.items() if {'ice', 'snow'} & row['classes'].keys()}
    stops = re.findall(r'^dink.Goto (\d+) (\d+) (\d+)', ROUTE.read_text(), re.M)
    require({int(n) for n, _, _ in stops} == all_screens, 'Winter route and class list disagree')
    shots = re.findall(r'DINK PLAYER: screen=(\d+) map=([.\d-]+),([.\d-]+)', text)
    require(len(shots) == len(stops), 'Missing camera stops')
    peaks = []
    snow = []
    for (n, x, y), (m, u, v) in zip(stops, shots):
        require(n == m and abs(float(u)-int(x)) < 1 and abs(float(v)-int(y)) < 1, 'Camera moved on '+n)
        scene = json.loads((folder/f'f{n}.jsonl').read_text())
        require(scene['screen'] == int(n) and scene['player'] and scene['lights'], 'No scene for '+n)
        require(all(not p.get('default') for p in scene['prims']), 'Default material on '+n)
        for suffix in ('', 'h'):
            with Image.open(folder/f'f{n}{suffix}.png') as im:
                rgb = np.asarray(im.convert('RGB').resize((1280, 720)), float)
            require(rgb.std() > 8. and (rgb.mean(2) > 247).mean() < .1, 'Blank or blown out frame on '+n)
            if suffix and int(n) in (13, 82, 109, 114):
                peaks.append(ice_repeat(rgb))
                if int(n) in (13, 109):
                    # The western border is on the right in these overhead cameras.
                    edge = rgb[180:536, 1160:1240]
                    require((edge[:, :, 2] - edge[:, :, 1]).mean() > 10, 'Open water at the ice boundary '+n)
            if not suffix and int(n) in (79, 80, 111, 112, 149, 153):
                patch = rgb[490:683, 165:429].mean(2)
                require(150 < patch.mean() < 235 and patch.std() > 2., 'Snow lost its relief on '+n)
                snow.append(np.mean([np.diff(patch, axis=k).std() for k in (0, 1)]))
    require(max(peaks) < .13, f'Repeated cracks on the lake {max(peaks):.3f}')
    require(1 < np.mean(snow) < 10, 'Check the snow grain and dark streaks')
    print(f'{len(stops)} scene audits and {len(stops)*2} frames passed. Peak ice correlation {max(peaks):.3f}, '
          f'mean snow gradient {np.mean(snow):.1f}.')


def check_banks(folder, log):
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Fatal error:' not in text and 'not moved' not in text,
            'Check the bank camera stops and capture log')
    route = ROUTE.with_name('winter_banks.txt').read_text()
    frames = re.findall(r'^shot .*/(\w+)\.png$', route, re.M)
    require(len(frames) == 27, 'Missing winter bank views')
    for name in frames:
        with Image.open(folder/(name+'.png')) as im:
            rgb = np.asarray(im.convert('RGB'))
            if name == 'entry':
                # Interior 202 is lit by wall lamps, far below the snow outside.
                lo, hi = np.percentile(rgb.mean(2), [10, 99])
                require(hi - lo > 70 and lo < 40, 'Missing castle interior lighting')
            else:
                require(rgb.std() > 10. and rgb.mean() > 50., name + ' blank or obstructed frame')
    # The low view of the west bank used to show an unlit vertical
    # terrain skirt between the snow and the rocks. The plateau camera
    # must see Dink and the bank through a gap between the pines.
    with Image.open(folder/'face14.png') as im:
        lower_bank = np.asarray(im.convert('L').resize((1280, 720)))[388:528, 399:682]
        require((lower_bank < 32).mean() < .10, 'Exposed northern terrain skirt')
    with Image.open(folder/'j183.png') as im:
        middle = np.asarray(im.convert('RGB').resize((1280, 720)), float)[145:558, 533:749]
        require((middle[:, :, 1] - middle[:, :, 0] > 12).mean() < .30, 'Pine blocking the plateau camera')
    views = {f'f{n}': n for n in (14, 15, 16, 17)}
    views.update({f'j{n}': n for n in (180, 181, 182, 183, 186)})
    # The 117 survey looks back from 149. Dink cannot stand on the water.
    views.update({'j117': 149, 'entry': 202, 'return': 80})
    for name, n in views.items():
        scene = json.loads((folder/(name+'.jsonl')).read_text())
        require(scene['screen'] == n and scene['prims'], name + ' wrong or empty scene')
        meshes = {piece.get('mesh', '').split('.')[-1] for piece in scene['prims']}
        if n in (15, 16):
            require({'SM_Castle_Wall_8m', 'SM_Castle_Tower_Round'} <= meshes, 'Incomplete north wall on '+name)
        if n == 14:
            require(any(m.startswith('SM_Outcrop_') for m in meshes), 'Missing west bank rocks')
        if n == 202:
            require(len(scene['lights']) >= 2, 'Castle interior has no local lights')
        require(all(not p.get('default') for p in scene['prims']), name + ' default material')
    require(re.findall(r'DINK WALK: screen changed; now on screen (\d+)', text) == ['202', '80'],
            'Check entry and return at the drawbridge')
    print('Passed the six neighbouring banks, the four northern screens, 27 views and both drawbridge walks.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', nargs='?', type=Path, default=ROOT/'Saved/Winter')
    parser.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    parser.add_argument("--banks", action="store_true", help="verify winter_banks.txt instead")
    args = parser.parse_args()
    (check_banks if args.banks else check)(args.directory, args.log)
