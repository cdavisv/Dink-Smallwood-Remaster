"""Check weather.txt transitions, render errors, frame contents and matched views."""
import argparse
from pathlib import Path
import re

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]


def require(condition, message):
    if not condition:
        raise ValueError(message)


def check(log):
    text = log.read_text(errors='replace')
    require(not re.search(r'Error: |Fatal error|Failed to compile Material|nonfinite [1-9]', text),
            'Check engine errors, material compilation or particle positions')
    screens = re.findall(r'DINK PLAYER: screen=(\d+)', text)
    require(screens == ['438', '439', '13', '1'], f'Unexpected route {screens}')
    state = None
    shots = {}
    for line in text.splitlines():
        if 'DINK WEATHER: ' in line:
            fields = line.split('DINK WEATHER: ')[1].split()
            state = dict(zip(fields[::2], map(float, fields[1::2])))
        if 'DINK CAPTURE: shot ' in line:
            path = Path(line.split('DINK CAPTURE: shot ')[1].strip())
            require(state is not None, f'Missing weather log for {path}')
            with Image.open(path) as image:
                rgb = np.asarray(image.convert('RGB'), dtype=np.float32)
            require(rgb.std() > 10, f'Blank frame {path}')
            shots[path.stem] = (state, rgb)
    require(list(shots) == ['clear', 'mirror', 'pond', 'yard', 'flurries', 'room'], 'Incomplete weather capture')
    for name, (s, frame) in shots.items():
        require(s['mirror'] == int(name in ('mirror', 'pond')), f'{name} mirror status {s}')
        require(s['outside'] == int(name != 'room'), f'{name} outside status {s}')
        require(s['snow'] == int(name == 'flurries'), f'{name} snow status {s}')
        require(s['precipitation'] == int(name in ('pond', 'yard', 'flurries')), f'{name} precipitation {s}')
        if name in ('pond', 'yard'):
            require(s['wetness'] >= .75, f'{name} stayed dry')
        else:
            require(s['wetness'] == 0, f'{name} unexpectedly wet')
        if s['precipitation']:
            require(s['instances'] > 20, f'{name} missing precipitation')
        if name == 'room':
            require(s['instances'] == 0, 'Outdoor instances carried inside')
    delta = np.abs(shots['pond'][1] - shots['clear'][1]).mean()
    require(delta > 3, 'Little visual change during the downpour')
    print(f'Weather route OK, six frames. Mean absolute clear to rain change {delta:.1f}/255.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--log', type=Path, default=ROOT / 'Saved/PhotorealPass/lighting/tools/capture.log')
    check(parser.parse_args().log)
