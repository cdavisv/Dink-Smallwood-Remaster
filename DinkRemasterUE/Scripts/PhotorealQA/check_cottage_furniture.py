"""Verify the starting house before and after travelling outside in cottage_furniture.txt."""
import argparse
import json
from pathlib import Path
import re

from PIL import Image


def require(ok, message):
    if not ok:
        raise ValueError(message)


def read_scene(path, screen):
    scene = json.loads(path.read_text(encoding='utf-8-sig').splitlines()[-1])
    require(scene['screen'] == screen, f'Wrong screen in {path}')
    return scene['prims']


def furniture(prims):
    result = {}
    for kind, origins in [('Chair', ['', '']), ('Bed', ['S001_P23', 'S001_P24']), ('Table', ['S001_P22'])]:
        rows = [p for p in prims if p['mesh'].endswith(f'.SM_{kind}_Oak_01')]
        require(sorted(p['o'] for p in rows) == origins, f'Wrong {kind} count or origin')
        for i, p in enumerate(sorted(rows, key=lambda v: v['min'][1])):
            require(any(hit[3] == 'MI_Stonebrook_FloorOakV1' and abs(hit[0] - p['min'][2]) < .2
                        for hit in p['g']), f'{kind} off the oak floor')
            kit = 'CottageBeds' if kind == 'Bed' else 'DiningOak'
            require(p['mesh'].endswith(f'/{kit}/SM_{kind}_Oak_01.SM_{kind}_Oak_01'),
                    f'Expected the fitted {kind}')
            surfaces = ['MI_Joinery_Oak']
            if kind == 'Bed':
                surfaces.extend(['MI_Prop_Linen', 'MI_Stonebrook_Linen'])
            require([m['m'].split('.')[-1] for m in p['mats']] == surfaces and
                    not any(m.get(flag) for m in p['mats'] for flag in ('default', 'badtex')),
                    f'Unexpected {kind} material')
            result[p['o'] or f'Chair{i+1}'] = (p['min'], p['max'])
    for mesh, origin, surfaces in [
        ('SM_FeedSack_Jute_01', 'S001_P52', ['MI_Prop_Hessian', 'MI_Prop_Hessian_Red', 'MI_Struct_Rope']),
        ('SM_Basket_Wicker_01', '', ['MI_Prop_Wicker', 'MI_Struct_Rope']),
    ]:
        item, = [p for p in prims if p['mesh'].endswith('.'+mesh)]
        require(item['o'] == origin and '/FarmWeave/' in item['mesh'], 'Check identity of '+mesh)
        require([m['m'].split('.')[-1] for m in item['mats']] == surfaces and
                not any(m.get('default') or m.get('badtex') for m in item['mats']),
                'Check woven materials on '+mesh)
        require(any(hit[3] == 'MI_Stonebrook_FloorOakV1' and abs(hit[0]-item['min'][2]) < .2
                    for hit in item['g']), mesh+' off floor')
        result[mesh] = (item['min'], item['max'])
    return result


def walks(trace):
    # Each approach aims at the centre of a solid prop. Contact must stop
    # the player near the surface, then the reverse walk must succeed.
    trace = trace.split('DINK ORIGIN: S001_P24 screen=1')[-1]
    hits = re.findall(r'DINK WALK: (.*?); now on screen 1 at .*?, (\d+) cm from the target', trace)
    expected = [('north chair', 55), ('south chair', 55), ('east bed', 149), ('west bed', 149)]
    require(len(hits) == 10, 'Expected four approaches and retreats plus two aisle walks')
    for i, (status, cm) in enumerate(hits):
        if i < 8 and i % 2 == 0:
            name, distance = expected[i//2]
            require(status.startswith('timed out') and abs(int(cm) - distance) <= 5,
                    f'Unexpected contact with {name} at {cm} cm')
        else:
            require(status == 'arrived' and int(cm) <= 15, f'Blocked retreat or aisle on walk {i+1}')


def check_rail(frame):
    # The "legs" camera looks at the shadowed face of the east oak rail.
    # With the window grazing its surface, the old placement produced
    # isolated bright streaks across more than 2% of this patch.
    width, height = frame.size
    require(abs(width/height - 16/9) < .01, 'Use the 16:9 furniture cameras')
    patch = frame.convert('L').crop((round(width*730/1280), round(height*182/720),
                                     round(width*1180/1280), round(height*255/720)))
    histogram = patch.histogram()
    count = sum(histogram)
    mean = sum(i*n for i, n in enumerate(histogram)) / count
    require(8 < mean < 80, 'Expected the shaded oak rail')
    require(sum(histogram[int(mean)+36:]) < .005*count, 'Window glare on east bed rail')


def laid_oak(prims):
    grid = {}
    for row in prims:
        if not row['mesh'].endswith('.SM_Floor_Oak_2m_01'):
            continue
        require('/Refinements/LaidOak/' in row['mesh'], 'Unexpected floor module')
        require([m['m'].split('.')[-1] for m in row['mats']]==
                ['MI_Stonebrook_FloorOakV1','MI_Stonebrook_WroughtIron'], 'Check the oak and nails')
        x,y,z = row['min']
        require(abs(z+11)<.1 and abs(row['max'][2])<.1, 'Floor height changed')
        require((x,y) not in grid, 'Duplicate oak section')
        grid[x,y] = row['max']
    xs = sorted({x for x,y in grid})
    ys = sorted({y for x,y in grid})
    require((len(xs),len(ys),len(grid))==(8,7,56), 'Missing oak sections')
    for x in xs:
        for y,nxt in zip(ys,ys[1:]):
            require(abs(grid[x,y][1]-nxt)<.15, 'Gap across a continuous plank')
    return grid


def check(folder, log):
    home = read_scene(folder / 'home.jsonl', 1)
    returned = read_scene(folder / 'return.jsonl', 1)
    require(laid_oak(home)==laid_oak(returned), 'Floor moved after travel')
    initial = furniture(home)
    read_scene(folder / 'outside.jsonl', 439)
    require(initial == furniture(returned), 'Furniture moved on return')
    trace = log.read_text(errors='replace')
    for origin in ['S001_P23', 'S001_P24']:
        require(re.search(f'DINK ORIGIN: {origin} screen=1 .*hidden=0', trace), f'Missing {origin}')
    walks(trace)
    for line in Path(__file__).with_name('cottage_furniture.txt').read_text().splitlines():
        if line.startswith('shot '):
            path = folder / Path(line).name
            with Image.open(path) as frame:
                require(frame.format == 'PNG' and min(frame.size) >= 540, f'Incomplete frame {path}')
                low, high = frame.convert('L').getextrema()
                require(high - low > 32, f'Blank frame {path}')
                if path.name == 'legs.png':
                    check_rail(frame)
    print('Furniture stayed on the floor through travel. Four contacts, four retreats and both aisles passed.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    check(args.folder, args.log)
