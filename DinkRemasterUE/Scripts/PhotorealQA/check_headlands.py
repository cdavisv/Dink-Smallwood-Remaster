"""Check the shore circuit. The sandbar on 298 has no player anchor, so look from 299."""
import argparse
import json
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def require(ok,msg):
    if not ok:
        raise ValueError(msg)


def check(folder,log,before):
    events = log.read_text(errors='replace')
    require(not any(bad in events for bad in ('Error: ', 'Fatal error:', 'missing usage flag',
                                               'Warning: dink.Goto:', 'Failed to compile Material', 'missing mesh /Game/')),
            'Check camera moves, errors and materials')
    require('SW_s6-warp_L46@S253_P06 (teleport_machine) SCR_253 -> SCR_154 (309, 279): moved' in events,
            'Missing original shrine warp')
    manifest = ROOT/'SourceAssets/Art/PhotorealPass/Headlands/manifest.json'
    models = {m['screen']:m for m in json.loads(manifest.read_text())['modules']}
    route = Path(__file__).with_name('headlands.txt').read_text().splitlines()
    shots = [Path(s).stem for s in route if s.startswith('shot ')]
    terrain = set()
    edges = set()
    for stem in shots:
        with Image.open(folder/(stem+'.png')) as image:
            require(image.format=='PNG' and min(image.size)>=540, f'Incomplete image {stem}')
            image.verify()
        n = int(''.join(c for c in stem if c.isdigit()))
        if stem[-1] in 'NESW':
            edges.add(n)
        screen = 299 if n==298 else n
        audit = stem+'.jsonl'
        row = json.loads((folder/audit).read_text(encoding='utf-8-sig'))
        require(row['screen']==screen,f'Unexpected map in {stem}')
        if n==253:
            stands = [p for p in row['prims'] if p['mesh'].endswith('.SM_Veg_PineForestEdge_V_01')
                      and p['a']=='DinkGreyboxScreen']
            require(len(stands)==1 and stands[0]['inst']==1,'Missing the relocated forest strip')
            trees = stands[0]
            require(trees['min'][1]>22212. and trees['max'][1]<24400. and
                    any(hit[2]=='CollisionSolid' for hit in trees['is'][0]['g']),
                    'The trees must stand on the solid forest north of the machine')
        if n==188:
            fence = [p for p in row['prims'] if p['mesh'].endswith('.SM_Fence_SplitRail_4m_PR')]
            require(len(fence)==1 and fence[0]['inst']==25 and fence[0]['min'][1]>13011.,
                    'Check the shared church fence at the north coast')
        if before and stem[-1] in 'NESW':
            old = json.loads((before/audit).read_text(encoding='utf-8-sig'))
            require(old['screen']==screen and max(abs(a-b) for a,b in zip(old['player'],row['player']))<10.,
                    f'Moved anchor in {stem}')
        if stem[-1] not in 'NESW':
            continue
        model = models[n]
        prim, = [p for p in row['prims'] if p['mesh'].endswith('.'+model['name'])]
        require(prim['inst']==1 and prim['t']==model['lod0_triangles'],f'Unexpected geometry in {stem}')
        require(sorted(m['m'].split('.')[-1] for m in prim['mats'])==sorted(model['materials']),
                f'Missing coastal surface in {stem}')
        terrain.add(n)
    require(edges==set(models) and terrain==edges,'Incomplete coastal circuit')
    print(f'{len(shots)} views, {len(terrain)} audited banks including the sandbar seen from 299')


if __name__=='__main__':
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument('folder',type=Path,nargs='?',default=ROOT/'Saved/Headlands')
    ap.add_argument('--log',type=Path,default=ROOT/'Saved/PhotorealPass/lighting/tools/capture.log')
    ap.add_argument('--before',type=Path,help='Original shore circuit for comparison')
    args = ap.parse_args()
    check(args.folder,args.log,args.before)
