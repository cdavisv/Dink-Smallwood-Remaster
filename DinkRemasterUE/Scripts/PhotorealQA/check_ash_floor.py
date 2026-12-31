"""Verify the three cottage floor finishes, room reset and return from the yard."""
import argparse
import json
from pathlib import Path
from statistics import median

from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[2]
STATES = ('0', '1', '2', 'reset', 'return')


def require(ok, msg):
    if not ok:
        raise ValueError(msg)


def check_room(scene, state):
    require(scene['screen'] == 1, f'Wrong room in {state}')
    prims = scene['prims']
    tiles = [p for p in prims if '/LaidOak/' in p['mesh']]
    require(len(tiles) == 56 and len({tuple(p['min']) for p in tiles}) == 56,
            f'Missing or duplicate floor tile in {state}')
    for p in tiles:
        require(p['mats'][0]['m'].endswith('.MI_Stonebrook_FloorOakV1') and abs(p['max'][2]) < .5,
                f'Check floor material and level in {state}')
    burning = [p for p in prims if p['cn'] == 'Card' and p['o'] == 'S001_P27']
    require(len(burning) == int(state == '1'), f'Unexpected fire state in {state}')
    burnt = state in ('2', 'return')
    marks = sorted(p['o'] for p in prims if 'SM_Burn_Hole_' in p['mesh'])
    require(marks == ([f'S001_P{i}' for i in range(44, 50)] if burnt else []),
            f'Check original damage marks in {state}')
    parts = [p for p in prims if '/CottageDebris/' in p['mesh']]
    require(len(parts) == (15 if burnt else 0), f'Check debris count in {state}')
    return sorted((p['mesh'], p['min'], p['max']) for p in tiles)


def warmth(folder, key, box):
    # All probes lie on exposed boards. Red minus blue separates warm
    # oak from cold grey ash even when a window shadow falls across it.
    with Image.open(folder/(key+'.png')) as image:
        w, h = image.size
        patch = image.convert('RGB').crop(tuple(round(s*f) for s, f in zip((w,h,w,h), box)))
    stats = ImageStat.Stat(patch)
    red, green, blue = stats.mean
    require(15 < green < 165 and stats.stddev[1] > 4, f'Check light and surface detail in {key}')
    return red-blue


def cross_board_step(rows):
    """Largest shared jump in light across five adjacent strips of the floor."""
    # A sawn end darkens one plank. A wrapping seam cuts several at
    # the same height. Below row 500 exclude the bed in the lower right.
    peak = 0
    for y in range(len(rows)-6):
        count = 9 if y > 500 else 16
        change = [(sum(row[x] for row in rows[y+4:y+7]) - sum(row[x] for row in rows[y:y+3])) / 3
                  for x in range(count)]
        peak = max(peak, *(abs(median(change[x:x+5])) for x in range(count-4)))
    return peak


def check(folder, log):
    events = log.read_text(errors='replace')
    for error in ('Error: ', 'Fatal error:', 'Failed to compile Material', 'Warning: dink.Goto:',
                  'missing usage flag', "Can't find file for asset"):
        require(error not in events, f'Check capture log for {error}')
    route = Path(__file__).with_name('ash_floor.txt').read_text().splitlines()
    shots = [Path(line).name for line in route if line.startswith('shot ')]
    tag = 'DINK CAPTURE: shot '
    recorded = [Path(line.split(tag, 1)[1]).name for line in events.splitlines() if tag in line]
    require(recorded == shots, 'Missing, stale or out-of-order floor capture log')
    for name in shots:
        with Image.open(folder/name) as image:
            require(image.format == 'PNG' and min(image.size) >= 540, 'Check ' + name)
            image.verify()
    rooms = [check_room(json.loads((folder/(s+'.jsonl')).read_text(encoding='utf-8-sig')), s)
             for s in STATES]
    require(all(tiles == rooms[0] for tiles in rooms), 'Oak moved between visions')

    def probe(view, area, stages=STATES):
        return [warmth(folder, view+s, area) for s in stages]

    for state in ('2', 'return'):
        with Image.open(folder/('east'+state+'.png')) as image:
            strips = image.convert('L').resize((16, 720), Image.Resampling.BOX).tobytes()
        step = cross_board_step([strips[i:i+16] for i in range(0, len(strips), 16)])
        require(step < 12, f'Check for a texture seam across the boards in east{state} ({step:.1f})')

    edge = (.02, .34, .23, .8)
    clean, hot, cold, reset, revisit = probe('east', edge)
    require(clean > 45 and cold+6 < hot < clean-4, 'Check progression from oak to soot to ash')
    require(abs(reset-clean) < 10 and abs(revisit-cold) < 10, 'Check east floor after reset or return')
    for view, area in [('grain', (.26, .35, .49, .8)), ('west', (.76, .35, .98, .73))]:
        oak, _, ash, restored, back = probe(view, area)
        require(ash < .72*oak and back < .78*restored, f'Missing cooled ash in {view}')
        require(restored > .75*oak and abs(back-ash) < 12, f'Stale floor in {view}')
    path, after = probe('east', (.46, .34, .65, .71), ('0', '2'))
    require(after > .72*path and after > cold+10, 'Keep a strip of warm oak between the marks')
    print(f'{len(shots)} captures, 56 fixed oak tiles, three fire stages, reset and return passed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/AshFloor')
    parser.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder, args.log)
