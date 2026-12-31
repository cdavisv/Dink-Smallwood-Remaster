"""Check the six surf clam meshes and optional Unreal shore captures."""
import argparse
from collections import Counter, defaultdict
import json
from pathlib import Path
import re
import sys
import zlib

import numpy as np
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT/'Scripts'))
import barrel_fbxparse as fbx

TERRAIN = ROOT/'SourceAssets/Art/PhotorealPass/Terrain'
# Near and far triangles, closed shells, open valves, original extent in metres.
CLUSTERS = {
    'A': ((1392,796), 3, 2, (.34645241,.28675365,.03072792)),
    'B': ((1440,872), 2, 4, (.33164617,.33726630,.03391534)),
    'C': ((1056,616), 2, 2, (.24722761,.27554926,.03178641)),
}
PREFIX = 'SM_ClamShell_Cluster_'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def components(faces):
    edges = Counter()
    adjacent = defaultdict(set)
    for a,b,c in faces:
        for i,j in ((a,b),(b,c),(c,a)):
            adjacent[i].add(j)
            edges[i,j] += 1
    require(all(n==1 and edges[j,i]==1 for (i,j),n in edges.items()),
            'Found an open edge, reversed face or shared wall')
    left = set(adjacent)
    while left:
        todo = [min(left)]
        group = []
        while todo:
            i = todo.pop()
            if i in left:
                left.remove(i)
                group.append(i)
                todo.extend(adjacent[i])
        yield sorted(group)


def surface(g, variant, level):
    counts, shut, cups, extent = CLUSTERS[variant]
    pos = np.asarray(g.first('Vertices').props[0]).reshape(-1,3)
    faces = np.array(g.first('PolygonVertexIndex').props[0]).reshape(-1,3)
    require(np.all(faces[:,:2]>=0) and np.all(faces[:,2]<0), 'Expected triangles')
    faces[:,2] = ~faces[:,2]
    require(len(faces)==counts[level] and len(np.unique(faces))==len(pos), 'Unexpected topology')
    require(np.allclose(np.ptp(pos,axis=0),extent,atol=1e-6) and
            np.allclose(pos.min(axis=0),np.array(extent)*[-.5,-.5,0],atol=1e-6), 'Patch extent or pivot changed')
    layer = g.first('LayerElementUV')
    uv = np.asarray(layer.first('UV').props[0]).reshape(-1,2)
    uv = uv[np.array(layer.first('UVIndex').props[0])].reshape(-1,3,2)
    require(len(uv)==len(faces) and np.all((uv>=0)&(uv<=1)), 'Invalid atlas coordinates')
    require(np.all(np.ptp(uv[:,:,1],axis=1)<.42), 'Triangle across nacre and outer shell')
    require(np.all(np.abs(np.linalg.det(uv[:,1:]-uv[:,:1]))>1e-9), 'Collapsed UVs')
    tri = pos[faces]
    normals = np.cross(tri[:,1]-tri[:,0],tri[:,2]-tri[:,0])
    require(np.min(np.linalg.norm(normals,axis=1))>1e-8, 'Collapsed triangle')
    floor = 0
    closed = 0
    for group in components(faces):
        mask = np.isin(faces[:,0],group)
        require(mask.sum()==2*len(group)-4 and np.sum(tri[mask,0]*normals[mask])>0,
                'Shell has a hole or faces inward')
        feet = np.isclose(pos[group,2],0,atol=1e-7)
        require(feet.sum()>=12 and np.sum(mask & (tri[:,:,2].max(axis=1)<1e-7))>=11, 'Missing flat sand contact')
        # Each component starts at the centre of its top face. Nacre must
        # be above the sand and below the rim, not cut away at the pivot.
        center = pos[group[0],2]
        if uv[mask,:,1].min()<.5:
            require(.003 < center < pos[group,2].max()-.007, 'Missing cup depth or pearl floor')
            floor += 1
        else:
            require(center>.009, 'Flattened closed shell')
            closed += 1
    require((closed,floor)==(shut,cups), 'Wrong count of closed and open shells')
    return tri


def silhouette(tri, a, t):
    c, s = np.cos(a), np.sin(a)
    projection = np.array([[c,s,0], [-s*np.sin(t),c*np.sin(t),np.cos(t)]])
    pixels = (tri @ projection.T)*1100 + 256
    image = Image.new('L',(512,512))
    pen = ImageDraw.Draw(image)
    for row in pixels.reshape(-1,6).tolist():
        pen.polygon(row,fill=1)
    return np.asarray(image).astype(bool)


def exports(terrain=TERRAIN):
    rows = json.loads((terrain/'manifest.json').read_text())['scatter_meshes']
    for variant,(counts,_,_,_) in CLUSTERS.items():
        name = PREFIX+variant
        row, = [r for r in rows if r['name']==name]
        require(row['material']=='MI_Scatter_Clam' and row['families']==['seashell_clam'], name+' material or family')
        require((row['lod0_triangles'],row['lod1_triangles'])==counts and counts[1]<counts[0]<=1500, name+' budget')
        _, nodes = fbx.parse(terrain/row['fbx'])
        objects = next(n for n in nodes if n.name=='Objects')
        geos = sorted(objects.find('Geometry'),key=lambda g:g.props[1])
        require(len(geos)==2, name+' detail count')
        levels = []
        for i,g in enumerate(geos):
            require(g.props[1].startswith(f'{name}_LOD{i}'), name+' level order')
            levels.append(surface(g,variant,i))
        overlap = []
        for angle in range(4):
            for elevation in (12,40,90):
                a,b = [silhouette(tri,angle*np.pi/4,np.deg2rad(elevation)) for tri in levels]
                overlap.append((a&b).sum()/(a|b).sum())
        print(f'{name} triangles {counts}, minimum projected overlap {min(overlap):.1%}')
        require(min(overlap)>.94, name+' silhouette changed at distance')


SITES = {730:'ABB', 727:'BBC', 615:'ABB', 483:'AB'}
LEGACY = {'A':3615, 'B':3653, 'C':2827}


def instances(folder, screen, reference=False):
    data = json.loads((folder/f's{screen}.jsonl').read_text(encoding='utf-8-sig').splitlines()[-1])
    require(data['screen']==screen, f'Missed beach on {screen}')
    result = []
    for p in data['prims']:
        if PREFIX not in p['mesh']:
            continue
        key = p['mesh'][-1]
        path = '/Game/Dink/Photoreal/Scatter/'
        name = PREFIX+key
        require(p['mesh']==path+name+'.'+name and p['cn'].startswith('FamilyArt_Decor_92_'), 'Wrong placement family')
        require([slot['m'] for slot in p['mats']]==[path+'MI_Scatter_Clam.MI_Scatter_Clam'], 'Wrong shell material')
        require(p['t']==CLUSTERS[key][0][0] or (reference and p['t']==LEGACY[key]), f'Unexpected triangles on {name}')
        require(len(p['is'])==p['inst'], 'Missing individual shell instances')
        for inst in p['is']:
            result.append((key, p['cn'], inst['min'], inst['max'], inst['surface_cm']))
    require(sorted(r[0] for r in result)==list(SITES[screen]), f'Wrong patch mix on {screen}')
    return sorted(result)


def check_lighting(folder):
    """Each box covers the shoulder of one closed shell at the forced cameras."""
    spots = {'A':[(.303,.50),(.573,.68),(.735,.514)],
             'B':[(.305,.55),(.71,.51)], 'C':[(.365,.55),(.47,.35)]}
    changes = []
    for key, centers in spots.items():
        levels = []
        for lod in (0,1):
            with Image.open(folder/f'{key}{lod}.png') as image:
                width,height = image.size
                require(abs(width/height-16/9)<.01, 'Use the 16:9 clam capture camera')
                luma = np.asarray(image.convert('L'),dtype=float)
                samples = []
                for u,v in centers:
                    x0,x1 = round((u-.033)*width),round((u+.033)*width)
                    y0,y1 = round((v-.044)*height),round((v+.044)*height)
                    samples.append(luma[y0:y1,x0:x1].mean())
                levels.append(np.array(samples))
        near,far = levels
        require(np.all((near>32)&(near<165)), f'Check exposure or framing on {key}')
        changes.extend(abs(far/near-1))
    print(f'Maximum change in mean shell brightness {max(changes):.1%}')
    require(max(changes)<.10, 'Shell brightness changed across levels')


def captures(folder, log, before):
    text = log.read_text(errors='replace')
    require('Error: ' not in text and 'Fatal error:' not in text, 'Check capture errors')
    require(re.findall(r'r.ForceLOD = "(-?\d+)"',text)==['0','1','-1']*3, 'Did not exercise and restore both levels')
    shots = [Path(line).name for line in Path(__file__).with_name('surf_clams.txt').read_text().splitlines()
             if line.startswith('shot ')]
    require(len(set(shots))==22, 'Incomplete route')
    for name in shots:
        with Image.open(folder/name) as im:
            require(im.format=='PNG' and min(im.size)>=540, f'Incomplete shot {name}')
            im.verify()
    check_lighting(folder)
    total = 0
    for screen in SITES:
        rows = instances(folder,screen)
        total += len(rows)
        for key,_,lo,hi,surface_cm in rows:
            require(-1.7<=lo[2]-surface_cm<=.15, f'{key} off the sand on {screen}')
            require(abs(hi[2]-lo[2]-150*CLUSTERS[key][-1][2])<.16, f'{key} changed height on {screen}')
        if before:
            original = instances(before,screen,True)
            require(rows==original, f'Shell location, shape or ground height changed on {screen}')
    print(f'{len(shots)} views, {total} patches on {len(SITES)} beaches')


def placements():
    groups = defaultdict(list)
    for p in json.loads((ROOT/'ImportData/placements.json').read_text())['placements']:
        if p['class_id']=='seashell_clam':
            require(p['seq']==92 and p['frame'] in (2,3) and not p['script'], 'Unexpected scripted shell')
            groups[p['screen']].append(p)
    require(len(groups)==48 and sum(map(len,groups.values()))==66, 'Check the placement roster')
    return groups


def variant(origin):
    # Same stable decoration choice as DinkArtFamily::StableVariant.
    return 'ABC'[(zlib.crc32(origin.encode('utf-32le'),0x5EED1E57)>>8)%3]


def survey_route():
    lines = Path(__file__).with_name('surf_clams.txt').read_text().splitlines()
    require(lines.pop()=='quit', 'Expected end of the detailed route')
    # The default centre lies in water or behind a blocker on these beaches.
    starts = {352:(365,380), 484:(130,82), 487:(460,300), 720:(100,200), 743:(112,87)}
    for screen in sorted(placements().keys()-SITES.keys()):
        x,y = starts.get(screen,(300,200))
        path = f'<PROJECT>/Saved/SurfClams/s{screen}'
        lines.extend([f'dink.Goto {screen} {x} {y}', 'dink.View 90 -22', 'wait 1.5',
                      f'dink.SceneAudit {path}.jsonl', f'shot {path}.png'])
    return '\n'.join(lines+['quit',''])


def survey(folder):
    groups = placements()
    seen = Counter()
    for screen,expected in groups.items():
        path = folder/f's{screen}.jsonl'
        scene = json.loads(path.read_text(encoding='utf-8-sig').splitlines()[-1])
        require(scene['screen']==screen, f'Missed survey screen {screen}')
        records = []
        for p in scene['prims']:
            if PREFIX not in p['mesh']:
                continue
            key = p['mesh'][-1]
            require(p['t']==CLUSTERS[key][0][0] and p['mats'][0]['m'].endswith('.MI_Scatter_Clam'),
                    f'Stale shell asset on {screen}')
            for obj in (p['is'] if p.get('inst') else [p]):
                center = (np.array(obj['min'])+obj['max'])[:2]*.5
                records.append((key,center,obj.get('o')))
                seen[key] += 1
        for place in expected:
            # Sprite origins and the centres of decoration cards differ slightly.
            key = variant(place['id'])
            dist,index = min(((np.linalg.norm(xy-np.array(place['world'])*100),i)
                              for i,(letter,xy,origin) in enumerate(records)
                              if letter==key and (not origin or origin==place['id'])), default=(np.inf,-1))
            require(dist<65, f"Missing or misplaced shell {place['id']} variant {key}, offset {dist:.1f} cm")
            records.pop(index)
        require(not records, f'Duplicate shells on {screen}')
        if screen not in SITES:
            with Image.open(folder/f's{screen}.png') as im:
                require(im.format=='PNG' and min(im.size)>=540, f'Missing view of {screen}')
                im.verify()
    print(f'{sum(seen.values())} clusters on {len(groups)} maps, variants {dict(seen)}')


if __name__=='__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder',type=Path,nargs='?',help='Unreal capture directory')
    parser.add_argument('--before',type=Path,help='Reference run of surf_clams.txt')
    parser.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    parser.add_argument('--write-survey',type=Path,help='Write the extended 48-map capture route')
    parser.add_argument('--survey',action='store_true',help='Check the full 48-map capture')
    args = parser.parse_args()
    if args.survey and not args.folder:
        parser.error('--survey needs the capture directory')
    if args.write_survey:
        args.write_survey.write_text(survey_route())
    exports()
    if args.folder:
        captures(args.folder,args.log,args.before)
        if args.survey:
            survey(args.folder)
