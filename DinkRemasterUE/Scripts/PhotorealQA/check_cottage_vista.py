"""Check both window views, context visibility, fire states and return to the starting house."""
import argparse
import json
from pathlib import Path

from PIL import Image

COTTAGE = 'SM_Cottage_Stonebrook_PR'


def require(condition, message):
    if not condition:
        raise ValueError(message)


def scenes(folder, name, screen):
    audit = json.loads((folder / (name + '.jsonl')).read_text(encoding='utf-8-sig').splitlines()[-1])
    require(audit['screen'] == screen, f'{name} did not reach screen {screen}')
    return [p for p in audit['prims'] if p['mesh'].split('.')[-1].startswith(COTTAGE)]


def neighbours(folder, name):
    houses = [p for p in scenes(folder, name, 1) if p['a'] == 'DinkArtContextActor']
    require(len(houses) == 2, 'Expected both neighbours in ' + name)
    for p in houses:
        require(not p['o'] and p['mesh'].endswith('.' + COTTAGE), 'Context house changed identity')
        materials = {mat['m'].split('.')[-1] for mat in p['mats']}
        require({'MI_Struct_Fieldstone', 'MI_Struct_OakWeathered', 'MI_Struct_Thatch'} <= materials,
                'Missing cottage surfaces')
        require(-2 < p['min'][2] < 0, 'Check foundation seating')
    return sorted((p['min'], p['max']) for p in houses)


def check(folder):
    require(neighbours(folder, 'neighbours') == neighbours(folder, 'return'), 'Neighbours moved on return')
    data = Path(__file__).resolve().parents[2] / 'Content/Dink/Data/Art'
    exterior = json.loads((data / 'stonebrook_exterior.json').read_text())
    centre, = [row['world_cm'] for row in exterior['elements'] if row['name'] == 'DinksCottage']
    for i, suffix in enumerate(('', '_Burning', '_Burnt')):
        prims = scenes(folder, 'home' + str(i), 439)
        require(not any(p['a'] == 'DinkArtContextActor' for p in prims), 'Neighbours leaked into screen 439')
        # The extra-mesh audit can also see cottages on other maps.
        home, = [p for p in prims if all(p['min'][i] < centre[i] < p['max'][i] for i in (0, 1))]
        require(home['mesh'].endswith('.' + COTTAGE + suffix), f'Incorrect playable cottage in vision {i}')
    route = Path(__file__).with_name('cottage_vista.txt').read_text().splitlines()
    frames = [Path(line).name for line in route if line.startswith('shot ')]
    for name in frames:
        with Image.open(folder / name) as image:
            require(image.format == 'PNG' and min(image.size) >= 540, 'Check ' + name)
            low, high = image.convert('L').getextrema()
            require(high - low > 32, 'Blank frame ' + name)
    print(f'{len(frames)} views, two intact neighbours on return, three playable cottage states')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    check(parser.parse_args().folder)
