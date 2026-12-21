"""Fit rock masses only inside closed map outlines, including those shared across a screen rim."""
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import random

import numpy as np

from export_import_bundle import label_components, read_index_png
from export_landforms import distance, reached_mask

W,H = 600,400


def neighbours(screens):
    """Group the contiguous rock sheets. Empty cells in a group's box remain open to the exterior."""
    todo = set(screens)
    while todo:
        start = min(todo)
        queue = [start]
        group = {}
        while queue:
            n = queue.pop()
            if n not in todo:
                continue
            todo.remove(n)
            s = group[n] = screens[n]
            for k in (n-1,n+1,n-32,n+32):
                if k in todo and screens[k]['sheet']==s['sheet'] and abs(screens[k]['col']-s['col'])<=1:
                    queue.append(k)
        yield group


def sealed_rock(hard,rock,protected):
    """Flood from outside and from known entries. Never rely on a movable sprite to close a gap."""
    labels,count = label_components(~hard)
    outside = np.zeros(count+1,bool)
    outside[labels[[0,-1],:]] = True
    outside[labels[:,[0,-1]]] = True
    outside[labels[protected]] = True
    outside[0] = True
    areas = np.bincount(labels.ravel(),minlength=count+1)
    covered = np.bincount(labels[rock],minlength=count+1)
    selected = ~outside & (covered>=450) & (covered>=areas*.21)
    return selected[labels]


def masks(repo, screens, collision, actors, destinations, tile_ids, components):
    x0 = min(s['col'] for s in screens.values())
    y0 = min(s['row'] for s in screens.values())
    cols = max(s['col'] for s in screens.values())+1-x0
    rows = max(s['row'] for s in screens.values())+1-y0
    hard = np.zeros((rows*H,cols*W),bool)
    rock = np.zeros_like(hard)
    access = np.ones_like(hard)
    free = np.ones_like(hard)
    boxes = {}
    for n,s in screens.items():
        x,y = (s['col']-x0)*W,(s['row']-y0)*H
        boxes[n] = x,y
        window = np.s_[y:y+H,x:x+W]
        sid = s['id']
        for kind in ('solid','low'):
            for a,b,c,d in collision[sid][kind]:
                hard[y+b:y+d,x+a:x+c] = True
        base = repo/'tools/dinkex/out'
        source = json.loads((base/f'screens/{sid}.json').read_text())
        for t in source['tiles']:
            if t['num'] in tile_ids:
                i,j = x+50*t['col'],y+50*t['row']
                rock[j:j+50,i:i+50] = True
        codes = read_index_png(base/source['hardness']['image'])
        reached,_ = reached_mask(sid,codes,components.get(sid,[]))
        access[window] = reached | (codes==200)
    # Protect entries after filling every window. A point near a seam may
    # also exclude part of the adjacent screen.
    for n,(x,y) in boxes.items():
        for i,j in destinations[n]:
            if x+i+5>=0 and y+j+5>=0:
                access[max(0,y+j-5):y+j+6,max(0,x+i-5):x+i+6] = True
        for p in actors[n]:
            i,j = x+p['map_x'],y+p['map_y']
            if (p['script'] or p['is_warp']) and i+2>=0 and j+2>=0:
                access[max(0,j-2):j+3,max(0,i-2):i+3] = True
            # Leave scenery in place, including trees rooted in isolated pockets.
            radius = 32 if p['script'] or p['is_warp'] else (21 if 'tree' in p['class_id'] else 10)
            if i+radius>=0 and j+radius>=0:
                free[max(0,j-radius):j+radius+1,max(0,i-radius):i+radius+1] = False
    inside = sealed_rock(hard,rock,access)
    return inside & free, rock, boxes


def terrain_inputs(repo,screens,collision,placements):
    repo = Path(repo)
    classes = json.loads((repo/'DinkRemasterUE/Content/Dink/Data/Environment/ground_classes.json').read_text())['screens']
    selected = {n:s for n,s in screens.items() if not s.get('excluded') and not s['indoor']
                and 'rock_mass' in classes.get(str(n),{}).get('classes',{})}
    actors,destinations = defaultdict(list),defaultdict(list)
    for p in placements:
        actors[p['screen']].append(p)
    for w in json.loads((repo/'DinkRemasterUE/ImportData/warps.json').read_text())['warps']:
        if w['dst_valid']:
            destinations[w['dst_screen']].append((w['dst_x'],w['dst_y']))
    with (repo/'tools/data/tile_classes.csv').open() as f:
        terrain = {int(r['tile_num']):r['terrain'] for r in csv.DictReader(f)}
    ids = {k for k,v in terrain.items() if v=='rock_mass'}

    # Some northern caps occupy only the grassy edge of the painted tile.
    # Continue onto the next sheet cell only where the two tile edges meet.
    def rim(n, ground):
        sid = screens[n]['id']
        data = json.loads((repo/f'tools/dinkex/out/screens/{sid}.json').read_text())
        return {(t['col'],t['row']) for t in data['tiles'] if terrain.get(t['num'])==ground}

    for n,s in list(selected.items()):
        edge = rim(n,'rock_mass')
        for k,dx,dy in ((n-1,-1,0),(n+1,1,0),(n-32,0,-1),(n+32,0,1)):
            other = screens.get(k)
            if not other or k in selected or other.get('excluded') or other['indoor']:
                continue
            if s['sheet']!=other['sheet'] or s['col']+dx!=other['col'] or s['row']+dy!=other['row']:
                continue
            if 'grass_rocky' not in classes.get(str(k),{}).get('classes',{}):
                continue
            if any((x+11*dx,y+7*dy) in edge for x,y in rim(k,'grass_rocky')):
                selected[k] = other
    components = json.loads((repo/'tools/analyse/out/connectivity.json').read_text())['components']
    for group in neighbours(selected):
        yield group,masks(repo,group,collision,actors,destinations,ids,components)


def minimum_scale(group):
    """Shortest world metre distance per map pixel, allowing for shear as well as stretching."""
    scales = []
    for row in group.values():
        nw,ne,sw,se = (np.asarray(row['corners'][k]) for k in ('nw','ne','sw','se'))
        for dx in (ne-nw,se-sw):
            for dy in (sw-nw,se-ne):
                scales.append(np.linalg.svd(np.stack([dx/W,dy/H]),compute_uv=False)[-1])
    return float(min(scales))


def centres(mask,seed):
    """Pack larger peaks first. Cover the spaces between them with smaller stones."""
    rows,cols = mask.shape
    # Use a finer lattice for the two narrow bands along the snow ledges.
    cell = 2 if mask.sum()<7500 else 5
    down = mask.reshape(rows//cell,cell,cols//cell,cell).all(axis=(1,3))
    # The distance to the nearest non-interior cell overestimates Euclidean
    # distance by at most 8.24% on this stencil. Also subtract a cell diagonal.
    clear = distance(np.pad(~down,1,constant_values=True),25)[1:-1,1:-1]
    radius = np.minimum(71.,(clear*.92-1.42)*cell)
    y,x = np.nonzero(radius>=6)
    sizes = radius[y,x]
    rng = np.random.default_rng(seed)
    score = sizes*rng.uniform(.82,1.12,len(sizes))
    x,y = x*cell+cell//2,y*cell+cell//2
    order = np.argsort(-score,kind='stable')
    for idx in order:
        r = sizes[idx]
        if r < 6:
            continue
        yield int(x[idx]),int(y[idx]),float(r)
        sizes[np.hypot(x-x[idx],y-y[idx]) < np.where(sizes>15.,.56,.69)*(r+sizes)] = 0


def outcrops(repo,screens,collision,placements):
    models = json.loads((Path(__file__).resolve().parents[1]/'SourceAssets/Art/PhotorealPass/Outcrops/manifest.json').read_text())['modules']
    result = defaultdict(list)
    for group,(mask,_,boxes) in terrain_inputs(repo,screens,collision,placements):
        if not mask.any():
            continue
        seed = 84031+min(group)
        rng = random.Random(seed)
        strike = rng.uniform(-38.,38.)
        scatter = random.Random(seed+619)
        previous = []
        scale = minimum_scale(group)
        owners = {(x//W,y//H):n for n,(x,y) in boxes.items()}
        for i,(x,y,radius) in enumerate(centres(mask,seed)):
            n = owners[x//W,y//H]
            span = radius*scale
            if i==0 and span>1.45:
                model = rng.choice(models[:3])
            elif span>1.32:
                model = rng.choice(models[:5])
            else:
                model = rng.choice(models[3:])
            if any(m is model and math.hypot(x-u,y-v)<1.25*(radius+r) for u,v,r,m in previous):
                pool = models[:5] if span>1.32 else models[3:]
                model = scatter.choice([m for m in pool if m is not model])
            previous.append((x,y,radius,model))
            width,depth,_ = model['dimensions_m']
            ratio = rng.uniform(.64,.94)
            # Use the circumscribed disc, including after yaw. Roots extend
            # below the local maximum so the sloped sides cannot float.
            sx = 2*span/math.hypot(width,depth*ratio)
            sy = sx*ratio
            sz = sx*(.78 if i==0 else rng.uniform(.41,.69))
            yaw = strike + rng.choice([0,180]) + rng.uniform(-30,30)
            if span<1.45:
                yaw += scatter.uniform(-85.,85.)
                sz *= scatter.uniform(.64,1.22)
            result[n].append(dict(mesh='/Game/Dink/Photoreal/Structures/'+model['name'],
                                  px=[x%W,y%H],offset_cm=[0.,0.,round(-10*span,2)],
                                  yaw=round(yaw,3),scale=[round(v,5) for v in (sx,sy,sz)]))
    return result
