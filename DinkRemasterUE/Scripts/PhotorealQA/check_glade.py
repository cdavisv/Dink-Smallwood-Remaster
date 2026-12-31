"""Check daylight in the forest slot, the western lip, its player lane and the return to a lit room."""
import argparse
import json
from pathlib import Path
import re

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def pine_layout():
    families = json.loads((ROOT/'Content/Dink/Data/Art/families.json').read_text())['families']
    family, = [f for f in families if f['family']=='tree_pine_large']
    layout = {k:v for k,v in family['actor_meshes'].items() if k.startswith('S134_')}
    require(len(layout)==43 and len(set(layout.values()))==2, 'Check the authored glade layout')
    # The original and refreshed scenes both omit these two actors beyond
    # the east edge (map x=727 and 704). Keep all 43 authoring bindings.
    # A change to either off-map placement needs a new runtime review.
    placements = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
    beyond = {'S134_P34': (727,39), 'S134_P37': (704,408)}
    positions = {p['id']:(p['map_x'],p['map_y']) for p in placements if p['id'] in beyond}
    require(positions==beyond and beyond.keys()<=layout.keys(), 'Check the east edge pines')
    return {k:v for k,v in layout.items() if k not in beyond}


def check_pines(layout, scans):
    # SceneAudit includes a 2 m margin toward the player in indoor screens.
    # Each extra mesh filter also returns that variant beyond the margin.
    # Count only the requested variant in each scan to avoid double counting.
    found = {}
    for index,rows in enumerate(scans, 1):
        suffix = f'.SM_Glade_Pine_{index:02}'
        for item in rows:
            if not item['mesh'].endswith(suffix):
                continue
            origin = item['o']
            require(origin not in found, f'Duplicate glade pine {origin}')
            require(item['mesh']==layout.get(origin), f'Unexpected glade pine at {origin}')
            require(not item.get('default'), f'Missing glade material at {origin}')
            found[origin] = (item['mesh'], item['min'], item['max'])
    require(found.keys()==layout.keys(), f'Missing glade pines {sorted(layout.keys()-found.keys())}')
    return found


def check(folder,log):
    events = log.read_text(errors='replace')
    require(not any(bad in events for bad in ('Error: ','Fatal error:', 'missing usage flag',
                                               'Failed to compile Material','missing mesh /Game/')),
            'Inspect the log for material fallback or load errors')
    shots = [Path(line).name for line in Path(__file__).with_name('glade.txt').read_text().splitlines()
             if line.startswith('shot ')]
    for name in shots:
        with Image.open(folder/name) as im:
            require(im.format=='PNG' and min(im.size)>=540, f'Incomplete image {name}')
            im.verify()

    def prims(key,n):
        scene = json.loads((folder/f'{key}.jsonl').read_text(encoding='utf-8-sig'))
        require(scene['screen']==n,f'Wrong map in {key}')
        return scene['prims']

    layout = pine_layout()
    visits = []
    for key in ('ridge','return'):
        row = prims(key,134)
        bank, = [p for p in row if 'SM_Glade_Bank' in p['mesh']]
        require(bank['c']=='InstancedStaticMeshComponent' and bank['inst']==1,'Expected one forest bank')
        require({m['m'].split('.')[-1] for m in bank['mats']}==
                {'MI_Env_Terrain_ForestFloor','MI_Env_Terrain_MeadowTurf'},'Missing terrain')
        visits.append(check_pines(layout, [prims(f'{key}-{i}',134) for i in (1,2)]))
        for kind in ('SM_Escarpment','SM_Veg_Fern','SM_Veg_PineForestEdge'):
            require(any(kind in p['mesh'] for p in row),f'Missing {kind}')
        require(not any('SM_Prop_Lantern_Hanging' in p['mesh'] for p in row),'Room lights left in forest')
    require(visits[0]==visits[1], 'Glade pine bounds changed after travel')
    room = prims('room',226)
    street = prims('street',505)
    require(any('SM_Prop_Lantern_Hanging' in p['mesh'] for p in room),'Room lights did not return')
    require(not any('SM_Glade_' in p['mesh'] for p in room+street),'Clearing visible in another room')
    require('body hidden 1' not in events and events.count('DINK CAMERA PROBE: interior 1')==6,
            'Check the original interior orbit')
    require('DINK WALK: arrived; now on screen 134' in events,'Missed west lane')
    stops = re.findall(r'DINK PLAYER: screen=134 map=([.\d]+),([.\d]+)',events)
    x,y = map(float,stops[-1])
    require(141<x<148 and abs(y-233)<3,f'Moved the tree stop to {x},{y}')
    print(f'{len(shots)} views, {len(layout)} glade pines, room and street returns, west lane and tree stop at {x},{y}')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/Glade')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log)
