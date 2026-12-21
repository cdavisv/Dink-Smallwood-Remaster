#!/usr/bin/env python3
"""Can a walking player get inside an assembled town house?
    python3 -I Scripts/PhotorealQA/town_walk_check.py [--out report.txt] [--radius-cm 30]

The kit houses have no collision of their own: the player is stopped by the 1997 hardness (ImportData/collision.json:
solid, low, sprite, fill_water and fill_solid rectangles; a door's warp rectangle takes the player away, so it counts as
closed). The ground behind a wall line, the inside of a 1997 building, has hardness 0, so a house body that stands
there is only safe when that ground cannot be reached. This check erodes the walkable ground by the capsule radius,
labels it over each 1997 building's block of screens (the building's screens and one screen around them) and reports,
per house, how much of its core (60 cm inside its walls) can be reached from the block perimeter or a warp.
A courtyard inside the wall is not treated as a street just because it is large. Check each screen in its
own bilinear projection, including the part of a house on another screen. Exit 1 above 2 m2 per row.
This checks the exported collision. Run town_entries.txt separately for the rendered approaches."""
import json, math, os, sys
import numpy as np
ROOT = os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
sys.path.insert(0, os.path.join(ROOT, 'Scripts'))
from export_import_bundle import label_components    # noqa: E402
BLOCKING = ('solid', 'low', 'sprite', 'warp', 'fill_water', 'fill_solid')
LIMIT_M2 = 2.0


def erode(mask, r):
    out = mask.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy > r * r or (dx == 0 and dy == 0): continue
            sh = np.zeros_like(mask)
            sh[max(0, -dy):mask.shape[0] + min(0, -dy), max(0, -dx):mask.shape[1] + min(0, -dx)] = mask[max(0, dy):mask.shape[0] + min(0, dy), max(0, dx):mask.shape[1] + min(0, dx)]
            out &= sh
    return out


def main():
    out = sys.argv[sys.argv.index('--out') + 1] if '--out' in sys.argv else None
    radius_cm = float(sys.argv[sys.argv.index('--radius-cm') + 1]) if '--radius-cm' in sys.argv else 30.0
    data = json.load(open(os.path.join(ROOT, 'Content/Dink/Data/Art/town_houses.json'))); town = data['screens']
    coll = json.load(open(os.path.join(ROOT, 'ImportData/collision.json')))['screens']
    mpp = {}
    for p in json.load(open(os.path.join(ROOT, 'ImportData/placements.json')))['placements']: mpp.setdefault(p['screen'], p['m_per_px'])
    screens = {s['screen']: s for s in json.load(open(os.path.join(ROOT, 'ImportData/screens.json')))['screens']}
    warps = json.load(open(os.path.join(ROOT, 'ImportData/warps.json')))['warps']

    def world(n, x, y):
        c = screens[n]['corners']
        u, v = x / 600., y / 400.
        return 100 * ((complex(*c['nw'])*(1-u) + complex(*c['ne'])*u)*(1-v)
                      + (complex(*c['sw'])*(1-u) + complex(*c['se'])*u)*v)

    def walkable(n):
        row = coll.get('SCR_%03d' % n)
        if row is None: return None
        m = np.ones((400, 600), bool)
        for k in BLOCKING:
            for x0, y0, x1, y1 in row.get(k) or []: m[y0:y1, x0:x1] = False
        return m

    rows_out, bad = [], 0
    for b in data['buildings']:
        cols = sorted({(n - 1) % 32 for n in b['screens']}); rows = sorted({(n - 1) // 32 for n in b['screens']})
        c0, c1, r0, r1 = max(0, cols[0] - 1), min(31, cols[-1] + 1), max(0, rows[0] - 1), min(23, rows[-1] + 1)
        wd, hd = (c1 - c0 + 1) * 600, (r1 - r0 + 1) * 400
        walk = np.zeros((hd, wd), bool)
        sheet = screens[b['screens'][0]]['sheet']
        tiles = {}
        for r in range(r0, r1 + 1):
            for c in range(c0, c1 + 1):
                n = r * 32 + c + 1
                if screens.get(n, {}).get('sheet') != sheet:
                    continue
                tiles[n] = ((c-c0)*600, (r-r0)*400)
                m = walkable(n)
                if m is not None: walk[(r - r0) * 400:(r - r0 + 1) * 400, (c - c0) * 600:(c - c0 + 1) * 600] = m
        scale = sum(mpp[n] for n in b['screens']) / len(b['screens'])
        rpx = max(1, int(round(radius_cm / (scale * 100.0))))
        lab, cnt = label_components(erode(walk, rpx))
        # Only a continuation to a neighbour on the same sheet is an
        # entrance. At Joppa the western map edge is the ocean.
        entrances = set()
        for n, (left, top) in tiles.items():
            for dn, col, row in [(-1, -1, 0), (1, 1, 0), (-32, 0, -1), (32, 0, 1)]:
                neighbour = n + dn
                if neighbour in tiles or screens.get(neighbour, {}).get('sheet') != sheet:
                    continue
                if (neighbour-1) % 32 != (n-1) % 32 + col:
                    continue
                if col:
                    entrances.update(lab[top:top+400, left+(rpx if col < 0 else 599-rpx)])
                else:
                    entrances.update(lab[top+(rpx if row < 0 else 399-rpx), left:left+600])
        for w in warps:
            if not w['dst_valid'] or w['dst_screen'] not in tiles:
                continue
            x, y = tiles[w['dst_screen']]
            x += int(w['dst_x'])
            y += int(w['dst_y'])
            entrances.update(lab[max(0,y-5):y+6, max(0,x-5):x+6].ravel())
        entrances.discard(0)
        if not entrances:
            raise ValueError(f'No accessible ground around {b["id"]}')
        access = np.isin(lab, list(entrances))
        rows_out.append(f"{b['id']} on screens {b['screens']}, {len(entrances)} reachable component(s)")
        for hid in b['houses']:
            n = int(hid[1:4])
            prints = [f for f in town[str(n)]['footprints'] if f['house'] == hid]
            if not prints:
                raise ValueError(f'{hid} has no recorded footprint')
            hits = 0
            for f in prints:
                origin = world(n, *f['px'])
                a = math.radians(f['yaw'])
                axis = complex(math.cos(a), math.sin(a))
                x0, y0, x1, y1 = f['rect_cm']
                centre = origin + axis * complex((x0+x1)/2, (y0+y1)/2)
                # Bound the search in each screen using the minimum local
                # scale. The actual inclusion test uses world centimetres.
                radius = math.hypot(x1-x0, y1-y0)/2
                for tile, (left, top) in tiles.items():
                    nw = world(tile, 0, 0)
                    dx, dy = (world(tile, 600, 0)-nw)/600, (world(tile, 0, 400)-nw)/400
                    delta = centre - nw
                    det = dx.real * dy.imag - dx.imag * dy.real
                    u = (delta.real * dy.imag - delta.imag * dy.real) / det
                    v = (dx.real * delta.imag - dx.imag * delta.real) / det
                    curve = abs(world(tile, 600, 400) - nw - 600*dx - 400*dy)
                    extent = (radius + curve)*max(abs(dx), abs(dy))/abs(det) + 1
                    x, y = max(0, int(u-extent)), max(0, int(v-extent))
                    endx, endy = min(600, math.ceil(u+extent)), min(400, math.ceil(v+extent))
                    if endx <= x or endy <= y: continue
                    j, i = np.nonzero(access[top+y:top+endy, left+x:left+endx])
                    local = (world(tile, x+i, y+j) - origin)/axis
                    hits += np.count_nonzero((local.real >= x0+60) & (local.real <= x1-60)
                                             & (local.imag >= y0+60) & (local.imag <= y1-60))
            inside = hits * mpp[n]**2
            ok = inside <= LIMIT_M2
            bad += not ok
            rows_out.append('  house %s: %.2f m2 reachable -> %s' % (hid, inside, 'closed' if ok else 'CAN BE WALKED INTO'))
    rows_out.append('%d houses checked: %s' % (sum(len(b['houses']) for b in data['buildings']), 'none can be walked into' if not bad else '%d fail' % bad))
    text = '\n'.join(rows_out) + '\n'
    if out: open(out, 'w').write(text)
    sys.stdout.write(text)
    return 1 if bad else 0


if __name__ == '__main__':
    sys.exit(main())
