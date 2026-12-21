"""Check the loaded surfaces, exit frames and actual door crossings in room_edges.txt or room_join.txt."""
import argparse
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]



def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(directory, log, join=False):
    script = Path(__file__).with_name('room_join.txt' if join else 'room_edges.txt').read_text()
    config = json.loads((ROOT / 'Content/Dink/Data/Environment/environment.json').read_text())
    rooms = config['indoor']['room_edges']['rooms']
    audit = re.findall(r'^dink.SceneAudit .*/(d?\d+).jsonl$', script, re.M)
    expected = {'001', '145', '256'} | {k.zfill(3) for k in rooms}
    expected.update('d'+k.zfill(3) for k, v in rooms.items() if 'portal' in v)
    require(set(audit) == ({'260', 'd260'} if join else expected), 'Incomplete route')
    for name in audit:
        scene = json.loads((directory / (name + '.jsonl')).read_text())
        n = int(name.lstrip('d'))
        require(scene['screen'] == n, name + ' wrong screen')
        prims = scene['prims']
        require(all(not p.get('default') for p in prims), name + ' default material')
        if str(n) not in rooms:
            continue
        room = rooms[str(n)]
        floor = 'M_Env_IndoorBlack' if room.get('empty') else 'M_Env_RoomStone' if room.get('stone') else 'M_Env_RoomOak'
        surfaces = [p for p in prims if p['mesh'].endswith(f'.SM_SCR_{n:03}_Visual')]
        require(len(surfaces) == 1 and surfaces[0]['mats'][0]['b'].endswith('.'+floor), name + ' incorrect finish')
        if room.get('empty'):
            require(not any('Lantern' in p['mesh'] for p in prims), name + ' floating light')
        if 'portal' in room:
            style = 'Abbey' if room.get('stone') else 'Carved' if room.get('carved') else 'Oak'
            matching = [p for p in prims if p['mesh'].endswith('.SM_Threshold_'+style)]
            require(matching, name + ' missing ' + style)
            for arch in matching:
                require(arch['mats'][1]['b'].endswith('.M_Env_IndoorBlack'), name + ' exit reflects lamp light')
                require(arch['min'][2] < 0 and arch['max'][2] >= 300, name + ' floating sill or open lintel')

    frames = re.findall(r'^shot .*/(\w+)\.png$', script, re.M)
    require(len(frames) == len(set(frames)), 'Duplicate image paths')
    for name in frames:
        with Image.open(directory / (name + '.png')) as im:
            rgb = np.asarray(im.convert('RGB'))
        if name in ('133h', '197h'):
            require((rgb.max(2) > 12).mean() < .00001, name + ' light leaks into empty map')
        elif name in ('133', '197'):
            # Only the player silhouette can catch light on these fully solid screens.
            require((rgb.max(2) > 12).mean() < .05, name + ' lit scenery in the void')
        else:
            require(rgb.std() > 4., name + ' blank frame')
        # The return route faces the panels behind the booth exit, then the
        # corner beside the font. Either missing piece leaves a solid black patch.
        if join and name in ('reverse', '260'):
            h, w = rgb.shape[:2]
            l, t, r, b = (.43, .24, .58, .47) if name == 'reverse' else (.38, .02, .41, .18)
            face = rgb[int(t*h):int(b*h), int(l*w):int(r*w)]
            require((face.max(2) < 4).mean() < .5 and face.std() > 2., name + ' unfinished rear wall')
        if name in ('002h', '033h', '035h', '193h', '225h'):
            dark = (rgb.max(2) < 8).mean()
            require(.15 < dark < .9, name + ' check room surround')
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Fatal error:' not in text and 'Failed to compile Material' not in text,
            'Renderer errors')
    destinations = [int(v) for v in re.findall(r'DINK WALK: screen changed; now on screen (\d+)', text)]
    crossings = [290, 289, 188] if join else [499, 251, 188, 440, 469, 350, 37]
    require(destinations == crossings and 'DINK WALK: timed out' not in text,
            f'Unexpected crossings {destinations}')
    print(f'Passed {len(audit)} scene audits, {len(frames)} frames, {len(crossings)} walks.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, nargs='?')
    parser.add_argument('--join', action='store_true', help='Check the booth crossing and the church return route')
    parser.add_argument('--log', type=Path, default=ROOT / 'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.directory or ROOT / ('Saved/RoomJoin' if args.join else 'Saved/RoomEdges'), args.log, args.join)
