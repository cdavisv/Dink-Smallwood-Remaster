"""Validate pebble exports and optionally compare in-game placements on the survey route."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

from check_surf_clams import TERRAIN, components, fbx, require, silhouette

# Original stone count, original UE triangle count, bounds signature of the baked near stones.
BEDS = {
    'BeachPebbles_A': (4, 1158, '54dee156c58a1aa2'),
    'BeachPebbles_B': (7, 1509, '00c45e7123af8847'),
    'BeachPebbles_C': (10, 1616, 'c140b00a3ef9f928'),
    'BeachPebbles_D': (3, 779, 'bb7b627dcda86c68'),
    'Pebbles_A': (4, 1136, '47d42af1c75dc8b7'),
    'Pebbles_B': (7, 1594, '66451f5179432024'),
    'Pebbles_C': (10, 1740, '7175d9fe0a6e0f65'),
}
SITES = {154: (4,4,7), 164: (3,5,8), 244: (4,9,8), 727: (4,0,0,7),
         733: (0,8,8,0), 761: (9,0,0,9), 352: (5,0,0,5)}
ROUTE = Path(__file__).with_name('pebble_beds.txt')


def surface(g, bed, count):
    pos = np.asarray(g.first('Vertices').props[0]).reshape(-1,3)
    faces = np.array(g.first('PolygonVertexIndex').props[0]).reshape(-1,3)
    require(np.all(faces[:,:2]>=0) and np.all(faces[:,2]<0), 'Expected triangles')
    faces[:,2] = ~faces[:,2]
    require(len(faces)==count and np.array_equal(np.unique(faces),np.arange(len(pos))), 'Unexpected topology')
    layer = g.first('LayerElementUV')
    uv = np.asarray(layer.first('UV').props[0]).reshape(-1,2)
    uv = uv[np.array(layer.first('UVIndex').props[0])].reshape(-1,3,2)
    require(len(uv)==count and np.all((uv>=0)&(uv<=1)), 'Invalid atlas coordinates')
    require(np.all(np.abs(np.linalg.det(uv[:,1:]-uv[:,:1]))>1e-9), 'Collapsed UVs')
    require(np.max(np.ptp(uv,axis=1))<.2, 'Triangle crosses atlas islands')
    tri = pos[faces]
    normals = np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    require(np.min(np.linalg.norm(normals,axis=1))>1e-7, 'Collapsed triangle')
    boxes = []
    for ids in components(faces):
        points = pos[ids]
        boxes.append([*points.min(axis=0), *points.max(axis=0)])
        mask = np.isin(faces[:,0],ids)
        require(mask.sum()==2*len(ids)-4 and np.sum(normals[mask]*tri[mask,0])>0, 'Stone winding or topology')
        require(np.any((tri[mask,:,2]==0).all(axis=1)), 'Missing flat footprint')
    # Round to 0.01 mm so float representation changes do not hide an individual stone moving.
    fixed = np.rint(np.array(sorted(boxes))*1e5).astype('<i4')
    fingerprint = hashlib.sha256(fixed.tobytes()).hexdigest()[:16]
    require(len(boxes)==BEDS[bed][0] and fingerprint==BEDS[bed][2], bed+' stone extent or location changed')
    return tri


def exports(terrain=TERRAIN):
    rows = json.loads((terrain/'manifest.json').read_text())['scatter_meshes']
    counts = {}
    for bed in BEDS:
        name = 'SM_'+bed
        family = bed.rsplit('_',1)[0]
        row, = [r for r in rows if r['name']==name]
        local = json.loads((terrain/'Scatter'/f'scatter_{family}.json').read_text())
        export, = [r for r in local if r['name']==name]
        require(all(row.get(k)==v for k,v in export.items()) and row['material']=='MI_Scatter_'+family, name+' stale manifest or material')
        near, far = row['lod0_triangles'], row['lod1_triangles']
        require(0<far<=near*.45 and near<=1500, name+' budget')
        _, nodes = fbx.parse(terrain/row['fbx'])
        geos = sorted(next(n for n in nodes if n.name=='Objects').find('Geometry'),key=lambda g:g.props[1])
        require(len(geos)==2, name+' detail count')
        levels = []
        for i,g in enumerate(geos):
            require(g.props[1].startswith(f'{name}_LOD{i}'), name+' level order')
            levels.append(surface(g,bed,(near,far)[i]))
        # Fit the diagonal of the widest bed inside the projection.
        overlap = []
        for angle in range(4):
            for elevation in (12,40,90):
                a,b = [silhouette(tri*.68,angle*np.pi/4,np.deg2rad(elevation)) for tri in levels]
                overlap.append((a&b).sum()/(a|b).sum())
        print(f'{name} {near}/{far} triangles, minimum projected overlap {min(overlap):.1%}')
        require(min(overlap)>.90, name+' silhouette changed at distance')
        counts[bed] = near
    return counts


def instances(folder, screen, counts):
    data = json.loads((folder/f's{screen}.jsonl').read_text(encoding='utf-8-sig').splitlines()[-1])
    require(data['screen']==screen, f'Missed screen {screen}')
    result = []
    path = '/Game/Dink/Photoreal/Scatter/'
    for p in data['prims']:
        if 'Pebbles_' not in p['mesh'] or not p['cn'].startswith('FamilyArt'):
            continue
        bed = p['mesh'].split('.SM_')[-1]
        require(bed in BEDS and p['mesh']==path+'SM_'+bed+'.SM_'+bed, 'Wrong scatter mesh')
        material = 'MI_Scatter_'+bed.rsplit('_',1)[0]
        require([slot['m'] for slot in p['mats']]==[path+material+'.'+material], 'Wrong stone material')
        parts = p['is'] if 'inst' in p else [p]
        require(p['t']==counts[bed] and len(parts)==p.get('inst',1), f'Unexpected mesh or instance count on {bed}')
        for part in parts:
            result.append((bed, p['cn'], part['min'], part['max'], part.get('surface_cm')))
    expected = SITES[screen]
    family = 'BeachPebbles_' if len(expected)==4 else 'Pebbles_'
    require(Counter(r[0] for r in result)==Counter({family+k:n for k,n in zip('ABCD',expected) if n}),
            f'Wrong stone mix on {screen}')
    return sorted(result)


def captures(folder, log, before, counts):
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Fatal error:' not in text, 'Check capture errors')
    require(re.findall(r'r.ForceLOD = "(-?\d+)"',text)==['0','1','-1']*7, 'Expected both levels and restore')
    shots = [Path(line).name for line in ROUTE.read_text().splitlines() if line.startswith('shot ')]
    require(len(set(shots))==41, 'Incomplete route')
    for name in shots:
        with Image.open(folder/name) as im:
            require(im.format=='PNG' and min(im.size)>=540, f'Incomplete shot {name}')
            im.verify()
    total = 0
    for screen in SITES:
        rows = instances(folder,screen,counts)
        total += len(rows)
        if before:
            old = instances(before,screen,{k:v[1] for k,v in BEDS.items()})
            # The legacy distant meshes expanded the combined bounds slightly.
            # The audit rounds to 0.1 cm, so permit one unit on the box only.
            for new, prior in zip(rows,old,strict=True):
                require(new[:2]==prior[:2] and new[4]==prior[4] and
                        np.allclose(new[2:4],prior[2:4],atol=.100001,rtol=0),
                        f'Stone bed placement changed on {screen}')
    print(f'{len(shots)} views, {total} beds on {len(SITES)} maps')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--captures',type=Path)
    parser.add_argument('--log',type=Path)
    parser.add_argument('--before',type=Path)
    args = parser.parse_args()
    counts = exports()
    if args.captures:
        captures(args.captures,args.log or args.captures/'run.log',args.before,counts)
