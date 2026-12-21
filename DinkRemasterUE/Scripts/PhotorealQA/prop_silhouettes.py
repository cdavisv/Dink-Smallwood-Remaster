"""Rank lost prop silhouette across five orthographic views. Needs Pillow.

Compare filled geometry only, before materials, alpha and lighting. A big loss
can flag a missing leg or rail. Always review the forced levels in game too.
"""
import argparse
import csv
import json
import math
from pathlib import Path
import sys

from PIL import Image, ImageChops, ImageDraw

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
from props_fbxparse import parse  # noqa: E402

VIEWS = {'X': (1, 0, 0), 'Y': (0, 1, 0), 'Top': (0, 0, 1),
         'Diagonal A': (.64, .64, .42), 'Diagonal B': (-.64, .64, .42)}


def levels(path):
    nodes = next(n for n in parse(path)[1] if n.name == 'Objects')
    meshes = {}
    for geometry in nodes.find('Geometry'):
        name = geometry.props[1].split(chr(0))[0]
        if name.startswith('UCX_'):
            continue
        level = int(name.split('_LOD')[-1].split('.')[0])
        coords = iter(geometry.first('Vertices').props[0])
        indices = iter(geometry.first('PolygonVertexIndex').props[0])
        points = list(zip(coords, coords, coords, strict=True))
        faces = []
        for a, b, c in zip(indices, indices, indices, strict=True):
            if a < 0 or b < 0 or c >= 0:
                raise ValueError(f'Expected triangles in {name}')
            faces.append((a, b, ~c))
        if level in meshes:
            raise ValueError(f'Ambiguous LOD{level} in {path}')
        meshes[level] = points, faces
    return [meshes[i] for i in range(3)]


def missing(meshes, direction):
    x, y, z = direction
    h = math.hypot(x, y)
    u = (-y/h, x/h, 0) if h else (1, 0, 0)
    v = (-x*z/h, -y*z/h, h) if h else (0, 1, 0)
    masks = []
    for points, triangles in meshes:
        xy = [(sum(a*b for a, b in zip(pt, u)), sum(a*b for a, b in zip(pt, v))) for pt in points]
        if not masks:
            # Same transform at all levels so a receding end stays visible.
            xx, yy = zip(*xy)
            left, top = min(xx), min(yy)
            scale = 480 / max(max(xx)-left, max(yy)-top)
        proj = [(round(16+(a-left)*scale), round(16+(b-top)*scale)) for a, b in xy]
        img = Image.new('L', (512, 512))
        draw = ImageDraw.Draw(img)
        for a, b, c in triangles:
            draw.polygon([proj[a], proj[b], proj[c]], fill=255)
        masks.append(img)
    area = masks[0].histogram()[255]
    return [round(100 * ImageChops.subtract(masks[0], m).histogram()[255] / area, 1) for m in masks[1:]]


def review(folder, out):
    rows = []
    for asset in json.loads((folder / 'manifest.json').read_text())['assets']:
        meshes = levels(ROOT.parent / asset['fbx'])
        mid, far = zip(*(missing(meshes, d) for d in VIEWS.values()))
        rows.append([asset['name'], max(mid), max(far), *far])
    rows.sort(key=lambda r: -r[2])
    out.parent.mkdir(exist_ok=True, parents=True)
    with out.open('w', newline='') as file:
        writer = csv.writer(file)
        writer.writerow(['Mesh', 'Mid worst %', 'Far worst %', *(f'Far {name} %' for name in VIEWS)])
        writer.writerows(rows)
    print(f'Compared {len(rows)} props in {len(VIEWS)} views. Wrote {out}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--out', type=Path, default=ROOT / 'Saved/PropSilhouettes.csv')
    review(ROOT / 'SourceAssets/Art/PhotorealPass/Props', parser.parse_args().out)
