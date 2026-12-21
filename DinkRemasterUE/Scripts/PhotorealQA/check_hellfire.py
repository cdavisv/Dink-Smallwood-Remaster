"""Verify hellfire.txt in the rendered game, including two real screen changes and both shaft warps."""
import argparse
from collections import Counter
import json
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
VIEWS = {
    85: 'entry back ledge cross above edge elbow seam arrive85 eastbound hole returned',
    86: 'west hall north milder east reverse south opposite far flank westbound arrive86 story14 story15',
    100: 'stone turn dragon totem bonca bones recess side near stop',
    254: 'exited shaft',
}


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check(directory, log):
    sets = json.loads((ROOT/'Content/Dink/Data/Art/structure_sets.json').read_text())['screens']
    lights = json.loads((ROOT/'Content/Dink/Data/Environment/environment.json').read_text())['indoor']['dungeon']
    checks = 0

    def image(name):
        with Image.open(directory/(name+'.png')) as im:
            a = np.array(im.convert('RGB'), dtype=np.float32)
        require(a.shape[1]>=960 and a.shape[0]>=540 and a.std()>6, name+' blank or too small')
        return a

    for n, group in VIEWS.items():
        expected = Counter(m['mesh'].split('/')[-1] for h in sets.get(str(n), {}).get('houses', [])
                           for m in h['modules'] if m['mesh'].split('/')[-1].startswith(
                               ('SM_Basalt_', 'SM_Lava_', 'SM_Veg_GrassPatch_', 'SM_Cave_Shale_')))
        for name in group.split():
            scene = json.loads((directory/(name+'.jsonl')).read_text().splitlines()[-1])
            require(scene['screen']==n, name+' wrong screen')
            meshes = Counter()
            for row in scene['prims']:
                key = row['mesh'].split('.')[-1]
                meshes[key] += row.get('inst', 1)
                require(not row.get('default'), name+' default material on '+key)
                if key.startswith(('SM_Basalt_', 'SM_Lava_')):
                    material = 'MI_Hellfire_Basalt' if key.startswith('SM_Basalt_') else 'M_Hellfire_Flow'
                    require([v['m'].split('.')[-1] for v in row['mats']]==[material], name+' wrong surface on '+key)
            for mesh, count in expected.items():
                require(meshes[mesh]==count, f'{name} expected {count} of {mesh}, saw {meshes[mesh]}')
            frame = image(name)
            sources = [a for a in scene['lights'] if a['at'][2]==86 and a['r']==lights['lava_radius_cm']
                       and a['i']>0 and not a['shadow'] and a['col'][0]>a['col'][1]*3]
            if n in (85,86,100):
                ground, = [v for v in scene['prims'] if v['mesh'].endswith(f'.SM_SCR_{n:03}_Visual')]
                origin = np.array(ground['min'][:2])
                extent = np.array(ground['max'][:2])-origin
                step = extent / [600,400]
            if n in (85,86):
                require(len(sources)==len(lights['lava_px'][str(n)]), name+' missing glow')
                for xy in lights['lava_px'][str(n)]:
                    at = origin + step*xy
                    require(any(np.linalg.norm(at-a['at'][:2])<.3 for a in sources), name+' misplaced glow')
                require(ground['mats'][0]['m'].split('.')[-1].startswith('MID_MI_Ground_'), name+' original glow still active')
                bed, = [v for v in scene['prims'] if v['mesh'].endswith(f'.SM_Lava_Flow_{n}')]
                require(bed['min'][:2]==ground['min'][:2] and bed['max'][:2]==ground['max'][:2], name+' displaced bed')
                require(meshes[f'SM_Lava_Flow_{n}']==1 and meshes['SM_Basalt_Vault']==6, name+' missing flow or roof')
                require(meshes['SM_Corpse_Soldier_PR']==int(n==86 and name!='story15'), name+' wrong story state')
                require(meshes['SM_Cave_Hole_PR']==int(n==85), name+' shaft')
                if name in ('entry','ledge'):
                    # Catch the old line of sunlight on the high wall and clipped white-hot liquid.
                    require((frame[:frame.shape[0]//4].min(2)>178).mean()<.01, name+' daylight above the columns')
                    require((frame.min(2)>185).mean()<.025, name+' blown highlights')
            else:
                require(not sources and not meshes['SM_Basalt_Vault'], name+' leaked lava room')
            if n==100:
                require(meshes['SM_Dragon_Corpse_PR']==1 and meshes['SM_Prop_Lantern_Hanging_01']==4, name+' alcove')
            if name=='stop':
                y = (scene['player'][1]-origin[1])/step[1]
                require(255<y<272, 'Dink did not stop at the original rock boundary')
            checks += 1

    image('S100_P34')
    image('lowS100_P34')
    a,b = image('crust'), image('current')
    # A fixed low camera catches animation within the stream, away from wall lights.
    lower = slice(a.shape[0]//2,None)
    delta = (np.max(np.abs(a[lower]-b[lower]), axis=2)>18).mean()
    require(.01<delta<.8, f'Unexpected area of changing lava {delta:.3f}')
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Fatal error:' not in text, 'Capture reported an error')
    require(text.count('DINK WALK: screen changed')==4 and text.count('DINK WALK: timed out')==1,
            'Expected four crossings and one blocked approach')
    for marker in ('dink.ScreenScripts 1','dink.Fact story 14','dink.Fact story 15'):
        require(marker in text, marker)
    print(f'Passed {checks} audit views, four crossings, the stone barrier and Milder story change. '
          f'{delta:.1%} of lower frame changed between flow samples.')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path, nargs='?', default=ROOT/'Saved/Hellfire')
    parser.add_argument('--log', type=Path, default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.directory, args.log)
