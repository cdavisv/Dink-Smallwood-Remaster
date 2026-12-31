"""Check the sequence 447 field tools at all eleven placements in field_tools.txt."""
import argparse
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ORIGINS = {'pitchfork': (1,11), 'rake': (3,13), 'scythe': (12,)}
MATERIAL = '/Game/Dink/Materials/Stonebrook440/MI_S440_HandTools.MI_S440_HandTools'


def scene(folder, screen):
    data = json.loads((folder/f'site{screen}.jsonl').read_text(encoding='utf-8-sig').splitlines()[-1])
    if data['screen'] != screen:
        raise ValueError(f'Expected screen {screen}')
    return data['prims']


def find_actor(prims, origin):
    found = [p for p in prims if p['o'] == origin and p['cn'] == 'FamilyArt']
    if len(found) != 1:
        raise ValueError(f'{origin} has {len(found)} family meshes')
    return found[0]


def check(folder, log, before=None):
    events = log.read_text(errors='replace')
    for text in ('Error: ', 'Fatal error:', 'Failed to compile Material', 'missing usage flag', 'no actor of'):
        if text in events:
            raise ValueError('Check capture log for ' + text)
    placements = json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
    families = json.loads((ROOT/'Content/Dink/Data/Art/families.json').read_text())['families']
    bindings = {r['family']:r for r in families if r.get('family') in ORIGINS}
    assets = json.loads((ROOT/'SourceAssets/Art/FieldTools/art_manifest.json').read_text())['assets']
    seen = set()
    for p in placements:
        family = p['class_id']
        if p['seq'] != 447 or p['frame'] not in ORIGINS.get(family, ()):
            continue
        screen, origin = p['screen'], p['id']
        prims = scene(folder, screen)
        actor = find_actor(prims, origin)
        row = bindings[family]
        name = row['mesh'].split('.')[-1]
        if (actor['mesh'] != row['mesh'] or actor['t'] != assets[name]['triangles_per_lod'][name+'_LOD0']
                or actor.get('default') or len(actor['mats']) != 1 or actor['mats'][0]['m'] != MATERIAL
                or actor['mats'][0].get('badtex')):
            raise ValueError(f'Check family model and surface for {origin}')
        if abs(actor['min'][2] - actor.get('surface_cm', 0)) > 1.0:
            raise ValueError(f'Tool not resting on the floor or terrain at {origin}')
        if origin in ('S409_P33', 'S762_P07'):
            # The horizontal fence run immediately south of the tool must
            # leave the full shaft and head on the same side of the rails.
            runs = [inst for component in prims if '.SM_Fence_' in component['mesh']
                    or '.SM_Island_Fence_' in component['mesh'] for inst in component.get('is', [])
                    if inst['min'][0] < actor['max'][0] and inst['max'][0] > actor['min'][0]
                    and inst['max'][1] > actor['min'][1] and inst['min'][1] < actor['max'][1]+60]
            if not runs or any(r['min'][1]-actor['max'][1] < 10 for r in runs):
                raise ValueError(f'Check shaft clearance for {origin}')
        if before:
            previous = find_actor(scene(before,screen),origin)
            if not previous['mesh'].endswith(f'.SM_{family.title()}_PR'):
                raise ValueError(f'Expected the original tool at {origin}')
            # The earlier pass already placed the scythe clear of the stones.
            shift = row.get('offset_cm',{}).get(origin,[0,0,0])
            if origin == 'S440_P22':
                shift = [0,0,0]
            for edge in ('min','max'):
                if any(abs(old+delta-new) > .15 for old,new,delta in zip(previous[edge][:2],actor[edge][:2],shift)):
                    raise ValueError(f'Footprint or angle changed for {origin}')
        seen.add(origin)
    route = Path(__file__).with_name('field_tools.txt').read_text().splitlines()
    frames = [Path(line).name for line in route if line.startswith('shot ')]
    if len(seen) != 11 or not all(origin+'.png' in frames for origin in seen):
        raise ValueError('Missing live tools or camera views')
    for name in frames:
        with Image.open(folder/name) as frame:
            lo, hi = frame.convert('L').getextrema()
            if frame.format != 'PNG' or min(frame.size)<540 or hi-lo<32:
                raise ValueError('Incomplete capture '+name)
    print(f'{len(seen)} tools and {len(frames)} views passed with shared materials and ground contact')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('log', type=Path)
    parser.add_argument('--before',type=Path)
    args = parser.parse_args()
    check(args.folder,args.log,args.before)
