"""Check live water-level placement, the yard path and the return from 438."""
import argparse
import json
import re
from pathlib import Path

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
ART = ROOT/'Content/Dink/Data/Art'


def require(ok, explanation):
    if not ok:
        raise ValueError(explanation)


def components(folder, key):
    scene = json.loads((folder/(key+'.jsonl')).read_text(encoding='utf-8-sig').splitlines()[-1])
    require(scene['screen'] == 471, key+' missed screen 471')
    return [p for p in scene['prims'] if p['a']=='StaticMeshActor']


def material(p, expected):
    names = [m['m'].split('.')[-1] for m in p['mats']]
    require(not p.get('default') and len(names)==1 and
            (names[0]==expected or re.fullmatch(rf'MID_{expected}_[0-9]+', names[0])),
            'Unexpected surface on '+p['mesh'])


def leaf_cover(image):
    # These fixed close views centre on the leaves below the horizon. The
    # original submerged plants left only ripples and reflections here.
    rgb = np.asarray(image.convert('RGB').resize((1280,720)), dtype=float)
    red,green,blue = rgb[270:505,535:739].transpose(2,0,1)
    return ((green>red*1.05) & (green>blue*1.35+9) & (green>60)).mean()


def check(folder, log):
    events = log.read_text(errors='replace')
    require('Error: ' not in events and 'Fatal error:' not in events, 'Check the capture log')
    require('field 471 replaces 104 visible tiles, collision retained' in events, 'Check landforms')
    require('Entered SCR_438' in events, 'Missing pond visit')
    field = json.loads((ART/'stonebrook_fields_471.json').read_text())
    rows = {r['mesh']:r for r in field['elements'] if 'SM_StreamPlant_' in r['mesh']}
    require(len(rows)==3, 'Expected three water plants')
    for key in ('field','return'):
        observed = [p for p in components(folder,key) if 'SM_StreamPlant_' in p['mesh']]
        require(len(observed)==3 and {p['mesh'] for p in observed}==rows.keys(), key+' lost a plant')
        for p in observed:
            row = rows[p['mesh']]
            material(p,'MI_Veg_GroundCover')
            low,high = np.asarray(p['min']),np.asarray(p['max'])
            require(abs(low[2]+3.)<.15 and 45 < high[2] < 100,
                    'Expected roots 6 cm beneath the water at +3 cm on '+row['name'])
            require(np.linalg.norm((low+high)[:2]*.5-row['world_cm'][:2])<.25,
                    'Moved away from original root at '+row['name'])
    lane, = [p for p in components(folder,'lane') if p['mesh'].endswith('.SM_Path_StreamBank_01')]
    material(lane,'MI_Env_Terrain_EarthLane')
    require(abs(lane['max'][2]-.4)<.08 and 50140. < lane['max'][1] < 50200. and
            abs(lane['min'][1]-49067.2)<.2, 'Check the door and bank ends of the track')
    shots = [Path(line.split()[-1]).name for line in Path(__file__).with_name('stream_plants.txt').read_text().splitlines()
             if line.startswith('shot ')]
    for name in shots:
        with Image.open(folder/name) as image:
            rgb = np.asarray(image.convert('RGB'))
            require(rgb.std()>7, name+' empty view')
            if name in ('shoot5.png','shoot6.png','shoot7.png','return.png'):
                require(leaf_cover(image)>.25, name+' missing leaves over the water')
    print(f'{len(shots)} views, three rooted plants on both visits and dry farm track')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/StreamPlants')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log)
