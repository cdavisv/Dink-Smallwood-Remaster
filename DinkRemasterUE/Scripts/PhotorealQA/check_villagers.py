"""Verify the three dress variants and their idle motion in villagers.txt."""
import argparse
import json
from pathlib import Path

import numpy as np
from PIL import Image

PEOPLE = [('maiden','Blue','S004_P16'), ('maidenbrown','Brown','S410_P06'), ('maidenred','Red','S122_P09')]


def require(ok, message):
    if not ok:
        raise ValueError(message)


def check_cloth(image, name):
    # At 1280x720 the bottom stitch slopes down to the right.
    # The original patch occupied 50, 313 and 225 pixels indoors,
    # outdoors and in the waste respectively in the packaged build.
    cloth = image[420:544,438:810]
    y, x = np.ogrid[:cloth.shape[0], :cloth.shape[1]]
    neutral = (y >= x*.11) & (cloth.min(axis=2)>88) & (np.ptp(cloth, axis=2)<46)
    count = int(neutral.sum())
    require(count < 12, f'{name} pale patch below waist ({count} pixels)')
    if name in ('maidenbrown', 'maidenred'):
        # In both outdoor views the old belt bake put dark rectangles
        # on half the pleats. Compare the dark tail with the brighter
        # fabric in the same strip so an exposure change cancels out.
        strip = (y > x*.11) & (y <= 21+x*.11) & (x > 157)
        low, high = np.percentile(cloth[:,:,0][strip], [20, 85])
        require(low > .55*high, f'{name} dark blocks below waist ({low:.0f} vs {high:.0f})')
    return count


def check(directory, log):
    text = log.read_text(errors='replace')
    for problem in ('Error: ', 'Fatal error:', 'DINK CAL: no actor', 'Unknown command'):
        require(problem not in text, problem)
    for name, variant, origin in PEOPLE:
        scene = json.loads((directory / (name+'.jsonl')).read_text())
        require(scene['screen'] == int(origin[1:4]), name+' wrong room')
        actor, = [p for p in scene['prims'] if p['o'] == origin and '/SK_' in p['mesh']]
        mesh = 'SK_Maiden'+variant+'_Photoreal'
        require(actor['mesh'].endswith('/'+mesh+'.'+mesh), name+' wrong body')
        require(not actor.get('default') and all(not (m.get('default') or m.get('badtex')) for m in actor['mats']),
                name+' missing material or texture')
        expected = {'MI_Maiden'+variant+'_PR_'+s for s in ('Outfit','Skin','Hair')}
        expected.update(('MI_Maiden_PR_Eyes','MI_Maiden_PR_Gear'))
        require(len(actor['mats']) == 5 and {m['m'].split('.')[-1] for m in actor['mats']} == expected, name+' wrong costume')

        motion = []
        for tag in ('s','w','n','e','near','front','move0','move1','move2','move3'):
            with Image.open(directory / f'{name}-{tag}.png') as im:
                require(im.width >= 1280 and im.width*9 == im.height*16, name+' wrong resolution')
                frame = np.asarray(im.convert('RGB').resize((1280,720)))
            require(frame.std() > 10, name+' blank '+tag)
            if tag == 'near':
                count = check_cloth(frame, name)
            if tag.startswith('move'):
                motion.append(frame[100:600,530:765].astype(float))
        changes = [np.abs(motion[0]-frame).mean() for frame in motion[1:]]
        print(f'{origin} {variant}, pale patch pixels {count}, idle change {max(changes):.2f}')
        require(max(changes) > .4, name+' no visible idle motion')
    print('Checked three placed actors, six angles and four idle frames each.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory',type=Path)
    parser.add_argument('--log',type=Path)
    args = parser.parse_args()
    check(args.directory, args.log or args.directory/'run.log')
