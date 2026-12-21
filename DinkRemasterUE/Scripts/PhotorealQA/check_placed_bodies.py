"""Verify the placed_bodies.txt captures, death/reload behaviour and optional terrain comparison."""
import argparse
import json
from pathlib import Path
import sys

import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(ROOT / 'Scripts'))
import export_landforms as lf  # noqa: E402

PLACES = {
    'S001_P34': 'Corpse_Mother', 'S058_P06': 'Dink_Dead', 'S086_P01': 'Corpse_Soldier',
    'S091_P21': 'Corpse_Maiden', 'S092_P01': 'Corpse_Merchant_Green', 'S094_P01': 'Corpse_Merchant',
    'S100_P34': 'Dragon_Corpse', 'S157_P04': 'Corpse_Knight', 'S158_P07': 'Dragon_Corpse',
    'S222_P04': 'Corpse_Girl', 'S222_P05': 'Corpse_Peasant', 'S238_P12': 'Dragon_Corpse',
}


def compare_ground(before):
    old = lf.installed_grids(before)
    now = lf.installed_grids(ROOT / 'Content/Dink/Data/Environment')
    screens = json.loads((ROOT / 'ImportData/screens.json').read_text())['screens']
    placements = json.loads((ROOT / 'ImportData/placements.json').read_text())['placements']
    expected = {n: h.copy() for n, h in old.items()}
    lf.pool_beds(expected, {s['screen']: s for s in screens}, placements)
    assert old.keys() == now.keys()
    changed = []
    for n, h in now.items():
        np.testing.assert_array_equal(h, np.rint(expected[n]*1000)*.001, err_msg=str(n))
        if np.array_equal(h, old[n]):
            continue
        changed.append(n)
        assert n in {int(key[1:4]) for key in lf.POOL_BEDS}, n
        assert np.array_equal(h[[0, -1]], old[n][[0, -1]]), n
        assert np.array_equal(h[:, [0, -1]], old[n][:, [0, -1]]), n
        wet = old[n] <= 0
        assert np.array_equal(h[wet], old[n][wet]), n
    print('Ground comparison passed on', len(now), 'screens. Changed', sorted(changed))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path, nargs='?', default=ROOT / 'Saved/Pools')
    parser.add_argument('--log', type=Path, default=ROOT / 'Saved/PhotorealPass/lighting/tools/capture.log')
    parser.add_argument('--before', type=Path, help='Directory containing pre-pass landforms.json and PNG')
    args = parser.parse_args()

    def frame(name):
        with Image.open(args.folder / (name + '.png')) as im:
            assert im.width >= 960 and im.height >= 540 and np.std(im.convert('L')) > 4, name

    def scene(name, screen):
        lines = (args.folder / (name + '.jsonl')).read_text().splitlines()
        audit = json.loads(lines[-1])
        assert audit['screen'] == screen, name
        return audit['prims']

    def body(name, screen, kind):
        rows = [v for v in scene(name, screen) if v['mesh'].endswith('.SM_' + kind + '_PR')]
        assert len(rows) == 1 and rows[0].get('inst', 1) == 1, (name, kind)
        row = rows[0]
        assert 100 < row['t'] <= (60000 if kind == 'Dragon_Corpse' else 20000), name
        assert {m['m'].split('.')[-1] for m in row['mats']} == {'MI_'+kind+'_PR', 'MI_'+kind+'_Pool'}, name
        if name in lf.POOL_BEDS:
            assert abs(row['min'][2] - 100*lf.POOL_BEDS[name][1]) < .11, name
        return row

    for key, kind in PLACES.items():
        frame(key)
        frame('low' + key)
        body(key, int(key[1:4]), kind)
    for key in ('ridge', 'after', 'return', 'joppa', 'joppaSide'):
        frame(key)
    for key in ('after', 'return'):
        assert not any('SM_Dink_Dead_PR' in v['mesh'] for v in scene(key, 58)), key
    joppa = body('joppa', 419, 'Corpse_Mother_Joppa')
    other = body('joppaSide', 419, 'Corpse_Mother_Joppa')
    for field in ('n', 'min', 'max'):
        assert joppa[field] == other[field], field
    assert not any('SM_Corpse_Mother_Joppa' in v['mesh'] for v in scene('leave', 222))
    log = args.log.read_text(errors='replace')
    for marker in ('dink.Run s7-dink.talk sprite', 'dink.HurtSprite: s5-fmom = sprite', 'picture 365 on screen 419'):
        assert marker in log, marker
    assert 'Fatal error:' not in log and 'Error: ' not in log
    print('Passed 12 placements, 29 frames, the screen 58 return and the Joppa death and exit.')
    if args.before:
        compare_ground(args.before)


if __name__ == '__main__':
    main()
