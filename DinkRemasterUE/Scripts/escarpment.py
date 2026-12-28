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


# Native lengths (metres) of the bedded ledges of SourceAssets/Art/PhotorealPass/Escarpment/build_escarpment.py and its talus groups.
LEDGE_MESHES = {.95: (4, 5), 1.68: (1, 2, 3), 2.8: (6, 7), 3.8: (8,)}
TALUS_MESHES = ('Talus_01', 'Talus_02', 'Talus_03')
MESH = '/Game/Dink/Photoreal/Structures/SM_Escarpment_%s_PR'
STRATUM_RISE = .14          # the thin beds on the rising ground above the trace stand at most this proud (scale of a 1 m bed)


def ledges(repo, screens, collisions, placements, world):
    """Bedded ledges of mixed length along the solid trace, with gaps, talus and thin beds cropping out of the face above.

    23 Dec 2026: the first pass laid one loaf per 1-3 m end to end, which read as a wall of sandbags. A run is now cut into
    ledges of 0.6 to 4 m (each drawn by the mesh whose native length is nearest, so none is stretched by more than a third),
    short gaps where the bed has broken out and slumped into talus, and a second, smaller bed stacked behind some of them.
    Everything still stands on the solid trace: the gaps are visual, the 1997 line still stops the player. Above the trace,
    where the ground rises, thin beds (at most 14 cm proud) crop out along the face as strata. Visual only."""
    import sys
    sys.path.insert(0, str(Path(repo)/'DinkRemasterUE/Scripts'))
    try:
        from export_landforms import installed_grids
        grids = installed_grids(Path(repo)/'DinkRemasterUE/Content/Dink/Data/Environment')
    except Exception:                                   # no installed landforms: no strata, the ledges alone
        grids = {}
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
        grid = grids.get(n)
        pieces = []
        hard = np.zeros((400,600),bool)
        for x,y,u,v in collisions[f'SCR_{n:03d}']['solid']:
            hard[y:v,x:u] = True
        solid = np.argwhere(hard)

        def ground(x, y):
            return float(grid[min(40,max(0,round(y/10))),min(60,max(0,round(x/10)))]) if grid is not None else 0.

        def put(name, at, span, native, depth, rise, heading, burial):
            # Whatever stands higher than a stratum keeps its pivot on a solid pixel: the scatter off the trace is a few
            # pixels at most, and the nearest solid pixel takes it back.
            at = (round(at[0],2),round(at[1],2))
            if (name in TALUS_MESHES or rise > STRATUM_RISE) and not hard[int(at[1]),int(at[0])]:
                k = int(np.argmin((solid[:,1]-at[0])**2+(solid[:,0]-at[1])**2))
                at = (int(solid[k,1])+.5,int(solid[k,0])+.5)
            pieces.append(dict(mesh=MESH%name,px=list(at),offset_cm=[0.,0.,-burial],yaw=round(heading,3),
                               scale=[round(span/native,4),round(depth,4),round(rise,4)]))

        def ledge(at, span, depth, rise, heading, burial):
            native = min(LEDGE_MESHES,key=lambda v:abs(v-span))
            put('%02d'%rng.choice(LEDGE_MESHES[native]),at,span,native,depth,rise,heading,burial)

        for run in runs:
            if len(run) < 14:
                continue
            a,b = world(n,run[0]),world(n,run[-1])
            mpp = math.dist(a,b)/max(1,len(run)-1) or .1          # metres per pixel along this run
            i = 0 if run[0][0] == 0 else 3
            last = len(run)-1 if run[-1][0] == 599 else len(run)-4
            gap_before = True
            while last-i >= 6:
                # a gap where the bed has broken out: never at a screen edge (the next screen's ledge meets this one), never twice
                edge = i < 40 and run[0][0] == 0 or last-i < 60 and run[-1][0] == 599
                if not gap_before and not edge and rng.random() < .24:
                    j = min(last,i+max(4,round(rng.uniform(.5,1.7)/mpp)))
                    gap_before = True
                    if rng.random() < .8:                              # its talus: slabs lying where they slid, on the trace
                        x,y = run[(i+j)//2]
                        put(rng.choice(TALUS_MESHES),(x+rng.uniform(-2,2),y+rng.uniform(0,2.5)),1.,1.,rng.uniform(.75,1.2),rng.uniform(.6,1.1),rng.uniform(0,360),rng.randrange(0,5))
                    i = j
                    continue
                gap_before = False
                want = rng.choice((.6,.9,.9,1.4,1.7,1.7,2.2,2.8,2.8,3.4,3.9))*rng.uniform(.85,1.15)
                j = min(last,i+max(5,round(want/mpp)))
                if last-j<6:
                    j = last
                x,y = run[(i+j)//2]
                a,b = world(n,run[i]),world(n,run[j])
                length = math.dist(a,b)
                yaw = math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))
                # Taper the ledge into natural channels and vary the hard beds together.
                end = min(i if run[0][0] else 80,last-j if run[-1][0]!=599 else 80)
                weather = .62+.41*math.cos(.034*x+n)+.24*math.sin(.102*x+3*n)
                height = max(.18,weather*rng.uniform(.73,1.27)*min(1.,.42+end*.025))
                height = min(height,1.20)
                # the ledge covers its stretch of the trace with a little to spare, turned a few degrees off the line
                ledge((x,y+rng.uniform(-1.5,1.5)),length*rng.uniform(.96,1.16),rng.uniform(.95,1.5),height,
                      yaw+rng.uniform(-7.,7.),rng.randrange(6,15))
                if height > .5 and length > 1.3 and rng.random() < .5:
                    # a second, shorter bed standing on the back of the first
                    k = rng.randint(i,j)
                    ledge((run[k][0],run[k][1]-rng.uniform(1.5,3.5)),length*rng.uniform(.35,.7),rng.uniform(.8,1.1),
                          min(1.45,height*rng.uniform(1.15,1.4)),yaw+rng.uniform(-10.,10.),rng.randrange(4,10))
                if rng.random() < .3:
                    # a fallen slab or two at the foot, still on the solid line
                    k = rng.randint(i,j)
                    put(rng.choice(TALUS_MESHES),(run[k][0],run[k][1]+rng.uniform(1.5,3.)),1.,1.,rng.uniform(.5,.85),rng.uniform(.45,.8),rng.uniform(0,360),rng.randrange(2,7))
                i = j
            # strata: thin beds cropping out of the rising ground above the trace, in one or two broken lines
            if grid is None:
                continue
            for lo,hi,chance in ((9,20,.5),(24,42,.34)):
                i = rng.randint(4,30)
                while i < len(run)-12:
                    want = rng.choice((1.4,1.7,2.4,2.8,3.4,3.8))
                    j = min(len(run)-1,i+max(6,round(want/mpp)))
                    x,y = run[(i+j)//2]
                    up = y-rng.uniform(lo,hi)
                    if rng.random() < chance and up > 4 and ground(x,up) > ground(x,y)+.12 and ground(x,up-6) >= ground(x,up) \
                            and not any((x-ax)**2+(up-ay)**2 < r*r for ax,ay,r in avoid):
                        a,b = world(n,run[i]),world(n,run[j])
                        ledge((x,up),math.dist(a,b)*rng.uniform(.8,1.05),rng.uniform(.9,1.6),rng.uniform(.07,.14),
                              math.degrees(math.atan2(b[1]-a[1],b[0]-a[0]))+rng.uniform(-9.,9.),rng.randrange(1,4))
                    i = j+rng.randint(6,40)
        if pieces:
            groups[n] = pieces
    return groups
