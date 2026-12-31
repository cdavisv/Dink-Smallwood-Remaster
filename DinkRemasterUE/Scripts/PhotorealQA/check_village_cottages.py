"""Check the village_cottages.txt route and optionally compare the movement audits."""
import argparse
from collections import Counter
import csv
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
# A scene audit counts models at their world pivot. The house serving
# S619_P09 crosses the boundary and its centre falls on 618.
HOUSES = {274:1, 350:1, 409:1, 469:1, 497:1, 501:2, 532:1, 537:1, 618:1, 619:1, 734:1}
DOORS = {274:(7,5), 350:(9,289), 409:(16,2), 497:(12,66), 619:(9,161), 734:(31,290)}


def check(folder, log, before=None):
    def require(ok, message):
        if not ok:
            raise ValueError(message)

    def blockers(walk):
        with (walk/'walk_blockers.csv').open(newline='') as stream:
            return Counter((r['screen'], r['mesh'], r['enabled'], r['polygon_px']) for r in csv.DictReader(stream))

    def scene(name, screen):
        data = json.loads((folder/(name+'.jsonl')).read_text(encoding='utf-8-sig'))
        require(data['screen'] == screen, 'Wrong screen for ' + name)
        return data['prims']

    events = log.read_text(errors='replace')
    for error in ('Error: ', 'Fatal error:', 'Failed to compile Material', 'Warning: dink.Goto:',
                  'missing usage flag', "Can't find file for asset", 'DINK WALK: timed out'):
        require(error not in events, 'Check capture log for ' + error)
    route = Path(__file__).with_name('village_cottages.txt').read_text().splitlines()
    shots = [Path(line).name for line in route if line.startswith('shot ')]
    dim = []
    for name in shots:
        with Image.open(folder/name) as frame:
            require(frame.format == 'PNG' and min(frame.size) >= 540, 'Check ' + name)
            frame.verify()
        if name.startswith(('inside', 'room')):
            with Image.open(folder/name) as frame:
                # A working warp can leave the camera behind the door's
                # dark backing. Keep the arrival separate from later views.
                if sum(frame.convert('L').histogram()[40:]) < frame.width * frame.height * .05:
                    require(not name.startswith('room'), 'Still dark after moving into ' + name)
                    dim.append(name)
    visited = {int(line.split()[1]) for line in route if line.startswith('dink.WalkAudit ')}
    require(len(visited) == 18 and visited >= HOUSES.keys(), 'Incomplete boundary coverage')
    for n in sorted(visited):
        parts = scene(f's{n}', n)
        def count(key):
            return sum(p['inst'] for p in parts if key in p['mesh'])
        houses = HOUSES.get(n, 0)
        doors = {618:0, 619:2}.get(n, houses)
        require(count('/SM_Cottage_Thatched_') == houses, f'Check roof count on {n}')
        for key in ('SM_Cottage_Door_PR', 'SM_Threshold_Oak'):
            require(count('/'+key) == doors, f'Check {key} on {n}')
        walk = folder/f'walk{n}'
        mask = (walk/'walk_mask.csv').read_bytes()
        require(mask.startswith(f"screen,step,mask\n{n},3,".encode()) and (walk/'walk_audit.csv').stat().st_size > 300, f'Missing audit on {n}')
        if before:
            old = before/walk.name
            require(mask == (old/'walk_mask.csv').read_bytes(), f'Movement changed on {n}')
            require(blockers(walk) == blockers(old), f'Blocker changed on {n}')
    for n, (slot, dest) in DOORS.items():
        require(f'Warp S{n}_P{slot:02d} (door) SCR_{n} -> SCR_{dest:03d}' in events,
                f'Check original door on {n}')
        scene(f'inside{n}', dest)
    if dim:
        print('Review dark interior arrivals before signoff', ', '.join(dim))
    print(f'{len(shots)} views on {len(visited)} exterior screens, 12 cottages and six entrances.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/Village')
    parser.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    parser.add_argument('--before', type=Path, help='Baseline route containing the walk directories')
    args = parser.parse_args()
    check(args.folder, args.log, args.before)
