#!/usr/bin/env python3
"""Offline town-house assembler: python3 -I Scripts/assemble_town_houses.py

Reads ImportData/placements.json and writes Content/Dink/Data/Art/town_houses.json, which UDinkEnvironmentSubsystem
(dink.TownHouses) shows instead of the original walls, roofs, doors and hanging signs. Visual only: hardness, warps and scripts are untouched.

Join mirrored and repeated sprites on the common map grid before projecting wall runs to world centimetres.
Each town screen hides its own cards, even when the house stands on the next one. Keep the original actors and
warp rectangles. Stone thresholds and studded leaves share their wall bay. A locked door and its alternate
vision can share one opening. House footprints describe actual modules for grass clearing and coverage.
The 2.5 m coverage tolerance is one kit bay, unchanged from schema 3. Only bodies of the same building count.
REVIEW holds the houses that failed the look in the game (house id -> reason): they are still shown, but the audit
keeps their cards placeholder with that reason."""
import json, math, os, collections, zlib
ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
A_WALL = {1, 2, 3, 5, 6, 11, 14, 15, 16, 17}
NARROW = {2, 11, 18, 19}
DOOR = {3, 5, 6, 21, 23, 33, 34, 38, 39}
BLANK = {17, 46, 36, 42}
BAY, DEPTH, RIDGE_Y, RIDGE_Z = 250.0, 551.0, 275.5, 735.0
WALL_PAST, ROOF_PAST = 29.0, 48.0      # cm past a convex corner: jetty and eaves overhang x tan(26.6 deg)
ZS = (0.93, 1.0, 1.07, 1.13); SETBACK = (0.0, 18.0, 35.0); DSY = (0.94, 1.0, 1.08)
REVIEW = {}    # house id -> why its cards stay placeholder (failed the in-game review)
def H(*key): return zlib.crc32(':'.join(str(k) for k in key).encode())
def U(*key): return (H(*key) & 0xFFFFFF) / float(0x1000000)
placements = json.load(open(os.path.join(ROOT, 'ImportData/placements.json')))['placements']
by_screen = collections.defaultdict(list)
for p in placements:
    by_screen[p['screen']].append(p)
out = {'schema': 'dink-town-houses/3', 'generated_by': 'Scripts/assemble_town_houses.py', 'note': __doc__.split('\n\n')[1].replace('\n', ' '), 'screens': {}}
total = collections.Counter()
run_cards, run_span, bodies = {}, {}, []   # accounting (schema 3)
COVER_CM = BAY       # a card counts as covered when where it stood on the ground lies within one kit bay of a house body
def gpx(screen, x, y): return ((screen - 1) % 32 * 600 + x, (screen - 1) // 32 * 400 + y)   # town-wide map pixel
all_town = [p for p in placements if p['seq'] == 33 and p['class_id'].startswith('town_')]
town_card = {p['id']: p for p in all_town}
corners = {r['screen']: r['corners'] for r in json.load(open(os.path.join(ROOT, 'ImportData/screens.json')))['screens']}
screens = out['screens']
for n in sorted({p['screen'] for p in all_town}):
    screens[str(n)] = {'houses': [], 'footprints': [], 'stands_for': {}, 'uncovered_m': {}}


def world(n, x, y):
    """Map pixel to world cm, as DinkLayout::MapPixelToUnreal in ApplyTownHouses."""
    u, v = x / 600, y / 400
    a = corners[n]
    return complex(*(100 * ((a['nw'][i] * (1-u) + a['ne'][i] * u) * (1-v)
                            + (a['sw'][i] * (1-u) + a['se'][i] * u) * v) for i in (0, 1)))


def from_grid(x, y):
    col, row = int(x // 600), int(y // 400)
    n = row * 32 + col + 1
    return n, x - 600 * col, y - 400 * row


def point(x, y):
    return world(*from_grid(x, y))


def centre(p):
    mpp, card = p['m_per_px'], p['card']
    return gpx(p['screen'], p['map_x'] + card['offset_x_m'] / mpp, p['map_y'] - card['offset_z_m'] / mpp - 32)


def street_runs():
    # Copies on the next screen can be a whole house long. Join in original
    # global pixels, before projection into the nonuniform remaster layout.
    runs = []
    for slant, dy in [('A', -.5), ('B', .5)]:
        bays = [p for p in all_town if p['class_id'] in ('town_wall_stone_window', 'town_wall_stone_door')
                and (p['frame'] in A_WALL) == (slant == 'A')]
        mine = []
        for p in sorted(bays, key=lambda p: (centre(p), p['id'])):
            x, y = centre(p)
            half = 25 if p['frame'] in NARROW else 50
            for r in mine:
                if math.dist(centre(r['bays'][-1]), (x, y)) < 4:
                    r['cards'].append(p['id'])
                    break
                if math.dist(r['end'], (x-half, y-half*dy)) < 16:
                    r['bays'].append(p)
                    r['cards'].append(p['id'])
                    r['end'] = (x+half, y+half*dy)
                    break
            else:
                mine.append(dict(slant=slant, dy=dy, start=(x-half, y-half*dy), end=(x+half, y+half*dy),
                                 bays=[p], cards=[p['id']], join={}))
        runs += mine
    for r in runs:
        for end, opposite in [('start', 'end'), ('end', 'start')]:
            for q in runs:
                if r is not q and math.dist(r[end], q[opposite]) < 8:
                    joint = tuple((u+v)/2 for u, v in zip(r[end], q[opposite]))
                    r[end] = q[opposite] = joint
                    r['join'][end] = 'convex' if (end == 'start') == (r['slant'] == 'A') else 'concave'
    return runs


def entrances(p):
    # Include scripted doors without a warp (505) and both visions of 497.
    x, y = centre(p)
    seq = 61 if p['frame'] in A_WALL else 62
    for door in by_screen[p['screen']]:
        if door['seq'] != seq or not door['hardness']:
            continue
        l, t, r, b = door['hardness']['rect']
        if math.dist((x, y), gpx(door['screen'], (l+r)/2, (t+b)/2)) < 45:
            yield door


# The rear wings are measured from the north-west screen of each building.
# Each line is the outside wall in map pixels, followed by the depth in
# metres. Follow the edges of the original lots, retaining lanes and yards.
# Riverfront masonry extends down to the submerged part of the bank.
WINGS = {
    186: [  # Edge of the World, leave room for the church and pine belt
        (476, 463, 750, 464, 8.3), (845, 434, 960, 404, 7.8),
        (981, 359, 981, 562, 6.1), (503, 611, 503, 482, 7.2),
    ],
    385: [  # Joppa's stepped quays inside the curtain wall
        (209, 316, 432, 316, 9.4), (454, 350, 672, 350, 8.5),
        (693, 285, 919, 252, 9.1), (951, 246, 1155, 275, 8.6),
        (1179, 348, 1408, 348, 9.7), (1437, 322, 1623, 273, 8.4),
        (1647, 236, 1848, 195, 7.3), (1874, 181, 2066, 176, 7.0),
        (255, 353, 255, 500, 8.2), (636, 385, 636, 570, 7.3),
        (1280, 390, 1280, 550, 8.2), (1855, 229, 1855, 349, 8.1),
    ],
    465: [  # Terris
        (314, 181, 547, 182, 8.0), (568, 215, 644, 214, 7.0),
        (684, 457, 909, 457, 10.4), (933, 481, 1146, 476, 9.1),
        (1171, 431, 1401, 374, 8.5), (338, 207, 338, 312, 7.2),
    ],
    472: [  # Windemere has two lots on different bends of the river
        (317, 211, 317, 358, 6.9), (389, 393, 525, 402, 8.9), (558, 409, 770, 427, 8.2),
        (795, 457, 1008, 457, 9.8), (1040, 480, 1258, 471, 9.9),
        (1285, 443, 1516, 424, 8.6), (901, 523, 901, 645, 8.4),
        (1358, 971, 1516, 955, 7.5), (1546, 917, 1738, 909, 8.0),
        (1761, 896, 1924, 823, 8.2),
    ],
    553: [  # Kernsin, west of the square
        (224, 270, 402, 270, 8.9), (481, 271, 672, 270, 8.9),
        (213, 293, 213, 401, 7.6), (611, 294, 611, 402, 7.8),
    ],
    554: [  # Kernsin, east of the square
        (476, 268, 663, 268, 8.6), (739, 265, 925, 265, 8.3),
        (461, 293, 461, 412, 7.4), (871, 290, 871, 410, 8.6),
    ],
}


def courtyard_runs():
    for origin, rows in WINGS.items():
        for x, y, u, v, depth in rows:
            yield dict(start=gpx(origin, x, y), end=gpx(origin, u, v), depth=depth,
                       slant='R', block=origin, join={}, bays=[], cards=[])


# Match active signs to their actual shop instead of the nearest wall.
# Frames 2 and 7 are opposite views of the same tan emblem.
SIGNS = {
    'S498_P10': 'S498_P14', 'S498_P11': 'S498_P13',
    'S499_P07': 'S499_P13', 'S504_P15': 'S504_P17',
    'S506_P20': 'S506_P16', 'S538_P21': 'S538_P22',
    'S539_P12': 'S539_P05', 'S585_P14': 'S585_P17',
}
sign_rows = {p['id']: p for p in placements if p['class_id'] == 'shop_sign' and p['vision'] == 0}
if set(sign_rows) != set(SIGNS.values()):
    raise ValueError('Active shop signs changed. Recheck their doorway anchors.')
emblems = {2: 'Trade', 4: 'Healer', 6: 'Ale', 7: 'Trade', 10: 'Fish'}
sign_owner = {}
door_owner = {}
rear_owners = collections.defaultdict(list)
for r in street_runs() + list(courtyard_runs()):
    rear = 'block' in r
    gx, gy = r['start']
    ex, ey = r['end']
    screen, _, _ = from_grid((gx + ex)/2, (gy + ey)/2)
    # A long wall can pass through a screen with no source card.
    if str(screen) not in screens and not rear:
        screen = r['bays'][len(r['bays'])//2]['screen']
    owner = screens[str(screen)]
    houses, footprints = owner['houses'], owner['footprints']
    ox, oy = gpx(screen, 0, 0)
    sx_, sy_ = gx - ox, gy - oy
    # Use a common reference inside the screen, avoiding extrapolation of
    # one screen’s map projection onto its neighbours.
    anchor = (300, 200)
    ref = world(screen, *anchor)
    base = point(gx, gy)
    span = point(ex, ey) - base
    length = abs(span)
    axis = span / length
    c, s = axis.real, axis.imag
    yaw = math.degrees(math.atan2(s, c))
    slant = r['slant']
    sy0 = r['depth'] * 100 / DEPTH if rear else 1.65
    key = (screen, slant, round(sx_), round(sy_))
    entry_bays = {}
    # kit bays, left to right: what each sprite shows, varied by hash; the door bay stands where the warp trigger is
    kinds, review = [], []
    for p in r['bays']:
        n = 2 if p['frame'] in NARROW else 4
        # World scale (doc/remaster/WORLD_SCALE.md): the kit bay is a real 2.5 m. A sprite bay was ~10-11 m at the
        # 0.1 m/px settlements; at a larger layout scale it takes more kit bays instead of stretching them (doors and
        # windows keep their real width): more bays once four would stretch by more than 20 %.
        seg_cm = (25.0 if p['frame'] in NARROW else 50.0) * 2.0 * math.hypot(1.0, r['dy']) * 100.0 * p['m_per_px']
        if seg_cm / (n * BAY) > 1.2: n = max(n, int(round(seg_cm / BAY)))
        window = 0.3 if p['frame'] in BLANK else 0.62
        k = []
        for j in range(n):
            u = U(p['id'], j, 'bay')
            k.append('SM_Town_Wall_Plain' if u > window else 'SM_Town_Wall_Window_L' if u < window * 0.5 else 'SM_Town_Wall_Window_R')
        if p['frame'] not in BLANK and all(x == 'SM_Town_Wall_Plain' for x in k): k[H(p['id'], 'w') % n] = 'SM_Town_Wall_Window_L'
        if p['frame'] in DOOR:
            matches = list(entrances(p))
            if not matches:
                raise ValueError('No matching trigger or script for ' + p['id'])
            door = matches[0]
            x0, y0, x1, y1 = door['hardness']['rect']
            # The approach crosses the southern edge of the trigger.
            # Aim well inside that edge, clear of the hard corners.
            tx = x0 + (x1 - x0) * (.71 if slant == 'A' else .34)
            target = (world(door['screen'], tx, y1) - base) / axis
            entry_bays[len(kinds)] = (target, matches, k)
        review.append({'origin': p['id'], 'frame': p['frame'], 'kit_bays': k})
        kinds += k
    if rear:
        kinds = [('SM_Town_Wall_Window_L', 'SM_Town_Wall_Plain', 'SM_Town_Wall_Window_R')[H(*key, j) % 3]
                 for j in range(round(length / BAY))]
    # Match the nearest real bay, including when the projection changes
    # scale across a screen edge (the east end of Windemere on 539).
    width = length / len(kinds)
    projected = {}
    for first, (target, matches, part) in entry_bays.items():
        index = min(range(first, first + len(part)),
                    key=lambda j: abs((j + .5)*width - target.real))
        kinds[index] = part[index-first] = 'SM_Town_Wall_Door'
        projected[index] = (target, matches)
    entry_bays = projected
    # the bay that runs into a corner is plain: a window there is cut by the other wing's quoins
    if 'start' in r['join'] and kinds[0] != 'SM_Town_Wall_Door': kinds[0] = 'SM_Town_Wall_Plain'
    if 'end' in r['join'] and kinds[-1] != 'SM_Town_Wall_Door': kinds[-1] = 'SM_Town_Wall_Plain'
    n = len(kinds); sx = length / (n * BAY)
    end_kind = {k: r['join'].get(k, 'gable') for k in ('start', 'end')}
    # cut the run into houses of 2-4 bays
    sizes, left = [], n
    while left > 0:
        size = 2 + H(*key, len(sizes), 'size') % 3
        if left - size == 1: size += 1 if size < 4 else -1
        size = min(size, left)
        if left <= 4 and left - size not in (0, 2, 3, 4): size = left
        sizes.append(size); left -= size
    mods = []
    def add(mesh, lx, ly, lz=0.0, rel=0.0, scale=(1, 1, 1)):
        at = base + complex(lx, ly) * axis - ref
        mods.append({'mesh': mesh, 'px': list(anchor), 'offset_cm': [round(at.real, 1), round(at.imag, 1), round(lz, 1)],
                     'yaw': round(yaw + rel, 2), 'scale': [round(v, 4) for v in scale]})
    dormers = sum(1 for p in all_town if p['class_id'] == 'town_roof_dormer'
                  and (p['frame'] == 13) == (slant == 'A')
                  and gx - 60 < centre(p)[0] < ex + 60 and gy - 680 < centre(p)[1] < gy + 170)
    if rear: dormers = n // 6
    dormer_at = set(sorted(range(n), key=lambda i: H(*key, i, 'dormer'))[:dormers])
    plan, first, prev = [], 0, None
    for hi_, size in enumerate(sizes):
        last = hi_ == len(sizes) - 1
        anchored = (hi_ == 0 and end_kind['start'] != 'gable') or (last and end_kind['end'] != 'gable')
        zi = H(*key, hi_, 'z') % len(ZS)
        if prev is not None and ZS[zi] == prev['zs']: zi = (zi + 1) % len(ZS)
        h = {'first': first, 'size': size, 'zs': 1.0 if anchored else ZS[zi], 'setback': 0.0 if anchored else SETBACK[H(*key, hi_, 'sb') % len(SETBACK)],
             'sy': sy0 if anchored else sy0 * DSY[H(*key, hi_, 'd') % len(DSY)], 'x0': first * BAY * sx, 'x1': (first + size) * BAY * sx}
        for index, (target, matches) in entry_bays.items():
            if first <= index < first + size:
                # The stone returns at three inward-facing approaches need
                # more room for the player's shoulder beside the jamb.
                clearance = {'S419_P02': 38, 'S498_P11': 42, 'S585_P14': 56}.get(matches[0]['id'], 0)
                h['setback'] = max(clearance, min(130, 25 - target.imag))
        if first == 0 and 'S538_P07' in r['cards']:
            # End this wing one bay short at the warehouse yard. Leave
            # S538_P17 and its break animation on the original hardbox.
            h['first'] += 1
            h['size'] -= 1
            h['x0'] += sx * BAY
            review[0]['kit_bays'][0] = None
        plan.append(h); prev = h; first += size
    for hi_, h in enumerate(plan):
        last = hi_ == len(plan) - 1
        zs, sb, syh = h['zs'], h['setback'], h['sy']
        lo_kind = end_kind['start'] if hi_ == 0 else 'party'
        hi_kind = end_kind['end'] if last else 'party'
        past = lambda kind, convex, concave: convex if kind == 'convex' else concave if kind == 'concave' else 0.0
        # front wall row (a convex corner: a little past the corner, so the jetties of both wings close)
        w0, w1 = h['x0'] - past(lo_kind, WALL_PAST, 0.0), h['x1'] + past(hi_kind, WALL_PAST, 0.0)
        # Remap a few front bay boundaries around the fixed doorway.
        # The neighbouring windows absorb the difference. Keep the roof
        # and party walls on the old outside edges.
        edges = [w0 + (w1-w0)*j/h['size'] for j in range(h['size'] + 1)]
        for index, (target, matches) in entry_bays.items():
            j = index - h['first']
            if 0 <= j < h['size']:
                expected = (edges[j]+edges[j+1])*.5
                shift = max(-52., min(52., target.real - expected))
                if j: edges[j] += shift * (.30 if j+1 == h['size'] else 1)
                if j+1 < h['size']: edges[j+1] += shift * (.30 if j == 0 else 1)
        for j in range(h['size']):
            k = kinds[h['first'] + j]
            x = edges[j]
            wsx = (edges[j+1]-x)/BAY
            add(k, x, -sb, scale=(wsx, 1, zs))
            if k == 'SM_Town_Wall_Door':
                # The lintel begins at 2.10 m. Tuck the planks behind it.
                add('SM_Town_Door_Studded', x + 73.0 * wsx, 2.5 - sb, scale=(wsx, 1, zs * 1.043))
                origins = [d['id'] for d in entry_bays[h['first'] + j][1]]
                mods[-1]['origins'] = origins
                if origins[0] in SIGNS:
                    sign = sign_rows[SIGNS[origins[0]]]
                    emblem = emblems[sign['frame']]
                    side = 1 if sign['frame'] <= 5 else -1
                    # Bolt the arm into the jetty at the side of the
                    # entrance. Angle the faces towards street traffic.
                    add('/Game/Dink/Photoreal/Structures/SM_ShopSign_' + emblem,
                        x + (125 + side*103)*wsx, 48 - sb, max(306, 298*zs), rel=-side*21)
                    mods[-1]['sign'] = sign['id']
        # roof rows and back row (a concave corner: half a depth past the corner, both wings: a valley)
        r0, r1 = h['x0'] - past(lo_kind, ROOF_PAST, 0.5 * DEPTH * syh), h['x1'] + past(hi_kind, ROOF_PAST, 0.5 * DEPTH * syh)
        nr = max(1, int(round((r1 - r0) / (BAY * sx)))); rsx = (r1 - r0) / (nr * BAY)
        roofs = []
        for j in range(nr):
            x = r0 + j * BAY * rsx
            bay = h['first'] + min(h['size'] - 1, max(0, int((x + 0.5 * BAY * rsx - h['x0']) / (BAY * sx))))
            v = H(*key, hi_, j, 'roof') % 2
            roof = 'SM_Town_Roof_Dormer' if bay in dormer_at and h['x0'] <= x + 0.5 * BAY * rsx <= h['x1'] and not any(m == 'SM_Town_Roof_Dormer' and b == bay for m, b in roofs) else ('SM_Town_Roof_Slope', 'SM_Town_Roof_Slope_B')[(j + v) % 2]
            roofs.append((roof, bay))
            add(roof, x, -sb, scale=(rsx, syh, zs))
            add(('SM_Town_Roof_Slope_B', 'SM_Town_Roof_Slope')[(j + v) % 2], x + BAY * rsx, -DEPTH * syh - sb, rel=180.0, scale=(rsx, syh, zs))
            add('SM_Town_Wall_Plain' if H(*key, hi_, j, 'back') % 3 else 'SM_Town_Wall_Window_L', x + BAY * rsx, -DEPTH * syh - sb, rel=180.0, scale=(rsx, 1, zs))
        caps = int(math.ceil((r1 - r0) / 150.0))
        for j in range(caps):
            add('SM_Town_Roof_RidgeCap', r0 + j * (r1 - r0) / caps, -RIDGE_Y * syh - sb, RIDGE_Z * zs, scale=((r1 - r0) / (caps * 150.0), 1, 1))
        # ends: a whole gable wall where the house ends in the open, at the screen edge (no verge: the neighbour screen
        # continues) and at a party wall when this house is the taller (or as tall and deeper) of the two
        def end(side, kind, other):
            x = h['x0'] if side == 'left' else h['x1']
            wall = kind in ('gable', 'edge', 'convex') or (kind == 'party' and (zs, syh, side == 'left') > (other['zs'], other['sy'], side != 'left'))
            verge = kind in ('gable', 'convex') or (kind == 'party' and wall and zs - other['zs'] > 0.03)
            quoin = kind in ('gable', 'convex') or (kind == 'party' and (sb < other['setback'] or (sb == other['setback'] and wall)))
            if side == 'left':
                if wall: add('SM_Town_Wall_GableEnd', x, -DEPTH * syh - sb, rel=90.0, scale=(syh, 1, zs))
                if verge: add('SM_Town_Roof_Verge', x, -DEPTH * syh - sb, rel=90.0, scale=(syh, 1, zs))
                if quoin: add('SM_Town_Corner_Quoin', x, -sb, scale=(1, 1, zs))
            else:
                if wall: add('SM_Town_Wall_GableEnd', x, -sb, rel=-90.0, scale=(syh, 1, zs))
                if verge: add('SM_Town_Roof_Verge', x, -sb, rel=-90.0, scale=(syh, 1, zs))
                if quoin: add('SM_Town_Corner_Quoin', x, -sb, rel=-90.0, scale=(1, 1, zs))
            return wall
        ends = []
        if end('left', lo_kind, plan[hi_ - 1] if hi_ else None): ends.append('left')
        if end('right', hi_kind, plan[hi_ + 1] if not last else None): ends.append('right')
        # one chimney per house, on the ridge just inside one end (an end with a wall of its own first)
        side = (ends or ['left', 'right'])[H(*key, hi_, 'chimney') % len(ends or [0, 1])]
        if lo_kind in ('convex', 'concave') and side == 'left': side = 'right'
        if hi_kind in ('convex', 'concave') and side == 'right': side = 'left'
        outside = 12.0 if (side == 'left' and lo_kind == 'gable') or (side == 'right' and hi_kind == 'gable') else -45.0
        if side == 'right': add('SM_Town_Chimney_Stack', h['x1'] + outside, -RIDGE_Y * syh - sb, rel=-90.0, scale=(1, 1, zs))
        else: add('SM_Town_Chimney_Stack', h['x0'] - outside, -RIDGE_Y * syh - sb, rel=90.0, scale=(1, 1, zs))
        if rear and r['block'] in (465, 472):
            # A closed stone foundation follows each waterfront building.
            # Stop below the dressed course and sink the base into the bank.
            plinth = '/Game/Dink/Photoreal/WallKits/SM_Wall_Dungeon_Straight_A'
            for u, v, width, turn in ((w0, -sb, w1-w0, 0), (w1, -sb-DEPTH*syh, w1-w0, 180),
                                      (w0, -sb-DEPTH*syh, DEPTH*syh, 90), (w1, -sb, DEPTH*syh, -90)):
                count = round(width / BAY)
                delta = complex(math.cos(math.radians(turn)), math.sin(math.radians(turn))) * width / count
                for j in range(count):
                    at = complex(u, v) + j * delta
                    add(plinth, at.real, at.imag, -140, turn, (width/count/BAY, .84, .49))
        h.update({'ends': ends, 'chimney': side, 'roofs': [m for m, _ in roofs], 'rect': [min(w0, r0), -DEPTH * syh - sb - 30.0, max(w1, r1), -sb + 30.0]})
        # The footprint and modules use the very same world origin.
        delta = (base - ref) / axis
        footprints.append({'house': f'S{screen}_{slant}{len(houses) + 1}', 'px': list(anchor), 'yaw': round(yaw, 2), 'rect_cm': [round(v + shift, 1) for v, shift in zip(h['rect'], (delta.real, delta.imag)*2)]})
    houses.append({'id': f'S{screen}_{slant}{len(houses) + 1}', 'slant': slant, 'yaw': round(yaw, 2), 'start_px': [round(sx_, 1), round(sy_, 1)], 'end_px': [round(ex-ox, 1), round(ey-oy, 1)],
                   'length_m': round(length / 100.0, 2), 'kit_bays': n, 'bay_scale': round(sx, 3), 'depth_scale': round(sy0, 3), 'ends': end_kind,
                   'door_bays': [i for i, k in enumerate(kinds) if k == 'SM_Town_Wall_Door'], 'bays': review,
                   'houses': [{'bays': [h['first'], h['first'] + h['size'] - 1], 'length_m': round((h['x1'] - h['x0']) / 100.0, 2), 'z_scale': h['zs'], 'setback_cm': round(h['setback'], 1), 'depth_m': round(DEPTH * h['sy'] / 100.0, 2),
                               'gable_walls': h['ends'], 'chimney': h['chimney'], 'roof_bays_front': h['roofs']} for h in plan],
                   'modules': mods, 'hide': []})
    run_cards[houses[-1]['id']] = sorted(r['cards'])
    current = houses[-1]['id']
    if rear: rear_owners[r['block']].append(current)
    run_span[current] = ((gx, gy), (ex, ey))
    for m in mods:
        if 'sign' in m:
            sign_owner[m['sign']] = current
        for origin in m.get('origins', []):
            if origin in door_owner: raise ValueError('Duplicate leaf for ' + origin)
            door_owner[origin] = current
    bodies += [(current, base, axis, h['rect']) for h in plan]
    total['runs'] += 1; total['houses'] += len(plan); total['modules'] += len(mods)
# --- accounting: which assembled house stands for which sprite card ---------------------------------------------------
def picture(p):      # the card's picture rectangle in town-wide map pixels (offset_x_m: its centre, offset_z_m: its bottom edge)
    mpp, c = p['m_per_px'], p['card']
    x, y = gpx(p['screen'], p['map_x'] + c['offset_x_m'] / mpp, p['map_y'] - c['offset_z_m'] / mpp)
    return (x - c['pixel_w'] / 2.0, y - c['pixel_h'], x + c['pixel_w'] / 2.0, y)
rects = {p['id']: picture(p) for p in all_town}
group = {i: i for i in rects}
def root(i):
    while group[i] != i: group[i] = group[group[i]]; i = group[i]
    return i
ids = sorted(rects); TOUCH = 4.0
for n, a in enumerate(ids):
    for b in ids[n + 1:]:
        ra, rb = rects[a], rects[b]
        if ra[0] - TOUCH <= rb[2] and rb[0] - TOUCH <= ra[2] and ra[1] - TOUCH <= rb[3] and rb[1] - TOUCH <= ra[3]: group[root(a)] = root(b)
wall_house = {o: h for h, cards in run_cards.items() for o in cards}
members = collections.defaultdict(list)
for i in ids: members[root(i)].append(i)
screen_of = {p['id']: p['screen'] for p in all_town}
out['buildings'], stands, orphans = [], {}, []
for n, cards in enumerate(sorted(members.values(), key=lambda c: (min(screen_of[i] for i in c), min(c))), 1):
    runs = sorted({wall_house[i] for i in cards if i in wall_house})
    for i in cards:
        if i in wall_house: stands[i] = wall_house[i]
        elif runs:
            x, y = (rects[i][0] + rects[i][2]) / 2.0, (rects[i][1] + rects[i][3]) / 2.0
            def reach(h):
                (x0, y0), (x1, y1) = run_span[h]
                return (abs(x - min(max(x, min(x0, x1)), max(x0, x1))), abs(y - (y0 + y1) / 2.0), h)
            stands[i] = min(runs, key=reach)
        else: orphans.append(i)
    out['buildings'].append({'id': f'B{n}', 'screens': sorted({screen_of[i] for i in cards}), 'cards': len(cards), 'houses': runs})
for block in out['buildings']:
    block['houses'].extend(rear_owners.pop(min(block['screens'])))
if rear_owners:
    raise ValueError('Rear wings without a corresponding street block')
building_of = {hid: b['id'] for b in out['buildings'] for hid in b['houses']}


def gap_cm(i):
    p = town_card[i]
    if p['class_id'] in ('town_wall_stone_window', 'town_wall_stone_door'):
        pts = [point(*centre(p))]
    else:
        x0, y0, x1, y1 = rects[i]
        pts = [point(x0 + (x1-x0)*u/8, y0 + (y1-y0)*v/8) for u in range(9) for v in range(9)]
    best, nearest = float('inf'), None
    for hid, origin, basis, (x0, y0, x1, y1) in bodies:
        if building_of[hid] != building_of[stands[i]]: continue
        for pos in pts:
            local = (pos-origin)/basis
            x, y = local.real, local.imag
            dist = math.hypot(max(0, x0-x, x-x1), max(0, y0-y, y-y1))
            if dist < best: best, nearest = dist, hid
    if i not in wall_house: stands[i] = nearest
    return best


uncovered = {}
for i in ids:
    if i not in stands: continue
    gap = gap_cm(i)
    if gap > COVER_CM: uncovered[i] = round(gap/100, 1)
for i, hid in {**stands, **door_owner, **sign_owner}.items():
    screens[str(int(i[1:4]))]['stands_for'][i] = hid
for s, row in screens.items():
    if not row['houses']:
        row['houses'].append(dict(id='S'+s+'_cards', modules=[], hide=[]))
    row['houses'][0]['hide'] = sorted(row['stands_for'])
    row['uncovered_m'] = {i: uncovered[i] for i in row['stands_for'] if i in uncovered}
    total['hidden'] += len(row['stands_for'])
    for h in row['houses']:
        if h['id'] in REVIEW: h['review'] = dict(state='placeholder', reason=REVIEW[h['id']])
dest = os.path.join(ROOT, 'Content/Dink/Data/Art/town_houses.json')
json.dump(out, open(dest, 'w'), indent=1)
print(f"accounting: {len(out['buildings'])} buildings, {len(stands)} cards stood for by a house, {len(orphans)} left as sprite cards {sorted(orphans)}, {len(REVIEW)} houses failed review")
by_class = collections.Counter(p['class_id'] for p in all_town if p['id'] in uncovered)
print(f"  {len(stands) - len(uncovered)} cards covered by a house body, {len(uncovered)} not (their picture lay over ground the house does not stand on): {dict(sorted(by_class.items()))}")
print(f"town houses: {len(out['screens'])} screens, {total['runs']} runs cut into {total['houses']} houses, {total['modules']} modules, {total['hidden']} sprite cards hidden -> {dest}")
