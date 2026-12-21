"""Check that forced LOD shots were taken in the right room, including after warps."""
import argparse
import json
from pathlib import Path
import re

TARGETS = {
    'crates': {'large': 538, 'small': 499},
    'furniture': {'tavern': 34, 'bench': 34, 'seat': 162, 'chair': 196},
}


def check_bench(audit):
    """Use the merchant's standing proxy. Swaying sleeves widen the character mesh bounds."""
    scene = json.loads(audit.read_text(encoding='utf-8-sig').splitlines()[-1])
    if scene['screen'] != 34:
        raise ValueError('Expected the Terris tavern')
    bench, = [p for p in scene['prims'] if p['o'] == 'S034_P29' and 'SM_Bench_' in p['mesh']]
    merchant, = [p for p in scene['prims'] if 'SK_MerchantRed_' in p['mesh']]
    def center(p, k):
        return (p['min'][k] + p['max'][k]) / 2
    body, = [p for p in scene['prims'] if p['mesh'].endswith('.Cylinder')
             and all(abs(center(p, i) - center(merchant, i)) < 15 for i in (0, 1))]
    gap = bench['min'][1] - body['max'][1]
    if not bench['min'][0] < center(body, 0) < bench['max'][0] or not 0 < gap < 20:
        raise ValueError(f'Bench misplaced or intersects the merchant, clearance {gap:.1f} cm')
    print(f'Terris bench clears the merchant by {gap:.1f} cm.')


def verify(kind, log):
    levels = [-1, 0, 1, 2] if kind == 'crates' else [0, 1, 2]
    expected = {f"{view}_{'auto' if lod == -1 else lod}.png": (screen, lod)
                for view, screen in TARGETS[kind].items() for lod in levels}
    screen = lod = None
    for line in log.read_text(errors='replace').splitlines():
        if match := re.search(r'Entered SCR_(\d+)', line):
            screen = int(match[1])
        if match := re.search(r'r\.ForceLOD = "(-?\d+)"', line):
            lod = int(match[1])
        if 'DINK CAPTURE: shot ' in line:
            path = Path(line.split('DINK CAPTURE: shot ', 1)[1].strip())
            if path.name in expected:
                if (screen, lod) != expected[path.name] or not path.is_file():
                    raise ValueError(f'{path.name} expected {expected[path.name]}, got {(screen, lod)} at {path}')
                if path.name == 'tavern_0.png':
                    check_bench(path.with_name('tavern.jsonl'))
                del expected[path.name]
    if expected or lod != -1:
        raise ValueError(f'Missing views {sorted(expected)} or detail override still active ({lod})')
    print(f'Checked {kind} screens and detail levels. Automatic selection restored.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('kind', choices=TARGETS)
    parser.add_argument('log', type=Path)
    args = parser.parse_args()
    verify(args.kind, args.log)
