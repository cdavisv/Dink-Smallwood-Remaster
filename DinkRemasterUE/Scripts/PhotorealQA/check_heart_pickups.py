"""Check 15 placed hearts, both drops, three scripted rewards and the Windemere walk."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def extent(path, gold):
    # Measure the silhouette in a calibrated view. Ignore small sparkles,
    # scattered lights, the distant hearts and the moving ground shadow.
    with Image.open(path) as image:
        r,g,b = np.asarray(image.convert('RGB'),dtype=np.int16).transpose(2,0,1)
    mask = ((r-b>41)&(g-b>14)&(r>68)) if gold else ((r-g>55)&(r-b>46))
    region = mask[40:685,280:1000]
    # Measure the run of dense rows that includes the centre of the heart.
    # A torch or creature can appear above it in the distance.
    dense = region[:,210:510].sum(axis=1)>95
    dense = np.convolve(dense.astype(int),np.ones(9),mode='same')>=5
    rows = np.flatnonzero(dense)
    cols = np.flatnonzero(region[250:400,:].sum(axis=0)>38)
    require(len(rows)>140 and len(cols)>245,f'Hard to see the heart in {path.name}')
    runs = np.split(rows,np.flatnonzero(np.diff(rows)>1)+1)
    return int(cols[-1]-cols[0]+1),int(max(runs,key=len)[0])


def check(folder, log):
    route = Path(__file__).with_name('heart_pickups.txt').read_text()
    frames = re.findall(r'^shot <PROJECT>/Saved/HeartPickups/(.+\.png)',route,re.M)
    require(len(set(frames))==len(frames)==67,'Check capture names')
    for name in frames:
        with Image.open(folder/name) as image:
            require(image.size==(1280,720),f'Bad resolution in {name}')
            image.verify()
    sites = [p for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
             if p['seq'] in (52,53,54)]
    require(Counter(p['seq'] for p in sites)=={52:1,53:6,54:8},'Check original heart count')

    rest = {}

    def scene(name, screen, expected):
        view = json.loads((folder/(name+'.jsonl')).read_text())
        require(view['screen']==screen,f'Wrong screen in {name}')
        hearts = [p for p in view['prims'] if '.SM_Heart_' in p['mesh']]
        require(Counter(p['o'] for p in hearts)==Counter(expected.keys()),f'Wrong hearts in {name}')
        for p in hearts:
            if p['o']:
                bounds = p['min'] + p['max']
                require(rest.setdefault(p['o'],bounds)==bounds,f"Neighbour moved in {name}")
            seq = expected[p['o']]
            variant = 'Heart_Gold_PR' if seq==53 else 'Heart_Red_PR'
            mat, = p['mats']
            require(p['mesh'].endswith('.SM_'+variant) and mat['m'].endswith('.MI_'+variant)
                    and mat['b'].endswith('.M_Struct_Baked_HeartPulse'),f'Check heart art in {name}')
            width = p['max'][0]-p['min'][0]
            require(abs(width-(42.5 if seq==54 else 82.5))<2.0,f'Unexpected width {width} in {name}')

    for screen in sorted({p['screen'] for p in sites}):
        scene(f's{screen}',screen,{p['id']:p['seq'] for p in sites if p['screen']==screen})
    text = log.read_text(errors='replace')
    require('Failed to compile Material' not in text,'Check shader errors')
    for screen,key,script,hp,cap in [(101,'S101_P03','sheart',88,100),(106,'S106_P19','gheart',85,110),
                                     (190,'S190_P10','heart',100,100)]:
        scene(f'after{screen}',screen,{p['id']:p['seq'] for p in sites if p['screen']==screen and p['id']!=key})
        before,sep,after = text.partition(f'dink.Run {script}.touch sprite')
        require(sep,f'Missing {script} invocation')
        def facts(value):
            return re.findall(r'LogDinkNarrative: Display: (life(?:max)?) = (\d+)',value)
        require(facts(before)[-2:]==[('life','85'),('lifemax','100')] and
                facts(after)[:2]==[('life',str(hp)),('lifemax',str(cap))],f'Wrong {script} reward')
        def dimensions(view):
            data = json.loads((folder/f'{view}{screen}.jsonl').read_text())
            heart, = [p for p in data['prims'] if p['o']==key and '.SM_Heart_' in p['mesh']]
            return heart['max'][0]-heart['min'][0],heart['min'][2]
        initial,floor = dimensions('s')
        moving,base = dimensions('mid')
        require(abs(floor-base)<.5,f'Moving base at {key}')
        ratio = moving/initial
        require((1.0<ratio<=5.01) if script=='gheart' else (0<ratio<1.0),
                f'Wrong pickup scale during {script} ({ratio:.2f})')
        samples = [extent(folder/f'beat{screen}_{i:02}.png',screen==106) for i in range(12)]
        widths,tops = zip(*samples)
        print(f'{screen} pickup scale {ratio:.2f}, width {min(widths)}–{max(widths)} px, top moves {max(tops)-min(tops)} px')
        require(36<max(widths)-min(widths)<190 and 30<max(tops)-min(tops)<180,
                f'Missing pulse or unstable silhouette on {screen}')
        require(np.corrcoef(widths,tops)[0,1]>.65,f'The heart should descend as it widens on {screen}')
    scene('whole',60,{})
    scene('drop',60,{'':54})
    scene('slab',535,{})
    scene('gold',535,{'':53})
    scene('gone',535,{})
    require('script=gheart brain=6 map=86,371' in text and 'dink.WalkTo 86 371' in text and
            re.findall(r'lifemax = (\d+)',text)[-2:]==['999','1009'],'Windemere walk reward missing')
    print(f'{len(frames)} captures, {len(sites)} placements, two drops and four rewards checked')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log)
