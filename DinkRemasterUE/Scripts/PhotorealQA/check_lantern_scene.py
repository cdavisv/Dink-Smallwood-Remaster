"""Check every hanging lantern after running lantern_iron.txt with the world map."""
import argparse
from collections import Counter
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
INDOOR = json.loads((ROOT/'Content/Dink/Data/Environment/environment.json').read_text())['indoor']


def require(value, message):
    if not value:
        raise ValueError(message)


def centre(p):
    return [(lo+hi)/2 for lo, hi in zip(p['min'], p['max'])]


def screen_check(scene, cave, count):
    number = scene['screen']
    rows = scene['prims']
    fixtures = [p for p in rows if p['mesh'].endswith('.SM_Prop_Lantern_Hanging_01')]
    supports = [p for p in rows if '/Kits/LanternIron/' in p['mesh']]
    flames = [centre(p) for p in rows if p['mesh'].endswith('.Plane') and
              any(m['m'].endswith('.M_Env_Flame') for m in p['mats'])]
    timbers = [part for p in rows if '/SM_Ceil_' in p['mesh'] for part in p.get('is', [])]
    height, label = (500, 'Vault') if number == 260 else (
        (356, 'Hall') if number in (70, 102) else (300, 'Short'))
    if cave:
        height = INDOOR['dungeon']['ceiling_cm']
    prefix = f'Room {number} '
    require(len(fixtures) == count, prefix+f'expected {count} lanterns, found {len(fixtures)}')
    require(len(supports) == (0 if cave else count), prefix+'wrong support count')
    require(len(flames) == 2*count, prefix+'missing or duplicate flame planes')
    radius = INDOOR['dungeon' if cave else 'interior']['lamp_radius_cm']
    for lamp in fixtures:
        x, y, _ = centre(lamp)
        hook = lamp['max'][2]-.1
        wick = hook + INDOOR['props']['hanging_lantern']['socket_cm'][2]

        def aligned(pos):
            return abs(x-pos[0]) < .25 and abs(y-pos[1]) < .25

        def matches(pos, z):
            return aligned(pos) and abs(z-pos[2]) < .25

        nearby = [l for l in scene['lights'] if matches(l['at'], wick)]
        require(sum(l['r'] == radius and l['shadow'] for l in nearby) == 1,
                prefix+'room light misses wick')
        require(sum(l['r'] == 148 and not l['shadow'] for l in nearby) == 1,
                prefix+'missing lantern reflection')
        require(sum(matches(pos, wick+.4) for pos in flames) == 2, prefix+'flame off wick')
        if cave:
            require(abs(hook-height) < .25, prefix+'cave plate off ceiling')
            continue
        planes = [p for p in rows if p['mesh'].endswith('.Plane') and abs(p['min'][2]-height)<.25]
        require(any(p['min'][0] < x < p['max'][0] and p['min'][1] < y < p['max'][1]
                    for p in planes), prefix+'no ceiling over the lamp')
        candidates = [p for p in supports if aligned(centre(p))]
        require(len(candidates) == 1, prefix+'support off centre or duplicated')
        stem = candidates[0]
        require(stem['mesh'].endswith('.SM_Lantern_Stem_'+label), prefix+'wrong stem')
        require(abs(stem['min'][2]-hook+1.56) < .2 and .2 < stem['max'][2]-height < .7,
                prefix+'gap at hook or ceiling')
        require([m['m'].split('.')[-1] for m in stem['mats']] == ['MI_S440_WornIron'],
                prefix+'missing wrought iron')
        require(not stem['nanite'] and 0 < stem['t'] < 2000, prefix+'unexpected stem mesh')
        for beam in timbers:
            require(not (beam['min'][0]-7.1 < x < beam['max'][0]+7.1 and
                         beam['min'][1]-7.1 < y < beam['max'][1]+7.1),
                    prefix+'hanger enters timber')
    return len(fixtures)


def check(folder):
    screens = json.loads((ROOT/'ImportData/screens.json').read_text())['screens']
    caves = INDOOR['dungeon']['lanterns_px']
    skipped = INDOOR['skip_screens'] + INDOOR['open_air_rooms']
    totals = Counter()
    for rec in screens:
        n = rec['screen']
        cave = str(n) in caves
        if not cave and (not rec['indoor'] or rec['kind'] != 'interior' or n in skipped):
            continue
        count = len(caves[str(n)]) if cave else INDOOR['interior']['lamps_per_screen']
        if INDOOR['room_edges']['rooms'].get(str(n), {}).get('empty'):
            count = 0
        scene = json.loads((folder/f'r{n:03}.jsonl').read_text().splitlines()[-1])
        require(scene['screen'] == n, f'Expected room {n}')
        totals['screens'] += 1
        totals['cave' if cave else 'suspended'] += screen_check(scene, cave, count)
    shots = [line.split('/')[-1] for line in Path(__file__).with_name('lantern_iron.txt').read_text().splitlines()
             if line.startswith('shot ')]
    for shot in shots:
        with Image.open(folder/shot) as image:
            require(image.size == (1280, 720), shot+' wrong resolution')
            lo, hi = image.convert('L').getextrema()
            require(hi-lo > 12, shot+' empty view')
    print(dict(totals), len(shots), 'views verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    check(parser.parse_args().folder)
