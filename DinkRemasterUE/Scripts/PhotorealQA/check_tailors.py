"""Check the fitted townspeople in tailors.txt and their installed costume slots."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

PEOPLE = {'farmer': ('Peasant', 'S003_P23'), 'terris': ('Peasant', 'S038_P22'),
          'wine': ('Merchant', 'S290_P30'), 'traveller': ('Merchant', 'S374_P05'),
          'vendor': ('MerchantGreen', 'S164_P02'), 'bowl': ('MerchantGreen', 'S227_P02')}
COSTUMES = {'Peasant', 'Merchant', 'MerchantGreen', 'MerchantPurple', 'MerchantRed'}
ANGLES = ('front', 'left', 'right', 'collar', 'back', 'waist')
IDLE = ('farmer', 'wine', 'vendor')


def require(ok, message):
    if not ok:
        raise ValueError(message)


def materials(name):
    base = 'Peasant' if name == 'Peasant' else 'Merchant'
    return {f'MI_{base}_PR_{slot}': f'MI_{source}_PR_{slot}'
            for source, parts in [(base, ('Skin', 'Hair', 'Eyes')), (name, ('Outfit', 'Gear'))]
            for slot in parts}


def check_import(report):
    data = json.loads(report.read_text())
    require(not data['warnings'], 'photoreal import warnings')
    for name in sorted(COSTUMES):
        row = data['npcs'][name]
        mesh = f'SK_{name}_Photoreal'
        require(row['mesh'].endswith(f'/{name}/{mesh}.{mesh}'), name+' wrong mesh')
        require(row['skeleton'].endswith('/SK_Mannequin.SK_Mannequin') and row['lods'] == 4,
                name+' wrong skeleton or levels')
        slots = {key: value.split('.')[-1] for key, value in row['slots'].items()}
        require(slots == materials(name), name+' wrong material bindings')
    print('Verified all five bodies including the script-only red and purple costumes.')


def check_slots(actor, body, name):
    require(not actor.get('default') and all(not (m.get('default') or m.get('badtex')) for m in actor['mats']),
            name+' missing material or texture')
    require(len(actor['mats']) == 5 and {m['m'].split('.')[-1] for m in actor['mats']} ==
            set(materials(body).values()), name+' wrong costume')


def check_collar(name, image):
    if name == 'farmer':
        # A light band should extend from the knot to each hem.
        for x, y in [(517, 236), (603, 190), (488, 315), (565, 373)]:
            patch = image[y:y+35, x:x+31]
            require(np.median(patch.min(axis=2)) > 125, 'farmer missing scarf or tail')
    if name in ('farmer', 'terris'):
        # The original inward-facing roll lay flat across the throat.
        # Check the highlight at the raised turn of the neck.
        turn = image[153:210, 480:600, 0]
        low, high = np.percentile(turn, [12, 88])
        require(high > (248 if name == "farmer" else 103), name+" missing scarf roll")
        print(f'{name} scarf light range {low:.0f} to {high:.0f}')
    else:
        # The old exposed skin triangle below the roll occupied the same
        # patch on all four placed merchants. Allow for different exposures.
        patch = image[267:296, 541:584, 0]
        red = float(np.median(patch))
        print(f'{name} under collar {red:.0f}')
        require(red < {'traveller': 151, 'wine': 105, 'vendor': 28, 'bowl': 42}[name],
                name+' exposed throat below mantle')


def check_front(name, frame):
    r, g, b = np.median(frame[267:324, 270:370], axis=(0, 1))
    if name == 'keeper':
        require(min(r, b) > g+10 and b > r*.55, 'missing purple coat')
    else:
        require(r > 2*max(g, b) and r > 45, 'missing red coat')
    # In both front views the triangular opening was directly below
    # the chin. Measure the middle of the opening, clear of the jaw.
    require(np.median(frame[147:156, 309:335, 0]) < 110, name+' exposed throat below mantle')


def check_markers(prims):
    bodies = {p['n'] for p in prims if p['a'] == 'DinkScriptSpriteActor' and '/SK_' in p['mesh']}
    markers = [p['n'] for p in prims if p['n'] in bodies and p['cn'] == 'Marker']
    require(not markers, f'{len(markers)} visible markers on scripted characters')


def check_tavern(directory):
    scene = json.loads((directory/'tavern.jsonl').read_text())
    require(scene['screen'] == 34, 'tavern scene did not load')
    # The scene audit skips hidden components. A cylinder on the same
    # actor as a dressed body is a visible fallback even behind clothing.
    check_markers(scene['prims'])
    for name, colour in [('keeper', 'MerchantPurple'), ('patron', 'MerchantRed')]:
        mesh = f'SK_{colour}_Photoreal'
        actor, = [p for p in scene['prims'] if p['mesh'].endswith(f'/{mesh}.{mesh}')]
        require(actor['a'] == 'DinkScriptSpriteActor', name+' expected a scripted character')
        check_slots(actor, colour, name)
        for side in ('sw', 'ne', 'se', 'nw', 'e', 'w'):
            with Image.open(directory/f'{name}-{side}.png') as im:
                require(im.width >= 1280 and im.width*9 == im.height*16, name+' wrong resolution')
                frame = np.asarray(im.convert('RGB').resize((640, 360)))
            # The two reverse cameras see a silhouette against the lamp.
            # Judge colour on the lit front of the coat below the mantle.
            require(frame.std() > 10, name+' blank '+side)
            if (name, side) in (('keeper', 'se'), ('patron', 'ne')):
                check_front(name, frame)
    print('Checked the scripted red and purple merchants in the tavern.')


def check(directory, log, tavern=False):
    text = log.read_text(errors='replace')
    for problem in ('Error: ', 'Fatal error:', 'DINK CAL: no actor', 'Unknown command'):
        require(problem not in text, problem)
    if tavern:
        check_tavern(directory)
        return
    count = 0
    for name, (body, origin) in PEOPLE.items():
        scene = json.loads((directory/(name+'.jsonl')).read_text())
        require(scene['screen'] == int(origin[1:4]), name+' wrong room')
        count += len(scene['prims'])
        actor, = [p for p in scene['prims'] if p['o'] == origin and '/SK_' in p['mesh']]
        mesh = f'SK_{body}_Photoreal'
        require(actor['mesh'].endswith(f'/{mesh}.{mesh}'), name+' wrong body')
        check_slots(actor, body, name)
        motion = []
        for tag in ANGLES + (('move0', 'move1', 'move2', 'move3') if name in IDLE else ()):
            with Image.open(directory/f'{name}-{tag}.png') as im:
                require(im.width >= 1280 and im.width*9 == im.height*16, name+' wrong resolution')
                frame = np.asarray(im.convert('RGB').resize((1280, 720)))
            require(frame.std() > 10, name+' blank '+tag)
            if tag == 'collar':
                check_collar(name, frame)
            if tag.startswith('move'):
                motion.append(frame[145:560, 504:750].astype(float))
        if motion:
            change = max(np.abs(motion[0]-frame).mean() for frame in motion[1:])
            require(change > .4, name+' no visible idle motion')
            print(f'{name} idle change {change:.2f}')
    print(f'Checked six actors, {count} scene primitives, 36 angles and 12 idle frames.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    parser.add_argument('--log', type=Path)
    parser.add_argument('--import-report', type=Path)
    parser.add_argument('--tavern', action='store_true', help='Check the story actors from tailors_tavern.txt')
    args = parser.parse_args()
    if args.import_report:
        check_import(args.import_report)
    check(args.directory, args.log or args.directory/'run.log', args.tavern)
