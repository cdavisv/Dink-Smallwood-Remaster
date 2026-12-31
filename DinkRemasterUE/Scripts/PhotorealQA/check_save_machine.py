"""Verify the installed machines, the two pulse sequences and the menu route."""
import argparse
import json
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(folder, log):
    sites = [p for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']
             if p['seq']==449]
    require(len(sites)==10, 'Reconcile the route with the original placements')
    frames = []

    def picture(name):
        frames.append(name)
        with Image.open(folder/(name+'.png')) as image:
            require(image.size==(1280,720),f'Wrong resolution in {name}')
            rgb = np.array(image.convert('RGB'),dtype=np.int16)
            require(rgb[170:540,340:940].std()>5,f'Check visibility in {name}')
            return rgb

    for p in sites:
        n = p['screen']
        scene = json.loads((folder/f's{n}.jsonl').read_text())
        require(scene['screen']==n,f'Wrong landing on {n}')
        machines = [m for m in scene['prims'] if m['mesh'].endswith('.SM_Save_Machine_PR')]
        require(len(machines)==1 and machines[0]['o']==p['id'],f'Wrong machine on {n}')
        machine = machines[0]
        require(machine['mats'][0]['b'].endswith('.M_Struct_Baked_SavePulse'),f'Missing pulse on {n}')
        require(abs(machine['max'][2]-machine['min'][2]-99.4)<.4,f'Wrong scale on {n}')
        picture(f'play{n}')
        picture(f'machine{n}')
    for n in (37,408):
        picture(f'profile{n}')
        reds = []
        for k in range(12):
            rgb = picture(f'pulse{n}_{k:02d}')[165:530,325:960]
            reds.append(rgb[:,:,0]-np.maximum(rgb[:,:,1],rgb[:,:,2]))
        # Frame delivery varies with the GPU. Test for a broad change in
        # red confined to the machine, without assuming a fixed start phase.
        peak = np.max(reds,axis=0)
        pulse = (peak>90)&((peak-np.min(reds,axis=0))>45)
        count = np.count_nonzero(pulse)
        require(2500<count<65000,f'Weak or full-screen pulse on {n} ({count} pixels)')
        print(f'Screen {n} has {count} pulsing red pixels')
    for label in ('plan408','inlay408','lod1_408','lod2_408'):
        picture(label)
    matches = list((folder/'dialogue').glob('*_menu_Save_your_game*.png'))
    require(len(matches)==1,'Expected the savebot menu in the story captures')
    menu = picture('dialogue/'+matches[0].stem)
    leave = picture('leave')
    require(np.count_nonzero(abs(menu-leave)>35)>5000,'No menu transition')
    output = log.read_text(errors='replace')
    require('dink.Run savebot.talk sprite' in output and 'dink.Choose: ok' in output,
            'The savebot dialogue did not run or could not close')
    require('menu 1. Save your game' in output and 'menu 2. Leave the strange machine' in output,
            'Unexpected menu contents')
    require('Failed to compile Material' not in output,'Check shader errors')
    print(f'{len(sites)} origins and {len(frames)} captures checked')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path)
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    args = parser.parse_args()
    check(args.folder,args.log)
