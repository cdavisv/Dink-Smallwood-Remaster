"""Check the two closed gastropod meshes and all 29 placements of 92/4."""
import argparse
from functools import lru_cache
from pathlib import Path
import sys
import zlib

import numpy as np
from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parent))
from check_shore_plants import ROOT, identify, read, render_key
from check_surf_clams import components, fbx, require, silhouette
from landform_surface import elevation

KIT = ROOT/'SourceAssets/Art/PhotorealPass/Unclaimed/seashell_conch/Strand'
NAMES = ('SM_Conch_Striped_A', 'SM_Conch_Striped_B')
MAT = 'MI_Seashell_Conch_PR'
FOLDER = '/Game/Dink/Photoreal/Unclaimed/'
COUNTS = (1392, 816)


@lru_cache(maxsize=2)
def channel(role, index):
    with Image.open(KIT.parent/'Conch'/f'T_Seashell_Conch_PR_{role}.png') as im:
        require(im.size == (1024, 1024), 'Unexpected shell texture size')
        return np.asarray(im)[::-1, :, index].copy()


def glaze(uv):
    # Hidden surfaces in the old spiral bake have zero ambient occlusion
    # or inward normals. Keep the new shells off those parts of the atlas.
    samples = np.vstack([uv.reshape(-1, 2), uv.mean(axis=1)])
    x, y = (samples*1024).astype(int).T
    ao = channel('ORM', 0)[y, x]
    require(np.all(ao > 60) and np.all(ao[x < 913] > 200), 'Hidden whorl on visible glaze')
    require(np.all(channel('N', 2)[y, x] > 190), 'Invalid baked normal on shell')


def surface(g, level):
    xyz = np.asarray(g.first('Vertices').props[0]).reshape(-1, 3)
    faces = np.array(g.first('PolygonVertexIndex').props[0]).reshape(-1, 3)
    require(np.all(faces[:, :2] >= 0) and np.all(faces[:, 2] < 0), 'Expected triangles')
    faces[:, 2] = ~faces[:, 2]
    require(len(faces) == COUNTS[level] == 2*len(xyz)-4, 'Unexpected count or hole in shell')
    require(list(components(faces)) == [list(range(len(xyz)))], 'Detached geometry')
    require(np.allclose(xyz.min(0)[:2], -xyz.max(0)[:2], atol=1e-6), 'Off-centre pivot')
    require(abs(xyz[:, 2].min()+.012) < 1e-6, 'Incorrect sand depth')
    tri = xyz[faces]
    normal = np.cross(tri[:, 1]-tri[:, 0], tri[:, 2]-tri[:, 0])
    require((tri[:, 0]*normal).sum() > 0 and np.min(np.linalg.norm(normal, axis=1)) > 1e-7,
            'Inverted or degenerate shell')
    layer = g.first('LayerElementNormal')
    shading = np.asarray(layer.first('Normals').props[0]).reshape(-1, 3)
    if layer.first('NormalsIndex'):
        shading = shading[np.asarray(layer.first('NormalsIndex').props[0])]
    if len(shading) == len(xyz):
        shading = shading[faces]
    require(np.all((shading.reshape(-1, 3, 3)*normal[:, None, :]).sum(2) > 0), 'Inward corner normal')
    layer = g.first('LayerElementUV')
    uv = np.array(layer.first('UV').props[0]).reshape(-1, 2)
    uv = uv[np.array(layer.first('UVIndex').props[0])].reshape(-1, 3, 2)
    require(np.all((uv > 0) & (uv < 1)) and np.all(np.linalg.det(uv[:, 1:]-uv[:, :1]) < -1e-7),
            'UV fold or seam outside the atlas')
    glaze(uv)
    # Isolate the salmon throat by atlas strip. The return into the shell
    # has a continuous outer edge and a single recessed central point.
    inside = uv[:, :, 0].min(1) > .90
    lip = np.unique(faces[inside])
    outer = np.unique(faces[~inside])
    rim = np.intersect1d(outer, lip)
    require(len(rim) == (32, 28)[level], 'Broken lip')
    require(inside.sum() == len(rim)*(9, 7)[level], 'Missing rolled rim or throat')
    core, = np.unique(faces[uv[:, :, 0] > .984])
    surface_center = xyz[rim].mean(0)
    cavity = np.linalg.norm(surface_center-xyz[core])
    require(.04 < cavity < .095, 'Shallow or collapsed throat')
    return xyz, tri


@lru_cache(maxsize=2)
def geometry(name):
    _, nodes = fbx.parse(KIT/(name+'.fbx'))
    geos = sorted(next(n for n in nodes if n.name == 'Objects').find('Geometry'), key=lambda g: g.props[1])
    require(len(geos) == 2, 'Missing shell LOD')
    for level, g in enumerate(geos):
        require(g.props[1].split('\x00')[0].removesuffix('.001') == f'{name}_LOD{level}', 'Wrong object name')
    return [surface(g, i) for i, g in enumerate(geos)]


def exports():
    rows = read(KIT/'manifest.json')['assets']
    require([r['name'] for r in rows] == list(NAMES), 'Missing a conch')
    for row in rows:
        name = row['name']
        require(row['materials'] == [MAT] and row['material'] == MAT and
                row['families'] == ['seashell_conch'] and row['class'] == 'prop_small', 'Material or binding')
        require(tuple(row[f'lod{i}_triangles'] for i in range(2)) == COUNTS, 'Check triangle counts')
        for role in ('BC', 'N', 'ORM'):
            require(row['textures'][role] == f'../Conch/T_Seashell_Conch_PR_{role}.png' and
                    (KIT/row['textures'][role]).is_file(), 'Missing original bake')
        pair = geometry(name)
        require(np.allclose(np.ptp(pair[0][0], axis=0), row['dimensions_m'], atol=1e-5), 'Wrong size')
        overlap = []
        for azimuth in np.arange(12)*np.pi/6:
            for tilt in (0, .7, 1.53):
                a, b = [silhouette(tri, azimuth, tilt) for _, tri in pair]
                overlap.append((a & b).sum()/(a | b).sum())
        require(min(overlap) > .94, f'Silhouette pop on {name}')
        print(name, 'minimum silhouette overlap', round(float(min(overlap)), 4))


def roster():
    rows = read(ROOT/'ImportData/placements.json')['placements']
    shells = {p['id']: p for p in rows if p['class_id'] == 'seashell_conch'}
    require(len(shells) == 29 and len({p['screen'] for p in shells.values()}) == 27,
            'Unexpected shell roster')
    require(all(p['seq'] == 92 and p['frame'] == 4 and not p['script'] for p in shells.values()),
            'Check frame or script')
    return shells


def variant(key):
    # Separate the twins on screens 551 and 761, break up adjacent
    # repeats and show the side of the shell in the dark tunnel.
    if key in ('S257_P08', 'S551_P08', 'S725_P05', 'S761_P06', 'S765_P15'):
        return NAMES[1]
    return NAMES[(zlib.crc32(key.encode('utf-32le'), 0x5EED1E57) >> 8) % 2]


def orient(p):
    angle = np.deg2rad(p['rot_deg'] + zlib.crc32(p['id'].encode('utf-32le')) % 360)
    c, s = np.cos(angle), np.sin(angle)
    return np.array([[c, s, 0], [s, -c, 0], [0, 0, 1]])


def ground(n, point):
    # Joppa tunnel and Goblin Sanctuary have no landform grid.
    return 0. if n in (257, 679) else elevation(n, point)


def contact(p, name, center, bottom):
    n = p['screen']
    depths = []
    for xyz, _ in geometry(name):
        world = xyz*100 @ orient(p)
        world += [*center, bottom+1.2]
        base = world[world[:, 2] < bottom+3]
        buried = np.sort([ground(n, q)-q[2] for q in base])
        require(.8 < buried[-1] < 1.6 and buried[-4] > .1, 'Check contact '+p['id'])
        depths.append(buried[-1])
    return depths


def survey(folder, old=False):
    shells = roster()
    found, depths = {}, []
    for n in sorted({p['screen'] for p in shells.values()}):
        parts = read(folder/f's{n}.jsonl')['prims']
        candidates = [p for p in shells.values() if p['screen'] == n]
        for part in parts:
            if not part['cn'].startswith('FamilyArt_Decor_92_04_'):
                continue
            require(part['inst'] == len(part['is']) and not part['nanite'], 'Check instancing')
            require([m['m'] for m in part['mats']] == [FOLDER+MAT+'.'+MAT], 'Wrong material')
            require(part['t'] == (1440 if old else COUNTS[0]), 'Wrong near triangles')
            for item in part['is']:
                key = identify(item, candidates)
                require(key not in found, 'Duplicate '+key)
                name = 'SM_Seashell_Conch_PR' if old else variant(key)
                require(part['mesh'] == FOLDER+name+'.'+name, 'Wrong variant '+key)
                lo, hi = np.array(item['min']), np.array(item['max'])
                center = (lo+hi)[:2]/2
                p = shells[key]
                require(np.linalg.norm(center-render_key(p)) < .15, 'Moved '+key)
                z = ground(n, center)
                require(abs((0. if n == 257 else item['surface_cm'])-max(0., z)) < .15, 'Ground mismatch '+key)
                require(abs(lo[2]-z+(0 if old else 1.2)) < .15, 'Check pivot '+key)
                if not old:
                    xyz = np.vstack([x for x, _ in geometry(name)])
                    extent = np.ptp(xyz, axis=0)*100 @ abs(orient(p))
                    require(np.max(abs(hi-lo-extent)) < .15, 'Wrong scale or yaw '+key)
                    depths.extend(contact(p, name, center, lo[2]))
                found[key] = (*center, lo[2])
    require(found.keys() == shells.keys(), f'Check missed placements {shells.keys()-found.keys()}')
    if depths:
        print(len(found), 'conchs, range of burial depths in cm', np.round([min(depths), max(depths)], 2))
    return found


def captures(folder, before=None):
    current = survey(folder)
    if before:
        old = survey(before, True)
        for key, pt in current.items():
            require(np.max(abs(np.subtract(pt, old[key])-[0, 0, -1.2])) < .16, 'Drift '+key)
    log = (folder/'run.log').read_text(errors='replace')
    route = Path(__file__).with_name('conch.txt').read_text().splitlines()
    shots = [Path(line).name for line in route if line.startswith('shot ')]
    require(len(shots) == len(set(shots)) == 117, 'Incomplete route')
    require(all((folder/f).is_file() for f in shots), 'Missing screenshots')
    lods = [line.split('DINK CAPTURE: exec ')[1].strip() for line in log.splitlines()
            if 'DINK CAPTURE: exec r.ForceLOD ' in line]
    for setting in (0, 1):
        require(log.count(f'DINK CAPTURE: exec r.Shadow.Virtual.Cache {setting}') == 8,
                'Refresh virtual shadows for the forced comparisons and restore caching')
    require(lods == [f'r.ForceLOD {i}' for i in (0, 1, -1)]*8, 'Missing forced detail pass')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?')
    parser.add_argument('--before', type=Path)
    args = parser.parse_args()
    exports()
    if args.folder:
        captures(args.folder, args.before)
