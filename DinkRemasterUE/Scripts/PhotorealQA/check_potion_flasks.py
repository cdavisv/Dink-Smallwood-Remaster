"""Inspect every placed potion, the three stat effects and the all-stat pickup."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
COLOUR = {55:'Blue', 56:'Red', 57:'Purple', 75:'Mega'}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_room(folder, key, screen, sites):
    scene = json.loads((folder/(key+'.jsonl')).read_text(encoding='utf-8-sig'))
    require(scene['screen'] == screen, f'Wrong screen at {key}')
    flasks = [p for p in scene['prims'] if 'SM_Potion_Flask' in p['mesh']]
    require(Counter(p['o'] for p in flasks) == Counter(sites.keys()), f'Check flask count at {key}')
    for part in flasks:
        origin = part['o']
        colour = sites[origin]
        variant = '' if colour == 'Red' else '_'+colour
        require(part['mesh'].endswith(f'.SM_Potion_Flask{variant}_PR'), f'Wrong mesh at {origin}')
        slot, = part['mats']
        require(slot['m'].endswith('.MI_Prop_PotionGlass_'+colour) and slot['b'].endswith('.M_Potion_Flask'),
                f'Wrong glass at {origin}')
        require(abs(part['max'][2]-part['min'][2]-46.8)<.25, f'Wrong flask height at {origin}')
        require(part['g'] and abs(part['g'][0][0])<.5, f'Check flask contact at {origin}')


def check_rewards(folder, events, by_screen):
    # Read the saved stat values on each side of every scripted touch.
    values = re.findall(r'LogDinkNarrative: Display: (strength|defense|magic) = (\d+)', events)
    changes = [('S166_P20','ppotion',(0,0,1)), ('S166_P23','bpotion',(0,1,0)),
               ('S166_P24','rpotion',(1,0,0)), ('S127_P11','apotion',(1,1,1))]
    require(len(values) == 6*len(changes), 'Incomplete stat readback')
    remain = {k: dict(v) for k,v in by_screen.items()}
    for i,(origin, script, expected) in enumerate(changes):
        require(f'dink.Run {script} touch {origin}' in events, 'Missing pickup '+origin)
        keys, counts = zip(*values[i*6:i*6+6])
        require(keys == ('strength','defense','magic')*2, 'Stat order changed')
        delta = tuple(int(a)-int(b) for a,b in zip(counts[3:],counts[:3]))
        require(delta == expected, f'Check {origin} reward {delta}')
        screen = int(origin[1:4])
        del remain[screen][origin]
        check_room(folder, 'after'+origin, screen, remain[screen])


def check_glass(folder):
    def patch(name, box):
        with Image.open(folder/(name+'.png')) as image:
            return np.asarray(image.convert('RGB').crop(box),dtype=float)

    # The bottles have the same local camera on the bank and in the cave.
    # Sample inside the belly and away from the bright moving reflection.
    for names in [('S166_P24','S166_P23','S166_P20'), ('S352_P19','S352_P18','S352_P17')]:
        red, blue, purple = [patch(name,(477,450,583,512)).mean((0,1)) for name in names]
        require(red[0] > max(red[1:])+35 and red[0] > 60, f'Check strength glass at {names[0]}')
        require(blue[2] > blue[0]+40 and blue[1] > blue[0]+12, f'Check defence glass at {names[1]}')
        require(min(purple[0],purple[2]) > purple[1]+28 and purple[2] > 65,
                f'Check magic glass at {names[2]}')
        for name, rgb in zip(names,(red,blue,purple)):
            require(max(rgb)<235 and min(rgb)<110, f'Check clipped liquid at {name}')

    def sequence(key):
        return np.array([patch(f'glintS166_{key}_{i:02}',(550,295,645,585)) for i in range(12)])

    mega = sequence('P01')[:,128:199,7:79].mean((1,2))
    require(np.ptp(mega[:,0]-mega[:,2])>85, 'Missing all-stat colour change')
    strength = sequence('P24')
    red = (strength[:,:,:,0] - strength[:,:,:,1:].max(3))
    weights = np.maximum(0.,red-27).sum(2)
    require(weights.min(0).max()>0 and np.all(weights.sum(1)>0), 'Missing strength flask')
    centres = (weights @ np.arange(weights.shape[1]))/weights.sum(1)
    require(9 < np.ptp(centres) < 94, 'Check the strength flask hop')


def check_chests(folder):
    for screen in (395,536):
        for state in ('chest','drop','shift'):
            key = f'{state}{screen}'
            scene = json.loads((folder/(key+'.jsonl')).read_text(encoding='utf-8-sig'))
            require(scene['screen']==screen, 'Wrong room at '+key)
            bottles = [p for p in scene['prims'] if 'SM_Potion_Flask' in p['mesh']]
            require(len(bottles)==int(state!='chest'), 'Unexpected flask count in '+key)
            for part in bottles:
                require(not part['o'] and part['mesh'].endswith('.SM_Potion_Flask_Mega_PR') and
                        part['mats'][0]['m'].endswith('.MI_Prop_PotionGlass_Mega'),
                        'Check the spawned all-stat reward in '+key)


def check(folder, log):
    events = log.read_text(errors='replace')
    for error in ('Error: ', 'Fatal error:', 'Failed to compile Material', 'Warning: dink.Goto:',
                  'missing usage flag', "Can't find file for asset"):
        require(error not in events, 'Check capture log for ' + error)
    route = Path(__file__).with_name('potion_flasks.txt').read_text().splitlines()
    shots = [Path(line).name for line in route if line.startswith('shot ')]
    tag = 'DINK CAPTURE: shot '
    recorded = [Path(line.split(tag,1)[1]).name for line in events.splitlines() if tag in line]
    require(recorded == shots, 'Check capture sequence and log')
    for name in shots:
        with Image.open(folder/name) as image:
            require(image.format == 'PNG' and image.size == (1280,720), 'Check '+name)
            image.verify()
    by_screen = defaultdict(dict)
    for row in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']:
        if row['seq'] in COLOUR:
            colour = 'Mega' if row['script'] == 'apotion' else COLOUR[row['seq']]
            by_screen[row['screen']][row['id']] = colour
    for screen, sites in by_screen.items():
        check_room(folder, f's{screen}', screen, sites)
    check_rewards(folder, events, by_screen)
    check_glass(folder)
    check_chests(folder)
    print(f'{len(shots)} views, {sum(map(len,by_screen.values()))} flasks on {len(by_screen)} screens and four pickups passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/Flasks')
    parser.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder, args.log)
