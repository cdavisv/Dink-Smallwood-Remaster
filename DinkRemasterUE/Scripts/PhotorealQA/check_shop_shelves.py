"""Verify the 24 visible shelves, two invisible story markers and Joppa display."""

import argparse
import csv
import itertools
import json
from collections import Counter
from math import dist
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
MATERIAL = '/Game/Dink/Materials/ShopShelves/MI_Joinery_Oak.MI_Joinery_Oak'


def read(folder, n, suffix=''):
    data = json.loads((folder / f'site{n}{suffix}.jsonl').read_text(encoding='utf-8-sig').splitlines()[-1])
    if data['screen'] != n:
        raise ValueError(f'Wrong room for {n}')
    return [(p, item) for p in data['prims'] for item in p.get('is', [p])]


def centre(box):
    return [(a + b) / 2 for a, b in zip(box['min'][:2], box['max'][:2])]


def check_bombs(objects, shelf):
    bombs = sorted([i for p, i in objects if p['mesh'].endswith('.SM_Bomb_PR')], key=lambda b: b['min'][0])
    if len(bombs) != 3:
        raise ValueError('Expected three display bombs')
    x, y = centre(shelf)
    for box in bombs:
        if (
            abs(box['min'][2] - 102) > 0.1
            or box['max'][2] > 148
            or box['min'][0] < x - 178
            or box['max'][0] > x + 178
            or box['min'][1] < y - 27
            or box['max'][1] > y + 30
        ):
            raise ValueError('Bomb outside the 102 cm shelf')
    if any(a['max'][0] + 20 > b['min'][0] for a, b in itertools.pairwise(bombs)):
        raise ValueError('Crowded display')


def check_tools(n, objects, box):
    # Compare the rendered bounds to the usable area between the posts.
    # 228 has two hammers on the bottom and three axes on the upper boards.
    expected = {
        228: [
            ('Hammer_Smith', 14.3),
            ('Hammer_Smith', 14.3),
            ('Axe_Felling', 156),
            ('Axe_Felling', 209),
            ('Axe_Felling', 209),
        ],
        229: [('Axe_Felling', 77.2)],
    }
    if n not in expected:
        return []
    x, y = centre(box)
    hw, back, front = (178, 27.7, 31.7) if n == 228 else (162, 22.4, 26.4)
    tools = []
    heights = []
    for p, item in objects:
        name = p['mesh'].split('.')[-1]
        if name not in ('SM_Hammer_Smith_PR', 'SM_Axe_Felling_PR') or item['min'][2] < 1:
            continue
        left, near, z = item['min']
        right, far, _ = item['max']
        if left < x - hw or right > x + hw or near < y - back or far > y + front:
            raise ValueError(f'Unsupported tool on {n}')
        if any(abs(t['min'][2] - z) < 1 and t['min'][0] < right and left < t['max'][0] for t in tools):
            raise ValueError(f'Tools touch on {n}')
        heights.append((name[3:-3], round(z, 1)))
        tools.append(item)
    if Counter(heights) != Counter(expected[n]):
        raise ValueError(f'Wrong display tools on {n}: {heights}')
    return tools


def check_tool_transforms(screen, before, current, rows):
    # The scene report groups background meshes. Match them by the change
    # in their centres, then compare extents independently on all three axes.
    previous = read(before, screen)
    for row in rows:
        if not row['family'].startswith('447 '):
            continue
        for origin, offset in row.get('offset_cm', {}).items():
            if not origin.startswith(f'S{screen:03d}_'):
                continue
            scale = offset[3] if len(offset) == 4 else 1
            pairs = []
            for p, a in previous:
                if p['mesh'] != row['mesh']:
                    continue
                target = [c + d for c, d in zip(centre(a), offset[:2])]
                for m, b in current:
                    if (
                        m['mesh'] == p['mesh']
                        and dist(target, centre(b)) < 0.25
                        and abs(b['min'][2] - offset[2]) < 0.1
                    ):
                        pairs.append((a, b))
            if len(pairs) != 1:
                raise ValueError('Unexpected tool position for ' + origin)
            a, b = pairs[0]
            for axis in range(3):
                want = scale * (a['max'][axis] - a['min'][axis])
                if abs(b['max'][axis] - b['min'][axis] - want) > 0.25:
                    raise ValueError('Unexpected tool scale for ' + origin)


def collision(folder, screens):
    def rows(kind):
        for path in folder.glob(f'walk*/walk_{kind}.csv'):
            with path.open(encoding='utf-8-sig') as f:
                yield from csv.DictReader(f)

    masks = Counter((int(r['screen']), r['step'], r['mask']) for r in rows('mask'))
    polygons = Counter((int(r['screen']), r['mesh'], r['enabled'], r['polygon_px']) for r in rows('blockers'))
    if masks.total() != len(screens) or {s for s, _, _ in masks} != screens or not polygons:
        raise ValueError('Incomplete walk audits')
    return masks, polygons


def check(folder, log, before=None):
    events = log.read_text(errors='replace')
    for e in (
        'Error: ',
        'Fatal error:',
        'Failed to compile Material',
        'missing usage flag',
        'no actor of',
    ):
        if e in events:
            raise ValueError('Capture problem near ' + e)
    # WalkAudit tries to put Dink at the centre even on the dock, whose
    # centre is water. It still samples the named volume. Require a real
    # entry on dry ground immediately before that redundant centre probe.
    last_entry = ''
    command = ''
    for line in events.splitlines():
        if 'DINK CAPTURE: exec ' in line:
            command = line.split('DINK CAPTURE: exec ')[-1]
        if 'Entered SCR_' in line:
            last_entry = line.split('Entered SCR_')[-1].split()[0]
        if 'not moved' in line and not (
            last_entry == '533'
            and command.startswith('dink.WalkAudit 533 533 ')
            and 'SCR_533 300,200 ' in line
            and 'DINK WALKAUDIT: SCR_533 items ' in events
        ):
            raise ValueError('Failed to enter room during ' + command)
    placements = json.loads((ROOT / 'ImportData/placements.json').read_text())['placements']
    selected = [p for p in placements if p['class_id'] in ('shelf_bottles', 'shelf_empty')]
    assets = json.loads((ROOT / 'SourceAssets/Art/ShopShelves/art_manifest.json').read_text())['assets']
    rows = json.loads((ROOT / 'Content/Dink/Data/Art/families.json').read_text())['families']
    frames = {
        (int(r['family'].split()[0]), r['frame']): r for r in rows if '/ShopShelves/' in r.get('mesh', '')
    }
    screens = {r['screen'] for r in selected}
    counts = Counter()
    for n in sorted(screens):
        objects = read(folder, n)
        if before and n in (228, 229):
            check_tool_transforms(n, before, objects, rows)
        visible = [(p, i) for p, i in objects if '.SM_Shelf_' in p['mesh']]
        expected = [r for r in selected if r['screen'] == n and r['kind'] != 'hardness_only']
        if len(visible) != len(expected):
            raise ValueError(f'Unexpected shelf count on {n}')
        if n in (408, 533):
            if any('.SM_Shelf_' in p['mesh'] for p, _ in read(folder, n, 'off')):
                raise ValueError(f'Visible marker on {n}')
            continue
        for r in expected:
            key = r['seq'], r['frame']
            row = frames[key]
            origin = r['id']
            shift = row.get('offset_cm', {}).get(origin, (0, 0, 0))
            x, y = r['world']
            target = [100 * (x + r['card']['offset_x_m']) + shift[0], 100 * y + shift[1]]
            candidates = [(p, i) for p, i in visible if dist(centre(i), target) < 0.3]
            if len(candidates) != 1:
                raise ValueError(f'Wrong placement at {origin}')
            p, box = candidates[0]
            name = row['mesh'].split('.')[-1]
            if (
                p['mesh'] != row['mesh']
                or p['t'] != assets[name]['triangles_per_lod'][name + '_LOD0']
                or p.get('default')
                or len(p['mats']) != 1
                or p['mats'][0]['m'] != MATERIAL
                or p['mats'][0].get('badtex')
                or abs(box['min'][2]) > 0.1
                or box['max'][2] >= 264
                or (r['representation'] == 'actor' and p['o'] != origin)
            ):
                raise ValueError('Incorrect model, height or finish for ' + origin)
            tools = check_tools(n, objects, box)
            for other, item in objects:
                if item is box or item in tools or (n == 228 and other['mesh'].endswith('.SM_Bomb_PR')):
                    continue
                overlap = [
                    min(a, b) - max(c, d)
                    for a, b, c, d in zip(box['max'], item['max'], box['min'], item['min'])
                ]
                if min(overlap) > 1:
                    raise ValueError(f'{origin} overlaps {other["mesh"]}')
            if n == 228:
                check_bombs(objects, box)
            counts[key] += 1
    if counts != {(64, 1): 12, (459, 1): 1, (459, 2): 2, (459, 3): 2, (459, 4): 7} or len(screens) != 21:
        raise ValueError('Review coverage for the current world')
    route = Path(__file__).with_name('shop_shelves.txt').read_text().splitlines()
    names = [Path(l).name for l in route if l.startswith('shot ')]
    if len(set(names)) != 31 or any(p['id'] + '.png' not in names for p in selected):
        raise ValueError('Missing views')
    for name in names:
        with Image.open(folder / name) as im:
            low, high = im.convert('L').getextrema()
            if im.format != 'PNG' or min(im.size) < 540 or high - low < 32:
                raise ValueError('Bad frame ' + name)
    evidence = collision(folder, screens)
    if before and evidence != collision(before, screens):
        raise ValueError('Movement changed')
    print(
        f'Verified {counts.total()} shelves, 2 invisible markers, 3 bombs, 6 tools, {len(names)} views, {len(screens)} walk masks and {evidence[1].total()} player blockers'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('log', type=Path)
    parser.add_argument('--before', type=Path)
    args = parser.parse_args()
    check(args.folder, args.log, args.before)
