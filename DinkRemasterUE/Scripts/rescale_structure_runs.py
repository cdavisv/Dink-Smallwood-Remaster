#!/usr/bin/env python3
"""Close the runs of repeated modules in structure_sets.json after a change of the world scale.

    python3 -I Scripts/rescale_structure_runs.py --before <structure_sets.json of the old scale> --old <ImportData of the old scale> [--write]

A run (fence, lattice, castle wall, bridge deck, bridge rail) is laid out once: its modules get the map pixel of their middle and a
length in metres. The approved world scale of 26 Nov 2026 moved the pixels apart and left the lengths, so every fence broke into pairs
of posts, every bridge deck into slabs and Goodheart's curtain walls stood a metre open at each joint. This tool turns each module
that is still the one of --before back into the map segment it was made for, joins the segments of one run and lays the run out
again at the present scale: same end points on the map, whole modules, the direction those end points have now. A deck is widened
with its run, because the rails beside it moved too. Nothing else moves, and nothing here has collision (the player is stopped by
the 1997 hardness). A second run finds nothing to do. Run `assemble_structures.py --castle-dressing` afterwards: its piers stand on the joints.
"""
import argparse
import json
import math
import os
import re

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
SETS = os.path.join(ROOT, 'Content/Dink/Data/Art/structure_sets.json')
PITCH = {'SM_Fence_SplitRail_4m_PR': 4.0, 'SM_Island_Fence_Lattice_PR': 4.4, 'SM_Castle_Wall_8m': 8.0,
         'SM_Bridge_Wood_Deck_PR': 2.5, 'SM_Bridge_Wood_Rail_Plank_PR': 2.5, 'SM_Bridge_Wood_Rail_Rope_PR': 2.5}
DECK = 'SM_Bridge_Wood_Deck_PR'
STUB = 0.35            # a castle module shorter than this closes the end of a wall, square to it: its length is the wall's thickness, not a run
JOIN_PX = 1.5          # ends of one run's modules meet within this


def name(module):
    return module['mesh'].split('/')[-1].split('.')[0]


def scales(folder):
    """metres per map pixel of every screen, east-west and north-south"""
    out = {}
    with open(os.path.join(folder, 'placements.json')) as f:
        for p in json.load(f)['placements']:
            out.setdefault(p['screen'], (p['scale_x'], p['scale_y']))
    with open(os.path.join(folder, 'screens.json')) as f:
        for s in json.load(f)['screens']:
            c = s.get('corners')
            if c:
                out.setdefault(s['screen'], (math.dist(c['ne'], c['nw']) / 600.0, math.dist(c['sw'], c['nw']) / 400.0))
    return out


def identity(module):
    return name(module), tuple(module['px']), module['yaw'], module['scale'][0]


def segment(module, old):
    """the two map points the module was laid between, along its own X"""
    half = PITCH[name(module)] * module['scale'][0] / 2.0
    a = math.radians(module['yaw'])
    dx, dy = half * math.cos(a) / old[0], half * math.sin(a) / old[1]
    x, y = module['px']
    return (x - dx, y - dy), (x + dx, y + dy)


class Layout:
    """The present map: the runtime carries a set's pixel through the corners of the set's own screen (DinkLayout::MapPixelToUnreal)."""

    def __init__(self, screens):
        self.screens = {s['screen']: s for s in screens if s.get('corners')}

    def world(self, n, px):
        """world point of a pixel by screen n's own corners, also past its edge"""
        c = self.screens[n]['corners']
        u, v = px[0] / 600.0, px[1] / 400.0
        return tuple((c['nw'][i] * (1 - u) + c['ne'][i] * u) * (1 - v) + (c['sw'][i] * (1 - u) + c['se'][i] * u) * v for i in (0, 1))

    def ground(self, n, px):
        """world point of the map point: the 1997 map continues over a screen edge, on the screen that lies there"""
        dc, dr = int(px[0] // 600), int(px[1] // 400)
        c, r = (n - 1) % 32 + dc, (n - 1) // 32 + dr
        other, own = self.screens.get(r * 32 + c + 1), self.screens[n]
        if (dc or dr) and 0 <= c < 32 and other and all(other.get(k) == own.get(k) for k in ('sheet', 'indoor')):
            return self.world(other['screen'], (px[0] - 600.0 * dc, px[1] - 400.0 * dr))
        return self.world(n, px)

    def pixel(self, n, point):
        """the pixel the runtime carries to that world point"""
        x, y = 300.0, 200.0
        for _ in range(20):
            f, fx, fy = self.world(n, (x, y)), self.world(n, (x + 1.0, y)), self.world(n, (x, y + 1.0))
            a, b, c, d = fx[0] - f[0], fy[0] - f[0], fx[1] - f[1], fy[1] - f[1]
            det, rx, ry = a * d - b * c, point[0] - f[0], point[1] - f[1]
            x, y = x + (rx * d - ry * b) / det, y + (ry * a - rx * c) / det
        return x, y


def neighbours(n):
    return [n] + [m for m in (n + 1, n - 1, n + 32, n - 32, n + 31, n - 31, n + 33, n - 33) if m > 0]


def half_of(module, n, old, stubs, walls):
    """Half a lone castle wall on the map. The generator measured a run with the scale of the screen under its middle, which can be the next
    screen: the right scale is the one that lets the wall meet its fellow over the edge, or that puts its stub 1.25 m inside its end."""
    length = PITCH[name(module)] * module['scale'][0] / 1.012                    # the walls were made 1.2 % longer to overlap
    a = math.radians(module['yaw'])
    x, y = module['px']
    for m in neighbours(n):
        if m not in old:
            continue
        dx, dy = length / 2.0 * math.cos(a) / old[m][0], length / 2.0 * math.sin(a) / old[m][1]
        for px, yaw, scale in walls:                                              # already in this screen's frame
            step = abs(px[0] - x), abs(px[1] - y)
            if abs(yaw - module['yaw']) < 0.05 and scale == module['scale'] and abs(step[0] - 2 * abs(dx)) < 1.5 and abs(step[1] - 2 * abs(dy)) < 1.5:
                return dx, dy
        for s in stubs:
            sx, sy = s['px'][0] - x, s['px'][1] - y
            metres = math.hypot(sx * old[m][0], sy * old[m][1])
            size = math.hypot(dx, dy)
            if square(s, module) and abs(sx * dy - sy * dx) / size < 3.0 and abs(metres + 1.25 - length / 2.0) < 0.12:
                return dx, dy
    dx, dy = length / 2.0 * math.cos(a) / old[n][0], length / 2.0 * math.sin(a) / old[n][1]
    return dx, dy


def square(p, q):
    return abs((p['yaw'] - q['yaw']) % 180.0 - 90.0) < 0.1


def closed_ends(module, n, stubs, a, b, layout):
    """A curtain wall runs 1.2 m past its corners and a stub closes it 1.25 m inside each end. Those are metres, not map pixels: an end with
    a stub is measured from the stub, or the wall would grow past the hardness that stops the player."""
    wa, wb = layout.ground(n, a), layout.ground(n, b)
    ux, uy = b[0] - a[0], b[1] - a[1]
    size = math.hypot(ux, uy)
    ux, uy = ux / size, uy / size
    past = 1.25 * size / math.dist(wa, wb)
    for s in stubs:
        x, y = s['px']
        if not square(s, module) or abs((x - a[0]) * uy - (y - a[1]) * ux) > 3.0:
            continue
        if math.dist((x, y), a) < 1.8 * past:
            a = (x - ux * past, y - uy * past)
        elif math.dist((x, y), b) < 1.8 * past:
            b = (x + ux * past, y + uy * past)
    return a, b


def lay(run, n, old, layout, stubs=(), walls=()):
    """the run again on the present map"""
    first, kind = run[0], name(run[0])
    if len(run) > 1:                                       # the step on the map says how long each module was meant to be
        dx, dy = ((run[-1]['px'][i] - run[0]['px'][i]) / (len(run) - 1) / 2.0 for i in (0, 1))
        turn = math.radians(first['yaw'])
        if dx * math.cos(turn) + dy * math.sin(turn) < 0.0:
            dx, dy = -dx, -dy
        points = [q for m in run for q in ((m['px'][0] - dx, m['px'][1] - dy), (m['px'][0] + dx, m['px'][1] + dy))]
    elif kind == 'SM_Castle_Wall_8m':
        dx, dy = half_of(first, n, old, stubs, walls)
        points = [(first['px'][0] - dx, first['px'][1] - dy), (first['px'][0] + dx, first['px'][1] + dy)]
    else:
        points = list(segment(first, old[n]))
    ax, ay = (points[1][0] - points[0][0], points[1][1] - points[0][1])          # the modules' own +X on the map
    along = lambda q: (q[0] - points[0][0]) * ax + (q[1] - points[0][1]) * ay
    a, b = min(points, key=along), max(points, key=along)
    if kind == 'SM_Castle_Wall_8m':
        a, b = closed_ends(first, n, stubs, a, b, layout)
    length = math.dist(layout.ground(n, a), layout.ground(n, b))
    count = max(1, int(round(length / PITCH[kind])))
    out = []
    for i in range(count):
        p, q = (layout.ground(n, (a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t)) for t in (i / count, (i + 1) / count))
        yaw = math.degrees(math.atan2(q[1] - p[1], q[0] - p[0]))
        yaw += 360.0 * round((first['yaw'] - yaw) / 360.0)                       # the same turn as before, not its double
        px = layout.pixel(n, ((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0))
        scale = list(first['scale'])
        scale[0] = round(math.dist(p, q) / PITCH[kind], 4)
        if kind == DECK:                                   # as wide as before on the map
            c, s = math.cos(math.radians(first['yaw'])), math.sin(math.radians(first['yaw']))
            now = math.dist(layout.world(n, (px[0] - s, px[1] + c)), layout.world(n, px))
            scale[1] = round(scale[1] * now / math.hypot(s * old[n][0], c * old[n][1]), 4)
        m = dict(first)
        m.update(px=[round(px[0], 2), round(px[1], 2)], yaw=round(yaw, 2), scale=scale, offset_cm=list(first['offset_cm']))
        out.append(m)
    return out, length


def is_stub(module):
    return name(module) == 'SM_Castle_Wall_8m' and module['scale'][0] < STUB


def joins(run, module, old):
    last = run[-1]
    if name(last) != name(module) or last['scale'] != module['scale'] or last['offset_cm'] != module['offset_cm'] or abs(last['yaw'] - module['yaw']) > 0.05:
        return False
    p, q = segment(last, old), segment(module, old)
    return min(math.dist(p[1], q[0]), math.dist(p[0], q[1])) <= JOIN_PX


def deck_ends(m, n, layout):
    at, a = layout.world(n, m['px']), math.radians(m['yaw'])
    x, y = PITCH[DECK] * m['scale'][0] / 2.0 * math.cos(a), PITCH[DECK] * m['scale'][0] / 2.0 * math.sin(a)
    return (at[0] - x, at[1] - y), (at[0] + x, at[1] + y)


def join_decks(row, n, layout):
    """Two bridge pictures of 1997 that follow one another may stand a few pixels apart; the player walks on over open water there.
    The two boards that face each other each grow by half the gap. -> gaps closed"""
    decks, closed = [m for h in row['houses'] for m in h['modules'] if name(m) == DECK], 0
    for i, m in enumerate(decks):
        for o in decks[i + 1:]:
            if abs((m['yaw'] - o['yaw'] + 90.0) % 180.0 - 90.0) > 3.0:
                continue
            p, q = min(((p, q) for p in deck_ends(m, n, layout) for q in deck_ends(o, n, layout)), key=lambda e: math.dist(*e))
            gap, a = math.dist(p, q), math.radians(m['yaw'])
            along = abs((q[0] - p[0]) * math.cos(a) + (q[1] - p[1]) * math.sin(a))
            if not 0.15 < along < 1.0 or gap - along > 0.1:
                continue
            for deck, end in ((m, p), (o, q)):
                middle, far = ((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0), max(deck_ends(deck, n, layout), key=lambda e: math.dist(e, end))
                deck['px'] = [round(v, 2) for v in layout.pixel(n, ((middle[0] + far[0]) / 2.0, (middle[1] + far[1]) / 2.0))]
                deck['scale'] = [round(math.dist(middle, far) / PITCH[DECK], 4)] + list(deck['scale'][1:])
            closed += 1
    return closed


def rescale(sets, before, old, layout):
    """-> what was done; `sets` is changed in place"""
    done = {'houses': 0, 'modules_before': 0, 'modules_after': 0, 'footprints': 0, 'deck_gaps': 0}
    walls = {}                                             # the old curtain walls of every screen, for the runs that cross an edge
    for key, row in before['screens'].items():
        walls[int(key)] = [m for h in row['houses'] for m in h['modules'] if name(m) == 'SM_Castle_Wall_8m' and not is_stub(m)]
    for key, row in sets['screens'].items():
        n = int(key)
        published = {identity(m) for h in before['screens'].get(key, {}).get('houses', []) for m in h['modules'] if name(m) in PITCH}
        if not published or n not in old or n not in layout.screens:
            continue
        beside = [((m['px'][0] + 600.0 * ((o - 1) % 32 - (n - 1) % 32), m['px'][1] + 400.0 * ((o - 1) // 32 - (n - 1) // 32)), m['yaw'], m['scale'])
                  for o in neighbours(n)[1:] for m in walls.get(o, [])]
        for house in row['houses']:
            modules, run, lengths, turned, stubs = [], [], [], [], []

            closing = [dict(m) for m in house['modules'] if is_stub(m) and identity(m) in published]

            def close():
                if run:
                    laid, length = lay(run, n, old, layout, closing, beside)
                    turned.append((run[0]['yaw'], laid[0]['yaw']))
                    modules.extend(laid)
                    lengths.append(length)
                    done['modules_before'] += len(run)
                    done['modules_after'] += len(laid)
                    run.clear()
            for m in house['modules']:
                if is_stub(m) and identity(m) in published:
                    close()
                    m = dict(m)
                    stubs.append(m)
                    modules.append(m)
                elif name(m) in PITCH and identity(m) in published:
                    if run and not joins(run, m, old[n]):
                        close()
                    run.append(m)
                else:
                    close()
                    modules.append(m)
            close()
            if not lengths:
                continue
            for m in stubs:                                # stays square to the wall it closes: turns with it, keeps its length
                square = [(abs((m['yaw'] - was) % 180.0 - 90.0), now - was) for was, now in turned]
                off, turn = min(square)
                if off < 0.1:
                    m['yaw'] = round(m['yaw'] + turn, 2)
            decks = [m for m in house['modules'] if name(m) == DECK]
            if decks:
                mid = [sum(m['px'][i] for m in decks) / len(decks) for i in (0, 1)]
                for f in row.get('footprints', []):
                    if math.dist(f['px'], mid) < 2.0:
                        o = layout.world(n, f['px'])
                        grow = [math.dist(o, layout.world(n, (f['px'][0] + 1 - i, f['px'][1] + i))) / old[n][i] for i in (0, 1)]
                        f['rect_cm'] = [round(v * grow[i % 2], 1) for i, v in enumerate(f['rect_cm'])]
                        done['footprints'] += 1
            house['modules'] = modules
            if 'length_m' in house:
                house['length_m'] = round(lengths[0], 2)
            if 'width_m' in house and decks:
                wide = next(m for m in modules if name(m) == DECK)
                house['width_m'] = round(house['width_m'] * wide['scale'][1] / decks[0]['scale'][1], 2)
            if len(lengths) == 1 and house.get('note'):
                house['note'] = re.sub(r'[\d.]+ m of ground, \d+ modules', '%.1f m of ground, %d modules' % (lengths[0], len(modules)), house['note'])
            done['houses'] += 1
        done['deck_gaps'] += join_decks(row, n, layout)
    return done


if __name__ == '__main__':
    ap = argparse.ArgumentParser(description=__doc__.split('\n')[0])
    ap.add_argument('--before', required=True)
    ap.add_argument('--old', required=True)
    ap.add_argument('--write', action='store_true')
    args = ap.parse_args()
    with open(SETS) as f:
        text = f.read()
    sets = json.loads(text)
    with open(args.before) as f:
        before = json.load(f)
    with open(os.path.join(ROOT, 'ImportData/screens.json')) as f:
        layout = Layout(json.load(f)['screens'])
    print(rescale(sets, before, scales(args.old), layout))
    if args.write:
        with open(SETS + '.new', 'w') as f:
            f.write(json.dumps(sets, **({'indent': 1} if text.startswith('{\n ') else {})) + ('\n' if text.endswith('\n') else ''))
        os.replace(SETS + '.new', SETS)
