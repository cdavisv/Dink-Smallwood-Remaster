"""In-game checks for the three two-storey fieldstone cottages, including the shared Kernsin door."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from PIL import Image, ImageChops, ImageStat

ROOT = Path(__file__).resolve().parents[2]
HOUSE = '/Game/Dink/Kits/Stonebrook440/SM_House_Stonebrook_TwoStorey_01'


def require(condition, explanation):
    if not condition:
        raise ValueError(explanation)


def walk_shapes(folder):
    with (folder / 'walk_blockers.csv').open(newline='') as stream:
        return Counter((r['screen'], r['mesh'], r['enabled'], r['polygon_px']) for r in csv.DictReader(stream))


def check(folder, log, before=None):
    events = log.read_text(errors='replace')
    for error in ('Error: ', 'Fatal error:', 'Failed to compile Material', 'Warning: dink.Goto:',
                  'missing usage flag', "Can't find file for asset", 'DINK WALK: timed out'):
        require(error not in events, 'Check capture log for ' + error)
    route = Path(__file__).with_name('two_storey.txt').read_text().splitlines()
    shots = [Path(line).name for line in route if line.startswith('shot ')]
    for name in shots:
        with Image.open(folder / name) as frame:
            require(frame.format == 'PNG' and min(frame.size) >= 540, 'Check ' + name)
            frame.verify()

    def scene(name, screen):
        data = json.loads((folder / (name+'.jsonl')).read_text(encoding='utf-8-sig'))
        require(data['screen'] == screen, 'Wrong screen for ' + name)
        return data['prims']

    for name, screen in [('farm',440), ('reverse',500), ('north',586), ('south',618)]:
        parts = scene(name, screen)
        # SceneAudit attributes primitives to the screen under their pivot.
        homes = [p for p in parts if p['mesh'].split('.')[0] == HOUSE]
        require(sum(p['inst'] for p in homes) == (0 if screen == 586 else 1), 'Check house count on ' + name)
        for p in homes:
            materials = {m['m'].split('.')[-1] for m in p['mats']}
            expected = {'MI_S440_'+k for k in ('Rubble','WeatheredOak','LeadedGlass','Thatch')}
            require(expected <= materials, 'Missing fieldstone house finish on ' + name)
            require(abs(p['min'][2]) < 1 and abs(p['max'][2]-1161) < 1, 'Check house scale on ' + name)

    require('Warp S618_P11 (door) SCR_618 -> SCR_130 (299, 328): moved' in events,
            'The original entrance did not open')
    scene('inside', 130)
    with (folder / 'walk618/walk_walls.csv').open(newline='') as stream:
        door, = [r for r in csv.DictReader(stream) if r['screen'] == '618' and r['placement'] == '11']
        require(int(door['pixels']) == 1050 and int(door['bare_pixels']) <= 75,
                'Check the step against the Kernsin door trigger')
    for screen in ('586', '618'):
        group = 'walk'+screen
        walk = folder / group
        require((walk / 'walk_mask.csv').stat().st_size > 100 and walk_shapes(walk),
                'Incomplete movement audit for ' + screen)
        if before:
            require((walk / 'walk_mask.csv').read_bytes() == (before / group / 'walk_mask.csv').read_bytes(),
                    'Player movement changed on ' + screen)
            require(walk_shapes(walk) == walk_shapes(before / group), 'Blockers changed on ' + screen)

    # Compare fibre contrast across and along the straw. The old long grooves
    # give a large horizontal jump. An unloaded surface fails the lower limit.
    for name in ('lower', 'upper', 'edge'):
        with Image.open(folder / (name+'.png')) as frame:
            patch = frame.convert('RGB').resize((640,360)).crop((122,125,481,273))
        r, g, b = ImageStat.Stat(patch).mean
        require(95 < r < 210 and r > g > b and r > 1.65*b, 'Check straw colour in ' + name)
        grey = patch.convert('L')
        def contrast(dx, dy):
            delta = ImageChops.difference(grey, ImageChops.offset(grey, dx, dy))
            return ImageStat.Stat(delta.crop((4,4,grey.width,grey.height))).mean[0]
        require(6 < contrast(3,0) < 32 and contrast(0,3) > 5, 'Check straw grain in ' + name)
    print(f'{len(shots)} views, three houses, four screens, one Kernsin entrance into screen 130')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT / 'Saved/Thatch')
    parser.add_argument('--log', type=Path, default=ROOT / 'Saved/PhotorealPass/lighting/tools/capture.log')
    parser.add_argument('--before', type=Path, help='Baseline route with both walk directories')
    args = parser.parse_args()
    check(args.folder, args.log, args.before)
