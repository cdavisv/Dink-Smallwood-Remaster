"""Validate the closed, rooted canes and embedded thorns in the six hedge FBXs."""
from collections import Counter, defaultdict
from pathlib import Path
import sys

import numpy as np
from PIL import Image, ImageDraw

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import barrel_fbxparse as fbx

EXPORT = Path(__file__).resolve().parents[2]/'SourceAssets/Art/PhotorealPass/Vegetation/Export'
# Width, depth and height in metres, cane count, thorn count by level.
BUSHES = {
    1: ((3.944186, 2.050049, 1.628568), 46, (188, 94, 0)),
    2: ((2.675089, 1.383815, 1.068495), 14, (104, 51, 0)),
}


def read_mesh(path):
    _, nodes = fbx.parse(path)
    obj = next(n for n in nodes if n.name=='Objects')
    geom, = obj.find('Geometry')
    xyz = np.asarray(geom.first('Vertices').props[0]).reshape(-1, 3)
    faces = np.array(geom.first('PolygonVertexIndex').props[0]).reshape(-1, 3)
    if np.any(faces[:, :2]<0) or np.any(faces[:, 2]>=0):
        raise ValueError(f'{path}: expected triangulated export')
    faces[:, 2] = ~faces[:, 2]
    return xyz, faces


def shells(faces):
    edges = Counter()
    links = defaultdict(set)
    for a, b, c in faces:
        for i, j in ((a,b), (b,c), (c,a)):
            edges[i,j] += 1
            links[i].add(j)
    if any(count != 1 or edges[j,i] != 1 for (i,j), count in edges.items()):
        raise ValueError('Open or inconsistently wound edge')
    remaining = set(links)
    while remaining:
        group = []
        todo = [min(remaining)]
        while todo:
            i = todo.pop()
            if i in remaining:
                remaining.remove(i)
                group.append(i)
                todo.extend(links[i])
        yield sorted(group)


def inside(point, triangles):
    """Signed solid angle at the base of a thorn inside its own closed cane."""
    a, b, c = (triangles-point).transpose(1,0,2)
    x, y, z = (np.linalg.norm(v, axis=1) for v in (a,b,c))
    det = np.sum(a*np.cross(b,c), axis=1)
    denom = x*y*z + np.sum(a*b,axis=1)*z + np.sum(b*c,axis=1)*x + np.sum(c*a,axis=1)*y
    return np.isclose(2*np.arctan2(det, denom).sum(), 4*np.pi)


def check(path, variant, level):
    extent, stems, tips = BUSHES[variant]
    xyz, faces = read_mesh(path)
    high = np.array(extent)*[.5, .5, 1.]
    if (not np.allclose(xyz.max(axis=0), high, atol=1e-5) or
            not np.allclose(xyz.min(axis=0), high*[-1,-1,0], atol=1e-5)):
        raise ValueError(f'{path}: changed hedge envelope')
    tri = xyz[faces]
    normals = np.cross(tri[:,1]-tri[:,0], tri[:,2]-tri[:,0])
    if np.min(np.linalg.norm(normals,axis=1)) < 1e-9:
        raise ValueError(f'{path}: degenerate face')
    by_vertex = defaultdict(list)
    for i, vertex in enumerate(faces[:,0]):
        by_vertex[vertex].append(i)
    canes = hooks = 0
    cane = None
    # The generator writes a cane followed by its thorns. Test the shoulder
    # against that cane, even where another cane crosses the same spot.
    for group in shells(faces):
        rows = [i for v in group for i in by_vertex[v]]
        if np.sum(tri[rows,0]*normals[rows]) <= 0:
            raise ValueError(f'{path}: inverted shell at {group[0]}')
        if len(group)>10:
            sides = ((5,4,3) if variant==1 else (6,4,3))[level]
            feet = group[:sides]+group[-sides:]
            if np.max(np.abs(xyz[feet,2])) > 1e-6:
                raise ValueError(f'{path}: raised foot on cane {canes}')
            cane = tri[rows]
            canes += 1
        else:
            center = xyz[group[:3]].mean(axis=0)
            if len(group)!=(7,4,0)[level] or cane is None or not inside(center,cane):
                raise ValueError(f'{path}: detached or malformed thorn {hooks} on cane {canes}')
            hooks += 1
    if (canes,hooks) != (stems,tips[level]):
        raise ValueError(f'{path}: found {canes} canes and {hooks} thorns')
    return len(faces)


def project(mesh,yaw,tilt):
    """Orthographic coverage in 8 cm blocks, sampled at 195 pixels per metre."""
    v,f=mesh
    c,s=np.cos(yaw),np.sin(yaw)
    matrix=np.array([[c,s,0],[-s*np.sin(tilt),c*np.sin(tilt),np.cos(tilt)]])
    uv=(v-[0,0,.8]) @ matrix.T * 195 + 512
    target=Image.new('L',(1024,1024))
    draw=ImageDraw.Draw(target)
    for row in uv[f].reshape(-1,6).tolist():
        draw.polygon(row,fill=1)
    return np.asarray(target).reshape(64,16,64,16).mean(axis=(1,3))


def check_coverage(variant, folder=EXPORT):
    meshes = [read_mesh(folder/f'SM_Veg_ThornBush_{variant:02}_LOD{i}.fbx') for i in range(3)]
    ratios = []
    for angle in range(8):
        for tilt in (10,35):
            near, middle, far = [project(mesh, angle*np.pi/4, np.deg2rad(tilt)) for mesh in meshes]
            for level, mask in enumerate((middle,far), 1):
                ratio = mask.sum()/near.sum()
                shift = np.abs(mask-near).sum()/(mask+near).sum()
                if abs(ratio-1) > .06 or shift > .10:
                    raise ValueError(f'Bush {variant} LOD{level} at {45*angle}/{tilt} '
                                     f'area {ratio:.1%}, local change {shift:.1%}')
                ratios.append(ratio)
    return min(ratios), max(ratios)


if __name__ == '__main__':
    for number in BUSHES:
        for lod in range(3):
            file = EXPORT/f'SM_Veg_ThornBush_{number:02}_LOD{lod}.fbx'
            print(file.name, check(file,number,lod), 'triangles')

        low, high = check_coverage(number)
        print(f'Middle and far area compared with near across 16 views: {low:.1%} to {high:.1%}')
