"""Validate the actual indoor camera on all drawn thresholds and two walk-in routes."""
import argparse
import json
from pathlib import Path
import re

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def cameras(log, validate=False):
    """Keep each shot with the most recent player and camera probes on this screen."""
    player = eye = status = None
    views = {}
    for line in log.splitlines():
        if 'DINK CAPTURE: exec dink.Goto ' in line:
            player = eye = status = None
        if 'DINK PLAYER: screen=' in line:
            match = re.search(r'screen=(\d+) map=([.\d-]+),([.\d-]+)', line)
            player = (int(match[1]), float(match[2]), float(match[3]))
            eye = None
        if 'DINK CAMERA PROBE: target arm' in line:
            match = re.search(r'target arm ([.\d]+), .*? eye V\(.*?Z=([.\d-]+)\)', line)
            eye = (float(match[1]), float(match[2]))
            status = None
        if 'DINK CAMERA PROBE: interior ' in line:
            status = line
        if 'DINK CAPTURE: shot ' in line:
            name = Path(line.split('DINK CAPTURE: shot ')[1]).stem
            require(name not in views, 'Duplicate shot ' + name)
            if validate and not name.startswith('approach'):
                require(status and 'interior 1,' in status and 'eye over the room 1,' in status,
                        'Camera outside the room on ' + name)
                if name.startswith('room'):
                    require('body hidden 0,' in status, 'Dink did not reappear on ' + name)
            views[name] = (player, eye)
            eye = status = None
    return views


def check(folder, logfile, before=None):
    log = logfile.read_text(errors='replace')
    for error in ('Error: ', 'Fatal error:', 'Warning: dink.Goto:', 'DINK WALK: timed out',
                  'DINK CAMERA PROBE: no player camera', 'Failed to compile Material'):
        require(error not in log, 'Check log for ' + error)
    config = json.loads((ROOT/'Content/Dink/Data/Environment/environment.json').read_text())
    rooms = config['indoor']['room_edges']['rooms']
    portals = {int(n) for n, r in rooms.items() if r.get('portal')}
    views = cameras(log, validate=True)
    shots = {Path(s).stem for s in Path(__file__).with_name('arrivals.txt').read_text().splitlines()
             if s.startswith('shot ')}
    require(views.keys() == shots, 'Missing or unexpected shots ' + repr(shots ^ views.keys()))
    require({int(k[4:]) for k in views if k.startswith('door')} == portals, 'Missing doorway coverage')
    if before:
        previous = cameras(before.read_text(errors='replace'))
        require(previous.keys() == views.keys(), 'Camera comparison requires matching routes')
    for key, (player, probe) in views.items():
        require(player, 'Missing player on ' + key)
        if before:
            old = previous[key][0]
            require(old and old[0] == player[0] and max(abs(old[i]-player[i]) for i in (1,2)) < 1.0,
                    'Player moved between captures on ' + key)
        with Image.open(folder/(key+'.png')) as frame:
            require(frame.format == 'PNG' and min(frame.size) >= 540, 'Check ' + key)
            frame.verify()
        if key.startswith('approach'):
            continue
        if key.startswith(('door','right')):
            require(player[0] == int(re.search(r'\d+', key)[0]), 'Wrong room on ' + key)
        require(probe and probe[1] < 290, 'Eye above the doorway on ' + key)
        with Image.open(folder/(key+'.png')) as frame:
            hist = frame.convert('L').histogram()
            require(sum(hist[40:]) >= frame.width * frame.height * .05, 'Dark arrival on ' + key)
    for outside, door, n, x, y in [(497,12,66,299,387), (619,9,161,299,328)]:
        require(f'Warp S{outside}_P{door:02d} (door) SCR_{outside} -> SCR_{n:03d}' in log,
                f'Entry from {outside} did not fire')
        require(views[f'inside{outside}'][0] == (n,x,y), f'Changed landing in {n}')
        require(json.loads((folder/f'inside{outside}.jsonl').read_text(encoding='utf-8-sig'))['screen'] == n,
                f'Missing room audit on {n}')
        after, camera = views[f'room{outside}']
        require(after[0] == n and after[2] < y-40 and camera[0] >= 225, f'Camera failed to recover in {n}')
    print(f'{len(portals)} doors, two walk-in arrivals, {len(shots)} rendered frames')


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder', type=Path, nargs='?', default=ROOT/'Saved/Arrival')
    ap.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    ap.add_argument('--before', type=Path, help='Original capture log for player-position comparisons')
    args = ap.parse_args()
    check(args.folder, args.log, args.before)
