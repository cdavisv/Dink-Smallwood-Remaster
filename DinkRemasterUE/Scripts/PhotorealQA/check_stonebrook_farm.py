"""Check the farm tools, firewood and three tied bales beside the house on 440."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
HAND_TOOLS = ('Axe_Felling_01', 'Hatchet_01', 'Tongs_Iron_01')


def check_material(item, key, reference=False):
    shared = key in HAND_TOOLS
    material = 'MI_S440_' + ('HandTools' if shared else key)
    allowed = {material}
    if reference and shared:
        allowed.add('MI_S440_' + key)
    expected = {f'/Game/Dink/Materials/Stonebrook440/{m}.{m}' for m in allowed}
    if item['inst'] != 1 or len(item['mats']) != 1:
        raise ValueError('Check farm material or count on ' + key)
    slot = item['mats'][0]
    if slot['m'] not in expected or slot.get('badtex') or slot.get('default'):
        raise ValueError('Check farm material on ' + key)


def check_turf(image):
    """Two fixed patches on opposite sides of the hatchet, clear of tools and shadows."""
    gray = image.convert('L').resize((1280, 720), Image.Resampling.LANCZOS)
    # The former warp stretched the right patch into horizontal bands
    # (2.5 times more contrast vertically) and lost detail on the left.
    for patch in ((690, 275, 947, 347), (147, 395, 283, 502)):
        y, x = np.gradient(np.asarray(gray.crop(patch), dtype=float))
        hi, lo = sorted((np.abs(y).mean(), np.abs(x).mean()), reverse=True)
        if lo < 4 or hi > 1.55 * lo:
            raise ValueError(f'Check turf definition beside the hatchet at {patch} ({hi:.2f}, {lo:.2f})')


def check_tool(folder, name):
    # Fixed daylight cameras. Sample only the centre of each tool. The
    # tall grass that hid the tools left <2% warm handle pixels or <1%
    # neutral metal pixels on the tongs. Partial cover still left 3.3%.
    with Image.open(folder/name) as image:
        if name == 'hatchet.png':
            check_turf(image)
        w, h = image.size
        crop = image.crop((3*w//8, 3*h//8, 5*w//8, 5*h//8)).convert('RGB')
        r, g, b = np.asarray(crop, dtype=float).transpose(2, 0, 1)
    if name in ('tongs.png', 'hinge.png'):
        visible = (b >= .78*g) & (g >= .72*r) & (g > 5)
    else:
        visible = r > 1.20*g
    if visible.mean() < .06:
        raise ValueError(f'Check for grass covering {name} ({visible.mean():.1%} tool colour)')


def long_tools(data, reference=False):
    """The two family actors are separate from the three tools on the house."""
    checked = []
    for origin, name in (('S440_P21', 'Pitchfork'), ('S440_P22', 'Scythe')):
        actors = [p for p in data['prims'] if p['o'] == origin and p['cn'] == 'FamilyArt']
        if len(actors) != 1:
            raise ValueError('Missing or duplicate tool ' + origin)
        item = actors[0]
        if (not item['mesh'].endswith(f'.SM_{name}_PR') or len(item['mats']) != 1
                or not item['mats'][0]['m'].endswith(f'.MI_{name}_PR')
                or item.get('default') or item['mats'][0].get('badtex')
                or abs(item['min'][2] - item['surface_cm']) > 1.0):
            raise ValueError('Check model, material or ground contact on ' + origin)
        # Across 439 and back, preserve each actor's footprint and orientation.
        # Only the scythe moved north, away from the stones on the fence corner.
        lo, hi = (list(item[k]) for k in ('min', 'max'))
        if name == 'Scythe':
            if hi[1] > 49095 and not reference:
                raise ValueError('Check for a scythe intersecting the split rail on 440')
            if reference and hi[1] > 49095:
                lo[1], hi[1] = round(lo[1] - 86, 1), round(hi[1] - 86, 1)
        checked.append((origin, lo, hi, item['t']))
    return checked


def check(folder, log, before=None):
    events = log.read_text(errors='replace')
    for error in ('Error: ', 'Fatal error:', 'Failed to compile Material', 'missing usage flag', 'no actor of'):
        if error in events:
            raise ValueError('Check capture log for '+error)
    views = set()
    for command in Path(__file__).with_name('stonebrook_farm.txt').read_text().splitlines():
        if command.startswith('shot '):
            name = Path(command).name
            views.add(name)
            with Image.open(folder/name) as im:
                if im.format!='PNG' or min(im.size)<540:
                    raise ValueError('Incomplete view '+command)
                im.verify()

    if not {'chop.png', 'round.png', 'bit.png', 'logs.png', 'split.png', 'tools.png',
            'hatchet.png', 'tongs.png', 'felling.png', 'approach.png', 'hinge.png',
            'basin.png', 'straps.png', 'wheel.png', 'tray.png', 'fork.png', 'scythe.png', 'rail.png'}.issubset(views):
        raise ValueError('Incomplete tool or firewood route')

    for name in ('felling.png', 'hatchet.png', 'tongs.png', 'hinge.png'):
        check_tool(folder, name)
    if 'DINK PLAYER: screen=440' not in events or 'DINK WORLD: scan screen 439:' not in events:
        raise ValueError('Check the player camera and return trip')

    def models(path, reference=False):
        data = json.loads(path.read_text(encoding='utf-8-sig'))
        if data['screen']!=440:
            raise ValueError('Wrong map')
        parts = [p for p in data['prims'] if '/Kits/Stonebrook440/' in p['mesh']]
        if len(parts)!=9 or any(p.get('default') for p in parts):
            raise ValueError('Check farm meshes and materials')
        by_name = {p['mesh'].split('.SM_')[-1]: p for p in parts}
        for key in ('Axe_Felling_01', 'Tongs_Iron_01', 'Hatchet_01',
                    'Woodpile_Split_01', 'ChoppingBlock_Axe_01',
                    'WaterTrough_Oak_01', 'Wheelbarrow_Oak_01'):
            item = by_name[key]
            check_material(item, key, reference)
            if abs(item['min'][2] - item['surface_cm']) > 1.0:
                raise ValueError('Lost contact with the turf on ' + key)
        hay = by_name['HayBale_01']
        if not hay['mats'][0]['m'].endswith('.MI_S440_HayBale_01'):
            raise ValueError('Wrong straw material')
        if sorted(p['min'][2] for p in hay['is'])!=[0.,0.,36.]:
            raise ValueError('Bale stack has shifted')
        # A tool refit can change its triangle count. The live counts
        # must be stable after travel, and all original bounds must match.
        yard = sorted((p['mesh'], p['min'], p['max'], p['inst'], p['t']) for p in parts)
        return yard, long_tools(data, reference)

    site = models(folder/'lot.jsonl')
    if any(models(folder/file) != site for file in ('bands.jsonl', 'revisit.jsonl')):
        raise ValueError('The yard changed on the return trip')

    def layout(site):
        rows, actors = site
        props = [row[:-1] + (None if row[0].split('.SM_')[-1] in HAND_TOOLS else row[-1],) for row in rows]
        return props, actors

    if before and layout(models(before/'lot.jsonl', True)) != layout(site):
        raise ValueError('The yard layout changed')
    print(f'{len(views)} farm views, three bales, four timber materials and one shared tool material, '
          'nine kit models, two family tools and placement bounds checked')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/StonebrookFarm')
    ap.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    ap.add_argument('--before', type=Path)
    args = ap.parse_args()
    check(args.folder,args.log,args.before)
