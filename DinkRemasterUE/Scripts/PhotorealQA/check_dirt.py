"""Check the three outdoor dirt areas in dirt.txt and the west gate on the way to feed the pigs."""
import argparse
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
VIEWS = {'gate': 407, 'pen': 407, 'clearing': 694, 'pigs': 694, 'guards': 713, 'approach': 713}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(directory, log):
    data = ROOT / 'Content/Dink/Data'
    ground = json.loads((data / 'Environment/ground_classes.json').read_text())['screens']
    require({int(k) for k, s in ground.items() if s['classes'].get('dirt')} == set(VIEWS.values()),
            'outdoor dirt survey is incomplete')
    pen = json.loads((data / 'Art/pigpen.json').read_text())
    paths = [v for v in pen['elements'] if v['mesh'].endswith('.SM_Path_Earth_8m_01')]
    require(len(paths) == 31 and not any(p['collision'] for p in paths), 'pen path or collision changed')
    scatter = {}
    for name, n in {**VIEWS, 'inside': 407, 'feed': 407}.items():
        scene = json.loads((directory / (name + '.jsonl')).read_text())
        require(scene['screen'] == n, name + ' wrong screen')
        prims = scene['prims']
        require(not any(p.get('default') for p in prims), name + ' default material')
        if name in ('inside', 'feed'):
            scatter[name] = [p['min'][2] for p in prims if p['mesh'].endswith('.SM_FeedScatter_Wheat_01')]
        soil = [p for p in prims if any(m['m'].endswith('.M_Env_Terrain_EarthPen') for m in p['mats'])]
        if n == 407:
            require(len(soil) == 31, name + ' missing soil')
            require(all(p['mesh'].endswith('.SM_Path_Earth_8m_01') for p in soil), name + ' soil on other meshes')
            require(all(abs(p['max'][2] - s['world_cm'][2]) < .07
                        for p, s in zip(sorted(soil, key=lambda p: p['max'][2]), sorted(paths, key=lambda s: s['world_cm'][2]))),
                    name + ' ground moved under feed')
        else:
            require(not soil, name + ' pen material escaped its screen')
        if n in (407, 694) and name in VIEWS:
            require(sum(p['mesh'].endswith('.SK_Pig_Photoreal') for p in prims) == (5 if n == 407 else 3),
                    name + ' wrong pig count')
    require(len(scatter['feed']) == len(scatter['inside']) + 1, 'no new grain after throw')
    require(min(scatter['feed']) > max(p['world_cm'][2] for p in paths), 'buried grain')
    frames = [k + suffix for k in VIEWS for suffix in ('', '_bed', '_low', '_back')]
    for name in frames + ['outside', 'inside', 'sack', 'feed', 'milder']:
        with Image.open(directory / (name + '.png')) as im:
            rgb = np.asarray(im.convert('RGB'))
        require(rgb.std() > 8 and (rgb.min(2) > 245).mean() < .05, name + ' check exposure')
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Failed to compile Material' not in text, 'check renderer log')
    require('dink.Arm item-pig: armed' in text and 'dink.Attack: used the armed item' in text, 'check feed pickup and use')
    require(re.search(r'DINK WALK: arrived; now on screen 407 ', text), 'gate blocked')
    require('DINK SCRIPT CHARACTER ART OK: s1-bul ' in text and 'story = 1' in text, 'Milder did not arrive')
    print('Checked all three outdoor dirt areas, 31 soil strips, 29 frames, gate passage and use of the feed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', nargs='?', type=Path, default=ROOT / 'Saved/Dirt')
    parser.add_argument('--log', type=Path, default=ROOT / 'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.directory, args.log)
