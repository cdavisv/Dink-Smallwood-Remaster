"""Verify the 15 original vine placements in seven Unreal scene surveys."""
import argparse
from functools import lru_cache
from pathlib import Path
import sys

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_herb_exports import EXPORT, fbx
from landform_surface import elevation
from check_shore_plants import ROOT, identify, read, render_key, require
from check_vine_exports import COUNTS, NAMES, inspect

# Mesh number, visual x/y/z in centimetres and uniform scale.
PLAN = {
    'S073_P18': (1, 0, -78, 32, 1),
    'S105_P13': (1, 20, -50, 73, 0.86),
    'S105_P14': (3, 179, 0, 27, 1),
    'S105_P15': (3, 179, -45, 70, 0.86),
    'S106_P10': (1, 12, -91, 5, 1.1),
    'S106_P11': (4, -165, 0, 37, 1),
    'S137_P15': (1, -200, -320, 42, 0.93),
    'S137_P16': (3, 199, 4, 40, 0.94),
    'S169_P10': (1, -33, -30, 53, 0.91),
    'S169_P18': (2, -34, -85, 30, 1),
    'S202_P10': (2, 20, -132, 61, 0.92),
    'S244_P57': (5, 0, 0, -20, 1),
    'S244_P58': (6, 0, 0, -17, 0.93),
    'S244_P59': (5, 0, 0, -19, 0.82),
    'S244_P60': (6, 0, 0, -14, 1.07),
}
MATERIALS = [('MI_Veg_DarkBark', 'M_Veg_Bark'), ('MI_Veg_GroundCover', 'M_Veg_Foliage')]
LEGACY = [('MI_Veg_Understory', 'M_Veg_Foliage')]


def records():
    rows = read(ROOT/'ImportData/placements.json')['placements']
    plants = {p['id']: p for p in rows if p['class_id'] == 'hanging_vines'}
    require(plants.keys() == PLAN.keys(), 'Check full vine roster')
    for key, p in plants.items():
        require(p['seq'] == 80 and p['frame'] in (21, 22) and
                (p['screen'] == 244) == (PLAN[key][0] >= 5), 'Check original placement '+key)
    return plants


def ridge_height(point):
    return elevation(244, point)


@lru_cache(maxsize=6)
def anchors(name):
    points = []
    for level in range(3):
        xyz, _ = inspect(name, level)
        points.append(xyz[0])
        if name in NAMES[4:]:
            # A runner has 17 stems. Of their 17 end caps, four descend
            # to the soil. Check these separately from the central root.
            ends = xyz[17:34]
            feet = ends[ends[:, 2] < .15]
            require(len(feet) == 4, 'Check runner roots')
            points.extend(feet)
    return np.array(points) * [100, -100, 100]


def curve_depth(wall,anchor):
    # The north-west turn in room 137 is yawed 180 degrees. Its AABB
    # includes open floor. Intersect the stone faces along the Y axis.
    path = ROOT/'SourceAssets/Art/PhotorealPass/WallKits/SM_Wall_Dungeon_Curve_NW.fbx'
    _,nodes = fbx.parse(path)
    geo = list(next(n for n in nodes if n.name=='Objects').find('Geometry'))[0]
    xyz = np.asarray(geo.first('Vertices').props[0]).reshape(-1,3)*[-100.,100.,100.]
    xyz += np.asarray(wall['min'])-xyz.min(0)
    raw = geo.first('PolygonVertexIndex').props[0]
    faces,poly = [],[]
    for i in raw:
        poly.append(i if i>=0 else ~i)
        if i<0:
            faces.extend((poly[0],poly[k-1],poly[k]) for k in range(2,len(poly)))
            poly = []
    a,b,c = (xyz[faces]-anchor).transpose(1,0,2)
    u,v = b-a,c-a
    det = u[:,0]*v[:,2]-u[:,2]*v[:,0]
    keep = abs(det)>1e-6
    a,u,v,det = a[keep],u[keep],v[keep],det[keep]
    s = (v[:,0]*a[:,2]-a[:,0]*v[:,2])/det
    t = (a[:,0]*u[:,2]-u[:,0]*a[:,2])/det
    hits = (a[:,1]+u[:,1]*s+v[:,1]*t)[(s>=0)&(t>=0)&(s+t<=1)]
    return max(hits,default=-1)


def depth(key, parts, point):
    if key.startswith('S244_'):
        return ridge_height(point) - point[2]
    if key == 'S137_P15':
        corner, = [p for p in parts if p['o'] == 'S137_P02' and '_Dungeon_Curve_NW.' in p['mesh']]
        return curve_depth(corner, point)
    return max((np.minimum(point-r['min'], r['max']-point).min()
                for p in parts if '_Dungeon_Straight_' in p['mesh']
                for r in p.get('is', [p])), default=-1)


def survey(folder, old=False):
    plants = records()
    heights = {a['name']: a['dimensions_m'][2]*100
               for a in read(EXPORT.parent/'manifest.json')['assets'] if a['name'] in NAMES}
    found = {}
    for n in sorted({p['screen'] for p in plants.values()}):
        parts = read(folder/f'{n}.jsonl')['prims']
        candidates = [p for p in plants.values() if p['screen'] == n]
        for part in parts:
            name = part['mesh'].split('.')[-1]
            if 'HangingVines' not in name:
                continue
            if n != 244 and not part['o'].startswith(f'S{n:03}_'):
                continue  # Neighbours can share a loaded interior.
            mats = [(m['m'].split('.')[-1], m['b'].split('.')[-1]) for m in part['mats']]
            require(mats == (LEGACY if old else MATERIALS) and not part['nanite'], name+' materials or LODs')
            for row in part.get('is', [part]):
                key = identify(row, candidates) if n == 244 else part['o']
                require(key not in found and key in plants, 'Duplicate or unknown vine '+key)
                p = plants[key]
                if n == 244:
                    require(part['cn'].startswith(f"FamilyArt_Decor_80_{p['frame']}_"), 'Wrong instance '+key)
                else:
                    require(part['cn'] == 'FamilyArt', 'Wrong actor '+key)
                i, x, y, z, scale = PLAN[key]
                if old:
                    require(name in NAMES[:2], 'Unexpected baseline model')
                    tris = (144, 96)[NAMES.index(name)]
                    x = y = z = 0
                else:
                    require(name == NAMES[i-1], 'Wrong vine '+key)
                    tris = COUNTS[name][0]
                require(part['t'] == tris, 'Triangle count '+key)
                lo, hi = np.array(row['min']), np.array(row['max'])
                center = (lo[:2]+hi[:2])/2
                surface = row['surface_cm'] if n == 244 else 0
                require(np.linalg.norm(center-render_key(p)-[x, y]) < .21, 'XY '+key)
                require(abs(lo[2]-surface-z) < .21, 'Height '+key)
                found[key] = surface
                if old:
                    continue
                require(abs(hi[2]-lo[2]-heights[name]*scale) < .21, 'Scale '+key)
                angle = np.deg2rad(p['rot_deg'])
                c, s = np.cos(angle), np.sin(angle)
                roots = scale * anchors(name) @ [[c, s, 0], [-s, c, 0], [0, 0, 1]]
                roots += [*center, lo[2]]
                if n == 244:
                    require(abs(ridge_height(center)-surface) < .15, 'Unexpected ground '+key)
                contact = [depth(key, parts, point) for point in roots]
                require(all((2 if n == 244 else 10) < d < 25 for d in contact), f'Check support {key} {contact}')
                print(key, name[-2:], 'minimum contact (cm)', round(float(min(contact)), 1))
    require(found.keys() == PLAN.keys(), f'Missing vines {PLAN.keys()-found.keys()}')
    return found


def check(folder, log, before=None):
    now = survey(folder)
    if before:
        require(now == survey(before, True), 'Ground changed')
    commands = [line.split('DINK CAPTURE: exec ')[1].strip() for line in log.read_text(
        errors='replace').splitlines() if 'DINK CAPTURE: exec ' in line]
    require([c for c in commands if c.startswith('r.ForceLOD ')] ==
            [f'r.ForceLOD {i}' for i in (0, 1, 2, -1)]*6, 'Review every LOD and restore auto')
    require(commands.count('dink.World.Wind 1') == 2, 'Missing wind captures')
    print(len(now), 'vine placements verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('log', type=Path)
    parser.add_argument('--before', type=Path)
    args = parser.parse_args()
    check(args.folder, args.log, args.before)
