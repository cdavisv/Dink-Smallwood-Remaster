"""Check baked sea stars, their in-game family and the map 481 bomb secret."""
import argparse
import json
from pathlib import Path
import re

import numpy as np
from PIL import Image

from check_surf_clams import TERRAIN, components, fbx, require, silhouette

ROUTE = Path(__file__).with_name('sea_stars.txt')
EXTENTS = {'A': (.13683,.10034,.017), 'B': (.13707,.13544,.017)}
SITES = {615:'AB',728:'ABBB',710:'AB',483:'AB',731:'BB',732:'AB',481:'A'}
FOLDER = '/Game/Dink/Photoreal/Scatter/'


def surface(g, letter, count, scale):
    pos = np.asarray(g.first('Vertices').props[0]).reshape(-1,3)
    faces = np.array(g.first('PolygonVertexIndex').props[0]).reshape(-1,3)
    require(np.all(faces[:,:2]>=0) and np.all(faces[:,2]<0), 'Expected triangles')
    faces[:,2] = ~faces[:,2]
    require(len(faces)==count and len(pos)*2-4==count, 'Unexpected triangle count or genus')
    require(list(components(faces))==[list(range(len(pos)))], 'Separated arms or unused vertices')
    size = np.array(EXTENTS[letter])*scale
    require(np.allclose(np.ptp(pos,axis=0),size,atol=1e-6) and
            np.allclose(pos.min(axis=0),size*[-.5,-.5,0],atol=1e-6), 'Base pivot or size changed')
    tri = pos[faces]
    normals = np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    require(np.linalg.norm(normals,axis=1).min()>1e-7 and np.sum(tri[:,0]*normals)>0, 'Collapsed or inverted shell')
    shading = g.first('LayerElementNormal')
    directions = np.asarray(shading.first('Normals').props[0]).reshape(-1,3)
    index = shading.first('NormalsIndex')
    if index:
        directions = directions[np.asarray(index.props[0])]
    directions = directions.reshape(-1,3,3)
    require(np.all((directions*normals[:,None,:]).sum(axis=2)>0), 'Corner normal points inside the surface')
    layer = g.first('LayerElementUV')
    uv = np.array(layer.first('UV').props[0]).reshape(-1,2)
    uv = uv[np.asarray(layer.first('UVIndex').props[0])].reshape(-1,3,2)
    left = 0 if letter=='A' else .5
    require(len(uv)==count and np.all((uv[:,:,0]>left)&(uv[:,:,0]<left+.5)) and
            np.all((uv[:,:,1]>0)&(uv[:,:,1]<1)), 'UV outside pose atlas')
    dorsal = uv[:,0,1]>.5
    require(np.all((uv[:,:,1]>.5)==dorsal[:,None]) and dorsal.sum()=={1440:900,720:480}[count], 'Mixed dorsal and oral UVs')
    require(np.all(np.linalg.det(uv[:,1:]-uv[:,:1])*np.where(dorsal,1,-1)>1e-7), 'Folded UV island')
    # Outside the disc the five arms must be separate. Measure in UV space
    # before posing so a shorter curled arm does not disappear from this test.
    centre = [left+.25,.75]
    outside = np.linalg.norm(uv-centre,axis=2)>.13
    edges = set()
    for f, keep in zip(faces[dorsal],outside[dorsal]):
        group = frozenset(f[keep])
        if group:
            edges.add(group)
    arms = []
    while edges:
        arm = edges.pop()
        while connected := {part for part in edges if part & arm}:
            edges -= connected
            arm = arm.union(*connected)
        arms.append(arm)
    require(len(arms)==5 and min(map(len,arms))>8, 'Missing or fused arm')
    return tri, uv


def exports(terrain=TERRAIN):
    manifest = json.loads((terrain/'manifest.json').read_text())['scatter_meshes']
    originals = json.loads((terrain/'Scatter/scatter_Starfish.json').read_text())
    for letter in EXTENTS:
        base = 'SM_Starfish_'+letter
        small, = [r for r in originals if r['name']==base]
        levels = []
        for name,scale in ((base,1.), ('SM_Starfish_Large_'+letter,2.1)):
            row, = [r for r in manifest if r['name']==name]
            require(row['families']==['starfish'] and row['material']=='MI_Scatter_Starfish', 'Wrong family')
            require(row['textures']==small['textures'] and row['texture_px']==1024, 'Unexpected atlas')
            if name==base:
                require(all(row[k]==v for k,v in small.items()), 'Source and manifest disagree')
            else:
                require(row['derived_from']==[base], 'Wrong pose source')
            counts = row['lod0_triangles'],row['lod1_triangles']
            require(counts==(1440,720), name+' budget')
            _,nodes = fbx.parse(terrain/row['fbx'])
            geos = sorted(next(n for n in nodes if n.name=='Objects').find('Geometry'),key=lambda g:g.props[1])
            require(len(geos)==2, name+' detail count')
            for i,g in enumerate(geos):
                require(g.props[1].startswith(f'{name}_LOD{i}'), name+' detail order')
                tri,uv = surface(g,letter,counts[i],scale)
                if name==base:
                    levels.append((tri,uv))
                else:
                    src,chart = levels[i]
                    require(np.allclose(tri,src*scale,atol=1e-6) and np.allclose(uv,chart), name+' scale or UV drift')
        overlap = []
        for angle in range(4):
            for elevation in (12,45,90):
                a,b = [silhouette(tri*2.1,angle*np.pi/4,np.deg2rad(elevation)) for tri,_ in levels]
                overlap.append((a&b).sum()/(a|b).sum())
        print(f'{base} near/far minimum overlap {min(overlap):.1%}')
        require(min(overlap)>.92, base+' distant silhouette')
    for role in ('BC','N','ORM'):
        with Image.open(terrain/'Scatter/Textures'/f'T_Scatter_Starfish_{role}.png') as image:
            require(image.size==(1024,1024), 'Wrong atlas dimensions')
            pixels = np.asarray(image.convert('RGB'))
            for half in np.split(pixels,2,axis=1):
                require(half.std(axis=(0,1)).max()>6, role+' empty pose')
            if role=='ORM':
                require(pixels[:,:,2].max()==0, 'Metallic skin')


def audit(path, screen):
    data = json.loads(path.read_text(encoding='utf-8-sig').splitlines()[-1])
    require(data['screen']==screen, f'Missed map {screen}')
    return data['prims']


def stars(folder, screen):
    result = []
    for p in audit(folder/f's{screen}.jsonl', screen):
        if 'SM_Starfish' not in p['mesh'] or not p['cn'].startswith('FamilyArt'):
            continue
        letter = p['mesh'][-1]
        name = 'SM_Starfish_Large_'+letter
        require(p['mesh']==FOLDER+name+'.'+name and p['t']==1440, 'Unexpected mesh')
        require([s['m'] for s in p['mats']]==[FOLDER+'MI_Scatter_Starfish.MI_Scatter_Starfish'], 'Wrong material')
        if screen==481:
            require(p['o']=='S481_P02' and 'inst' not in p, 'Secret must be an individual scripted actor')
        parts = p['is'] if 'inst' in p else [p]
        require(len(parts)==p.get('inst',1), 'Missing instance data')
        for part in parts:
            result.append((letter, p['cn'], part['min'], part['max'], part['surface_cm']))
    require(sorted(r[0] for r in result)==list(SITES[screen]), f'Wrong sea star mix on {screen}')
    return sorted(result)


def captures(folder, log, before):
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Fatal error:' not in text, 'Check capture errors')
    require(re.findall(r'r.ForceLOD = "(-?\d+)"',text)==['0','1','-1']*2, 'Expected both levels and restore')
    shots = [Path(line).name for line in ROUTE.read_text().splitlines() if line.startswith('shot ')]
    require(len(set(shots))==28, 'Incomplete route')
    for name in shots:
        with Image.open(folder/name) as im:
            require(im.format=='PNG' and min(im.size)>=540, f'Incomplete shot {name}')
            im.verify()
    for screen in SITES:
        current = stars(folder,screen)
        if before:
            for new,old in zip(current,stars(before,screen),strict=True):
                require(new[:2]==old[:2] and new[4]==old[4] and
                        np.allclose(new[2:4],old[2:4],atol=.100001,rtol=0), f'Moved star on {screen}')
    require('dink.Run dam-bom.main' in text and 'audio cue sound:43 ' in text, 'Missing bomb activation')
    post = audit(folder/'post481.jsonl',481)
    require(not any('SM_Starfish' in p['mesh'] for p in post), 'Secret sea star still visible')
    heart, = [p for p in post if p['mesh'].endswith('.SM_Heart_Gold_PR')]
    _,_,lo,hi,_ = stars(folder,481)[0]
    offset = np.mean([heart['min'],heart['max']],axis=0) - np.mean([lo,hi],axis=0)
    require(np.linalg.norm(offset[:2])<70, 'Gold heart appeared away from the secret')
    print('28 views on 7 maps including the bomb reveal on 481')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--captures',type=Path)
    parser.add_argument('--log',type=Path)
    parser.add_argument('--before',type=Path)
    args = parser.parse_args()
    exports()
    if args.captures:
        captures(args.captures,args.log or args.captures/'run.log',args.before)
