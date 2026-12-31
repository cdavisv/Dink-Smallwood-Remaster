"""Check every placed 448 vessel and the player footprints in pottery.txt."""

import argparse
from collections import Counter
import csv
from itertools import combinations
import json
from math import dist
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
SUPPORTS = {s: {23, 24, 26, 27, 28} for s in (33, 195, 225, 226)}
SUPPORTS[225].add(22)
SUPPORTS.update({34: {38, 39, 45, 46, 47, 48}, 36: {28, 29, 32, 33, 34}})


def scene(folder, key):
    data = json.loads((folder / f'site{key}.jsonl').read_text(encoding='utf-8-sig').splitlines()[-1])
    if str(data['screen']) != str(key).split('v')[0]:
        raise ValueError(f'Wrong screen for site{key}')
    return data['prims']


def model(prims, p):
    if p['representation'] == 'instance':
        found = [m for m in prims if m['cn'] == 'FamilyArt_Decor_448_02_0' and m.get('inst') == 1]
    else:
        found = [m for m in prims if m['o'] == p['id'] and m['cn'] == 'FamilyArt']
    if len(found) != 1:
        raise ValueError(f'{p["id"]} has {len(found)} visible family meshes')
    return found[0]


def centre(item):
    return [(a + b) / 2 for a, b in zip(item['min'][:2], item['max'][:2])]


def tops(prims):
    for p in prims:
        if any(part in p['mesh'] for part in ('.SM_Table_Oak_', '.SM_Counter_Oak_')):
            yield from p.get('is', [p])


def check_support(prims, placement, mesh, radius):
    origin = placement['id']
    if placement['index'] in SUPPORTS.get(placement['screen'], set()):
        # A whole vessel, including the rim, must fit on one actual top.
        for top in tops(prims):
            if abs(top['max'][2] - mesh['min'][2]) > 0.3:
                continue
            if all(top['min'][i] + radius < pos < top['max'][i] - radius for i, pos in enumerate(centre(mesh))):
                return True
        raise ValueError('Missing table or counter beneath ' + origin)
    surface = mesh.get('surface_cm', 0.0)
    if abs(surface - mesh['min'][2]) > 1.0 or (placement['screen'] == 764 and surface < 5):
        raise ValueError(f'Check ground at {origin}, bottom {mesh["min"][2]} vs surface {surface}')
    if origin in ('S409_P35', 'S409_P36', 'S663_P09'):
        rails = [box for r in prims if '.SM_Fence_SplitRail_' in r['mesh'] for box in r.get('is', [])]

        def gap(box):
            return max(max(box['min'][i] - mesh['max'][i], mesh['min'][i] - box['max'][i]) for i in (0, 1))

        if not rails or min(map(gap, rails)) < 5:
            raise ValueError('Insufficient fence clearance for ' + origin)
    return False


def collision(folder, screens):
    def entries(name):
        for path in sorted(folder.glob(f'walk*/walk_{name}.csv')):
            with path.open(encoding='utf-8-sig') as stream:
                yield from csv.DictReader(stream)

    masks = Counter((int(r['screen']), r['step'], r['mask']) for r in entries('mask'))
    blockers = Counter(
        (int(r['screen']), r['mesh'], r['enabled'], r['polygon_px']) for r in entries('blockers')
    )
    if {s for s, _, _ in masks} != screens or masks.total() != len(screens) or not blockers:
        raise ValueError('Missing or repeated walk evidence')
    return masks, blockers


def check(folder, log, before=None):
    events = log.read_text(errors='replace')
    for error in (
        'Error: ',
        'Fatal error:',
        'Failed to compile Material',
        'missing usage flag',
        'no actor of',
        'not moved',
    ):
        if error in events:
            raise ValueError('Capture problem in ' + str(log) + ' near ' + error)
    data = json.loads((ROOT / 'ImportData/placements.json').read_text())['placements']
    rows = json.loads((ROOT / 'Content/Dink/Data/Art/families.json').read_text())['families']
    assets = json.loads((ROOT / 'SourceAssets/Art/Pottery/art_manifest.json').read_text())['assets']
    by_frame = {r['frame']: r for r in rows if r['family'].split()[0] == '448'}
    ps = [p for p in data if p['seq'] == 448]
    screens = {p['screen'] for p in ps}
    if len(ps) != 70 or len(screens) != 14:
        raise ValueError('Review route coverage for the current world')
    if any(p['o'] == 'S409_P36' and p['cn'] == 'FamilyArt' for p in scene(folder, 409)):
        raise ValueError('Vision 1 crock visible too early')
    raised = 0
    for screen in sorted(screens):
        key = '409v1' if screen == 409 else screen
        prims = scene(folder, key)
        previous = scene(before, key) if before else None
        placed = []
        for p in [p for p in ps if p['screen'] == screen]:
            origin = p['id']
            m = model(prims, p)
            row = by_frame[p['frame']]
            name = row['mesh'].split('.')[-1]
            spec = assets[name]
            material = spec['materials'][0]
            if (
                m['mesh'] != row['mesh']
                or m['t'] != spec['triangles_per_lod'][name + '_LOD0']
                or m.get('default')
                or len(m['mats']) != 1
                or m['mats'][0].get('badtex')
                or m['mats'][0]['m'] != f'/Game/Dink/Materials/Pottery/{material}.{material}'
            ):
                raise ValueError('Incorrect frame model or finish at ' + origin)
            radius = 50 * max(spec['dimensions_m'][:2])
            raised += check_support(prims, p, m, radius)
            if previous:
                original = model(previous, p)
                shift = row.get('offset_cm', {}).get(origin, (0, 0, 0))
                expected = [c + delta for c, delta in zip(centre(original), shift)]
                if '.SM_Jar_' not in original['mesh'] or dist(expected, centre(m)) > 0.2:
                    raise ValueError('Check position against original for ' + origin)
            placed.append((origin, m, radius))
        for (a, x, r), (b, y, s) in combinations(placed, 2):
            if dist(centre(x), centre(y)) < r + s + 1 and max(x['min'][2], y['min'][2]) < min(
                x['max'][2], y['max'][2]
            ):
                raise ValueError(f'Check spacing between {a} and {b}')
    route = Path(__file__).with_name('pottery.txt').read_text().splitlines()
    names = [Path(line).name for line in route if line.startswith('shot ')]
    if len(set(names)) != 35:
        raise ValueError('Check camera sequence')
    for name in names:
        with Image.open(folder / name) as im:
            low, high = im.convert('L').getextrema()
            if im.format != 'PNG' or min(im.size) < 540 or high - low < 32:
                raise ValueError('Incomplete frame ' + name)
    evidence = collision(folder, screens)
    if before and evidence != collision(before, screens):
        raise ValueError('Walk masks or player polygons changed')
    print(
        f'{len(ps)} vessels on {len(screens)} screens, {raised} on furniture, {len(names)} views and {evidence[1].total()} blocker polygons checked'
    )


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('log', type=Path)
    parser.add_argument('--before', type=Path)
    args = parser.parse_args()
    check(args.folder, args.log, args.before)
