"""Check the captured wells against the running world's instances and materials."""
import argparse
import json
from pathlib import Path

from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[2]
WELL = 'SM_Well_Stone_PR'
CAP = 'SM_Well_ShaftCap_PR'
SCREENS = {408,432,497,600,766}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(folder):
    art = ROOT/'Content/Dink/Data/Art'
    layouts = json.loads((art/'structure_sets.json').read_text())['screens']
    sites = {int(n) for n,screen in layouts.items() for house in screen['houses']
             if house['kind']=='well'}
    require(sites==SCREENS, f'Update the route for {sites}')
    for n in sorted(sites):
        scene = json.loads((folder/f's{n}.jsonl').read_text())
        require(scene['screen']==n, f'Wrong landing on {n}')
        def instance(name):
            matches = [p for p in scene['prims'] if p['mesh'].split('.')[-1]==name]
            require(len(matches)==1 and len(matches[0]['is'])==1, f'Expected one {name} on {n}')
            return matches[0]
        well, cap = instance(WELL), instance(CAP)
        slots = [slot['m'].split('.')[-1] for slot in well['mats']]
        require(slots==['MI_Struct_Fieldstone','MI_Struct_OakWeathered','MI_Struct_Rope',
                        'MI_Struct_FieldBoulder'], f'Wrong material on {n} {slots}')
        for axis in (0,1):
            def midpoint(p):
                return (p['min'][axis]+p['max'][axis])/2
            require(abs(midpoint(well)-midpoint(cap))<5, f'Shaft off center on {n}')
        require(abs(well['min'][2]+370-cap['min'][2])<.25, f'Wrong shaft depth on {n}')
    images = [f'{view}{n}' for n in sites for view in ('well','play')]
    images.extend(k+'408' for k in ('pail','drum','shaft','crank','rear','lod1_','lod2_'))
    for name in images:
        with Image.open(folder/(name+'.png')) as frame:
            require(frame.size==(1280,720), f'Unexpected resolution in {name}')
            center = frame.convert('L').crop((480,230,800,490))
            require(ImageStat.Stat(center).stddev[0]>10, f'Check visibility in {name}')
    print(f'{len(sites)} wells and shaft caps, {len(images)} frames. Inspect the rope and pail visually.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    check(parser.parse_args().folder)
