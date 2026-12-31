"""Fit the separate family 63 cottage doors and share one roof across map edges."""

KIT = '/Game/Dink/Photoreal/Structures/'
LEAF = KIT + 'SM_Cottage_Door_PR'
OAK = KIT + 'SM_Threshold_Oak'
# The folded shutters reach 1.01 m either side of each window. These
# sockets sit in the clear masonry between the last shutter and quoin.
# Local X, south face and grass limits in cm, before scaling along X.
FACES = {
    KIT + 'SM_Cottage_Thatched_Small_PR': (311, 275, 350, -335),
    KIT + 'SM_Cottage_Thatched_Large_PR': (451, 325, 500, -385),
    KIT + 'SM_Cottage_Thatched_LShape_PR': (391, 540, 450, -500),
}
# The L's projecting wing spans X 10..450 and has a window at 230.
# Screen 350 approaches its west jamb, screen 734 its east jamb.
WEST_WING = 'S350_P09'
CENTRAL = 'S501_P11'
# Keep the proportions fitted to the existing yards on a full build as
# well as a scoped refresh. A new hardbox fit uses a wider map scale.
FRONT_SCALE = {'S350_P09': 1.1572, 'S469_P06': 1.5172, 'S734_P31': 1.1735}
# No trigger for these three painted doors. The offsets in centimetres
# from the sprite hardbox centre put each leaf in the fence gap.
PAINTED_CM = {'S469_P06': (-1151.6, 199.0), 'S532_P09': (-982.8, 234.7),
              'S537_P05': (-925.3, 233.1)}
# The exported apron is level. Bed the downhill corners in the ground
# while keeping the head of the door below the eaves on the uphill side.
# Shell and threshold depths on the three sloping sites. At the
# cobbler's the house sits at 86 cm, the front edge drops to 42 cm
# and the two posts span ground at 67 to 71 cm.
BED_CM = {'S274_P07': (38, 4), 'S350_P09': (51, 8), 'S469_P06': (35, 3)}


def fit(screens, placements, world, pixel):
    """Adjust only the shell, leaf, frame and associated grass exclusion.

    Works on both a fresh assembly and an older published set with hand
    placed yards. A repeated house retains its original sprite ownership.
    """
    sources = {p['id']: p for p in placements}
    for key, row in screens.items():
        n = int(key)
        for house in row['houses']:
            modules = house['modules']
            if not modules or modules[0]['mesh'] not in FACES:
                continue
            body = modules[0]
            socket, front, half, back = FACES[body['mesh']]
            # Footprints were emitted in house order, including the inset
            # copies. Match by depth first (mixed screens include wells).
            candidates = [f for f in row['footprints'] if f['rect_cm'][1] == back
                          or (front == 540 and f['rect_cm'][1] == -360)]
            if not candidates:
                raise ValueError('Missing cottage clearance for ' + house['id'])
            grass = min(candidates, key=lambda f: sum((a-b)**2 for a, b in zip(f['px'], body['px'])))
            owner = house.get('twin_of')
            if owner:
                if len(modules) != 1 or house.get('door'):
                    raise ValueError('Check adjoining cottage ' + house['id'])
                modules.clear()
                row['footprints'].remove(grass)
                for origin in house['hide']:
                    row['stands_for'][origin] = owner
                house['note'] = 'The adjoining screen draws this cottage with ' + owner + '.'
                continue

            door = house.get('door')
            if not door:
                continue
            leaf, = (m for m in modules if m['mesh'] == LEAF)
            anchor = world(n, body['px'])
            rect = (sources[door].get('hardness') or {}).get('rect')
            if rect:
                left, _, right, bottom = rect
                inset = 4 if door == CENTRAL else 5
                step = world(n, ((left + right) / 2, bottom - inset))
                x, y = (round(100 * (s-a), 1) for s, a in zip(step, anchor))
            elif door in PAINTED_CM:
                x, y = PAINTED_CM[door]
            else:
                x = round(leaf['offset_cm'][0] + 72 * leaf['scale'][0], 1)
                y = leaf['offset_cm'][1]
            sx = FRONT_SCALE.get(door, body['scale'][0])
            body['scale'][0] = sx
            if door == WEST_WING:
                socket = 69
            elif door == CENTRAL:
                socket = 0
            elif x < body['offset_cm'][0]:
                socket = -socket
            # Match the oak reveal's 3.04 m opening to a slightly wider
            # leaf. Push the boards clear of the raised stone quoins.
            width = {275: 0.32, 325: 0.39, 540: 0.35}[front] if socket else 0.46
            height = {275: 0.87, 325: 0.92, 540: 0.90}[front] if socket else 0.94
            scale = round(width * 2.15, 4)
            bx, by = round(x - socket * sx, 1), round(y - front - 10, 1)
            bed, sill = BED_CM.get(door, (0, 0))
            body['offset_cm'] = [bx, by, -bed]
            body['scale'][2] = round(1 + bed / 440, 4)
            leaf.update(px=body['px'], offset_cm=[round(x - 72 * scale, 1), y, -sill],
                        scale=[scale, 1.0, height])
            frame = dict(leaf, mesh=OAK, offset_cm=[x, round(y + 4, 1), -sill],
                         yaw=180.0, scale=[width, 0.56, height])
            modules[:] = [m for m in modules if m['mesh'] != OAK]
            modules.insert(2, frame)
            span = round(half * sx + 60, 1)
            grass.update(px=pixel(n, [anchor[0] + bx / 100, anchor[1] + by / 100]),
                         rect_cm=[-span, back, span, front + 160])
            yard = house['note'].partition('; yard: ')[2]
            house['note'] = f"{body['mesh'].split('/')[-1]}, oak surround at {door}"
            if yard:
                house['note'] += '; yard: ' + yard
