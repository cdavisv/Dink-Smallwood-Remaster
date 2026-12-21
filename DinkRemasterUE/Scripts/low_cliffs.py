"""Survey the mainland's small scarps on sheet 5, respecting both sides of each route."""
from collections import defaultdict
import csv
import json
import math
from pathlib import Path
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Scripts'))
import outcrops
from export_landforms import installed_grids
from remaster_paths import default_data_repo


def read(path):
    return json.loads(path.read_text())


def sites(root=ROOT,tilesets=(5,),sheets=('mainland',)):
    repo = default_data_repo(root)
    bundle = root/'ImportData'
    actors, destinations = defaultdict(list),defaultdict(list)
    for p in read(bundle/'placements.json')['placements']:
        actors[p['screen']].append(p)
    for w in read(bundle/'warps.json')['warps']:
        if w['dst_valid']:
            destinations[w['dst_screen']].append((w['dst_x'],w['dst_y']))
    collision = read(bundle/'collision.json')['screens']
    meta = read(repo/'tools/analyse/out/connectivity.json')['components']
    with (repo/'tools/data/tile_classes.csv').open() as f:
        ids = {int(t['tile_num']) for t in csv.DictReader(f)
               if t['terrain']=='cliff_face' and int(t['tileset']) in tilesets}
    screens = {}
    for row in read(bundle/'screens.json')['screens']:
        if row.get('excluded') or row['indoor'] or row['sheet'] not in sheets:
            continue
        source = read(repo/f"tools/dinkex/out/screens/{row['id']}.json")
        if any(t['num'] in ids for t in source['tiles']):
            screens[row['screen']] = row
    for group in outcrops.neighbours(screens):
        interior, paint, boxes = outcrops.masks(repo,group,collision,actors,destinations,ids,meta)
        # Include actors and entrances across a seam, even when the adjacent
        # screen has no cliffs. Keep their script space and all arrivals clear.
        for n,(x,y) in boxes.items():
            s = screens[n]
            window = np.s_[y:y+400,x:x+600]
            free = np.ones((400,600),bool)
            yy,xx = np.ogrid[:400,:600]
            for j in (-1,0,1):
                for i in (-1,0,1):
                    k = n+32*j+i
                    if (k-1)//32!=(n-1)//32+j:
                        continue
                    for p in actors[k]:
                        u,v = p['map_x']+600*i,p['map_y']+400*j
                        if not (-70<u<670 and -70<v<470):
                            continue
                        radius = 49 if p['is_warp'] or p['class_id']=='ground_hole_dark' else 33 if p['script'] else 18
                        free[(xx-u)**2+(yy-v)**2<=radius**2]=False
                    for u,v in destinations[k]:
                        free[(xx-u-600*i)**2+(yy-v-400*j)**2<=40**2]=False
            with Image.open(bundle/s['ground_mask']) as image:
                dry = np.asarray(image.resize((600,400),Image.Resampling.BILINEAR))[:,:,3] > 249
            with Image.open(bundle/s['ground_image']) as image:
                rgb = np.asarray(image.convert('RGB'),float)
            # Brown stone rather than grass on transition tiles.
            mineral = (rgb[:,:,0]>rgb[:,:,1]*1.06) | (rgb.mean(axis=2)<31.)
            yield n,s,paint[window],mineral,free & dry,interior[window]


def mean_field(mask,radius):
    a = np.pad(mask.astype(float), radius,mode='edge')
    p = np.pad(a.cumsum(0).cumsum(1),((1,0),(1,0)))
    k = 2*radius+1
    return (p[k:,k:]+p[:-k,:-k]-p[k:,:-k]-p[:-k,k:])/(k*k)


def fit(n, paint, mineral, free, pocket, *, scales=(29.,18.,10.,5.), grain=None, seam=None):
    """Fit the footprint of each stone. Only enclosed ground may take a high shoulder."""
    rand = np.random.default_rng(41937+n)
    core = mean_field(mineral,4)*paint
    support = mean_field(core,14)
    y,x = np.indices(core.shape)
    # Follow the local direction of the rock band, including its changes
    # in direction on the two corner tiles.
    dy,dx = np.gradient(mean_field(core,13))
    axis = .5*np.arctan2(mean_field(2*dx*dy,18),mean_field(dx*dx-dy*dy,18)) + math.pi*.5
    if grain is not None:
        # Use the geological grain for broad stone, keeping the waterline
        # and the outer transition from the painted shape.
        axis = np.where(support>.68,grain,axis)
    mask = free & (core>.30)
    sealed = pocket & free
    occupied = np.zeros_like(mask)
    shelves = []
    # Bias toward pockets of rock rather than an even pavement.
    noise = (np.sin(x*.067+y*.042+n)*.25+np.cos(x*.037-y*.056+n*.786)*.23)
    density = core*(.45+.55*support)*(1.+noise)
    if seam is not None:
        density *= seam
    budget = 2976
    phase = rand.uniform(-.25,.25)
    for rank,(pace,scale,threshold) in enumerate(zip((11,8,6,4),scales,(.27,.20,.12,.085))):
        oy,ox = rand.integers(0,pace,size=2)
        yy,xx = np.nonzero(mask[oy::pace,ox::pace])
        yy,xx = oy+yy*pace,ox+xx*pace
        score = density[yy,xx]*rand.uniform(.56,1.26,len(yy))*(1.+.41*sealed[yy,xx])
        for idx in np.argsort(-score,kind='stable'):
            if score[idx]<threshold or budget<16:
                break
            i,j = int(xx[idx]),int(yy[idx])
            if occupied[j,i]:
                continue
            a = scale*rand.uniform(.65,1.37)
            b = a*rand.uniform(.33,.74)
            ang = axis[j,i]+phase+rand.normal(0.,(.17,.24,.39,.78)[rank])
            c,s = math.cos(ang),math.sin(ang)
            if (min(i,599-i)<1.18*math.hypot(a*c,b*s)+1 or
                    min(j,399-j)<1.18*math.hypot(a*s,b*c)+1):
                continue
            radius = math.ceil(1.5*a)+2
            w = np.s_[max(0,j-radius):j+radius+1,max(0,i-radius):i+radius+1]
            u,v = x[w]-i,y[w]-j
            length = np.hypot((u*c+v*s)/a,(v*c-u*s)/b)
            face = length<1.
            if face.sum()<.91*math.pi*a*b or mask[w][face].mean()<.74 or occupied[w][face].mean()>.085:
                continue
            # The generator bounds every vertex by 1.17 times the ellipse.
            # Require clearance to the full projected hull, plus one pixel.
            hull = length<=1.18+1.5/b
            if not free[w][hull].all() or min(i,599-i,j,399-j)<3.:
                continue
            closed = sealed[w][hull].all() and min(i,599-i)>abs(a*c)*1.2+abs(b*s)*1.2+2 and min(j,399-j)>abs(a*s)*1.2+abs(b*c)*1.2+2
            rise = min(.052,a*.006)*rand.uniform(.61,1.)
            if closed:
                rise += min(a*.067,1.52)*rand.uniform(.43,1.)*(1.+.22*noise[j,i])
            # A near exposed lip has two rings. Bigger walls get a third
            # ring and a broken bedding seam just under the upper rim.
            rings = 3 if rise>.29 else 2
            count = (9,8,6,4)[rank]
            cost = count*rings*2
            if cost>budget:
                continue
            budget -= cost
            occupied[w][length<rand.uniform(.96,1.22)] = True
            shelves.append([i,j,round(a,3),round(b,3),round(float(ang),5),round(float(rise),4),
                            count,int(rand.integers(1000000))])
    return shelves


def survey(root=ROOT):
    grids = installed_grids(root/'Content/Dink/Data/Environment')
    rows = {}
    for n,s,*area in sites(root):
        stones = fit(n,*area)
        if not stones:
            raise ValueError(f'No shelves on {n}')
        grid = grids.get(n,np.zeros((41,61)))
        rows[n] = dict(corners=s['corners'],bed_mm=np.rint(grid*1000).astype(int).tolist(),stones=stones)
    return rows


if __name__=='__main__':
    rows = survey()
    target = ROOT/'Saved/LowCliffs/fit.json'
    target.parent.mkdir(exist_ok=True,parents=True)
    target.write_text(json.dumps(rows,separators=(',',':'))+'\n')
    for n,row in sorted(rows.items()):
        print(n,len(row['stones']),sum(a[5]>.052 for a in row['stones']),max(a[5] for a in row['stones']))
