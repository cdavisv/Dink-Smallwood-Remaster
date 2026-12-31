"""Check the trees visible outside the starting room before and after travel."""
import argparse
import json
import math
import sys
from itertools import product
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
import barrel_fbxparse as fbx

MODELS = {'large': 'SM_Veg_Pine_Large_01', 'medium': 'SM_Veg_Pine_Medium_01',
          '': 'SM_Pine_Stonebrook_V3'}


def check(condition, reason):
    if not condition:
        raise ValueError(reason)


def trees(folder, name, screen):
    result = []
    for suffix, model in MODELS.items():
        path = folder / (name + ('-' if suffix else '') + suffix + '.jsonl')
        scene = json.loads(path.read_text(encoding='utf-8-sig').splitlines()[-1])
        check(scene['screen'] == screen, f'{name} did not reach screen {screen}')
        for item in scene['prims']:
            if screen == 471:
                check(item['a'] != 'DinkArtContextActor', 'Room scenery leaked into the fields')
                # The optional mesh filter also returns trees outside the screen.
                # Only the three authored trees have a swap on a static actor here.
                if item['a'] != 'StaticMeshActor' or math.dist(item['min'][:2], scene['player'][:2]) > 4000:
                    continue
            elif item['a'] != 'DinkArtContextActor':
                continue
            if not item['mesh'].endswith('.' + model):
                continue
            check(suffix and not item['o'] and not item.get('default'), 'Check tree identity or material')
            materials = {m['m'].split('.')[-1] for m in item['mats']}
            check(materials == {'MI_Veg_PineBark', 'MI_Veg_PineNeedles'}, 'Check pine bark and needles')
            result.append((model, tuple(item['min']), tuple(item['max'])))
    check(len(result) == len(set(result)) == (26 if screen == 1 else 3), f'Unexpected woodland in {name}')
    return sorted(result)


def match_layout(observed, manifest):
    # Unreal rotates the local bounds, not the full vertex cloud. Read them
    # from LOD0 to catch stale packages and placements as well as missing trees.
    layout = json.loads(manifest.read_text())
    rows = [r for r in layout['elements'] if r['mesh'].endswith('.' + MODELS[''])]
    check(len(rows) == len(observed), 'Expected one visible component per pine')
    boxes = {}
    for name, low, high in observed:
        if name not in boxes:
            source = ROOT / 'SourceAssets/Art/PhotorealPass/Vegetation/Export' / (name + '_LOD0.fbx')
            _, nodes = fbx.parse(source)
            objects = next(n for n in nodes if n.name == 'Objects')
            geometry, = [g for g in objects.find('Geometry') if not g.props[1].startswith('UCX_')]
            xyz = geometry.first('Vertices').props[0]
            boxes[name] = list(product(*[(min(xyz[i::3]) * scale, max(xyz[i::3]) * scale)
                                          for i, scale in enumerate((100, -100, 100))]))

        def error(row):
            angle = math.radians(row['rotation_deg'][1])
            c, s = math.cos(angle), math.sin(angle)
            dx, dy, dz = row['world_cm']
            sx, sy, sz = row['scale']
            points = [(dx + c*x*sx - s*y*sy, dy + s*x*sx + c*y*sy, dz + z*sz)
                      for x, y, z in boxes[name]]
            return max(max(abs(min(axis) - lo), abs(max(axis) - hi))
                       for axis, lo, hi in zip(zip(*points), low, high))

        row = min(rows, key=error)
        check(error(row) < 1., f"Pine bounds differ from the published layout near {low}")
        rows.remove(row)


def verify(folder, manifest):
    home = trees(folder, 'home', 1)
    match_layout(home, manifest)
    match_layout(trees(folder, 'fields', 471), ROOT / 'Content/Dink/Data/Art/stonebrook_fields_471.json')
    check(home == trees(folder, 'return', 1), 'Pine mesh or bounds changed on return')
    route = Path(__file__).with_name('stonebrook_pines.txt').read_text().splitlines()
    views = [Path(command).name for command in route if command.startswith('shot ')]
    for name in views:
        with Image.open(folder / name) as shot:
            check(shot.format == 'PNG' and min(shot.size) >= 540, 'Small capture ' + name)
            low, high = shot.convert('L').getextrema()
            check(high - low > 32, 'Blank capture ' + name)
    print(f'{len(views)} views, 26 vista pines, 3 field pines, matching materials and bounds on return')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT / 'Saved/StonebrookPines')
    parser.add_argument('--manifest', type=Path, default=ROOT / 'Content/Dink/Data/Art/stonebrook_vista_v4.json')
    args = parser.parse_args()
    verify(args.folder, args.manifest)
