"""Follow the solid pixels at the gravel foot of the two mainland cliff sheets."""
import json
import math
from pathlib import Path
import random

import numpy as np


def traces(tiles, solids, avoid):
    """Return continuous horizontal runs. A gap in the original wall remains an opening."""
    hard = np.zeros((400,600),bool)
    for x,y,u,v in solids:
        hard[y:v,x:u] = True
    rows = {}
    for t in tiles:
        # Main sheet 6, bottom lip and path. Sheet 7 has a split level around a pass.
        if not (700 <= t['num'] <= 709 or 828 <= t['num'] <= 831 or 840 <= t['num'] <= 843):
            continue
        x,y = t['col']*50,t['row']*50
        points = rows.setdefault(y,{})
        for i in range(x,x+50):
            hits = np.flatnonzero(hard[y:y+50,i])
            if not len(hits) or hits[-1]-hits[0]>14:
                continue
            j = int(hits[len(hits)//2])+y
            if any((i-ax)**2+(j-ay)**2 < r*r for ax,ay,r in avoid):
                continue
            points[i] = j
    for y in sorted(rows):
        run = []
        for x,j in sorted(rows[y].items()):
            if run and (x!=run[-1][0]+1 or abs(j-run[-1][1])>4):
                yield run
                run = []
            run.append((x,j))
        if run:
            yield run


def ledges(repo, screens, collisions, placements, world):
    groups = {}
    for n,s in sorted(screens.items()):
        if s.get('excluded') or s['indoor'] or s['kind'] in ('dungeon','settlement','interior'):
            continue
        tiles = json.loads((Path(repo)/f"tools/dinkex/out/screens/SCR_{n:03d}.json").read_text())['tiles']
        if not any(t['num']//128 in (5,6) for t in tiles):
            continue
        avoid = [(p['map_x'],p['map_y'],55 if p['is_warp'] or p['class_id']=='ground_hole_dark' else 34)
                 for p in placements if p['screen']==n and (p['script'] or p['is_warp'])]
        runs = traces(tiles,collisions[f'SCR_{n:03d}']['solid'],avoid)
        rng = random.Random(26481+n)
        pieces = []
        for run in runs:
            i = 0 if run[0][0] == 0 else 3
            last = len(run)-1 if run[-1][0] == 599 else len(run)-4
            while last-i >= 6:
                j = min(last,i+rng.randint(10,28))
                if last-j<6:
                    j = last
                x,y = run[(i+j)//2]
                a,b = world(n,run[i]),world(n,run[j])
                length = math.dist(a,b)
                yaw = math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))
                # Taper the ledge into natural channels and vary the hard beds together.
                end = min(i if run[0][0] else 80,last-j if run[-1][0]!=599 else 80)
                weather = .62+.41*math.cos(.034*x+n)+.24*math.sin(.102*x+3*n)
                height = max(.16,weather*rng.uniform(.73,1.27)*min(1.,.42+end*.025))
                height = min(height,1.20)

                def rock(at, span, depth, rise, heading, burial):
                    part = rng.randrange(1,6)
                    pieces.append(dict(mesh=f'/Game/Dink/Photoreal/Structures/SM_Escarpment_{part:02d}_PR',
                                       px=list(at),offset_cm=[0.,0.,-burial],yaw=round(heading,3),
                                       scale=[round(span/1.68,4),round(depth,4),round(rise,4)]))

                # A projecting shelf erodes into flat slabs, then into short scree.
                # Keep each exposed crown on the hard trace and break up the rhythm.
                rock((x,y),length*rng.uniform(.82,1.22),rng.uniform(.94,1.34),height,
                     yaw+rng.uniform(-6.,6.),rng.randrange(6,15))
                if height > .72 and rng.random() < .71:
                    at = run[rng.randint(i,j)]
                    rock(at,rng.uniform(.57,1.31),rng.uniform(1.29,1.91),
                         height*rng.uniform(.26,.54),yaw+rng.uniform(-32.,32.),7)
                i = j
        if pieces:
            groups[n] = pieces
    return groups
