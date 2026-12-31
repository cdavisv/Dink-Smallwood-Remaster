"""Check a joppa.txt run. Use check_player_blockers.py on the same directory for reachability."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path
import re
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
from check_player_blockers import load_masks


def require(ok, message):
    if not ok:
        raise ValueError(message)


def validate_standard(panel):
    """Check the colours and orientation of the close-up, allowing for outdoor metering."""
    # The gold and the madder can both fall below their daylight thresholds
    # in shadow. Apply a bounded common gain, preserving their hue ratios.
    gain = np.clip(175 / max(1., np.percentile(panel[:, :, 0], 90)), .8, 1.6)
    red, green, blue = panel.transpose(2, 0, 1) * gain
    dragon = (red > green*1.05) & (green > blue*1.45) & (green > 90)
    madder = (red > green*1.5) & (green < 95) & (red > 65)
    require(.34 < dragon.mean() < .58 and .38 < madder.mean() < .66,
            'Missing gold dragon or madder field in standard.png')
    # A swapped pair of dyes can have the same coverage. Check the body
    # and the red gap above the wing at their fixed positions in the crop.
    h, w = dragon.shape
    body = dragon[h//2:3*h//4, w//3:2*w//3]
    gap = madder[:h//4, w//3:w//2]
    require(body.mean() > .55 and gap.mean() > .7, 'Wrong dragon pattern in standard.png')


def read_walls(directory):
    walls = []
    for batch in ('north_wall', 'centre', 'south'):
        with (directory / batch / 'walk_audit.csv').open() as f:
            walls.extend(r for r in csv.DictReader(f) if '/WallKits/SM_Wall_Dungeon_' in r['mesh'])
    return walls


def wall_key(row):
    return tuple(row[k] for k in ('screen', 'mesh', 'centre_x', 'centre_y', 'ground_z',
                                  'size_x_cm', 'size_y_cm', 'height_cm', 'cell_cm'))


def validate_walls(directory, reference):
    screens = {s+i for s in (385, 417, 449) for i in range(4)}
    masks = load_masks(directory)
    require(set(masks) == screens, 'Missing wall screens')
    walls = read_walls(directory)
    for mesh, count in (('_Arch', 2), ('_Curve', 6)):
        require(sum(r['mesh'].endswith(mesh) for r in walls) == count, 'Missing ' + mesh)

    # Cooked meshes release their CPU triangles. WalkAudit marks the
    # resulting boxes explicitly. An arch box fills its own opening. Pair
    # only these concave pieces with the same run in the editor, retaining
    # the stricter box check on straight walls and piers.
    concave = ('_Arch', '_Curve')
    paired = {}
    if reference:
        exact = read_walls(reference)
        require(Counter(map(wall_key, walls)) == Counter(map(wall_key, exact)), 'Wall transforms differ')
        baseline = load_masks(reference)
        require(set(baseline) == screens, 'Incomplete editor masks')
        for screen in screens:
            require(np.array_equal(masks[screen], baseline[screen]), f'Walk mask changed on {screen}')
        for row in exact:
            if not row['mesh'].endswith(concave):
                continue
            key = wall_key(row)
            require(row['bounds_only'] == '0' and key not in paired, 'Need unique triangle measurements')
            paired[key] = row

    used = 0
    for row in walls:
        if row['bounds_only'] == '1' and row['mesh'].endswith(concave):
            require(wall_key(row) in paired, 'Cooked arch and bend boxes require --editor-reference')
            row = paired[wall_key(row)]
            used += 1
        require(float(row['depth_cm']) < 20, f"Walk into {row['mesh']} on {row['screen']} at "
                f"{row['deepest_px_x']}, {row['deepest_px_y']}")
    if used:
        print(f'Matched {used} concave pieces to editor triangles and all 12 walk masks.')
    return len(walls)


def check(directory, log, reference=None):
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Fatal error:' not in text and 'DINK WALK: timed' not in text,
            'Check the capture log')
    walks = re.findall(r'DINK WALK: (arrived|screen changed); now on screen (\d+)', text)
    require(walks == [('screen changed', '226'), ('screen changed', '418'),
                      ('arrived', '451'), ('arrived', '451'), ('screen changed', '449'),
                      ('screen changed', '417')], f'House, gate or alley interrupted {walks}')
    require('HARDNESS_ENTRY_COMPLETE screen=417 required=1 projected=1 loading=0' in text,
            'The scripted wall on 417 was not ready')
    route = Path(__file__).with_name('joppa.txt').read_text()
    views = []
    for line in route.splitlines():
        if line.startswith('dink.Goto '):
            screen = int(line.split()[1])
        if line.startswith('dink.SceneAudit '):
            views.append((screen, Path(line.split()[-1]).stem))
    frames = re.findall(r'^shot .*/(\w+)\.png$', route, re.M)
    require(len(views) == 22 and len(frames) == 33, 'Incomplete gate route')
    for screen, name in views:
        scene = json.loads((directory / (name + '.jsonl')).read_text())
        require(scene['screen'] == screen, name + ' wrong screen')
        require(scene['prims'] and all(not p.get('default') for p in scene['prims']), name + ' material')
        require(all(not (m.get('default') or m.get('badtex')) for p in scene['prims'] for m in p['mats']),
                name + ' fallback slot or missing texture')
        if name in ('gate', 'inside'):
            gutters = [p for p in scene['prims'] if '/SM_Drainage_' in p['mesh']]
            require(sum(p['inst'] for p in gutters) == 16, name + ' incomplete drainage')
            for p in gutters:
                slots = {'MI_Outcrop_Granite'}
                if p['mesh'].endswith('_Grate'):
                    slots.add('MI_ShopSign_Oak')
                require({m['m'].split('.')[-1] for m in p['mats']} == slots, name + ' wrong gutter surface')
            standards = [p for p in scene['prims'] if '/SM_Standard_Dragon_' in p['mesh']]
            require(sorted((p['mesh'].split('.')[-1], p['inst']) for p in standards) ==
                    [('SM_Standard_Dragon_L', 2), ('SM_Standard_Dragon_R', 2)], name + ' missing dragon pair')
            for p in standards:
                require({m['m'].split('.')[-1] for m in p['mats']} == {'MI_Linen_Madder', 'MI_ShopSign_Oak'},
                        name + ' lost the dye or the fittings')
    for name in frames:
        with Image.open(directory / (name + '.png')) as im:
            require(np.asarray(im.convert('RGB')).std() > 12, name + ' blank frame')
    # The fixed close view samples only the field inside the inner hem.
    # A blank red panel or a slot swap still gives a non-blank screenshot.
    with Image.open(directory / 'standard.png') as im:
        panel = np.asarray(im.convert('RGB').resize((1280,720)), float)[122:476,495:789]
    validate_standard(panel)
    # The crown in the town-side view. Sample inside the ring so the sky
    # through the open gate and along the silhouette never counts as a gap.
    with Image.open(directory / 'gate.png') as im:
        blue = np.asarray(im.convert('RGB').resize((1280, 720)))[:, :, 2]
    y, x = np.indices(blue.shape)
    radius = np.hypot((x-641)/127., (y-202)/74.)
    crown = (radius >= .6) & (radius <= .8) & (y > 136) & (y < 162)
    require(np.count_nonzero(blue[crown] > 125) < 8, 'Daylight through the arch stones')
    count = validate_walls(directory, reference)
    print(f'Passed both gate walks, both alley crossings, the house round trip, 22 scene audits, 33 views and {count} wall pieces.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, nargs='?', default=ROOT / 'Saved/Joppa')
    parser.add_argument('--log', type=Path, default=ROOT / 'Saved/PhotorealPass/lighting/tools/capture.log')
    parser.add_argument('--editor-reference', type=Path, help='Matching editor capture for cooked wall geometry')
    args = parser.parse_args()
    check(args.directory, args.log, args.editor_reference)
