"""Check the farm tools, firewood and three tied bales beside the house on 440."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

ROOT = Path(__file__).resolve().parents[2]
HAND_TOOLS = ('Axe_Felling_01', 'Hatchet_01', 'Tongs_Iron_01')
BLOCK = 'ChoppingBlock_Axe_01'
BLOCK_SURFACES = {
    '/Game/Dink/Materials/Stonebrook440/MI_S440_HandTools.MI_S440_HandTools',
    '/Game/Dink/Photoreal/Vegetation/MI_Veg_Deadwood.MI_Veg_Deadwood',
    '/Game/Dink/Photoreal/Vegetation/MI_Veg_DeadwoodEnd.MI_Veg_DeadwoodEnd',
}
JOINERY = {
    '/Game/Dink/Materials/Stonebrook440/MI_S440_WorkedOak.MI_S440_WorkedOak',
    '/Game/Dink/Materials/Stonebrook440/MI_S440_WornIron.MI_S440_WornIron',
}
YARD_SURFACES = {
    BLOCK: BLOCK_SURFACES,
    'Woodpile_Split_01': {
        '/Game/Dink/Materials/Stonebrook440/MI_S440_Cordwood.MI_S440_Cordwood',
        '/Game/Dink/Materials/Stonebrook440/MI_S440_CutEnds.MI_S440_CutEnds',
    },
    'Wheelbarrow_Oak_01': JOINERY,
    'WaterTrough_Oak_01': JOINERY | {
        '/Game/Dink/Materials/Stonebrook440/MI_Fields_StreamWater.MI_Fields_StreamWater'},
}


def check_material(item, key, reference=False):
    if key in YARD_SURFACES and not (reference and len(item['mats']) == 1):
        slots = item['mats']
        expected = YARD_SURFACES[key]
        if (item['inst'] != 1 or len(slots) != len(expected)
                or {s['m'] for s in slots} != expected
                or any(s.get('badtex') or s.get('default') for s in slots)):
            raise ValueError('Check shared surfaces on ' + key)
        return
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


def check_bales(item, reference=False):
    slots = item['mats']
    expected = {'MI_S440_FieldStraw'}
    if reference:
        expected.add('MI_S440_HayBale_01')
    if (item['inst'] != 3 or len(slots) != 1 or slots[0].get('default') or slots[0].get('badtex')
            or slots[0]['m'] not in {f'/Game/Dink/Materials/Stonebrook440/{m}.{m}' for m in expected}):
        raise ValueError('Check the three straw bindings and their library maps')
    if sorted(p['min'][2] for p in item['is']) != [0., 0., 36.]:
        raise ValueError('Bale stack has shifted')


def check_water_motion(folder):
    """Compare the same patch of water and dry board over 2.8 seconds."""
    water, board, ratios = [], [], []
    # At the basin camera the far board and its reflection run diagonally.
    # Keep the sample clear of the side walls, nails and shadow on the right.
    y, x = np.ogrid[:720, :1280]
    offset = y - (357 - .51*(x-600))
    wet = (x > 360) & (x < 837) & (abs(offset) < 39)
    dry = (x > 361) & (x < 536) & (abs(offset+127) < 7)
    for name in ('basin', 'basin2', 'basin3', 'basin4'):
        with Image.open(folder/(name+'.png')) as image:
            gray = image.convert('L').resize((1280, 720), Image.Resampling.LANCZOS)
        pixels = np.asarray(gray, dtype=float)
        water.append(pixels[wet])
        board.append(pixels[dry])
        # Blur fine dither before measuring directional bias. The old stream
        # sheet has parallel bands with over four times the gradient variance
        # along one axis. Use the principal axes so rotated bands still fail.
        blurred = np.asarray(gray.filter(ImageFilter.GaussianBlur(2.5)), dtype=float)
        gradients = np.array(np.gradient(blurred))[:, wet]
        small, large = np.linalg.eigvalsh(np.cov(gradients))
        ratios.append(large / max(small, 1.e-6))
    wet_change = np.std(water, axis=0).mean()
    dry_change = np.std(board, axis=0).mean()
    if wet_change < max(.9, 2*dry_change):
        raise ValueError('Water should move independently of the dry rim')
    if np.median(ratios) > 3.5:
        raise ValueError('Check for parallel bands on the trough water')
    print(f'Trough water temporal deviation {wet_change:.2f}, dry rim {dry_change:.2f}, '
          f'median gradient variance ratio {np.median(ratios):.2f}')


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
        previous = reference and item['mesh'].endswith(f'.SM_{name}_PR')
        mesh = f'.SM_{name}_PR' if previous else f'.SM_{name}_Field_01'
        material = f'.MI_{name}_PR' if previous else '.MI_S440_HandTools'
        counts = {'Pitchfork': (1500, 2120), 'Scythe': (1698, 3336)}
        if (not item['mesh'].endswith(mesh) or len(item['mats']) != 1
                or not item['mats'][0]['m'].endswith(material)
                or item['t'] != counts[name][0 if previous else 1]
                or item.get('default') or item['mats'][0].get('badtex')
                or abs(item['min'][2] - item['surface_cm']) > 1.0):
            raise ValueError('Check model, material or ground contact on ' + origin)
        # Across 439 and back, preserve each actor's footprint and orientation.
        # Compare to the old kit after accounting for the two measured fence clearances.
        lo, hi = (list(item[k]) for k in ('min', 'max'))
        if name == 'Pitchfork':
            if previous:
                for v in (lo, hi):
                    v[0], v[1] = round(v[0]-24, 1), round(v[1]-12, 1)
            if hi[0] > 133805 or hi[1] > 48823:
                raise ValueError('Check the pitchfork tips at the fence on 440')
        if name == 'Scythe':
            if hi[1] > 49095 and not reference:
                raise ValueError('Check for a scythe intersecting the split rail on 440')
            if reference and hi[1] > 49095:
                lo[1], hi[1] = round(lo[1] - 86, 1), round(hi[1] - 86, 1)
        checked.append((origin, lo, hi))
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
            'basin.png', 'basin2.png', 'basin3.png', 'basin4.png', 'overhead.png', 'low.png',
            'straps.png', 'wheel.png', 'tray.png', 'fork.png', 'scythe.png', 'rail.png'}.issubset(views):
        raise ValueError('Incomplete tool or firewood route')

    check_water_motion(folder)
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
            if key in (BLOCK, 'Woodpile_Split_01', 'WaterTrough_Oak_01') and not reference and item['nanite']:
                raise ValueError('Expected authored LOD chain on ' + key)
            if abs(item['min'][2] - item['surface_cm']) > 1.0:
                raise ValueError('Lost contact with the turf on ' + key)
        check_bales(by_name['HayBale_01'], reference)
        # A tool refit can change its triangle count. The live counts
        # must be stable after travel, and all original bounds must match.
        yard = sorted((p['mesh'], p['min'], p['max'], p['inst'], p['t']) for p in parts)
        return yard, long_tools(data, reference)

    site = models(folder/'lot.jsonl')
    if any(models(folder/file) != site for file in ('bands.jsonl', 'revisit.jsonl')):
        raise ValueError('The yard changed on the return trip')

    def layout(site):
        rows, actors = site
        rebuilt = (*HAND_TOOLS, *YARD_SURFACES, 'HayBale_01')
        props = [row[:-1] + (None if row[0].split('.SM_')[-1] in rebuilt else row[-1],) for row in rows]
        return props, actors

    if before and layout(models(before/'lot.jsonl', True)) != layout(site):
        raise ValueError('The yard layout changed')
    print(f'{len(views)} farm views, three bales, shared wood, iron, water and tool materials, '
          'nine kit models, two family tools and placement bounds checked')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/StonebrookFarm')
    ap.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    ap.add_argument('--before', type=Path)
    args = ap.parse_args()
    check(args.folder,args.log,args.before)
