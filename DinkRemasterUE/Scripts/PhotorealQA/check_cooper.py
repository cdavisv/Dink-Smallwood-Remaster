"""Check the scripted smash on 60, its saved picture and the room instance on 193."""
import argparse
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
INTACT = '/Game/Dink/Props/Stonebrook/PhotorealBarrelV1/SM_Barrel_Oak_01.SM_Barrel_Oak_01'
BROKEN = '/Game/Dink/Props/Stonebrook/Cooper/SM_Barrel_Smashed_PR.SM_Barrel_Smashed_PR'
SLOTS = {'MI_S440_WorkedOak', 'MI_S440_CutEnds', 'MI_S440_WornIron'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def scene(folder, name, screen):
    data = (folder/(name+'.jsonl')).read_text(encoding='utf-8-sig').splitlines()
    row = json.loads(data[-1])
    require(row['screen']==screen, f'Wrong screen in {name}')
    return row['prims']


def check(folder, log):
    events = log.read_text(errors='replace')
    for flag in ('Error: ', 'Fatal error:', 'missing usage flag', 'Failed to compile Material', 'missing mesh /Game/'):
        require(flag not in events, 'Inspect capture log for '+flag)
    require('dink.Run bar-sh hit S060_P08' in events, 'Missing scripted hit')
    views = [Path(line).name for line in Path(__file__).with_name('cooper.txt').read_text().splitlines()
             if line.startswith('shot ')]
    for name in views:
        with Image.open(folder/name) as im:
            require(im.format=='PNG' and min(im.size)>=540, 'Incomplete capture '+name)
            im.verify()

    whole,drop,saved = [scene(folder,name,60) for name in ('whole','drop','saved')]
    intact, = [p for p in whole if p['o']=='S060_P08']
    require(intact['mesh']==INTACT and intact['t']==16648,'Check intact barrel')
    require(not any(p['o']=='S060_P08' for p in drop),'Smash did not hide the actor')
    require(any(p['mesh'].endswith('.SM_Heart_Red_PR') for p in drop),'Missing small heart')
    for neighbor in ('S060_P09','S060_P10'):
        for rows in (whole,drop,saved):
            item, = [p for p in rows if p['o']==neighbor]
            require(item['mesh']==INTACT,'Changed neighbouring barrel '+neighbor)
    burst, = [p for p in saved if p['o']=='S060_P08']
    require(burst['c']=='StaticMeshComponent','Lost the saved actor')
    room, = [p for p in scene(folder,'room',193) if p['mesh'].endswith('.SM_Barrel_Smashed_PR')]
    require(room['c']=='InstancedStaticMeshComponent' and room['inst']==1 and
            room['cn'].startswith('FamilyArt_Decor_173_06_'),'Expected one 173/6 room instance')
    for item,low,high in [(burst,(247920.9,-160086.7,46.),(248113.3,-159894.9,55.5)),
                          (room,(-161692.5,431336.4,0.),(-161467.5,431561.1,9.6))]:
        require(item['mesh']==BROKEN and 0<item['t']<=6000,'Unexpected broken barrel')
        require(not item.get('default') and {m['m'].split('.')[-1] for m in item['mats']}==SLOTS,
                'Check the wood, end grain and iron slots')
        for key,point in [('min',low),('max',high)]:
            require(max(abs(a-b) for a,b in zip(item[key],point))<.2,'Bounds changed on '+item['cn'])
    print(f'{len(views)} views, scripted heart, saved debris, adjacent barrels and room instance verified')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/Cooper')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log)
