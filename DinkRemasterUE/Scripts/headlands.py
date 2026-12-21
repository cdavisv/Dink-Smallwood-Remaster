"""Fit the seaward faces of mainland headlands to the installed terrain."""
from collections import defaultdict
import json
import math
from pathlib import Path
import sys

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'Scripts'))
from export_landforms import installed_grids

# Clockwise from the north-west corner. Leave the beaches open where a
# bank meets the original water fill. The limits below are in map pixels.
SIDES = {
    117:'N', 120:'NEW', 144:'NW', 145:'NE', 149:'W', 150:'N', 151:'N', 153:'NE', 176:'W',
    178:'N', 179:'N', 180:'N', 186:'N', 187:'N', 188:'NE', 208:'W', 220:'E',
    237:'NW', 238:'N', 239:'N', 253:'NE', 269:'W', 286:'N', 287:'N', 288:'NE',
    298:'NW', 299:'NES', 301:'W', 320:'E', 333:'W', 363:'NW', 364:'N', 395:'W',
    425:'N', 426:'N', 736:'E', 765:'S', 766:'S', 767:'S', 768:'ES',
}
LIMITS = {(117,'N'):(70,550), (298,'N'):(0,300), (298,'W'):(160,400), (320,'E'):(0,130),
          (425,'N'):(120,600), (736,'E'):(180,400), (765,'S'):(0,280)}
CORNERS = ('nw','ne','se','sw','nw')


# Broken stone on the three empty, inaccessible pieces of coast. Map
# coordinates, radius in metres, bearing in degrees and height above sea.
# Leave gaps for the strips of sand and the shallow southern coves.
SHOALS = {
    117: [
        (73,42,3.3,71,1.42), (54,26,1.5,66,.49), (83,80,2.2,73,.86),
        (92,166,2.8,31,1.19), (71,154,1.8,64,.76),
        (110,278,4.9,53,2.53), (85,282,4.3,65,1.84), (68,307,2.8,33,1.28),
        (44,333,1.6,78,.51), (125,309,3.1,14,1.5), (167,311,1.7,21,.46),
        (224,302,2.3,165,.76), (243,297,1.5,177,.66),
        (402,298,3.1,-7,1.36), (442,284,4.4,-20,2.14), (476,310,3.8,-8,1.43),
        (510,282,5.1,137,1.88), (549,273,3.7,-21,1.24), (572,257,1.8,161,.61),
        (521,237,2.5,-69,.84), (500,199,1.5,-7,.93),
        (514,82,3.8,61,1.72), (542,98,2.6,59,.71), (500,44,2.9,45,1.43)],
    298: [
        (11,181,2.1,85,.94), (38,211,3.4,14,1.29), (71,220,2.4,-17,.95),
        (49,238,1.7,70,.44), (122,208,3.5,-8,1.68), (149,206,2.3,71,1.22),
        (180,201,2.4,101,.68), (165,178,2.5,119,.74),
        (169,111,3.2,148,1.48), (182,124,2.7,160,1.03), (207,118,1.7,67,.52),
        (258,96,3.3,-44,1.55), (274,76,2.4,101,.94), (299,98,1.7,87,.49),
        (269,22,3.9,110,1.62), (296,11,2.1,80,.81)],
    299: [
        (29,8,4.9,34,2.12), (5,56,3.7,71,1.34), (45,36,2.2,79,1.54),
        (17,106,2.4,51,.84), (4,215,3.6,129,1.04), (30,231,2.6,141,1.35),
        (33,365,5.1,109,2.22), (4,339,3.2,102,1.22), (66,386,3.2,176,1.63),
        (89,377,2.4,-51,1.21), (381,21,3.6,22,1.92), (407,17,2.1,-64,1.24),
        (574,272,4.4,91,1.82), (568,310,2.6,152,1.47), (593,248,2.7,99,1.15)],
}


# Short, disconnected runs of shallow fragments. Endpoints, count and
# drift width (map pixels), then the largest radius (metres).
SHINGLE = {
    117: [
        (77,18,93,108,10,13,1.36), (85,152,101,200,8,12,1.28),
        (98,235,79,305,12,18,1.61), (95,307,196,296,14,12,1.73),
        (216,299,277,309,7,13,1.13), (348,299,436,283,12,19,1.46),
        (474,312,552,278,10,14,1.72), (521,258,507,169,9,11,1.31),
        (521,101,512,23,10,19,1.31)],
    298: [
        (19,213,70,228,12,13,1.29), (101,208,167,222,16,16,1.58),
        (166,209,174,155,10,10,1.01), (159,117,207,106,12,17,1.37),
        (233,115,271,97,13,16,1.12), (271,70,266,3,16,10,1.09)],
    299: [
        (3,49,11,136,14,13,1.29), (2,173,15,251,10,15,1.35),
        (20,313,1,396,14,15,1.57), (61,389,100,395,6,10,1.09)],
}


def edge(corners,side):
    i = 'NESW'.index(side)
    return tuple(tuple(corners[k]) for k in CORNERS[i:i+2])


def sites(root=ROOT):
    screens = json.loads((root/'ImportData/screens.json').read_text())['screens']
    mainland = {s['screen']:s['corners'] for s in screens if s['sheet']=='mainland'}
    for screen in screens:
        if screen['screen'] in SHOALS and screen['reached']:
            raise ValueError('Review the offshore rocks before opening this screen to the player')
    boundary = {edge(c,side) for c in mainland.values() for side in 'NESW'}
    grid = installed_grids(root/'Content/Dink/Data/Environment')
    ends = defaultdict(list)
    rows = {}
    for n,sides in SIDES.items():
        rock = 'MI_Outcrop_Lichen'
        snow = n in (120,149,150,151,153)
        if snow or n>=736:
            rock = 'MI_Outcrop_Granite'
        elif n in (178,179,180,286,287,288,298,425,426):
            rock = 'MI_Escarpment_Sandstone'
        info = dict(corners=mainland[n],bed_mm=np.rint(1000*grid[n]).astype(int).tolist(),
                    materials=([rock,'MI_Env_Terrain_Snow'] if snow else [rock]),edges=[])
        if n in SHOALS:
            info['shoals'] = SHOALS[n]
            info['shingle'] = SHINGLE[n]
        rows[n] = info
        for side in sides:
            a,b = edge(mainland[n],side)
            if (b,a) in boundary:
                raise ValueError(f'{n}{side} borders another screen')
            length = 600 if side in 'NS' else 400
            lo,hi = LIMITS.get((n,side),(0,length))
            # Blender Y increases northwards.
            normal = [(b[1]-a[1])/math.dist(a,b), (b[0]-a[0])/math.dist(a,b)]
            # The original reachable area touches these five sides or
            # comes within 24 px. On them keep the whole lip seaward.
            safe = n in (286,287,288,765)
            row = dict(side=side,lo=lo,hi=hi,normal=normal,walk_edge=safe)
            info['edges'].append(row)
            if lo==0:
                ends[a].append((row,'start'))
            if hi==length:
                ends[b].append((row,'end'))
    for point,entries in ends.items():
        if len(entries)==1:
            continue
        (a,k),(b,l) = entries
        # Unite the two lips at the bisector, including the inside corners.
        # The fit digest includes these floats. Keep the sum of squares in a
        # fixed order across BLAS builds, including those with fused dot products.
        x, y = (u + v for u, v in zip(a['normal'], b['normal']))
        length = math.sqrt(x*x + y*y)
        a[k] = b[l] = [x / length, y / length]
        if a['walk_edge'] or b['walk_edge']:
            a[k+'_low'] = b[l+'_low'] = True
    return rows


if __name__=='__main__':
    rows = sites()
    out = ROOT/'Saved/Headlands/fit.json'
    out.parent.mkdir(exist_ok=True,parents=True)
    out.write_text(json.dumps(rows,sort_keys=True))
    print(len(rows),'screens,',sum(len(info['edges']) for info in rows.values()),'coastal edges')
