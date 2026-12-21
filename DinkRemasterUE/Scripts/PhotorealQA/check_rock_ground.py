"""Check the painted granite materials, shared shoreline and rendered close views."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0,str(ROOT/'Scripts/PhotorealQA'))
from ground_mask_seams import weights  # noqa: E402


def require(ok, message):
    if not ok:
        raise ValueError(message)


def compare(before, installed):
    for name in ('placements','warps','samples','collision','sprites'):
        require((before/f'{name}.json').read_bytes()==(installed/f'{name}.json').read_bytes(),name+' changed')
    old,new = [json.loads((p/'screens.json').read_text())['screens'] for p in (before,installed)]
    require(len(old)==len(new),'Changed screen count')
    changed = 0
    def rest(row):
        return {k:v for k,v in row.items() if k not in ('ground_mask_hash','ground_layers')}

    for a,b in zip(old,new):
        if a==b:
            continue
        require(rest(a)==rest(b),f"Non-terrain edit on {a['id']}")
        _,alpha = weights(before,a)
        _,after = weights(installed,b)
        require(np.array_equal(alpha,after),f"Changed water on {a['id']}")
        changed += 1
    print(f'{changed} updated terrain records, unchanged gameplay files and shore distances')


def check(folder, installed, survey=None):
    rows = json.loads((installed/'screens.json').read_text())['screens']
    classes = json.loads((ROOT/'Content/Dink/Data/Environment/ground_classes.json').read_text())['screens']
    expected = {int(k) for k,v in classes.items() if v['classes'].get('rock_mass')}
    require(len(expected)==76,'Unexpected number of rock screens')
    painted = set()
    for row in rows:
        n,sid = row['screen'],row['id']
        if 'GraniteScree' not in [m['name'] for m in row.get('ground_layers',[])]:
            continue
        layers,_ = weights(installed,row)
        texels = layers['GraniteScree']
        if 'rock_mass' in classes[str(n)]['classes'] and texels.max()>.5:
            painted.add(n)
        path = ROOT/'Content/Dink/_Generated/Screens'/sid/('MI_Ground_'+sid+'.uasset')
        asset = path.read_bytes()
        require(b'/Game/Dink/Materials/Environment/M_Env_Terrain' in asset,'Fallback ground on '+sid)
        for kind in ('BC','N','H','Macro','ORM'):
            ref = '/Game/Dink/Textures/Environment/T_Env_GraniteScree_'+kind
            require(ref.encode()+b'\0' in asset,'Missing '+kind+' on '+sid)
        with Image.open(installed/row['ground_mask']) as image:
            digest = hashlib.sha1(image.tobytes()+json.dumps(row['ground_layers'],sort_keys=True).encode()).hexdigest()
            require(row['ground_mask_hash']==digest,'Mask mismatch on '+sid)
    require(painted==expected,f'Missing granite on {sorted(expected-painted)}')
    route = Path(__file__).with_name('rock_ground.txt').read_text().splitlines()
    shots = [folder/Path(s).name for s in route if s.startswith('shot ')]
    for path in shots:
        with Image.open(path) as im:
            require(im.format=='PNG' and min(im.size)>=540, 'Incomplete capture '+path.name)
            im.verify()
    checked = set()
    for line in route:
        if line.startswith('dink.SceneAudit '):
            path = folder/Path(line).name
            scene = json.loads(path.read_text(encoding='utf-8-sig').splitlines()[-1])
            require(scene['screen']==int(path.stem),'Unexpected map in '+path.name)
            checked.add(scene['screen'])
    if survey:
        for n in sorted(expected-checked):
            scene = json.loads((survey/f'{n}.jsonl').read_text(encoding='utf-8-sig').splitlines()[-1])
            require(scene['screen']==n,f'Wrong survey location on {n}')
            with Image.open(survey/f'{n}.png') as im:
                im.verify()
            shots.append(survey/f'{n}.png')
    print(f'{len(shots)} captures, {len(painted)} rock screens with granite')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/RockGround')
    parser.add_argument('--before',type=Path,help='Pre-pass ImportData for a gameplay and shoreline comparison')
    parser.add_argument('--survey',type=Path,help='Supplementary survey by screen number')
    args = parser.parse_args()
    if args.before:
        compare(args.before,ROOT/'ImportData')
    check(args.folder,ROOT/'ImportData',args.survey)
