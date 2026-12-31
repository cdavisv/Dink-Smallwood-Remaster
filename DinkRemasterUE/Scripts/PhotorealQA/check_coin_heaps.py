"""Check the four sequence 178 screens and both scripted gold pickups."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

from PIL import Image, ImageStat

ROOT = Path(__file__).resolve().parents[2]
MESH = {1:'Gold_Coin_PR', 2:'Gold_Coins_Few_PR', 4:'Gold_Pile_PR'}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(folder, log):
    sites = [p for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
             if p['seq']==178]
    require(Counter(p['frame'] for p in sites)=={1:8,2:1,4:15}, 'Check original coin counts')

    def scene(screen, prefix='s', removed=None):
        view = json.loads((folder/f'{prefix}{screen}.jsonl').read_text())
        require(view['screen']==screen,f'Wrong landing on {screen}')
        coins = [m for m in view['prims'] if '.SM_Gold_' in m['mesh']]
        expected = {p['id']:p['frame'] for p in sites if p['screen']==screen and p['id']!=removed}
        require(Counter(c['o'] for c in coins)==Counter(expected.keys()),f'Wrong pickups in {prefix}{screen}')
        for c in coins:
            key = c['o']
            frame = expected[key]
            material, = c['mats']
            parent = '.M_Struct_Baked' + ('_CoinEdges' if frame!=1 else '')
            require(c['mesh'].endswith('.SM_'+MESH[frame]) and c['t']=={1:768,2:1408,4:1500}[frame],
                    f'Unexpected mesh or triangle count at {key}')
            require(material['m'].endswith('.MI_'+MESH[frame]) and material['b'].endswith(parent),
                    f'Check stamped gold material at {key}')

    for screen in sorted({p['screen'] for p in sites}):
        scene(screen)
    scene(352,'after','S352_P35')
    scene(663,'after','S663_P16')
    output = log.read_text(errors='replace')
    require('Failed to compile Material' not in output,'Check shader errors')
    for script in ('lgold','sgold'):
        require(f'dink.Run {script}.touch sprite' in output,f'Missing {script} invocation')
    a,b,c,d = map(int,re.findall(r'LogDinkNarrative: Display: gold = (\d+)',output))
    require(50<=b-a<=74 and c==b and 2<=d-c<=11,f'Check gold changes {a,b,c,d}')
    route = Path(__file__).with_name('coin_heaps.txt').read_text()
    frames = re.findall(r'^shot <PROJECT>/Saved/CoinHeaps/(.+\.png)',route,re.M)
    require(len(frames)==len(set(frames))==19,'Check route captures')
    for name in frames:
        with Image.open(folder/name) as image:
            require(image.size==(1280,720),f'Wrong resolution in {name}')
            region = image.crop((340,170,940,540)).convert('L')
            require(ImageStat.Stat(region).stddev[0]>4,f'Check visibility in {name}')
    print(f'{len(sites)} gold placements, {len(frames)} captures, lgold +{b-a} and sgold +{d-c}')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log)
