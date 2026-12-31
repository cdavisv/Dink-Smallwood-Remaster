"""Verify the hearth, insert, candle supports and reverse views of the chimney."""
import argparse
import json
from pathlib import Path

from PIL import Image


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check_roof_joint(image):
    # The west view is fixed to S001_P19. It looks up past the bricks at
    # the north roof cutout, independent of where the NPC is standing.
    # On the 1280x720 reference, the narrow slit alone lit 71 pixels here.
    w, h = image.size
    require(abs(w / h - 16 / 9) < .01, 'Use the 16:9 hearth cameras')
    band = image.crop((round(409*w/1280), 0, round(550*w/1280), round(70*h/720))).convert('L')
    require(sum(band.histogram()[190:]) < .001 * band.width * band.height, 'Daylight through the roof joint')


def check(folder):
    scene = json.loads((folder / 'house.jsonl').read_text().splitlines()[-1])
    require(scene['screen'] == 1, 'Expected the starting house')

    def find(name):
        return [row for row in scene['prims'] if row['mesh'].endswith('.' + name)]

    body, = find('SM_Fireplace_Stonebrook_FiredClayV4')
    lining, = find('SM_Firebox_01')
    require(lining['mesh']=='/Game/Dink/Kits/Embers/SM_Firebox_01.SM_Firebox_01' and
            [m['m'].split('.')[-1] for m in lining['mats']]==['MI_Embers_BankedFire'],
            'Wrong firebox or missing ash material')
    require(not lining['nanite'] and 0<lining['t']<=3000, 'Unexpected firebox detail')
    for axis,low,high in ((0,-60.4,60.4),(1,-31.9,48.03)):
        center = (body['min'][axis]+body['max'][axis])/2
        require(abs(lining['min'][axis]-center-low)<.2 and abs(lining['max'][axis]-center-high)<.2,
                'Firebox moved relative to the brickwork')
    require(abs(lining['max'][2]-125)<.1,'Lining misses the lintel')

    stack, = find('SM_Chimney_Stonebrook_V8')
    require(body['o'] == 'S001_P19', 'Fireplace must keep the original scripted placement')
    require(abs(body['max'][2] - stack['min'][2]) < .25, 'Break between brick courses')
    # The lower stack flares to match the hearth's top course. Equal Z alone
    # allowed a detached chimney after the room grew from 1.75 to 2 m per tile.
    # The stack bounds include the asymmetric sheet metal above the brick courses.
    for axis, expected in enumerate([0, -2.7]):
        def centre(item):
            return (item['min'][axis] + item['max'][axis]) / 2
        require(abs(centre(stack) - centre(body) - expected) < 1, 'Chimney displaced from hearth')

    flashing, = find('SM_Chimney_Flashing_01')
    require(flashing['t'] == 96 and 'MI_Shared_IronLead2m' in flashing['mats'][0]['m'], 'Wrong roof flashing')
    for axis, offset in enumerate((-24.1, 3.5, 414)):
        centre_cm = (flashing['min'][axis] + flashing['max'][axis]) / 2
        zero = (body['min'][axis] + body['max'][axis]) / 2 if axis < 2 else 0
        require(abs(centre_cm - zero - offset) < .5, 'Flashing off the flue')

    mantel, table = sorted(find('SM_Candle_Iron_PR'), key=lambda item: item['min'][1])
    for holder, material in [(mantel, 'MI_Shared_FiredClay2m'), (table, 'MI_Joinery_Oak')]:
        support, = [hit for hit in holder['g'] if hit[3] == material]
        require(abs(support[0] - holder['min'][2]) <= .5, 'Candle off its support on ' + material)

    for name in ('entry', 'house', 'hearth', 'slope', 'east', 'lintel', 'table', 'meal',
                 'flashing', 'flashingEast', 'mantel', 'firebox', 'grate', 'fuel', 'ash',
                 'smoke', 'logs', 'oblique', 'fuelMiddle', 'fuelFar'):
        path = folder / (name + '.png')
        with Image.open(path) as image:
            require(image.format == 'PNG' and min(image.size) >= 540, 'Incomplete frame ' + name)
            image.verify()
        # A failed render can still produce a valid black PNG with no bright pixels.
        with Image.open(path) as image:
            low, high = image.convert('L').getextrema()
            require(high - low > 32, 'Blank or unreadable frame ' + name)
            if name == 'slope':
                check_roof_joint(image)
    print('Starting house passed with the scripted hearth, joined stack and both candle supports')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    check(parser.parse_args().folder)
