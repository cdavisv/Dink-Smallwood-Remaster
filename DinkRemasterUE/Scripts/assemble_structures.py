#!/usr/bin/env python3
"""Offline assembler of structures that the 1997 game draws in several sprites: python3 -I Scripts/assemble_structures.py

Use --headlands for the mainland sea cliffs and --scarps for the larger cliff sheets.
Use --low-cliffs for the fitted sandstone on the small mainland cliff tiles.
Use --rock-beds to bind the Blender plates fitted to the walkable granite.
Use --outcrops to replace only the granite piles inside the original rock outlines.
Use --escarpment to replace only the sandstone ledges, retaining other sets and their original coordinates.
Use --village-cottages to fit the family 63 door frames and share adjoining cottage shells.
Use --kernsin-house to align the two-storey house on 618 with its door and share it with 586.
Use --pond-footing to add the boulder revetment under the pond wall of the stone house on 465. Use --castle-dressing to add the piers and overlays of 23 Dec 2026 to the published curtain walls, which stay where they are.
Use --cave-dressing to add dripstone and rockfall behind the walkable edge of the published cave rooms.
Use --screens=70,187,188,251,270 for a partial refresh when existing sets come from another world scale.
Generate the full set first so shared buildings still have a single owner.

Reads ImportData/placements.json and tools/dinkex/out/sequences.json (frame hotspots and hardboxes) and writes
Content/Dink/Data/Art/structure_sets.json in the schema of town_houses.json (dink-town-houses/3), which
UDinkEnvironmentSubsystem shows instead of the sprite cards (dink.TownHouses 0 keeps the cards). Visual only:
hardness, warps, scripts and origin IDs are untouched; a hidden card keeps its actor, its hardbox and its script.

Why not family rows: a family mesh stands at real size under the middle of its card. The remaster lays the outdoor
screens out at 2.75 to 4 times the sprite scale, so a fence sprite is 18 m of ground and a 4.4 m fence module in the
middle of it leaves gaps; a bridge deck would be a third as wide as the ground the player walks on. Here every
piece is laid along the ground line its sprite stands on and scaled along that line to close the run.

What is assembled (each rule names the sprite frames it reads):
  cave walls         Rock faces along the solid contours of the 16 underground rooms.
  cave shafts        89 frame 10 on the matching opening in landform_holes.json or the flat floor of 85.
  rock masses        Closed pockets on rock tiles, including pockets split over two adjacent screens.
  sandstone ledges   The solid edge below the mainland escarpment on tile sheets 6 and 7.
  snow house         96 frames 1, 2, 3 and 10 on the northern snow ledge.
  snow castle        67 with the down drawbridge of 68 frame 6 along the snow island road.
  Joppa sea walls    80 around the island, including the south gate on screen 451.
  guardroom          186 frames 4 and 5 at the south exit of Goodheart.
  throne room        67 frames 2, 6 and 8 on the indoor map of Goodheart.
  split-rail fence   93 lands/fence/fence-: frame 1 an east-west run, 4 a north-south run seen edge-on, 2 and 5 runs that
                     rise to the right, 3 and 6 runs that fall to the right. The ground line is the frame's hardbox (its
                     middle line, or its diagonal). SM_Fence_SplitRail_4m_PR every 4 m, scaled along the run.
  island fence       424 struct/island/isle- frames 7 (east-west) and 8 (north-south): SM_Island_Fence_Lattice_PR every 4.4 m.
  wooden bridge      58 struct/bridge/brdge-: frames 1-3 are deck pieces of a north-south bridge (the picture is the deck);
                     frames 6, 8, 10 are the far rail of an east-west bridge with the deck boards drawn under it and
                     7, 9, 11 its near rail. Deck modules fill the picture (north-south) or the ground between the
                     two rail lines (east-west); a rope rail stands on each rail line (the far side boarded).
  well               186 struct/landmark/landm- frames 1-3: SM_Well_Stone_PR with SM_Well_ShaftCap_PR (the shaft goes
                     below the ground, which is not cut: the cap closes it with an unlit black disc).
  thatched cottage   63 struct/home: frames 1 (long), 6 (large), 7 and 8 (small), 4 and 5 (two-storey), 10 (L-shaped). The
                     sprite is a house turned 45 degrees; its hardbox is an east-west rectangle. The house stands at real
                     size, square to the screen, its front (south) wall on the hardbox's south line. The door stands on
                     that wall where the warp door sprite (61, 62) or the door picture (63 frames 2, 3) is; the house
                     moves east or west so the door is on its wall. The warp trigger stays where it was, a few metres in
                     front of the wall. Door, chimney and window pictures on such a screen are hidden: the meshes carry
                     their own chimneys and windows.
  island hut         424 struct/island/isle- frames 1-3 (round) and 4-6 (two tiers): the hut at 1.25 x on the middle of its
                     picture, turned so that the doorway looks where the sprite's does (frames differ only in that).

Left to the family rows or to their cards: everything else. Screens and origins that an art manifest dresses
(Content/Dink/Data/Art, schema dink-art/1) are skipped, as the family layer skips them.

The JSON lists per screen `houses` (one per run or structure: id, kind, note, the placements it stands for in `hide`,
and `modules`: mesh package path, px = map pixel of the piece's middle, offset_cm, yaw in Unreal degrees, scale) and
`footprints` (the grass carpet stays out of bridge decks)."""
import collections
import json
import math
import os
import random
import sys

import numpy as np

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
REPO = os.path.dirname(ROOT)
S = '/Game/Dink/Photoreal/Structures/'
FENCE, LATTICE = S + 'SM_Fence_SplitRail_4m_PR', S + 'SM_Island_Fence_Lattice_PR'
DECK, RAIL_ROPE, RAIL_PLANK = S + 'SM_Bridge_Wood_Deck_PR', S + 'SM_Bridge_Wood_Rail_Rope_PR', S + 'SM_Bridge_Wood_Rail_Plank_PR'
WELL, WELL_CAP = S + 'SM_Well_Stone_PR', S + 'SM_Well_ShaftCap_PR'
COTTAGE_DOOR = S + 'SM_Cottage_Door_PR'            # hinge pivot at x = 0, leaf 1.44 m along +X, face to the south
HUT_ROUND, HUT_TWO, HUT_SCALE = S + 'SM_Island_Hut_Round_PR', S + 'SM_Island_Hut_TwoStorey_PR', 1.25
# The two-storey house (63 frames 4, 5): the Stonebrook440 kit's house (SourceAssets/Art/Stonebrook440, imported to /Game/Dink/Kits/Stonebrook440 by
# Scripts/import_stonebrook440.sh). Chosen by eye over SM_Cottage_Thatched_TwoStorey_PR (queue row DS-03, 15 Nov 2026): rounded thatch with a rolled
# eave over drystone rubble, as the 1997 picture; lower walls 11.0 x 8.5 m (eaves 13.3 x 10.8 m), its double door modelled in the south wall 1.73 m
# west of the middle (no separate door leaf).
K440 = '/Game/Dink/Kits/Stonebrook440/'
HOUSE_440 = K440 + 'SM_House_Stonebrook_TwoStorey_01'
MODELLED_DOOR = {HOUSE_440}
TURNED = set()      # filled below: meshes that may be turned off the screen axes
# The yard of screen 440 (the 1997 screen shows a pitchfork, a scythe, an axe, tongs and a hatchet beside the house: the first two are family rows).
# Rows: (mesh, metres east / south of the house middle or None for a map pixel, map pixel or None, yaw, z cm, origins it stands for).
# Pieces that read as solid stand on the closed ground of the house's hardness outline (structure_walk_check.py); the three hand tools lie flat.
YARD_440 = [('SM_Woodpile_Split_01', (5.5 + 0.30, -1.6), None, 90.0, 0.0, []), ('SM_WaterTrough_Oak_01', (-5.5 - 0.45, 1.2), None, 90.0, 0.0, []),
            ('SM_ChoppingBlock_Axe_01', (5.5 + 1.9, 3.0), None, 160.0, 0.0, []), ('SM_Wheelbarrow_Oak_01', (5.5 + 2.6, 0.2), None, 205.0, 0.0, []),
            ('SM_HayBale_01', (5.5 + 1.2, -3.4), None, 12.0, 0.0, []), ('SM_HayBale_01', (5.5 + 1.25, -3.35), None, 96.0, 36.0, []), ('SM_HayBale_01', (5.5 + 2.5, -2.9), None, -24.0, 0.0, []),
            ('SM_Axe_Felling_01', None, 'S440_P23', 205.0, 0.0, ['S440_P23']), ('SM_Tongs_Iron_01', None, 'S440_P24', 40.0, 0.0, ['S440_P24']), ('SM_Hatchet_01', None, 'S440_P25', 120.0, 0.0, ['S440_P25'])]
# class -> (mesh, wall width east-west, wall depth, x of the doorway cut in the front wall or None when the wall is whole); metres
U = '/Game/Dink/Photoreal/Unclaimed/'
CABIN, CABIN_DOOR, CABIN_WINDOW = U + 'SM_Log_Cabin_PR', U + 'SM_Door_Cabin_PR', U + 'SM_Cabin_Window_PR'     # door opening x -1.9..-0.9, window x 1.2..2.2, z 0.95..1.75
# The church of screens 187 / 188 (60 frame 1): SM_Church_PR, nave walls about 21 x 8.4 m (22.3 x 10.6 m over the buttresses), which is the size of
# its 1997 hardbox; the door is in the west gable. Its outer face is 11.125 m west of the centred export pivot. The shared building spans screens 187 and 188.
CHURCH, CHURCH_DOOR = U + 'SM_Church_PR', U + 'SM_Door_Church_PR'
TURNED.update((CABIN, CHURCH))
COTTAGE = {'log_cabin': (CABIN, 7.6, 4.5, -1.4), 'church': (CHURCH, 21.0, 8.4, -8.0),
           'cottage_thatched_small': (S + 'SM_Cottage_Thatched_Small_PR', 7.0, 5.5, None), 'cottage_thatched_large': (S + 'SM_Cottage_Thatched_Large_PR', 10.0, 6.5, None),
           'cottage_thatched_long': (S + 'SM_Cottage_Stonebrook_PR', 18.0, 9.0, 5.3), 'cottage_thatched_two_storey': (HOUSE_440, 11.0, 8.5, -1.73),
           'cottage_thatched_l_shape': (S + 'SM_Cottage_Thatched_LShape_PR', 9.3, 6.0, None)}
FENCE_PITCH, LATTICE_PITCH, DECK_LEN, DECK_WIDTH, RAIL_LEN = 4.0, 4.4, 2.5, 1.76, 2.5   # metres of run per module / deck width
SNAP_PX = 16.0    # fence ends closer than this (map pixels) are one corner

MODES = {'--debug', '--village-cottages', '--kernsin-house', '--pond-footing', '--castle-dressing', '--cave-dressing', *('--'+k for k in ('escarpment', 'outcrops', 'rock-beds', 'low-cliffs', 'headlands', 'scarps'))}
if __name__ == '__main__':
    unknown = [a for a in sys.argv[1:] if a not in MODES and not a.startswith('--screens=')]
    if unknown:      # an unknown option (--help too) must never fall through to the full rebuild, which rewrites every set
        sys.exit(f'{__doc__}\nunknown option: {" ".join(unknown)}; known: {" ".join(sorted(MODES))} --screens=<list>')

placements = json.load(open(os.path.join(ROOT, 'ImportData/placements.json')))['placements']
sys.path.insert(0, os.path.join(ROOT, 'Scripts'))
from village_cottages import fit as fit_cottages  # noqa: E402
from escarpment import ledges  # noqa: E402
from outcrops import outcrops  # noqa: E402
from export_import_bundle import label_components    # noqa: E402
COLLISION = json.load(open(os.path.join(ROOT, 'ImportData/collision.json')))['screens']
BLOCKING = ('solid', 'low', 'sprite', 'warp', 'fill_water', 'fill_solid')
GATE, GATE_POST = S + 'SM_Fence_Gate_PR', S + 'SM_Fence_GatePost_PR'
_BLOCKED = {}


def blocked3(screen):
    """bool (1200, 1800): the 1997 hardness of the screen and its eight neighbours (the screen is the middle; a screen that
    does not exist is closed). What stops the player; a warp rectangle counts, it takes the player away."""
    if screen not in _BLOCKED:
        big = np.ones((1200, 1800), bool)
        for dr in (-1, 0, 1):
            for dc in (-1, 0, 1):
                c, r = (screen - 1) % 32 + dc, (screen - 1) // 32 + dr
                row = COLLISION.get('SCR_%03d' % (r * 32 + c + 1)) if 0 <= c < 32 and 0 <= r < 24 else None
                if row is None:
                    continue
                m = np.zeros((400, 600), bool)
                for k in BLOCKING:
                    for x0, y0, x1, y1 in row.get(k) or []:
                        m[max(0, y0):y1, max(0, x0):x1] = True
                big[(dr + 1) * 400:(dr + 2) * 400, (dc + 1) * 600:(dc + 2) * 600] = m
        _BLOCKED[screen] = big
    return _BLOCKED[screen]


def closed_ground(screen, x, y):
    """The closed ground around map pixel (x, y): the hardness outline the 1997 map draws round a building together with the
    ground inside it, which has hardness 0 but cannot be walked to. bool (1200, 1800) in the block of blocked3, or None."""
    big = blocked3(screen)
    lab, _ = label_components(~big)
    rim = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])).tolist()) - {0}
    closed = ~np.isin(lab, sorted(rim)) if rim else np.ones_like(big)
    lab2, _ = label_components(closed)
    v = lab2[int(round(y)) + 400, int(round(x)) + 600] if 0 <= y + 400 < 1200 and 0 <= x + 600 < 1800 else 0
    return (lab2 == v) if v else None


_OPEN = {}


def open_area(screen, hx, hy, sx, sy, rect_m, core=0.25):
    """m2 of a rectangle (metres east / south of map pixel (hx, hy), shrunk by `core`) on ground the player can walk to"""
    if screen not in _OPEN:
        lab, _ = label_components(~blocked3(screen))
        rim = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])).tolist()) - {0}
        _OPEN[screen] = np.isin(lab, sorted(rim))
    x0, y0 = int(math.floor(hx + (rect_m[0] + core) / sx)) + 600, int(math.floor(hy + (rect_m[1] + core) / sy)) + 400
    x1, y1 = int(math.ceil(hx + (rect_m[2] - core) / sx)) + 600, int(math.ceil(hy + (rect_m[3] - core) / sy)) + 400
    return float(_OPEN[screen][max(0, y0):max(0, y1), max(0, x0):max(0, x1)].sum()) * sx * sy


def open_rot(screen, hx, hy, sx, sy, cx, cy, W, D, yaw, core=0.25, step=0.25):
    """m2 of a W x D rectangle (middle cx, cy metres east / south of map pixel (hx, hy), turned by yaw degrees, shrunk by `core`) on ground the player can walk to"""
    open_area(screen, hx, hy, sx, sy, (0, 0, 0, 0))
    a = math.radians(yaw); lx, ly = np.meshgrid(np.arange(-W / 2 + core, W / 2 - core + 1e-6, step), np.arange(-D / 2 + core, D / 2 - core + 1e-6, step))
    x = np.rint(hx + (cx + lx * math.cos(a) - ly * math.sin(a)) / sx).astype(int) + 600; y = np.rint(hy + (cy + lx * math.sin(a) + ly * math.cos(a)) / sy).astype(int) + 400
    ok = (x >= 0) & (x < 1800) & (y >= 0) & (y < 1200)
    return float(_OPEN[screen][y[ok], x[ok]].sum()) * step * step


CASTLE = {'wall': S + 'SM_Castle_Wall_8m', 'tower': S + 'SM_Castle_Tower_Round', 'gate': S + 'SM_Castle_Gatehouse'}
# 23 Dec 2026: every 8 m of curtain wall was the same module with a hard joint to the next. A pilaster pier now stands over each
# joint of a run, and overlays dress single modules: a repair patch or a stepped buttress on the field face, a blind arch on the
# courtyard face (SourceAssets/Art/PhotorealPass/Structures/tools/castle_variants.py). The wall module keeps its name and place.
CASTLE_PIER, CASTLE_BUTTRESS, CASTLE_PATCH, CASTLE_ARCH = (S + 'SM_Castle_Wall_' + n for n in ('Pier', 'Buttress', 'Patch', 'Arch'))


def castle_dressing(rng, count, buttress_ok=lambda i, t: True):
    """overlays for a run of `count` wall modules -> [(mesh, module index, metres along the wall from that module's middle)];
    a pier belongs to the joint after its module (offset = half a module, filled in by the caller as None)"""
    out = [(CASTLE_PIER, i, None) for i in range(count - 1)]
    last = None
    for i in range(count):
        r = rng.random()
        kind = CASTLE_BUTTRESS if r < 0.28 else CASTLE_PATCH if r < 0.55 else None
        if kind == last == CASTLE_BUTTRESS:
            kind = CASTLE_PATCH
        t = rng.uniform(-1.6, 1.6)
        if kind == CASTLE_BUTTRESS and not buttress_ok(i, t):
            kind = None
        if kind:
            out.append((kind, i, t))
        last = kind
        if rng.random() < 0.38:
            out.append((CASTLE_ARCH, i, rng.uniform(-1.8, 1.8)))
    return out

CASTLE_PITCH, CASTLE_WALL_Z, CASTLE_TOWER = 8.0, 1.5, 1.6      # metres of run per wall module; height scale of the walls; scale of the towers


def block_of(c0, r0, c1, r1):
    """blocked (True) over the screens of columns c0..c1, rows r0..r1 (0-based); a screen that does not exist and the map's own
    edge are closed. -> bool array with a one-pixel closed frame where the block ends at the edge of the map."""
    big = np.ones(((r1 - r0 + 1) * 400, (c1 - c0 + 1) * 600), bool)
    for r in range(r0, r1 + 1):
        for c in range(c0, c1 + 1):
            row = COLLISION.get('SCR_%03d' % (r * 32 + c + 1))
            if row is None:
                continue
            m = np.zeros((400, 600), bool)
            for k in BLOCKING:
                for x0, y0, x1, y1 in row.get(k) or []:
                    m[max(0, y0):y1, max(0, x0):x1] = True
            big[(r - r0) * 400:(r - r0 + 1) * 400, (c - c0) * 600:(c - c0 + 1) * 600] = m
    if r0 == 0: big[0, :] = True
    if r1 == 23: big[-1, :] = True
    if c0 == 0: big[:, 0] = True
    if c1 == 31: big[:, -1] = True
    return big


def snow_castle():
    """The island has a narrow playable strip between two open outlines. Following a
    closed polygon here builds on the wrong side of the road. These survey points
    are in 1997 pixels from the NW corner of screen 14, at 9 cm per pixel."""
    per = collections.defaultdict(list)
    pictures = collections.defaultdict(list)
    for p in placements:
        if p['group'] == 'snow_isle' and p['vision'] == 0 and (p['seq'] == 67 or p['id'] == 'S080_P05'):
            pictures[p['screen']].append(p)

    def put(mesh, x, y, yaw, scale, z):
        c, r = int(x // 600), int(y // 400)
        n = 14 + c + 32 * r
        per[n].append(dict(mesh=mesh, px=[round(x - c * 600, 2), round(y - r * 400, 2)],
                           offset_cm=[0, 0, z], yaw=round(yaw % 360, 3), scale=[round(v, 5) for v in scale]))

    def curtain(points, height):
        for (x, y), (u, v) in zip(points, points[1:]):
            dx, dy = u - x, v - y
            length = math.hypot(dx, dy) * 0.09
            count = max(1, round(length / CASTLE_PITCH))
            yaw = math.degrees(math.atan2(dy, dx))
            for i in range(count):
                t = (i + 0.5) / count
                put(CASTLE['wall'], x + t * dx, y + t * dy, yaw,
                    [(length / count + 0.04) / CASTLE_PITCH, 1.0, height], -95)
            if height < 1.0:                             # the low lake wall keeps its plain face
                continue
            rng = random.Random(int(x * 7 + y * 13 + u * 3 + v))
            # Snow Castle: the survey lines do not say which side the road is on, so no buttress (it projects 42 cm) and no patch
            for mesh, i, t in castle_dressing(rng, count, lambda i, t: False):
                if mesh == CASTLE_PATCH:
                    continue
                f = (i + 1.0) / count if t is None else (i + 0.5) / count + t / max(length, 1e-6)
                put(mesh, x + f * dx, y + f * dy, yaw, [1.0, 1.0, height], -95)

    # Roadside curtain. End each bay inside its tower or gate pier.
    curtain([(574, 825), (639, 851), (639, 921), (786, 925), (1140, 1102), (1186, 1102),
             (1186, 1197), (1310, 1197), (1445, 1055), (1515, 1055), (1560, 1080), (1615, 1080),
             (1642, 1046)], 1.19)
    curtain([(1720, 1045), (1760, 1045), (1795, 1010), (1795, 875), (1885, 875),
             (2435, 580), (2546, 580), (2580, 541), (2580, 474)], 1.19)
    # The return walls and inner ward are visible above the parapet from the valley.
    curtain([(2580, 474), (2298, 398), (1598, 58), (1500, 430), (705, 45),
             (574, 825)], 1.35)
    curtain([(736, 886), (1500, 510), (1500, 430)], 1.32)
    curtain([(1500, 510), (2270, 398)], 1.32)
    for x, y, size in [(574, 813, 1.48), (736, 886, 1.67), (1151, 1072, 1.32), (1250, 1158, 1.63),
                       (1477, 1013, 1.53), (1765, 1005, 1.32), (1863, 836, 1.48), (2190, 663, 1.35),
                       (2532, 532, 1.72), (2549, 473, 1.33), (2298, 398, 1.51), (1598, 58, 1.62),
                       (705, 45, 1.6), (1500, 510, 2.27)]:
        put(CASTLE['tower'], x, y, 0, [size, size, size], -95)

    # The north paving used to end in a straight cut over the ice.
    # Tie the two existing corner towers together with a lower lake wall.
    # All pieces sit on the far side of the inner ward, away from the road.
    curtain([(705, 4), (1598, 4)], .73)
    for x in (1006, 1340):
        put(CASTLE['tower'], x, 8, 0, [.94, .94, .93], -95)

    # Broken shelves under the two snow banks. Their horizontal offsets
    # carry the feet over the frozen water while the pivots stay on land.
    shelves = ('Shelf', 'Crown', 'Heel', 'Rubble', 'Spur')
    for start, end in ((224, 710), (1591, 1914)):
        for j, x in enumerate(range(start, end, 39)):
            i = (start + 3*j) % len(shelves)
            size = 1.02 + .16*math.sin(j*2.28)
            angle = (11*j + start) % 35 - 17 + 180*(j % 2)
            put(S+'SM_Outcrop_'+shelves[i]+'_PR', x, 2, angle,
                [size, .77 + .17*math.cos(j*1.65), .51 + .09*math.sin(j*2.1)], -70)
            per[14 + x//600][-1]['offset_cm'][1] = round(-70 + 69*math.cos(j*1.13), 2)

    # The centre of the wide warp is blocked by a rock spur. Its clear east
    # channel, directly south of the drawbridge sprite, is the way in.
    put(CASTLE['gate'], 1682, 1034, 0, [1.23, 1.12, 1.24], -50)
    put(U + 'SM_Castle_Drawbridge_PR', 1682, 1080, 0, [1.2, 1.0, 1.0], -9)
    put(U + 'SM_Banner_Red_PR', 1682, 1067, 180, [1.5, 2, 2.82], 651)

    result = {}
    for n in sorted(set(per) | set(pictures)):
        result[n] = dict(mods=per[n], hide=pictures[n],
                         note='Snow Castle curtain walls, inner ward and drawbridge on the island approach.')
    return result


def castles():
    """Curtain walls of the castles (sprite family 67): the 1997 map draws a castle as one closed hardness outline several screens
    wide, with a handful of wall and tower pictures on it. Kit wall modules run along that outline (so the wall the player sees
    is the line that stops him), a round tower stands at the outline corner nearest each tower picture and the gatehouse where
    the gate picture or the door's warp is. -> {screen: (modules, [placements hidden], note)}"""
    out = snow_castle()
    cast = [p for p in placements if p['group'] != 'snow_isle' and p['seq'] == 67 and p.get('vision', 0) == 0 and p['screen'] not in SKIP_SCREENS and p['id'] not in SKIP_ORIGINS]
    todo = sorted({p['screen'] for p in cast}); groups = []
    while todo:                                        # screens that touch (also diagonally) are one castle
        g = {todo.pop(0)}; grew = True
        while grew:
            grew = False
            for n in list(todo):
                if any(abs((n - 1) % 32 - (m - 1) % 32) <= 1 and abs((n - 1) // 32 - (m - 1) // 32) <= 1 for m in g):
                    g.add(n); todo.remove(n); grew = True
        groups.append(sorted(g))
    for g in groups:
        c0, c1 = max(0, min((n - 1) % 32 for n in g) - 1), min(31, max((n - 1) % 32 for n in g) + 1)
        r0, r1 = max(0, min((n - 1) // 32 for n in g) - 1), min(23, max((n - 1) // 32 for n in g) + 1)
        big = block_of(c0, r0, c1, r1)
        gp = lambda p: ((( p['screen'] - 1) % 32 - c0) * 600 + p['map_x'], ((p['screen'] - 1) // 32 - r0) * 400 + p['map_y'])
        lab, _ = label_components(~big)
        rim = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])).tolist()) - {0}
        closed = ~np.isin(lab, sorted(rim)) if rim else np.ones_like(big)
        lab2, _ = label_components(closed)
        mine = [p for p in cast if p['screen'] in g]
        doors_ = [p for p in placements if p['screen'] in g and p.get('vision', 0) == 0 and p.get('class_id') == 'castle_door']
        hits = collections.Counter(int(lab2[min(big.shape[0] - 1, max(0, int(gp(p)[1]))), min(big.shape[1] - 1, max(0, int(gp(p)[0])))]) for p in mine)
        hits.pop(0, None)
        if not hits:
            total['castle_without_closed_ground'] += 1; continue
        v = hits.most_common(1)[0][0]; region = lab2 == v
        if region.sum() < 40000 and '--debug' in sys.argv: print('small castle', g, int(region.sum()), dict(hits))
        if region.sum() < 40000:                       # a few metres of wall, not a castle: left to the cards
            total['castle_too_small'] += 1; continue
        core = shrink(region, 8)
        poly = simplify(outline(core), 24.0)
        if len(poly) < 3:
            continue
        mpp_at = lambda x, y: SCREEN_MPP.get(int(min(r1, max(r0, r0 + y // 400))) * 32 + int(min(c1, max(c0, c0 + x // 600))) + 1, (0.1, 0.1))
        open_ = np.isin(lab, sorted(rim))

        def beside_open(x, y, r=36):
            xi, yi = int(round(x)), int(round(y))
            return bool(open_[max(0, yi - r):yi + r + 1, max(0, xi - r):xi + r + 1].any())
        towers = []
        for p in mine:
            if p['class_id'] != 'castle_tower_round':
                continue
            x, y = gp(p); vx = min(poly, key=lambda q: math.hypot(q[0] - x, q[1] - y))
            if math.hypot(vx[0] - x, vx[1] - y) <= 260 and beside_open(*vx) and all(math.hypot(vx[0] - t[0], vx[1] - t[1]) > 60 for t in towers):
                towers.append(vx)
        if len(towers) < 2:                            # a stray wall picture (an interior sheet, a ruin): left to its cards
            total['castle_without_towers'] += 1; continue
        tr = 3.1 * CASTLE_TOWER
        moved = []
        for t in towers:                               # the tower stands inside the corner: its outer side one metre past the wall line, the rest on closed ground
            ys_, xs_ = np.nonzero(region[max(0, int(t[1]) - 90):int(t[1]) + 90, max(0, int(t[0]) - 90):int(t[0]) + 90])
            sx, sy = mpp_at(*t); cx_, cy_ = xs_.mean() + max(0, int(t[0]) - 90), ys_.mean() + max(0, int(t[1]) - 90)
            dx, dy = (cx_ - t[0]) * sx, (cy_ - t[1]) * sy; L = math.hypot(dx, dy) or 1.0
            moved.append((t[0] + dx / L * (tr - 0.5) / sx, t[1] + dy / L * (tr - 0.5) / sy))
        towers = moved
        gates = []
        for p in placements:
            if p['screen'] in g and p.get('vision', 0) == 0 and (p.get('class_id') in ('castle_gatehouse', 'castle_door') or (p.get('is_warp') and (p.get('class_id') or '').startswith('door'))):
                x, y = gp(p); best = None
                for i, a in enumerate(poly):
                    b = poly[(i + 1) % len(poly)]; L2 = (b[0] - a[0]) ** 2 + (b[1] - a[1]) ** 2 or 1e-9
                    t = max(0.0, min(1.0, ((x - a[0]) * (b[0] - a[0]) + (y - a[1]) * (b[1] - a[1])) / L2)); q = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
                    d = math.hypot(q[0] - x, q[1] - y)
                    if best is None or d < best[0]: best = (d, q, a, b)
                if best and best[0] <= 90 and all(math.hypot(best[1][0] - q[1][0], best[1][1] - q[1][1]) > 120 for q in gates):
                    gates.append(best)
        mods = []          # (global px x, y, mesh, yaw, scale)

        def facing(x, y, yaw):
            """yaw turned by 180 when the module's field face (-Y) would look into the castle"""
            a = math.radians(yaw); ox, oy = math.sin(a), -math.cos(a)
            xi, yi = int(round(x + 14 * ox)), int(round(y + 14 * oy))
            inside = 0 <= yi < region.shape[0] and 0 <= xi < region.shape[1] and core[yi, xi]
            return yaw + 180.0 if inside else yaw
        for t in towers:
            mods.append((t[0], t[1], CASTLE['tower'], 0.0, [CASTLE_TOWER] * 3))
        for d, q, a, b in gates:
            sx, sy = mpp_at(*q); yaw = math.degrees(math.atan2((b[1] - a[1]) * sy, (b[0] - a[0]) * sx))
            yaw = facing(q[0], q[1], yaw); a_ = math.radians(yaw); ix, iy = -math.sin(a_), math.cos(a_)      # into the castle
            # the gate block is 6 m deep with its turrets: it stands back so that its field face is on the wall's, not on the road
            mods.append((q[0] + 2.6 * ix / sx, q[1] + 2.6 * iy / sy, CASTLE['gate'], yaw, [1.25, 1.25, 1.25]))

        def keep(x, y):
            sx, sy = mpp_at(x, y)
            if not beside_open(x, y):
                return False
            if any(math.hypot((x - t[0]) * sx, (y - t[1]) * sy) < tr - 0.6 for t in towers):
                return False
            return not any(math.hypot((x - q[1][0]) * sx, (y - q[1][1]) * sy) < 6.3 for q in gates)     # the walls end inside the gatehouse: at 7.2 m a dark slit stood on each side of it (402)
        length = 0.0
        for a, b in yard_runs(poly, mpp_at((poly[0][0]), poly[0][1]), keep, min_m=3.0):
            mid = ((a[0] + b[0]) / 2, (a[1] + b[1]) / 2); sx, sy = mpp_at(*mid)
            ux, uy = (b[0] - a[0]) * sx, (b[1] - a[1]) * sy; L = math.hypot(ux, uy) or 1.0
            nx, ny = uy / L, -ux / L                   # a unit normal (metres); made to point out of the castle
            turned = False
            if core[min(core.shape[0] - 1, max(0, int(round(mid[1] + 14 * ny / sy)))), min(core.shape[1] - 1, max(0, int(round(mid[0] + 14 * nx / sx))))]:
                nx, ny = -nx, -ny; turned = True
            # The outline is a staircase of tiles and the wall is straight: the wall is moved in until its field face (0.9 m out from
            # its middle) no longer stands on ground the player can reach, so the wall he sees is never in front of the line that stops him.
            shift = 0.0
            while shift < 4.0:
                bad = 0; n_ = max(2, int(L / 0.5))
                for k in range(n_):
                    px_ = a[0] + (b[0] - a[0]) * (k + 0.5) / n_ + (0.9 - shift) * nx / sx; py_ = a[1] + (b[1] - a[1]) * (k + 0.5) / n_ + (0.9 - shift) * ny / sy
                    yi, xi = int(round(py_)), int(round(px_))
                    bad += bool(0 <= yi < open_.shape[0] and 0 <= xi < open_.shape[1] and open_[yi, xi])
                if bad <= 0.04 * n_:
                    break
                shift += 0.2
            a2 = (a[0] - shift * nx / sx, a[1] - shift * ny / sy); b2 = (b[0] - shift * nx / sx, b[1] - shift * ny / sy)
            # each run is 1.2 m longer at both ends: runs moved in by different amounts would leave slits one can see through
            L0 = L
            ex, ey = ux / L * 1.2 / sx, uy / L * 1.2 / sy
            a2 = (a2[0] - ex, a2[1] - ey); b2 = (b2[0] + ex, b2[1] + ey)
            ms, L = run_modules(CASTLE['wall'], a2, b2, (sx, sy), CASTLE_PITCH)
            length += L
            for m in ms:
                mods.append((m['px'][0], m['px'][1], m['mesh'], m['yaw'] + (180.0 if turned else 0.0), [m['scale'][0] * 1.012, 1.0, CASTLE_WALL_Z]))      # 1.2 % (10 cm) overlap: the joints showed as dark slits (433)
            if ms:
                rng = random.Random(int(a2[0] * 7 + a2[1] * 13 + b2[0] * 3 + b2[1]))
                tx, ty = ux / L0 / sx, uy / L0 / sy          # map pixels per metre along the run
                step = L / len(ms)

                def clear(i, t, out=1.4):
                    # a buttress stands 0.42 m out of the field face: only where that ground is not open to the player
                    for d in (-0.8, 0.0, 0.8):
                        qx = ms[i]['px'][0] + (t + d) * tx + out * nx / sx; qy = ms[i]['px'][1] + (t + d) * ty + out * ny / sy
                        yi, xi = int(round(qy)), int(round(qx))
                        if 0 <= yi < open_.shape[0] and 0 <= xi < open_.shape[1] and open_[yi, xi]:
                            return False
                    return True
                for mesh, i, t in castle_dressing(rng, len(ms), clear):
                    t = step / 2 if t is None else t
                    mods.append((ms[i]['px'][0] + t * tx, ms[i]['px'][1] + t * ty, mesh, ms[i]['yaw'] + (180.0 if turned else 0.0), [1.0, 1.0, CASTLE_WALL_Z]))
            # The wall module has no end faces. Where a run ends beside one that was moved in by another amount, its open end showed
            # as a black slit one sees through (433, and left of the gatehouse of 402). Each end is closed by a 2.5 m piece of the
            # same wall turned across it, standing inside the wall's own thickness (2.6 m), its face 5 cm proud of the end.
            if ms:
                yaw_run = ms[0]['yaw']
                for end, sign in ((a2, 1.0), (b2, -1.0)):
                    cx_, cy_ = end[0] + sign * ux / L0 * 1.25 / sx, end[1] + sign * uy / L0 * 1.25 / sy
                    mods.append((cx_, cy_, CASTLE['wall'], yaw_run + 90.0, [2.5 / CASTLE_PITCH, 1.0, CASTLE_WALL_Z]))
        per = collections.defaultdict(list)
        for x, y, mesh, yaw, sc in mods:
            c, r = int(min(c1, max(c0, c0 + x // 600))), int(min(r1, max(r0, r0 + y // 400))); n = r * 32 + c + 1
            if 'SCR_%03d' % n not in COLLISION:              # no such screen (the edge of a sheet): the nearest screen of the castle carries it
                n = min(g, key=lambda m: abs((m - 1) % 32 - c) + abs((m - 1) // 32 - r)); c, r = (n - 1) % 32, (n - 1) // 32
            per[n].append({'mesh': mesh, 'px': [round(x - (c - c0) * 600, 2), round(y - (r - r0) * 400, 2)], 'offset_cm': [0.0, 0.0, 0.0], 'yaw': round(yaw % 360.0, 2), 'scale': [round(v_, 4) for v_ in sc]})
        note = 'castle of screens %s: %.0f m of curtain wall along its hardness outline, %d towers, %d gatehouses' % (', '.join(str(n) for n in g), length, len(towers), len(gates))
        total['castles'] += 1; total['castle_modules'] += len(mods)
        screens_with = sorted(per)
        for n in sorted(set(g) | set(per)):
            hide = [p for p in mine + (doors_ if gates else []) if p['screen'] == n]
            # a screen of the castle whose pictures lie inside the outline has no module of its own: its cards are stood for by the
            # nearest screen's part of the wall (the loader hides by origin, whichever screen names it)
            out.setdefault(n, {'mods': per.get(n, []), 'hide': hide, 'note': note})
        lonely = [n for n in g if not per.get(n)]
        for n in lonely:
            if screens_with:
                tgt = min(screens_with, key=lambda m: abs((m - 1) % 32 - (n - 1) % 32) + abs((m - 1) // 32 - (n - 1) // 32))
                # the loader hides cards screen by screen, so the lonely screen keeps a set of its own: one wall module of the nearest
                # screen's wall, a little smaller, inside that wall (the trick of the cottage twins)
                src = next((m for m in out[tgt]['mods'] if m['mesh'] == CASTLE['wall']), out[tgt]['mods'][0]); m = dict(src)
                gx = src['px'][0] + ((tgt - 1) % 32 - (n - 1) % 32) * 600.0; gy = src['px'][1] + ((tgt - 1) // 32 - (n - 1) // 32) * 400.0
                m['px'] = [round(gx, 2), round(gy, 2)]; m['scale'] = [round(v_ * 0.97, 4) for v_ in src['scale']]
                out[n]['mods'] = [m]; out[n]['note'] += '; this screen holds no part of the wall: one module inside the wall of screen %d stands for its pictures' % tgt
    return out


def shrink(mask, r):
    out = mask.copy()
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            if dx * dx + dy * dy > r * r or (dx == 0 and dy == 0):
                continue
            sh = np.zeros_like(mask)
            sh[max(0, -dy):mask.shape[0] + min(0, -dy), max(0, -dx):mask.shape[1] + min(0, -dx)] = mask[max(0, dy):mask.shape[0] + min(0, dy), max(0, dx):mask.shape[1] + min(0, dx)]
            out &= sh
    return out


def outline(mask):
    """the longest closed boundary of a mask as a list of pixel-corner points (x, y), walked with the inside on the right"""
    m = np.pad(mask, 1); nxt = collections.defaultdict(list)
    ys, xs = np.nonzero(m)
    for y, x in zip(ys.tolist(), xs.tolist()):
        if not m[y - 1, x]: nxt[(x, y)].append((x + 1, y))
        if not m[y, x + 1]: nxt[(x + 1, y)].append((x + 1, y + 1))
        if not m[y + 1, x]: nxt[(x + 1, y + 1)].append((x, y + 1))
        if not m[y, x - 1]: nxt[(x, y + 1)].append((x, y))
    best = []
    while nxt:
        start = next(iter(nxt)); loop = [start]; cur = start
        while True:
            outs = nxt[cur]; b = outs.pop()
            if not outs: del nxt[cur]
            if b == start: break
            loop.append(b); cur = b
            if cur not in nxt: break
        if len(loop) > len(best): best = loop
    return [(x - 1, y - 1) for x, y in best]


def simplify(pts, tol):
    """Douglas-Peucker on a closed outline"""
    def dp(a):
        if len(a) < 3: return a
        (x0, y0), (x1, y1) = a[0], a[-1]; L = math.hypot(x1 - x0, y1 - y0) or 1e-9
        d = [abs((x1 - x0) * (y0 - y) - (x0 - x) * (y1 - y0)) / L for x, y in a[1:-1]]
        i = max(range(len(d)), key=d.__getitem__)
        if d[i] <= tol: return [a[0], a[-1]]
        return dp(a[:i + 2])[:-1] + dp(a[i + 1:])
    if len(pts) < 4: return pts
    far = max(range(len(pts)), key=lambda i: math.hypot(pts[i][0] - pts[0][0], pts[i][1] - pts[0][1]))
    return dp(pts[:far + 1])[:-1] + dp(pts[far:] + [pts[0]])[:-1]


def yard_runs(poly, mpp, keep, step_m=0.25, min_m=1.6, closed=True):
    """the stretches of an outline (map pixels; closed, or an open line) where keep(x, y) holds: [(a, b)] along its edges, each at least min_m long"""
    runs = []
    for i, a in enumerate(poly if closed else poly[:-1]):
        b = poly[(i + 1) % len(poly)]
        L = math.hypot((b[0] - a[0]) * mpp[0], (b[1] - a[1]) * mpp[1]); n = max(1, int(math.ceil(L / step_m)))
        flags = [keep(a[0] + (b[0] - a[0]) * (k + 0.5) / n, a[1] + (b[1] - a[1]) * (k + 0.5) / n) for k in range(n)]
        k = 0
        while k < n:
            if not flags[k]:
                k += 1; continue
            j = k
            while j < n and flags[j]: j += 1
            if (j - k) * L / n >= min_m:
                runs.append(((a[0] + (b[0] - a[0]) * k / n, a[1] + (b[1] - a[1]) * k / n), (a[0] + (b[0] - a[0]) * j / n, a[1] + (b[1] - a[1]) * j / n)))
            k = j
    return runs


def yard(screen, seed, picture_rect, mpp, mesh, pitch, keep, inset_px=6, reach_px=45):
    """Fence modules along the closed ground a building stands in. The remaster lays these screens out at three to four times the
    sprite scale while a house keeps its real size, so the blocked ground is far larger than the house: without the fence the
    player is stopped metres away from it by nothing he can see. The closed ground is taken within reach_px of the picture
    (it often runs on into a cliff, a shore or the next house); the fence stands only where open ground lies just outside it.
    -> (modules, note) or ([], reason)."""
    region = closed_ground(screen, *seed)
    if region is None:
        return [], 'no closed ground at the building'
    x0, y0, x1, y1 = [int(round(v)) for v in picture_rect]
    win = np.zeros_like(region); win[max(0, y0 - reach_px + 400):y1 + reach_px + 400, max(0, x0 - reach_px + 600):x1 + reach_px + 600] = True
    lab, _ = label_components(region & win)
    v = lab[int(round(seed[1])) + 400, int(round(seed[0])) + 600]
    if not v:
        return [], 'no closed ground at the building'
    region = lab == v
    core = shrink(region, inset_px)
    if not core.any():
        return [], 'the closed ground is too narrow for a fence line'
    walk = ~blocked3(screen)
    lab, _ = label_components(walk)
    rim = set(np.unique(np.concatenate([lab[0], lab[-1], lab[:, 0], lab[:, -1]])).tolist()) - {0}
    open_ = np.isin(lab, sorted(rim))
    r = inset_px + 5

    def beside_open(x, y):
        xi, yi = int(round(x)) + 600, int(round(y)) + 400
        return bool(open_[max(0, yi - r):yi + r + 1, max(0, xi - r):xi + r + 1].any())
    poly = [(x - 600, y - 400) for x, y in simplify(outline(core), 4.0)]
    mods = []; total = 0.0
    for a, b in yard_runs(poly, mpp, lambda x, y: keep(x, y) and beside_open(x, y)):
        m, length = run_modules(mesh, a, b, mpp, pitch); mods += m; total += length
    if not mods:
        return [], 'no open ground beside the closed ground'
    return mods, '%.0f m of fence in %d modules along its hardness outline' % (total, len(mods))


FRAMES = {(q['seq'], f['frame']): f for q in json.load(open(os.path.join(REPO, 'tools/dinkex/out/sequences.json')))['sequences'] for f in q['frames']}


def dressed():
    """screens and origins an art manifest handles (FDinkFamilyPrecedence::AddManifest)"""
    screens, origins = set(), set()
    art = os.path.join(ROOT, 'Content/Dink/Data/Art')
    for fn in sorted(os.listdir(art)):
        if not fn.endswith('.json'):
            continue
        try:
            d = json.load(open(os.path.join(art, fn)))
        except ValueError:
            continue
        if not isinstance(d, dict) or d.get('schema') != 'dink-art/1':
            continue
        for field in ('replacements', 'warp_overrides'):
            origins.update(x['origin'] for x in d.get(field) or [] if isinstance(x, dict) and x.get('origin'))
        origins.update(o for o in d.get('hide_origins') or [] if isinstance(o, str))
        hv = d.get('hide_origins_by_vision')
        for lst in (hv.values() if isinstance(hv, dict) else [hv] if isinstance(hv, list) else []):
            origins.update(o for o in lst or [] if isinstance(o, str))
        for field in ('hide_screen_visuals', 'authored_collision_screens'):
            screens.update(int(x) for x in d.get(field) or [] if isinstance(x, (int, float)))
        if d.get('elements') and isinstance(d.get('screen'), (int, float)):
            screens.add(int(d['screen']))
    return screens, origins


_SCREENS = {q['screen']: q for q in json.load(open(os.path.join(ROOT, 'ImportData/screens.json')))['screens']}


def _world(n, px):
    c = _SCREENS[n]['corners']; u, v = px[0] / 600.0, px[1] / 400.0
    top = [c['nw'][i] + (c['ne'][i] - c['nw'][i]) * u for i in (0, 1)]; bot = [c['sw'][i] + (c['se'][i] - c['sw'][i]) * u for i in (0, 1)]
    return [top[i] + (bot[i] - top[i]) * v for i in (0, 1)]


SKIP_SCREENS, SKIP_ORIGINS = dressed()
SCREEN_MPP, SCREEN_SHEET = {}, {}
for _p in placements:
    SCREEN_MPP.setdefault(_p['screen'], (_p['scale_x'], _p['scale_y']))
for _s in _SCREENS.values():      # a screen without placements
    SCREEN_SHEET[_s['screen']] = _s.get('sheet')
    _c = _s.get('corners')
    if _c:
        SCREEN_MPP.setdefault(_s['screen'], (math.hypot(_c['ne'][0] - _c['nw'][0], _c['ne'][1] - _c['nw'][1]) / 600.0, math.hypot(_c['sw'][0] - _c['nw'][0], _c['sw'][1] - _c['nw'][1]) / 400.0))
by_screen = collections.defaultdict(list)
for p in placements:
    if p['screen'] not in SKIP_SCREENS and p['id'] not in SKIP_ORIGINS and p.get('vision', 0) == 0:
        by_screen[p['screen']].append(p)


def unique(ps):
    """the bundle lists some placements twice (a background and a live copy at the same point, sometimes a pixel apart): one piece for both"""
    out = []
    for p in ps:
        twin = next((q for q in out if q['seq'] == p['seq'] and q['frame'] == p['frame'] and abs(q['map_x'] - p['map_x']) <= 2 and abs(q['map_y'] - p['map_y']) <= 2), None)
        if twin:
            twin['_also'].append(p['id'])
        else:
            out.append(dict(p, _also=[]))
    return out


def run_modules(mesh, a, b, mpp, pitch, yaw_add=0.0, z=0.0, scale_y=1.0):
    """modules of `pitch` metres along the ground line a -> b (map pixels), scaled along their own X to close it"""
    dx, dy = (b[0] - a[0]) * mpp[0], (b[1] - a[1]) * mpp[1]
    length = math.hypot(dx, dy)
    if length < 0.3:
        return [], 0.0
    n = max(1, int(round(length / pitch)))
    yaw = math.degrees(math.atan2(dy, dx))
    mods = []
    for i in range(n):
        t = (i + 0.5) / n
        mods.append({'mesh': mesh, 'px': [round(a[0] + (b[0] - a[0]) * t, 2), round(a[1] + (b[1] - a[1]) * t, 2)], 'offset_cm': [0.0, 0.0, round(z, 1)],
                     'yaw': round(yaw + yaw_add, 2), 'scale': [round(length / (n * pitch), 4), round(scale_y, 4), 1.0]})
    return mods, length


def ground_line(p, kind):
    """the ground line of a fence sprite from its hardbox: 'ew' the middle line, 'ns' the middle column, 'rise' / 'fall' a diagonal"""
    hb = FRAMES[(p['seq'], p['frame'])]['hardbox']; x, y = p['map_x'], p['map_y']
    if kind == 'ew':
        m = (hb['top'] + hb['bottom']) / 2.0
        return (x + hb['left'], y + m), (x + hb['right'], y + m)
    if kind == 'ns':
        m = (hb['left'] + hb['right']) / 2.0
        return (x + m, y + hb['top']), (x + m, y + hb['bottom'])
    if kind == 'rise':
        return (x + hb['left'], y + hb['bottom']), (x + hb['right'], y + hb['top'])
    return (x + hb['left'], y + hb['top']), (x + hb['right'], y + hb['bottom'])


def picture(p):
    """map-pixel rectangle (x0, y0, x1, y1) the sprite's picture covers"""
    f = FRAMES[(p['seq'], p['frame'])]; k = p.get('size_percent', 100) / 100.0
    x0, y0 = p['map_x'] - f['origin']['x'] * k, p['map_y'] - f['origin']['y'] * k
    return x0, y0, x0 + f['width'] * k, y0 + f['height'] * k


# Cave galleries are connected across several screens. Wall coordinates are the
# inside edge of the 1997 solid lines, with a little room around uneven corners.
# Leave the mouths of the tunnels and the return paths to the warps clear.
def cave_runs(screen):
    runs = []
    def north(y, a, b): runs.append((a, y, b, y, -1))
    def south(y, a, b): runs.append((a, y, b, y, 1))
    def west(x, a, b): runs.append((x, a, x, b, -1))
    def east(x, a, b): runs.append((x, a, x, b, 1))

    if screen == 132:
        # The northern opening connects the inner chamber to the outer floor.
        # Keep the room usable on both sides of the old contour.
        west(0, 0, 400)
        east(600, 0, 400)
        north(0, 0, 600)
        south(400, 0, 600)
    elif screen in (69, 101, 164, 165, 166, 198, 227, 229):
        top = 80
        west(78, top, 320)
        if screen == 229:
            north(78, 78, 455)
            west(455, 40, 78)
            north(40, 455, 540)
            east(540, 40, 320)
            south(320, 78, 540)
        else:
            north(top, 77, 520)
            east(520, top, 320)
            a, b = (447, 520) if screen in (69, 101, 227) else (248, 349)
            south(320, 78, a)
            if b < 520:
                south(320, b, 520)
            west(a, 320, 405)
            east(b, 320, 405)
    elif screen == 98:
        north(131, 178, 600)
        west(178, 131, 319)
        south(319, 178, 418)
        east(418, 231, 319)
        south(231, 418, 600)
    elif screen == 99:
        north(131, 0, 600)
        south(231, 0, 125)
        west(125, 231, 400)
        east(421, 231, 400)
        south(231, 421, 600)
    elif screen == 100:
        north(131, 0, 275)
        west(275, 31, 131)
        north(31, 275, 470)
        east(470, 31, 131)
        north(131, 470, 570)
        east(570, 131, 270)
        # An inaccessible alcove keeps the fallen dragon (S100_P34) in
        # view. Its broken sill follows the old solid line at y=272.
        south(272, 292, 366)
        west(366, 272, 379)
        south(379, 366, 480)
        east(480, 272, 379)
        south(272, 480, 570)
        east(292, 272, 370)
        south(370, 125, 292)
        west(125, 231, 370)
        south(231, 0, 125)
    elif screen == 131:
        west(125, 0, 320)
        east(421, 0, 320)
        south(320, 125, 209)
        south(320, 337, 421)
        west(209, 320, 405)
        east(337, 320, 405)
    elif screen == 257:
        north(81, 275, 600)
        south(320, 275, 600)
        west(275, 81, 175)
        west(275, 228, 320)
        north(175, 0, 275)
        south(228, 0, 275)
    elif screen == 258:
        north(81, 0, 600)
        south(320, 0, 600)
    elif screen == 259:
        north(81, 0, 422)
        south(320, 0, 422)
        east(422, 81, 175)
        east(422, 228, 320)
        north(175, 422, 600)
        south(228, 422, 600)
    return runs


def hellfire_grass(screen):
    """Leave a trodden lane between the shaft and the arena and keep the pool bare."""
    from random import Random
    r = Random(63481+screen)
    result = []
    for _ in range(82 if screen == 85 else 187):
        x,y = (r.uniform(63,598),r.uniform(308,359)) if screen == 85 else (
               (r.uniform(1,71),r.uniform(308,359)) if r.random()<.06 else
               (r.uniform(63,542),r.uniform(111,358)))
        dry = r.random()<.43
        for i in range(r.randrange(2,5)):
            px,py = x+r.gauss(0,7.5), y+r.gauss(0,5.4)
            if not (2 < px < 598 and 109 < py < 360):
                continue
            if screen == 85:
                if py<309 or px<58 or (abs(px-112)<52 and abs(py-331)<37):
                    continue
                if abs(py-333-4*math.sin(px*.027))<10 and r.random()<.92:
                    continue
            else:
                if px>544 or (px<59 and py<311):
                    continue
                if math.hypot(px-325,py-223)<34 or (abs(py-337+.34*px)<14 and r.random()<.83):
                    continue
            size = r.uniform(.53,1.15)
            kind = 'Dry_01' if dry else r.choice(('Short_01','Short_02'))
            height = size*r.uniform(.22,.39) if dry else size*r.uniform(.56,1.07)
            result.append(dict(mesh='/Game/Dink/Photoreal/Vegetation/SM_Veg_GrassPatch_'+kind,
                          px=[round(px,2),round(py,2)],yaw=r.randrange(360),offset_cm=[0,0,-1],
                          scale=[round(size,2),round(size,2),round(height,2)]))
    return result


def hellfire(screen):
    """The lava is visible across the original two-screen room. Keep the central seam open."""
    modules = []

    def basalt(part, x, y, degrees, scale, z=0):
        modules.append(dict(mesh=S+'SM_Basalt_'+part, px=[round(x, 3), round(y, 3)],
                            yaw=degrees, scale=scale, offset_cm=[0, 0, z]))

    # Six-metre sections extend into each other at the base and along the
    # broken skyline. The thin strip below the path is only 1.96 m wide.
    def run(x, y, dx, dy, count, yaw, depth, seed):
        for i in range(count):
            t = (i+.5)/count
            v = (i+seed) % 7
            face = 'BCACABA'[v]
            high = (1.23,.92,.85,1.08,.94,1.3,.96)[v]
            basalt('Wall_'+face, x+t*dx, y+t*dy, yaw, [1.06, depth, high])

    run(0, 5, 600, 0, 8, 0, 1.49, screen)
    run(0, 394, 600, 0, 8, 180, .43, screen+3)
    if screen == 85:
        run(6, 0, 0, 400, 5, -90, 1.16, 4)
        stacks = [(89,183,157,1.8,1.35),(99,114,14,1.26,1.56),(210,166,78,.82,.58),
                  (233,138,233,1.14,.93),(359,226,302,.89,.64),(457,71,38,1.51,1.35),
                  (514,91,257,1.71,1.61),(568,211,39,.84,.34),(334,47,311,1.1,1.57)]
        banks = [(115,260,19,1.16),(332,250,-16,.91),(466,261,5,.93),(51,210,78,1.25),
                 (547,203,53,1.18),(268,150,36,1.35),(169,134,136,1.58)]
    else:
        run(594, 0, 0, 400, 5, 90, 1.17, 3)
        stacks = [(36,224,126,.88,.82),(125,55,12,1.19,1.37),(328,47,284,1.43,.86),
                  (516,58,66,1.12,1.19),(565,209,201,.78,.82),(568,274,41,.98,.46)]
        banks = [(69,51,161,1.13),(262,58,16,.99),(397,56,24,1.22),(33,116,75,.87),
                 (34,262,88,.85),(562,159,94,1.08),(569,335,68,1.15)]
    for i in range(3):
        for j in range(2):
            quarter = (3*i+j+screen) % 4
            basalt('Vault',100+200*i,100+200*j,90*quarter,[1.06,1.06,1+.08*quarter],1020+19*quarter)
    # Cool clinker in discontinuous shelves where the flow meets the turf.
    # Keep every stone on the lava side of the two-pixel hardness line.
    shelves = [(91,379,6),(183,381,178),(198,383,-4),(321,381,171),(386,383,7),
               (497,380,180),(516,382,-7),(573,382,4)]
    if screen==85:
        shelves += [(86,278,169),(153,286,5),(202,284,174),(227,281,-16),(294,284,5),
                    (411,287,-8),(432,284,18),(527,289,174),(576,284,6)]
    else:
        shelves += [(109,87,18),(136,84,-11),(287,86,-4),(454,81,14),(468,84,2),
                    (62,183,91),(59,231,79),(52,259,102),(541,255,85),(540,311,95)]
    for i,(x,y,yaw) in enumerate(shelves):
        w = (.49,.28,.62,.32,.39)[(i+screen)%5]
        basalt('Talus',x,y,yaw,[w,w*1.17,w*.88],-7)
    for x,y,yaw,r,h in stacks:
        basalt('Stack',x,y,yaw,[r,r,h])
    for i,(x,y,yaw,r) in enumerate(banks):
        basalt('Talus',x,y,yaw,[r,r,r*(1.65 if i%2 else .9)])
    modules.append(dict(mesh=S+f'SM_Lava_Flow_{screen}',px=[300,200],yaw=0,scale=[1,1,1],offset_cm=[0,0,0]))
    modules.extend(hellfire_grass(screen))
    return modules


def cave_rock(screen, runs):
    """Place the 6 m variants with their authored edges meeting. The surface
    projects at most 1.14 m. Keep each join outside its 1997 contour."""
    mods = []
    for index, (ax, ay, bx, by, sign) in enumerate(runs):
        vertical = ax == bx
        mpp = SCREEN_MPP[screen][int(vertical)]
        length = math.hypot(bx - ax, by - ay) * mpp
        extends = []
        for x, y, end in ((ax, ay, -1), (bx, by, 1)):
            # At the outside of a turn the two backs have to overlap. At the
            # inside corner stop at the adjoining wall to keep the turn open.
            around = any((u == w) != vertical and direction == end and
                         min(math.hypot(x - u, y - v), math.hypot(x - w, y - z)) < 15
                         for u, v, w, z, direction in runs)
            extends.append(1.40 if around else 0.)
        length += sum(extends)
        count = max(1, round(length / 5.8))
        yaw = (90 if sign > 0 else -90) if vertical else (180 if sign > 0 else 0)
        for i in range(count):
            pos = (length * (i + 0.5) / count - extends[0]) / mpp
            centre = [round(ax if vertical else ax + pos, 2), round(ay + pos if vertical else ay, 2)]
            offset = [0, 0, -26]
            # The outer shell on 132 is visible at the edge itself. Keep
            # its lining within 20 cm of that edge, clear of the capsule.
            depth = 0.17 if screen == 132 else 1
            offset[int(not vertical)] = 0 if screen == 132 else sign * 116
            letter = 'ABCD'[(screen + index * 3 + i * (1 if index % 2 else -1)) % 4]
            mods.append(dict(mesh=S + 'SM_Cave_Shale_' + letter, px=centre, offset_cm=offset, yaw=yaw,
                             scale=[round((length / count + 0.016) / 6, 5), depth, 1]))
    if screen == 100:
        mods.append(dict(mesh=S+'SM_Cave_Shale_B',px=[423,289],yaw=180,
                         offset_cm=[0,0,-16],scale=[1.28,.85,.15]))
        # Broken teeth hang from the roof over a shallow, impassable
        # rockfall. Keep space above the centre for the view of the bones.
        for x,y,z,yaw,s in ((383,290,-8,14,1.13),(462,293,-5,168,.94),(420,287,-8,5,.57),
                            (380,311,-6,88,.79),(468,334,-12,69,.78)):
            mods.append(dict(mesh=S+'SM_Basalt_Talus', px=[x,y], yaw=yaw,
                             offset_cm=[0,0,z], scale=[s,s,s]))
        for x,y,z,yaw,w,d,h in ((379,287,-25,116,.63,.82,.81),(468,295,-24,220,.72,.84,.89),
                                (425,291,366,9,1.83,1.29,-1.37)):
            name = 'SM_Basalt_Talus' if h < 0 else 'SM_Basalt_Stack'
            mods.append(dict(mesh=S+name,px=[x,y],yaw=yaw,offset_cm=[0,0,z],scale=[w,d,h]))
    # The far end of each original exit otherwise shows the grey room shell.
    # Give it the same arch language as the castle. Only the original warp
    # changes the map. The leaves and masonry add no player collision.
    if screen in (69, 101, 227):
        end = (495, 400, 0, 4.2)
    elif screen == 131:
        end = (269, 400, 0, 5.0)
    elif screen in (132, 164, 165, 166, 198):
        end = (295, 400, 0, 4.6)
    elif screen == 257:
        end = (39, 200, 90, 3.8)
    elif screen == 259:
        end = (556, 199, -90, 3.8)
    else:
        end = None
    if end:
        x, y, yaw, span = end
        def portal(mesh, u, v, rotation, scale, z=0):
            angle = math.radians(yaw)
            dx = round(u * math.cos(angle) - v * math.sin(angle), 2)
            dy = round(u * math.sin(angle) + v * math.cos(angle), 2)
            mods.append(dict(mesh=mesh, px=[x, y], offset_cm=[dx, dy, z], yaw=yaw + rotation, scale=scale))
        if screen != 132:
            portal(S + 'SM_Cave_Shale_C', 0, 0, 180, [1.87, 0.15, 1], -26)
        portal('/Game/Dink/Photoreal/WallKits/SM_Wall_Dungeon_Arch', -50 * span, -6, 0,
               [round(span / 2.5, 4), .78, 1.03])
        for side in (-1, 1):
            portal(CHURCH_DOOR, 32 * span * side, -25, 180, [round(.271 * span * side, 4), .75, 1.6])
    return mods


CAVE_KIT = '/Game/Dink/Photoreal/CaveDress/SM_Cave_'
with open(os.path.join(ROOT, 'Content/Dink/Data/Environment/environment.json')) as _f:
    CAVE_LAMPS = json.load(_f)['indoor']['dungeon']['lanterns_px']
CAVE_CEILING_CM = 356            # indoor.dungeon.ceiling_cm of environment.json


def cave_dressing(screen, runs, lamps):
    """Dripstone and fallen rock along the walls of a cave room. What stands on the floor stays on the solid side of the
    1997 line (the faces of cave_rock lie 1.16 m behind it), so nobody walks through a stone; what hangs, hangs at the
    ceiling, clear of the lanterns. `lamps`: their map pixels."""
    rng = random.Random(6007 * screen)
    sx, sy = SCREEN_MPP[screen]
    mods, stood, hung = [], [], []
    # name, half depth of the piece (m), share
    floor = (('Stalagmites_A', .62, 3), ('Stalagmites_B', .48, 4), ('Rockfall_A', .45, 3), ('Rockfall_B', .36, 4), ('Column_A', .69, 1))

    def far(rows, x, y, gap):
        return all(math.hypot((x - a) * sx, (y - b) * sy) > gap for a, b in rows)

    def put(name, x, y, yaw, size, z=0.0):
        mods.append(dict(mesh=CAVE_KIT + name, px=[round(x, 2), round(y, 2)], offset_cm=[0, 0, z], yaw=round(yaw, 1), scale=[size, size, 1.0 if name == 'Column_A' else size]))

    for ax, ay, bx, by, sign in runs:
        vertical = ax == bx
        mpp, out = (sy, sx) if vertical else (sx, sy)
        length = math.hypot(bx - ax, by - ay) * mpp
        at = rng.uniform(1.0, 2.6)
        while at < length - 1.0:
            x, y = (ax, ay + at / mpp) if vertical else (ax + at / mpp, ay)

            def off(metres):          # across the line: positive = into the rock
                return (x + sign * metres / out, y) if vertical else (x, y + sign * metres / out)
            if screen != 132 and 1.3 < at < length - 1.3 and rng.random() < .78:
                name, half, _ = rng.choices(floor, [row[2] if row[0] != 'Column_A' or sum('Column' in m['mesh'] for m in mods) < 2 else 0 for row in floor])[0]
                size = round(rng.uniform(.82, 1.0), 2)
                px, py = off(half * size + .10)
                if far(stood, px, py, 1.5):
                    put(name, px, py, (90 if vertical else 0) + rng.choice((0, 180)) + rng.uniform(-9, 9), size)
                    stood.append((px, py))
            if rng.random() < .72:
                px, py = off(-rng.uniform(.2, 2.6))
                if far(hung, px, py, 1.6) and far(lamps, px, py, 1.7) and 8 < px < 592 and 8 < py < 392:
                    put(rng.choice(('Stalactites_A', 'Stalactites_B', 'Stalactites_B')), px, py, rng.uniform(0, 360), round(rng.uniform(.75, 1.15), 2), CAVE_CEILING_CM)
                    hung.append((px, py))
            at += rng.uniform(1.7, 3.4)
    return mods


def guardroom():
    """South half of the Goodheart hall. The bridge pictures are mostly beyond
    the map edge. The aisle between the guards is 10 m wide at the exit."""
    modules = []
    wall = '/Game/Dink/Photoreal/WallKits/SM_Wall_Dungeon_'

    def place(mesh, x, y, yaw, scale, dx=0, dy=0, z=0):
        modules.append(dict(mesh=mesh, px=[x, y], yaw=yaw, scale=scale, offset_cm=[dx, dy, z]))

    # A single stone causeway, with the kerbs under the two guard lines.
    place(S + 'SM_Bridge_Stone_PR', 300, 378, 90, [0.83, 2.78, 0.57], z=3.5)
    # The greybox shell reaches the screen edge. Bring the 42 cm masonry
    # face forward 15 cm while leaving its solid core outside the room.
    for i in range(8):
        module = wall + ('Straight_A' if i % 2 else 'Straight_B')
        place(module, 0, i * 50, 90, [1, 1, 1.2], dx=-27)
        place(module, 600, 400 - i * 50, -90, [1, 1, 1.2], dx=27)
    for i in range(12):
        module = wall + ('Straight_B' if i % 2 else 'Straight_A')
        place(module, i * 50, 400, 0, [1, 1, 1.2], dy=27)
    # Recess the two leaves behind the arch. The door faces the aisle.
    place(wall + 'Arch', 240, 400, 0, [2.4, 0.78, 1.03], dy=-8)
    for sign in (-1, 1):
        place(CHURCH_DOOR, 300 + 38 * sign, 400, 180, [1.605 * sign, 0.75, 1.60], dy=-26)
    for x in (164, 231, 369, 436):
        place('/Game/Dink/Photoreal/Props/SM_Dungeon_Pillar_Twin_PR', x, 395, 0, [0.94, 0.85, 1.49])
    for x in (197, 403):
        place(U + 'SM_Banner_Red_PR', x, 400, 0, [1.14, 1, 1.9], dy=-25, z=114)
    return modules


def throne_room():
    """Map 70, at 5 cm per pixel. Keep the dais on the solid band behind the king.
    The wall kit starts at the left joint. Its dressed face looks along local -Y.
    """
    wall = '/Game/Dink/Photoreal/WallKits/SM_Wall_Dungeon_'
    pillar = '/Game/Dink/Photoreal/Props/SM_Dungeon_Pillar_Twin_PR'
    banner = U + 'SM_Banner_Red_PR'
    modules = []

    def add(mesh, x, y, yaw, scale, elevation=0, dx=0, dy=0):
        modules.append(dict(mesh=mesh, px=[x, y], yaw=yaw, scale=scale, offset_cm=[dx, dy, elevation]))

    # South-facing stonework, with a blind arch framing the throne.
    for i in range(6):
        add(wall + ('Straight_A' if i % 2 else 'Straight_B'), 450 - 50 * i, 159, 180, [1, 0.82, 1.2])
    add(wall + 'Arch', 338, 172, 180, [1, 0.82, 1.03])
    for x in (201, 264, 362, 425):
        add(pillar, x, 171, 180, [0.86, 0.8, 1.49])
    for x in (231, 394):
        add(banner, x, 167, 180, [1.08, 1, 1.78], 126)

    # Continue the masonry behind the side aisles, keeping the floor and exits clear.
    for i in range(12):
        add(wall + ('Straight_B' if i % 2 else 'Straight_A'), 600 - i * 50, 0, 180, [1, 1, 1.2], dy=-27)
    for i in range(8):
        module = wall + ('Straight_B' if i % 2 else 'Straight_A')
        add(module, 0, i * 50, 90, [1, 1, 1.2], dx=-27)
        add(module, 600, 400 - i * 50, -90, [1, 1, 1.2], dx=27)
    return modules


FENCE_KIND = {1: 'ew', 4: 'ns', 2: 'rise', 5: 'rise', 3: 'fall', 6: 'fall'}
out = {'schema': 'dink-town-houses/3', 'generated_by': 'Scripts/assemble_structures.py', 'families_yield': True,
       'note': 'Structures the 1997 game draws in several sprites, laid along their ground lines: split-rail and island fences, wooden bridges, wells. '
               'Reads ImportData/placements.json and tools/dinkex/out/sequences.json; shown by UDinkEnvironmentSubsystem beside town_houses.json (dink.TownHouses). '
               'Visual only: hardness, warps and scripts are untouched.', 'screens': {}}
total = collections.Counter()
with open(os.path.join(ROOT, 'Content/Dink/Data/Environment/landform_holes.json')) as f:
    CAVE_OPENINGS = {row['id']: row['polygon_px'] for row in json.load(f)['holes']}
CASTLES = castles()
CAVES = {n: runs for n in (int(key[4:]) for key in COLLISION) if (runs := cave_runs(n))}
for screen in sorted(set(by_screen) | set(CASTLES) | set(CAVES)):
    ps = by_screen[screen]; sets = []; footprints = []; fence_lines = []

    def emit(kind, pieces, mods, note, **extra):
        ids = sorted({i for p in pieces for i in [p['id']] + p.get('_also', [])})
        sets.append(dict({'id': 'S%d_%s%d' % (screen, kind, len(sets) + 1), 'kind': kind, 'note': note, 'modules': mods, 'hide': ids}, **extra))
        total[kind] += 1; total['modules'] += len(mods); total['hidden'] += len(ids)

    if screen in CAVES:
        emit('cave', [], cave_rock(screen, CAVES[screen]) + cave_dressing(screen, CAVES[screen], CAVE_LAMPS.get(str(screen), [])), 'Rock faces outside the accessible cave floor.')

    if screen == 149:
        pieces = {p['frame']: p for p in ps if p['seq'] == 96}
        assert set(pieces) == {1, 2, 3, 10} and not any(p['is_warp'] for p in pieces.values())
        door = pieces[10]
        at = [door['map_x'], door['map_y']]
        # Both stairways are part of the lower storey. Its bounding box includes
        # their 69 cm overhang on the two adjoining faces. The runtime samples
        # the snow height per module. Level each sill with its 24 cm step.
        def lodge(part, x, y, z, yaw=0., scale=(1.,1.,1.)):
            return dict(mesh='/Game/Dink/Photoreal/SnowLedge/SM_'+part+'_PR', px=at,
                        offset_cm=[x-365., y-510., z], yaw=yaw, scale=list(scale))
        mods = [lodge('Snow_House_Lower', 34.5, 34.5, 0.),
                lodge('Snow_House_Timber', 0., 0., 300.5),
                lodge('Snow_House_Roof', 0., 0., 580.5),
                lodge('LedgeRoof_Snow', 0., 0., 580.5),
                lodge('Door_Snow_House', 365., 510., 21., 0., (.92,1.,.93)),
                lodge('Door_Snow_House', 510., -365., 31.2, -90., (.92,1.,.93))]
        emit('snow_house', list(pieces.values()), mods, 'Snow ledge lodge. The east and south steps have closed doors.')

    if screen == 70:
        backdrop = [p for p in ps if p['seq'] == 67 and p['frame'] in (2, 6, 8)]
        if len(backdrop) == 3:
            emit('throne_room', backdrop, throne_room(), 'Goodheart hall with a recessed arch, paired columns and red hangings.')

    if screen == 102:
        bridge = [p for p in ps if p['class_id'] == 'bridge_stone']
        if len(bridge) == 4:
            emit('guardroom', bridge, guardroom(), 'Goodheart gate with a stone causeway between the guards.')

    if screen in CASTLES:
        emit('castle', CASTLES[screen]['hide'], CASTLES[screen]['mods'], CASTLES[screen]['note'])

    # ---- fences: one set per sprite, so a run reads in the JSON as the sprites it came from
    for cls_prefix, seq, mesh, pitch, kinds in (('fence_rail_', 93, FENCE, FENCE_PITCH, FENCE_KIND), ('island_fence_lattice', 424, LATTICE, LATTICE_PITCH, {7: 'ew', 8: 'ns'})):
        pieces = unique([q for q in ps if q['seq'] == seq and (q.get('class_id') or '').startswith(cls_prefix) and q['frame'] in kinds])
        lines = [list(ground_line(p, kinds[p['frame']])) for p in pieces]
        # the hardboxes of neighbouring sprites end a few pixels apart: ends within SNAP_PX of each other become one point, so a run has no gaps or steps
        ends = [(i, j) for i in range(len(lines)) for j in (0, 1)]; done = set()
        for e in ends:
            if e in done:
                continue
            group = [f for f in ends if f not in done and math.hypot(lines[f[0]][f[1]][0] - lines[e[0]][e[1]][0], lines[f[0]][f[1]][1] - lines[e[0]][e[1]][1]) <= SNAP_PX]
            if len(group) > 1 and len({f[0] for f in group}) > 1:
                m = (sum(lines[f[0]][f[1]][0] for f in group) / len(group), sum(lines[f[0]][f[1]][1] for f in group) / len(group))
                for f in group:
                    lines[f[0]][f[1]] = m
            done.update(group)
        for p, (a, b) in zip(pieces, lines):
            fence_lines.append((a, b))
            mods, length = run_modules(mesh, a, b, (p['scale_x'], p['scale_y']), pitch)
            if mods:
                emit('fence' if seq == 93 else 'lattice', [p], mods, '%s frame %d: %.1f m of ground, %d modules' % (p['class_id'], p['frame'], length, len(mods)), length_m=round(length, 2))

    # ---- wooden bridges
    decks = unique([q for q in ps if q['seq'] == 58 and q['frame'] in (1, 2, 3)])
    for p in decks:                                    # north-south bridge: the picture is the deck
        x0, y0, x1, y1 = picture(p); cx = (x0 + x1) / 2.0
        width = (x1 - x0) * p['scale_x'] * 0.86        # the picture's side beams are part of its width
        mods, length = run_modules(DECK, (cx, y0), (cx, y1), (p['scale_x'], p['scale_y']), DECK_LEN, scale_y=width / DECK_WIDTH)
        emit('deck', [p], mods, 'bridge_wood_deck frame %d: %.1f m long, %.1f m wide' % (p['frame'], length, width), length_m=round(length, 2), width_m=round(width, 2))
        footprints.append({'px': [round(cx, 2), round((y0 + y1) / 2.0, 2)], 'yaw': 0.0,
                           'rect_cm': [round(-50.0 * width - 30.0, 1), round(-50.0 * length - 30.0, 1), round(50.0 * width + 30.0, 1), round(50.0 * length + 30.0, 1)]})
    far = unique([q for q in ps if q['seq'] == 58 and q['frame'] in (6, 8, 10)])
    near = unique([q for q in ps if q['seq'] == 58 and q['frame'] in (7, 9, 11)])
    if far and near:                                   # east-west bridge: the deck lies between the two rail lines
        ends = lambda ps_, fr: [p for p in ps_ if p['frame'] in fr] or ps_     # the middle pieces (10, 11) have another hotspot
        yf = sum(p['map_y'] for p in ends(far, (6, 8))) / len(ends(far, (6, 8))); yn = sum(p['map_y'] for p in ends(near, (7, 9))) / len(ends(near, (7, 9)))
        x0 = min(picture(p)[0] for p in far + near); x1 = max(picture(p)[2] for p in far + near)
        mpp = (far[0]['scale_x'], far[0]['scale_y'])
        # The walkway is the band of hardness 0 between the rails: the rails stand on the blocked rows just outside it and end where
        # those rows end, so nothing that looks solid stands where the player walks (owner decision, 14 Nov 2026).
        big = blocked3(screen); tops, bots = [], []
        for x in range(int(x0) + 12, int(x1) - 12, 4):
            col = big[400:800, 600 + x] if 0 <= x < 600 else None
            ym = int(round((yf + yn) / 2.0))
            if col is None or not (0 <= ym < 400) or col[ym]:
                continue
            t = ym
            while t > 0 and not col[t - 1]: t -= 1
            b_ = ym
            while b_ < 399 and not col[b_ + 1]: b_ += 1
            tops.append(t); bots.append(b_)
        if tops:
            yf, yn = float(np.median(tops)) - 2.0, float(np.median(bots)) + 3.0
        def rail(mesh_, y, yaw_add=0.0):
            """rail modules along row y, only over the stretches of it that are blocked"""
            row = big[400 + int(round(min(399, max(0, y)))), 600:1200]; out_ = []
            for a_, b_ in yard_runs([(max(0.0, x0), y), (min(600.0, x1), y)], mpp, lambda x, y_: bool(row[int(min(599, max(0, x)))]), min_m=5.0, closed=False):       # a lone 2.5 m of rail in mid-bridge read as a shelf (seen on 404)
                out_ += run_modules(mesh_, a_, b_, mpp, RAIL_LEN, yaw_add=yaw_add)[0]
            return out_
        width = (yn - yf) * mpp[1]
        deck, length = run_modules(DECK, (x0, (yf + yn) / 2.0), (x1, (yf + yn) / 2.0), mpp, DECK_LEN, scale_y=width / DECK_WIDTH)
        rails = rail(RAIL_PLANK, yf) + rail(RAIL_ROPE, yn, 180.0)
        emit('bridge', far + near, deck + rails, 'east-west wooden bridge: %.1f m long, %.1f m between the rail lines (the rows of hardness beside the walkway), %d deck and %d rail modules' % (length, width, len(deck), len(rails)),
             length_m=round(length, 2), width_m=round(width, 2))
        footprints.append({'px': [round((x0 + x1) / 2.0, 2), round((yf + yn) / 2.0, 2)], 'yaw': 0.0,
                           'rect_cm': [round(-50.0 * length - 30.0, 1), round(-50.0 * width - 60.0, 1), round(50.0 * length + 30.0, 1), round(50.0 * width + 60.0, 1)]})
    elif far or near:
        total['bridge_rails_without_pair'] += len(far) + len(near)

    # Cave mouths. Open the terrain on boundaries common to both grid sizes.
    # The mesh's pivot sits at the rim. Its shaft extends below it by 1.36 m.
    for p in (q for q in ps if q['class_id'] == 'cave_hole_warp' and q['seq'] == 89 and q['frame'] == 10):
        if screen == 85:  # fixed dungeon floor, no landforms mesh
            at = [112, 331]
        else:
            (left, top), _, (right, bottom), _ = CAVE_OPENINGS[p['id']]
            at = [(left + right) / 2, (top + bottom) / 2]
        width, depth = 50 * p['scale_x'], 30 * p['scale_y']
        # Inside the top sill, the lining is 1.70 x 1.30 metres. Place the
        # terrain edge under the kerb so a skewed map still meets it.
        sx, sy = width / 1.77, depth / 1.34
        z = {112: 8, 182: 6, 254: 4, 671: -3, 85: 46}.get(screen, 2)
        # On 85 the shaft's own dark earthen floor must sit above the flat lava.
        # The other shafts descend through the ground opening.
        mods = [dict(mesh=U + 'SM_Cave_Hole_PR', px=at, offset_cm=[0, 0, z], yaw=0,
                     scale=[round(sx, 4), round(sy, 4), 0.325 if screen == 85 else 1.12])]
        if screen not in (85, 671):
            # Keep the distant water plane and daylight out of the bottom of
            # the shaft. The unlit stop sits below the end of the ramp.
            mods.append(dict(mesh=WELL_CAP, px=at, offset_cm=[0, 0, -129], yaw=0,
                             scale=[round(width * 1.36, 4), round(depth * 1.36, 4), 1]))
        if screen == 671:
            # The cobbler's meadow has no warp or hardness here. Cap the opening
            # with walkable boards. Keep the lining visible between them.
            mods.append(dict(mesh=DECK, px=at, offset_cm=[0, 0, 6], yaw=0,
                             scale=[round(width / 2.5, 4), round(depth / 1.76, 4), 0.63]))
        # Small fragments of bedrock break up the straight edge of the excavation.
        # Leave the middle of each approach clear, including the return at 112.
        rubble = [(-1, -0.68, 0.88), (-0.8, -1, 0.6), (0.58, -1, 0.48), (0.98, 0.65, 0.65)]
        if screen == 85:
            rubble += [(1, -0.5, 1.1), (0.33, 1, 0.81), (-0.56, 1, 1.05), (-1, 0.6, 0.88)]
        for i, (u, v, size) in enumerate(rubble):
            side = -1 if screen % 2 else 1
            dx, dy = round(side * u * (101 * sx + 10)), round(v * (81 * sy + 10))
            scale = size * (1.3 if screen == 85 else 0.84)
            mods.append(dict(mesh=S + 'SM_Boulder_Field_C_PR', px=at,
                             offset_cm=[dx, dy, -round(13 * scale)], yaw=(screen * 19 + i * 113) % 360,
                             scale=[round(scale, 3)] * 3))
        emit('shaft', [p], mods, 'Boarded shaft in the meadow.' if screen == 671 else 'Timber shoring and two descending planks over the cave entrance.')
        extent_x, extent_y = round(width * 55 + 18, 1), round(depth * 57 + 18, 1)
        footprints.append(dict(px=at, yaw=0, rect_cm=[-extent_x, -extent_y, extent_x, extent_y]))

    # ---- wells
    for p in unique([q for q in ps if q.get('class_id') == 'well_stone']):
        hb = FRAMES[(p['seq'], p['frame'])]['hardbox']
        at = [round(p['map_x'] + (hb['left'] + hb['right']) / 2.0, 2), round(p['map_y'] + (hb['top'] + hb['bottom']) / 2.0, 2)]
        emit('well', [p], [{'mesh': m, 'px': at, 'offset_cm': [0.0, 0.0, 0.0], 'yaw': 0.0, 'scale': [1.0, 1.0, 1.0]} for m in (WELL, WELL_CAP)],
             'well_stone frame %d at the middle of its hardbox, with the shaft cap' % p['frame'])
        footprints.append({'px': at, 'yaw': 0.0, 'rect_cm': [-150.0, -110.0, 150.0, 110.0]})

    # ---- thatched cottages: the house at real size on its hardbox, front wall on the hardbox's south line, a door on that wall where the warp door is
    # Doors, window panes and gate gaps use the same placement as the building.
    cottages = unique([q for q in ps if (q.get('class_id') or '').startswith('cottage_thatched')
                       or q.get('class_id') in ('log_cabin', 'church')])
    doors = [q for q in ps if q.get('class_id') in ('door_wood_single', 'door_wood_wide', 'cottage_door')]
    used_doors = []
    for p in cottages:
        mesh, W, D, opening = COTTAGE[p['class_id']]
        hb = FRAMES[(p['seq'], p['frame'])]['hardbox']; sx, sy = p['scale_x'], p['scale_y']
        hx, hy = p['map_x'] + (hb['left'] + hb['right']) / 2.0, p['map_y'] + (hb['top'] + hb['bottom']) / 2.0
        south = p['map_y'] + hb['bottom']
        # the door: the warp sprite (61 / 62) first, else the door picture (63 frames 2, 3), within reach of this house's front
        near = sorted((q for q in doors if p['map_x'] + hb['left'] - 45 <= q['map_x'] <= p['map_x'] + hb['right'] + 45 and p['map_y'] + hb['top'] <= q['map_y'] <= south + 75),
                      key=lambda q: (not q['class_id'].startswith('door_wood'), abs(q['map_y'] - south) + 0.3 * abs(q['map_x'] - hx)))
        door = near[0] if near else None
        # The remaster lays these screens out at about four times the sprite scale, so the hardbox (and the door's place on it) is far
        # wider than a real cottage. The house is stretched along its front, at most 1.6 times, toward the hardbox width; a house with a
        # doorway cut in its wall is not stretched. Then it moves east or west only as far as it must for the door to be on its wall.
        scale_x = 1.0 if opening is not None else max(1.0, min(1.6, (hb['right'] - hb['left']) * sx / W))
        half = W * scale_x / 2.0 - 0.9
        mirror = bool(door) and (mesh in MODELLED_DOOR or mesh in (CABIN, CHURCH)) and (door['map_x'] - hx) * sx > 0.0      # frame 5 is frame 4 mirrored: the door on the east half
        if mirror:
            opening = -opening
        cx = 0.0; local = None                         # cx: metres east of the hardbox centre; local: door middle on the wall, from the house middle
        if door:
            d = (door['map_x'] - hx) * sx
            if opening is not None:
                local = opening; cx = d - local
            else:
                # the visible door may stand anywhere over the warp trigger (the door sprite's hardbox), which lets the house stay nearer its hardbox
                dh = FRAMES[(door['seq'], door['frame'])]['hardbox'] if door['class_id'].startswith('door_wood') else {'left': 0, 'right': 0}
                lo, hi = d + dh['left'] * sx + 0.5, d + dh['right'] * sx - 0.5
                lo, hi = (lo, hi) if lo <= hi else (d, d)
                target = max(lo, min(hi, max(-half, min(half, d))))
                local = max(-half, min(half, target)); cx = target - local
        cy = (south - hy) * sy + 0.10 - D / 2.0         # the front wall stands 10 cm south of the hardbox line
        # Better where the ground allows it (15 Nov 2026): the front wall on the south edge of the door's warp trigger, so Dink walks into the
        # door he sees instead of vanishing some metres in front of the house. Kept only if no part of the walls then stands on open ground.
        if door and door['class_id'].startswith('door_wood'):
            dh_ = FRAMES[(door['seq'], door['frame'])]['hardbox']
            # search: the door (1.5 m of wall) anywhere over the trigger's width, the front wall from the trigger's south edge northwards;
            # the southernmost place where the walls stand clear of open ground wins, then the one nearest the trigger's middle
            tx0, tx1 = (door['map_x'] + dh_['left'] - hx) * sx + 0.8, (door['map_x'] + dh_['right'] - hx) * sx - 0.8
            tmid = (tx0 + tx1) / 2.0; best = None
            for k in range(0, 13):
                front_y = (door['map_y'] + dh_['bottom'] - 3 - hy) * sy - 0.5 * k
                if front_y - D / 2.0 <= cy:
                    break
                xs_ = sorted({round(tmid + (tx1 - tx0) / 2.0 * f, 2) for f in (0.0, -0.5, 0.5, -1.0, 1.0)} if tx1 > tx0 else {round(tmid, 2)}, key=lambda v: abs(v - tmid))
                for dx_ in xs_:
                    for loc in ([opening] if opening is not None else [0.0, -half * 0.5, half * 0.5, -half, half]):
                        cx_try, cy_try = dx_ - loc, front_y - D / 2.0
                        if open_area(screen, hx, hy, sx, sy, (cx_try - W * scale_x / 2, cy_try - D / 2, cx_try + W * scale_x / 2, cy_try + D / 2)) <= 0.3:
                            best = (cx_try, cy_try, loc); break
                    if best: break
                if best: break
            if best:
                cx, cy, local = best; total['cottage_on_its_door'] += 1
        # A house whose 1997 hardness is a diagonal staircase (the picture shows it turned 45 degrees): the church and the log cabin are turned
        # about the vertical until their walls stand clear of open ground with the door over its trigger.
        yaw_h = 0.0
        depth_scale = 1.0
        if mesh == CABIN and screen == 251 and door:
            # On the snowfield the solid log wall band is only 25 pixels
            # deep. Fit the side walls to it and keep the door at full height.
            x0, _, x1, _ = door['hardness']['rect']
            mirror = True
            depth_scale = 25 * sy / D
            D *= depth_scale
            cx = ((x0 + x1) / 2 - hx) * sx - 1.4
            cy = (312.5 - hy) * sy
        elif mesh == HOUSE_440 and door and door['id'] == 'S618_P11':
            # The screen above draws the rear of this same house. Centre its
            # modelled door on the warp, with the step inside the south lip.
            x0, _, x1, y1 = door['hardness']['rect']
            anchor = _world(screen, (hx, hy))
            step = _world(screen, ((x0 + x1) / 2, y1 - 5))
            cx = step[0] - anchor[0] - opening
            cy = step[1] - anchor[1] - D / 2
        elif mesh == CHURCH and door:
            # The FBX is centred after modelling. Its west door spans local X
            # -11.125 to -10.425 m. Turn the nave into the closed band NW of
            # the warp, with the leaf centred just inside the trigger.
            yaw_h, mirror = -115.0, False
            x0, _, x1, y1 = door['hardness']['rect']
            yaw_rad = math.radians(yaw_h)
            cx = ((x0 + x1) / 2 - hx) * sx + 10.94 * math.cos(yaw_rad)
            cy = (y1 - 8 - hy) * sy + 10.94 * math.sin(yaw_rad)
            W, D = 22.25, 10.6
        elif mesh in TURNED and door and door['class_id'].startswith('door_wood') and open_rot(screen, hx, hy, sx, sy, cx, cy, W, D, 0.0) > 0.3:
            dh_ = FRAMES[(door['seq'], door['frame'])]['hardbox']; found = None
            txm = (door['map_x'] + (dh_['left'] + dh_['right']) / 2.0 - hx) * sx; txh = max(0.0, (dh_['right'] - dh_['left']) * sx / 2.0 - 0.8)
            for k in range(0, 13):
                ty = (door['map_y'] + dh_['bottom'] - 3 - hy) * sy - 0.5 * k
                for yw in (0.0, 20.0, -20.0, 35.0, -35.0, 45.0, -45.0, 60.0, -60.0):
                    a_ = math.radians(yw)
                    for op in (abs(opening), -abs(opening)):
                        for f in (0.0, -1.0, 1.0):
                            tx = txm + f * txh
                            ccx = tx - (op * math.cos(a_) - D / 2.0 * math.sin(a_)); ccy = ty - (op * math.sin(a_) + D / 2.0 * math.cos(a_))
                            if open_rot(screen, hx, hy, sx, sy, ccx, ccy, W, D, yw) <= 0.3:
                                found = (ccx, ccy, yw, op); break
                        if found: break
                    if found: break
                if found: break
            if found:
                cx, cy, yaw_h, op = found; mirror = (op > 0) != (COTTAGE[p['class_id']][3] > 0); opening = op; total['house_turned'] += 1
            else:
                total['house_does_not_fit'] += 1; continue        # left to its card
        sgn = -1.0 if mirror else 1.0

        def at(lx, ly, z=0.0, cx=cx, cy=cy, a_=math.radians(yaw_h)):
            """offset_cm of a point (metres east / south of the house middle before the turn)"""
            return [round(100 * (cx + lx * math.cos(a_) - ly * math.sin(a_)), 1), round(100 * (cy + lx * math.sin(a_) + ly * math.cos(a_)), 1), z]
        mods = [{'mesh': mesh, 'px': [round(hx, 2), round(hy, 2)], 'offset_cm': at(0.0, 0.0), 'yaw': yaw_h, 'scale': [round(-scale_x if mirror else scale_x, 4), round(depth_scale, 4), 1.0]}]
        hide = [p]
        if mesh == CABIN:                                 # the cabin's own leaf (hinge at x = 0, 1.03 m along +X) and the pane of its window opening
            for mesh_, lx_, z_, sc_ in ((CABIN_DOOR, sgn * -1.4 - 0.5, 0.0, [1.0, 1.0, 1.0]), (CABIN_WINDOW, sgn * 1.7, 95.0, [1.19, 1.0, 0.95])):
                mods.append({'mesh': mesh_, 'px': [round(hx, 2), round(hy, 2)], 'offset_cm': at(lx_, D / 2.0 - 0.2 * depth_scale, z_), 'yaw': yaw_h, 'scale': sc_})
        elif mesh == CHURCH:                              # the leaf (1.19 x 2.42 m, hinge at x = 0) fills the 1.6 m opening
            mods.append({'mesh': CHURCH_DOOR, 'px': [round(hx, 2), round(hy, 2)], 'offset_cm': at(-10.94, -0.8), 'yaw': yaw_h + 90, 'scale': [1.35, 1.0, 1.28]})
            # The export moved the modelling origin 2.775 m east, so the
            # window centres follow the same shift as the west doorway.
            def trim(mesh_path, x, y, z, turn, scale):
                mods.append(dict(mesh=mesh_path, px=[round(hx, 2), round(hy, 2)], offset_cm=at(x, y, z),
                                 yaw=yaw_h + turn, scale=scale))

            trim('/Game/Dink/Photoreal/WallKits/SM_Wall_Dungeon_Arch',
                 -11.21, 1.35, -3, 270, [1.08, 0.65, 1.08])
            trim(U + 'SM_Window_Stained_Twin_PR', -11.12, 0, 491, 90, [1, 1, 1])
            for side in (-1, 1):
                for bay in (-6.25, -2.75, 0.75, 4.25):
                    trim(U + 'SM_Window_Stained_Lancet_PR', bay - 2.775, side * 4.35, 224,
                         180 if side < 0 else 0, [1.25, 1, 1.39])
        elif door and mesh not in MODELLED_DOOR:
            front = D / 2.0
            if p['class_id'] == 'cottage_thatched_l_shape':   # the wing stands forward of the two-storey block: the door goes on the face in front of it
                front = 5.7 if local > 0.1 else 1.6
            leaf_x, leaf_y = (opening - 0.72, front - 0.2) if opening is not None else (local - 0.72, front + 0.06)
            mods.append({'mesh': COTTAGE_DOOR, 'px': [round(hx, 2), round(hy, 2)], 'offset_cm': [round(100 * (cx + leaf_x), 1), round(100 * (cy + leaf_y), 1), 0.0], 'yaw': 0.0, 'scale': [1.0, 1.0, 1.0]})
        if door:
            used_doors += [q for q in doors if abs(q['map_x'] - door['map_x']) <= 40 and abs(q['map_y'] - door['map_y']) <= 40]
        if screen == 440 and mesh == HOUSE_440:
            by_id = {q['id']: q for q in ps}
            for name, rel, origin, yaw_, z_, stands in YARD_440:
                if rel is not None:
                    mods.append({'mesh': K440 + name, 'px': [round(hx, 2), round(hy, 2)], 'offset_cm': [round(100 * (cx + rel[0]), 1), round(100 * (cy + rel[1]), 1), z_], 'yaw': yaw_, 'scale': [1.0, 1.0, 1.0]})
                elif origin in by_id:
                    mods.append({'mesh': K440 + name, 'px': [by_id[origin]['map_x'], by_id[origin]['map_y']], 'clear_grass': True, 'offset_cm': [0.0, 0.0, z_], 'yaw': yaw_, 'scale': [1.0, 1.0, 1.0]})
                    hide.append(by_id[origin])
        # the yard: a split-rail fence along the hardness outline the house stands in, open where the door's warp is (the gate)
        ext_x = (W * scale_x * abs(math.cos(math.radians(yaw_h))) + D * abs(math.sin(math.radians(yaw_h)))) / 2; ext_y = (W * scale_x * abs(math.sin(math.radians(yaw_h))) + D * abs(math.cos(math.radians(yaw_h)))) / 2
        hx0, hy0, hx1, hy1 = cx - ext_x - 0.6, cy - ext_y - 0.6, cx + ext_x + 0.6, cy + ext_y + 0.6      # the house (its bounding box when turned), metres from (hx, hy)
        gate = (door['map_x'], door['map_y']) if door else None

        def keep(x, y, sx=sx, sy=sy, hx=hx, hy=hy, box=(hx0, hy0, hx1, hy1), gate=gate):
            # The outline can include the far side of a blocked map boundary.
            # Keep adjoining yards on this sheet, e.g. the west end of the church.
            col = (screen-1)%32 + math.floor(x/600)
            neighbour = screen + math.floor(x/600) + 32*math.floor(y/400)
            if not 0 <= col < 32 or SCREEN_SHEET.get(neighbour) != SCREEN_SHEET[screen]:
                return False
            mx, my = (x - hx) * sx, (y - hy) * sy
            if box[0] <= mx <= box[2] and box[1] <= my <= box[3]:
                return False
            for (ax, ay), (bx, by) in fence_lines:           # a fence sprite already runs here
                ux, uy = (bx - ax) * sx, (by - ay) * sy; L2 = ux * ux + uy * uy or 1e-9
                t = max(0.0, min(1.0, (((x - ax) * sx) * ux + ((y - ay) * sy) * uy) / L2))
                if math.hypot((x - ax) * sx - t * ux, (y - ay) * sy - t * uy) < 1.8:
                    return False
            return not (gate and abs(x - gate[0]) * sx <= 1.7 and abs(y - gate[1]) * sy <= 4.5)
        fence, yard_note = yard(screen, (hx, hy), picture(p), (sx, sy), FENCE, FENCE_PITCH, keep)
        total['yard_modules'] += len(fence); total['yards'] += bool(fence); total['no_yard'] += not fence
        mods += fence
        emit('cottage', hide, mods, '%s frame %d: %s, front x %.2f, %.1f m %s of its hardbox middle%s; yard: %s' % (p['class_id'], p['frame'], mesh.split('/')[-1], scale_x, abs(cx), 'east' if cx >= 0 else 'west',
             ', door at %s' % door['id'] if door else ', no door sprite in reach', yard_note), door=door['id'] if door else None)
        footprints.append({'px': [round(hx + cx / sx, 2), round(hy + cy / sy, 2)], 'yaw': yaw_h, 'rect_cm': [round(-50 * W * scale_x - 60, 1), round(-50 * D - 60, 1), round(50 * W * scale_x + 60, 1), round(50 * D + 160, 1)]})
    if cottages:
        # What the sprites draw on the houses and the meshes carry themselves: door pictures and warp door cards, chimneys, window
        # pictures. Each is hidden with the house it is drawn on (the nearest one), which stands for it.
        extra = [q for q in ps if q.get('class_id') in ('chimney_stone', 'cottage_door', 'log_cabin_window', 'log_cabin_door', 'church_door', 'church_stained_glass', 'church_window_small') or q in used_doors]
        houses_here = [h for h in sets if h['kind'] == 'cottage']
        for q in (unique(extra) if houses_here else []):
            h = min(houses_here, key=lambda h: math.hypot(h['modules'][0]['px'][0] - q['map_x'], h['modules'][0]['px'][1] - q['map_y']))
            ids = [q['id']] + q.get('_also', [])
            h['hide'] = sorted(set(h['hide']) | set(ids)); h.setdefault('parts', []).extend(sorted(ids)); total['hidden'] += len(ids); total['cottage_parts'] += len(ids)

    # ---- island huts: the hut at HUT_SCALE on the middle of its picture, turned so that its doorway looks where the sprite's does
    for p in unique([q for q in ps if q.get('class_id') in ('island_hut_round', 'island_hut_two_storey')]):
        x0, y0, x1, y1 = picture(p)
        mesh = HUT_ROUND if p['class_id'] == 'island_hut_round' else HUT_TWO
        yaw = {1: 35.0, 2: 0.0, 3: -35.0, 4: 35.0, 5: 0.0, 6: -35.0}[p['frame']]
        # The hut stands in the middle of its hardbox's depth (it was 1.4 m north of it: the back third of the hut could be walked
        # through); the hardbox is three times as wide as a real hut, so a lashed fence runs along the rest of it: a pen on each side.
        hb = FRAMES[(p['seq'], p['frame'])]['hardbox']; sx, sy = p['scale_x'], p['scale_y']
        hut_scale = round(max(0.85, min(HUT_SCALE, ((hb['bottom'] - hb['top']) * sy - 0.1) / 5.2)), 3)      # the wall ring (5.2 m across) fits the hardbox's depth
        radius = 2.6 * hut_scale
        hy_ = p['map_y'] + (hb['top'] + hb['bottom']) / 2.0
        hx_ = max(p['map_x'] + hb['left'] + radius / sx, min(p['map_x'] + hb['right'] - radius / sx, (x0 + x1) / 2.0))
        at = [round(hx_, 2), round(hy_, 2)]
        rect = [(p['map_x'] + hb['left'] + 4, p['map_y'] + hb['top'] + 4), (p['map_x'] + hb['right'] - 4, p['map_y'] + hb['top'] + 4),
                (p['map_x'] + hb['right'] - 4, p['map_y'] + hb['bottom'] - 4), (p['map_x'] + hb['left'] + 4, p['map_y'] + hb['bottom'] - 4)]
        pen = []
        for a, b in yard_runs(rect, (sx, sy), lambda x, y: math.hypot((x - hx_) * sx, (y - hy_) * sy) > radius + 0.5):
            pen += run_modules(LATTICE, a, b, (sx, sy), LATTICE_PITCH)[0]
        total['pen_modules'] += len(pen)
        emit('hut', [p], [{'mesh': mesh, 'px': at, 'offset_cm': [0.0, 0.0, 0.0], 'yaw': yaw, 'scale': [hut_scale] * 3}] + pen,
             '%s frame %d, doorway yaw %g, scale %g, on the middle of its hardbox with %d fence modules along the rest of it' % (p['class_id'], p['frame'], yaw, hut_scale, len(pen)))
        footprints.append({'px': at, 'yaw': 0.0, 'rect_cm': [-420.0, -420.0, 420.0, 520.0]})

    if screen in (85, 86):
        emit('basalt', [], hellfire(screen), 'Basalt columns on the lava side of the path through Hellfire.')
    if sets:
        out['screens'][str(screen)] = {'houses': sets, 'footprints': footprints,
                                       'stands_for': {o: h['id'] for h in sets for o in h['hide']}}

# Boundary cards without a local pivot belong to a neighbouring section.
for n, castle in CASTLES.items():
    if castle['mods']:
        continue
    target = min((m for m, row in CASTLES.items() if row['mods'] and row['note'] == castle['note']),
                 key=lambda m: (abs((m - 1) % 32 - (n - 1) % 32) + abs((m - 1) // 32 - (n - 1) // 32), m))
    owner = next(h['id'] for h in out['screens'][str(target)]['houses'] if h['kind'] == 'castle')
    row = out['screens'][str(n)]
    section = next(h for h in row['houses'] if h['kind'] == 'castle')
    section['twin_of'] = owner
    row['stands_for'].update({i: owner for i in section['hide']})


def story_run(n, mesh, a, b, pitch, z=0., across=1.):
    """The Koka beach is skewed. Fit each run to its endpoints in world metres."""
    x0, y0 = _world(n, a)
    x1, y1 = _world(n, b)
    metres = math.hypot(x1-x0, y1-y0)
    ratio = metres / math.dist(a, b)
    mods, _ = run_modules(mesh, a, b, (ratio, ratio), pitch, z=z, scale_y=across)
    for m in mods:
        m['yaw'] = round(math.degrees(math.atan2(y1-y0, x1-x0)), 3)
    return mods


def windemere_bridge(label, start, end):
    """Set the shore pivot on the crossing centre. Fit the deck and footing together."""
    kit = os.path.join(ROOT, 'SourceAssets/Art/PhotorealPass/RiverBridge/manifest.json')
    name = 'SM_WindemereBridge_' + label + '_PR'
    with open(kit) as stream:
        piece = next(m for m in json.load(stream)['modules'] if m['name'] == name)
    length, width, base, rise, run = piece['deck_cm']
    a, b = _world(533, (250,start)), _world(533, (250,end))
    dx, dy = b[0]-a[0], b[1]-a[1]
    scale = round(100 * math.hypot(dx,dy)/length, 6)
    module = dict(mesh=S+name, px=[250,start], offset_cm=[0.,0.,0.],
                  yaw=round(math.degrees(math.atan2(dy, dx)), 5), scale=[scale,1.,1.])
    return [module], [round(length*scale, 3),width,base,rise,round(run*scale, 3)]


def story_structures():
    """One actor owns each run, including its timing. Use no permanent clearings or extra blockers."""
    source = {p['id']: p for p in placements if p['screen'] in (489, 533, 731) and p.get('vision')}

    def add(origin, kind, mods, note, **extra):
        p = source[origin]
        assert p['representation'] == 'actor' and not p['script'] and mods
        row = out['screens'].setdefault(str(p['screen']), {'houses': [], 'footprints': [], 'stands_for': {}})
        name = origin + '_' + kind
        row['houses'].append(dict(id=name, kind=kind, vision=p['vision'], hide=[origin], modules=mods, note=note, **extra))
        row['stands_for'][origin] = name
        total[kind] += 1
        total['hidden'] += 1
        total['modules'] += len(mods)

    # s3-camp moves Dink up to (149,195) in map coordinates before he vanishes.
    # Put the entrance there, leaving the perimeter inside the original solid.
    hut = [dict(mesh=HUT_ROUND, px=[149.,165.], offset_cm=[0.,0.,-2.], yaw=0., scale=[.94,.80,.94])]
    for a,b in [((170,151),(228,151)), ((228,151),(228,179)), ((228,179),(170,179))]:
        hut.extend(story_run(489, LATTICE, a, b, LATTICE_PITCH, z=-2.))
    add('S489_P02','camp',hut,'Round tent and fenced side yard at the scripted entrance.')
    add('S489_P03','lattice',story_run(489, LATTICE, (82,330.5),(336,330.5),LATTICE_PITCH,z=-2.),
        'Stay inside the front line of the camp. Keep the western approach clear.')

    # Each pair of north-south sprites overlapped by 55 pixels. Share a
    # single joint within the overlap and close the four corners exactly.
    nw,ne,se,sw = (186,179.5),(433,179.5),(433,376.5),(186,376.5)
    west,east = (186,278),(433,278)
    for i,a,b in [(3,nw,ne),(10,sw,se),(11,west,sw),(12,nw,west),(13,ne,east),(14,east,se)]:
        add(f'S731_P{i:02d}', 'lattice', story_run(731, LATTICE, a, b, LATTICE_PITCH,
            z=-12. if i in (12,13) else -4.), 'Koka arena on the original fence line.')

    # s4-1st uses the ruined span through story 9. S533_P24 is the
    # collision-only break at y=157..209. The repair closes this same gap.
    for i,label,start,end in [(1,'North',96,157),(25,'South',304,209),(2,'Span',96,200),(3,'Span',304,200)]:
        mods,profile = windemere_bridge(label, start, end)
        add(f'S533_P{i:02d}', 'deck', mods,
            f'Windemere deck from y={start} to {end}, with rope rails outside the crossing.', deck_cm=profile)


def joppa_walls():
    """Fit the island's curtain walls to the hooked west alley and the gate through the south rampart."""
    root = '/Game/Dink/Photoreal/WallKits/SM_Wall_Dungeon_'
    pitch = 2.5 / .115    # map pixels per stone module in this layout
    curves = 22.          # radius on the centreline
    modules = collections.defaultdict(list)

    def place(n, mesh, x, y, yaw, scale=(1., 1., 1.), z=0.):
        # Keep the pivot even at a screen corner. Straight modules start at
        # their west end. Curve pivots are on the first joint of the arc.
        px, py = min(599., x), min(399., y)
        modules[n].append(dict(mesh=mesh, px=[px, py], yaw=yaw,
                               offset_cm=[round((x-px)*11.5, 2), round((y-py)*11.5, 2), z], scale=list(scale)))

        # The arch has two independent feet. A single convex hull here
        # would block the gate, and on a curve would fill the inside bend.
        if mesh == root+'Arch':
            modules[n][-1]['player_hulls_cm'] = [
                [[a,-42], [b,-42], [b,42], [a,42]] for a, b in ((0,55), (195,250))]
        elif mesh == root+'Curve':
            def joint(i, r):
                angle = math.pi * i / 12.
                return [round(r*math.sin(angle), 2), round(r*math.cos(angle)-250., 2)]
            modules[n][-1]['player_hulls_cm'] = [
                [joint(i,208), joint(i+1,208), joint(i+1,292), joint(i,292)] for i in range(6)]

    def turn(n, x, y, yaw):
        k = curves / pitch
        place(n, root+'Curve', x, y, yaw, (k, k, 1.01), -2.)

    def wall(n, x, y, units, yaw=0):
        count = max(1, round(units / pitch))
        step = units / count
        for i in range(count):
            style = 'A' if (i*17 + n + int(x+y)) % 7 in (0, 2, 3, 4) else 'B'
            place(n, root+'Straight_'+style, round(x + (step*i if yaw == 0 else 0.), 4),
                  round(y + (step*i if yaw == 90 else 0.), 4), yaw, (round(step/pitch, 6), 1., 1.01), -2.)

    # Keep the face above the last high tide mark of the two middle
    # beaches. Broad piers reinforce each long run between the returns.
    turn(385, 167, 105, 180)
    wall(385, 167, 105, 433)
    for n in (386, 387):
        wall(n, 0, 105, 600)
    wall(388, 0, 105, 363)
    turn(388, 385, 127, -90)
    for n, x in ((385, 145), (388, 385)):
        wall(n, x, 127, 273, 90)
    for n in (385, 386, 387, 388):
        for x in range(50, 600, 100):
            if (n == 385 and x < 180) or (n == 388 and x > 350):
                continue
            place(n, root+'Half', x, 99., 90, (1.104, 1.28, 1.10), -3.)
    wall(420, 385, 0, 400, 90)
    wall(417, 145, 0, 315, 90)
    turn(417, 145, 315, 90)
    wall(417, 167, 337, 99)
    turn(417, 288, 359, -90)
    wall(417, 288, 359, 41, 90)
    wall(417, 337, 286, 114, 90)
    # Solid strips either side of the lane meet here. Leave the 25 px
    # passage at x 300..325 open all the way down to the original end.
    wall(449, 288, 0, 290, 90)
    wall(449, 337, 0, 238, 90)
    wall(449, 288, 252, 49)
    turn(449, 288, 290, 90)
    wall(449, 310, 312, 290)
    wall(449, 337, 238, 263)
    wall(452, 337, 0, 238, 90)
    wall(452, 385, 0, 290, 90)
    wall(452, 337, 252, 48)
    turn(452, 363, 312, 0)
    wall(452, 0, 312, 363)
    wall(452, 0, 238, 337)
    # The north and south arches line up with the single walkable slot
    # through the rampart. The sign stands outside, towards the beach.
    for y in (238, 312):
        wall(450, 0, y, 600)
        wall(451, 0, y, 230)
        wall(451, 270, y, 330)
        place(451, root+'Arch', 230, y, 0, (round(40/pitch, 5), 1.45, 1.12), -2.)
        for x in (211, 289):
            # The two dragons face the passage on either side of the wall.
            hand = 'L' if (x == 211) == (y == 312) else 'R'
            place(451, S+'SM_Standard_Dragon_'+hand, x, y + (4.0 if y == 312 else -4.0),
                  180 if y == 312 else 0, z=82.)
    for x in (229, 271):
        wall(451, x, 238, 74, 90)

    def gutter(n, x, y, length, yaw, phase):
        # Four-metre runs, kerb on the local -Y side. Keep the joints
        # continuous at screen edges and finish short of the arch feet.
        dx, dy = {0:(1,0), 90:(0,1), 180:(-1,0), -90:(0,-1)}[yaw]
        count = max(1, round(length*11.5/400))
        for i in range(count):
            step = length/count
            suffix = 'Grate' if (i+phase)%5 == 2 else 'Channel_'+'ABBABA'[(i+phase)%6]
            place(n, S+'SM_Drainage_'+suffix, round(x+dx*i*step,4), round(y+dy*i*step,4),
                  yaw, (round(11.5*step/400,6), 1., 1.))

    gutter(385, 600, 105, 433, 180, 2)
    gutter(386, 600, 105, 600, 180, 4)
    gutter(387, 600, 105, 600, 180, 0)
    gutter(388, 363, 105, 363, 180, 0)
    gutter(385, 145, 127, 273, 90, 2)
    gutter(417, 145, 0, 315, 90, 0)
    gutter(388, 385, 400, 273, -90, 3)
    gutter(420, 385, 400, 400, -90, 1)
    gutter(452, 337, 229, 229, -90, 4)
    gutter(449, 337, 0, 229, 90, 3)
    gutter(449, 346.5, 238, 253.5, 0, 0)
    gutter(450, 0, 238, 600, 0, 2)
    gutter(451, 0, 238, 229.5, 0, 4)
    gutter(451, 270.5, 238, 329.5, 0, 2)
    gutter(452, 0, 238, 327.5, 0, 1)

    for n, mods in modules.items():
        walls = [p for p in placements if p['screen']==n and p['seq']==80]
        assert walls and not any(p['script'] or p['is_warp'] or p['vision'] for p in walls)
        ids = sorted(p['id'] for p in walls)
        row = out['screens'].setdefault(str(n), {'houses': [], 'footprints': [], 'stands_for': {}})
        name = f'S{n}_seawall'
        row['houses'].append(dict(id=name, kind='seawall', hide=ids, modules=mods,
                                  note='Joppa wall following the shore, service lanes and original south arch.'))
        row['stands_for'].update(dict.fromkeys(ids, name))
        total['seawall'] += 1
        total['hidden'] += len(ids)
        total['modules'] += len(mods)


joppa_walls()
story_structures()
for n,modules in ledges(REPO, _SCREENS, COLLISION, placements, _world).items():
    row = out['screens'].setdefault(str(n), {'houses': [], 'footprints': [], 'stands_for': {}})
    row['houses'].append(dict(id=f'S{n:03d}_escarpment',kind='escarpment',modules=modules,hide=[],
                              note='The solid edge of the gravel pass. No new blockers.'))
    total['escarpment'] += 1
    total['modules'] += len(modules)


for n,modules in outcrops(REPO, _SCREENS, COLLISION, placements).items():
    row = out['screens'].setdefault(str(n), {'houses': [], 'footprints': [], 'stands_for': {}})
    row['houses'].append(dict(id=f'S{n:03d}_outcrops',kind='outcrops',modules=modules,hide=[],
                              note='Jointed rock inside an original low hardness outline. Camera hull only.'))
    total['outcrops'] += 1
    total['modules'] += len(modules)


# Plates are cut around the original actors and follow the installed
# terrain at each vertex. Their pivot is on the common 10 px height grid.
def fitted_stone(kit, kind, suffix, note):
    with open(os.path.join(ROOT,'SourceAssets/Art/PhotorealPass',kit,'manifest.json')) as source:
        for bed in json.load(source)['modules']:
            n = bed['screen']
            row = out['screens'].setdefault(str(n), {'houses': [], 'footprints': [], 'stands_for': {}})
            module = dict(mesh=S+bed['name'], px=bed['px'], offset_cm=[0,0,0], yaw=0, scale=[1,1,1])
            row['houses'].append(dict(id=f'S{n:03d}_{suffix}', kind=kind, modules=[module], hide=[], note=note))
            total[kind] += 1
            total['modules'] += 1


fitted_stone('RockBeds','rock-beds','bed','Low granite on an open rock patch. No collision.')
fitted_stone('LowCliffs','low-cliffs','ledge','Sandstone following the small mainland cliffs. No collision.')
fitted_stone('Headlands','headlands','coast','Weathered shore outside the mainland. No collision.')
fitted_stone('Scarps','scarps','scarp','Exposed strata on the cliff tiles. No collision.')


def pine_clearing():
    """An open meadow in a detached interior slot, with the entire border beyond its collision."""
    import random
    rng = random.Random(13421)
    plants = '/Game/Dink/Photoreal/Vegetation/'
    parts = []
    def place(name,x,y,yaw=0.,scale=1.,z=0.):
        size = [scale]*3 if isinstance(scale,(int,float)) else scale
        parts.append(dict(mesh=name,px=[300,200],offset_cm=[round(5*(x-300),2),round(5*(y-200),2),round(100*z,2)],
                          yaw=round(yaw,2),scale=[round(v,4) for v in size]))
    place(plants+'SM_Glade_Bank',300,200)
    # Follow the edge of the bank. Both rows are outside the 30 by 20 m
    # clearing. The original 43 pines own every trunk inside the map.
    for d,step in ((3.65,7.6),(8.5,8.8)):
        for side in range(4):
            width,depth = (30.,20.) if side%2==0 else (20.,30.)
            count = round((width+2*d)/step)
            for i in range(count):
                a = (i+.5+rng.uniform(-.15,.15))/count-.5
                u,v = a*(width+2*d), -depth*.5-d
                for _ in range(side):
                    u,v = -v,u
                theta = math.atan2(-v,u)
                noise = .49*math.sin(7*theta+.21*d)+.31*math.cos(13*theta-.18*d)+.15*math.sin(23*theta)
                z = (d-1.3)**1.07*(.49+.27*noise)+.14+.12*noise
                place(plants+'SM_Veg_PineForestEdge_H_01',300+20*u,200+20*v,
                      90.*side+rng.uniform(-12.,12.),rng.uniform(.91,1.25),z-.50)
    # The west map tile hints at a short cliff. Its solid lip is only
    # three pixels deep, so the bulky beds recede behind the edge.
    for i,(x,y,w,h,a) in enumerate(((-29,153,1.64,1.24,64),(-21,207,2.27,2.11,105),(-18,251,1.67,1.09,78),
                                   (-49,206,2.71,3.4,86),(-34,243,1.84,2.62,128),(-39,318,1.78,1.12,95),
                                   (-9,287,.85,.8,76),(69,287,.67,.55,-10),(91,289,.37,.31,12),
                                   (113,212,.53,.59,8),(105,212,.28,.31,-16))):
        place(S+f'SM_Escarpment_{1+i%5:02d}_PR',x,y,a,[w,w,h],-.09*h)
    # A broken buttress and two stone fans interrupt the horizontal beds.
    for kind,x,y,yaw,w,h in (('Spur',-43,261,81,.73,.71),('Heel',-26,200,25,.43,.52),
                             ('Crown',-51,146,-51,.76,.59),('Rubble',-18,309,77,.33,.32)):
        place(S+'SM_Outcrop_'+kind+'_PR',x,y,yaw,[w,w*.81,h],-.38*h)
    chips = random.Random(134)
    for x,y,span in ((8,215,17),(58,215,10),(91,216,7),(81,286,6)):
        for n in range(11):
            u,v = x+chips.uniform(-span,span),y+chips.gauss(0.,3.9)
            width = chips.uniform(.09,.48) if n<5 else chips.uniform(.05,.13)
            rise = chips.uniform(.028,.063)
            place(S+f'SM_Escarpment_{chips.randint(1,5):02d}_PR',u,v,chips.uniform(-29.,28.),
                  [width,width*chips.uniform(.48,1.11),rise],-.24*rise)
        for n in range(4):
            place(plants+'SM_Veg_Grass_Meadow_03',x+chips.gauss(0.,span),y+chips.uniform(-8.,5.),
                  chips.uniform(0.,360.),chips.uniform(.58,1.11),-.01)
    # Ferns and short meadow tufts are concentrated around the original
    # roots. Leave the centre, the lanes and the exposed stone clear.
    for p in placements:
        if p['screen']!=134 or p['class_id']!='tree_pine_large':
            continue
        x,y=p['map_x'],p['map_y']
        if not (-20<=x<=620 and -20<=y<=420):
            continue
        bearing = rng.uniform(0.,math.tau)
        for i in range(13):
            theta = bearing+rng.gauss(0.,.87)
            dist = rng.uniform(7.,19.) if i<3 else rng.uniform(13.,34.)
            px,py = x+dist*math.cos(theta),y+dist*math.sin(theta)
            if not (0<=px<=600 and 0<=py<=400) or (px<100 and 202<py<300):
                continue
            kind = rng.choice(('Fern_01','Fern_02')) if i<3 else rng.choice(('Grass_Meadow_01','Grass_Meadow_03'))
            place(plants+'SM_Veg_'+kind,px,py,math.degrees(theta),rng.uniform(.79,1.36),-.018)
    row = out['screens'].setdefault('134',{'houses':[], 'footprints':[], 'stands_for':{}})
    row['houses'].append(dict(id='S134_glade',kind='pine-clearing',modules=parts,hide=[],
                              note='Forest bank, ground cover and the west ledge. No changes to trees or walking collision.'))
    total['pine-clearing'] += 1
    total['modules'] += len(parts)


pine_clearing()


def _px(n, w):
    """the map pixel of screen n that lies at world point w: the screens are sheared quadrilaterals, so the blend of _world is
    inverted by Newton steps from the middle of the screen"""
    x, y = 300.0, 200.0
    for _ in range(12):
        f = _world(n, (x, y)); fx = _world(n, (x + 1.0, y)); fy = _world(n, (x, y + 1.0))
        a11, a21, a12, a22 = fx[0] - f[0], fx[1] - f[1], fy[0] - f[0], fy[1] - f[1]; det = a11 * a22 - a12 * a21
        rx, ry = w[0] - f[0], w[1] - f[1]
        x += (rx * a22 - ry * a12) / det; y += (ry * a11 - rx * a21) / det
    return [round(x, 2), round(y, 2)]


def _true_world(n, px):
    """World point of a map pixel given in screen n's frame, also off that screen. The 1997 map continues over a screen edge
    as a rectangle (y -40 of a screen is y 360 of the one above); the remaster's screens are sheared quadrilaterals, and the
    runtime carries a set's pixel through its OWN screen's blend, which leaves the neighbour's ground by metres a few dozen
    pixels past the edge. So a point off the screen is read through the screen it lies on (found in the walk audit of
    16 Nov 2026: a house repeated on the next screen stood 9 m beside itself, in the lane between two yards)."""
    dc, dr = int(px[0] // 600), int(px[1] // 400)
    c, r = (n - 1) % 32 + dc, (n - 1) // 32 + dr
    other = r * 32 + c + 1
    if (dc or dr) and 0 <= c < 32 and 0 <= r < 24 and other in _SCREENS and 'SCR_%03d' % other in COLLISION \
            and _SCREENS[other].get('indoor') == _SCREENS[n].get('indoor') and _SCREENS[other].get('sheet') == _SCREENS[n].get('sheet'):
        return _world(other, (px[0] - dc * 600.0, px[1] - dr * 400.0))
    return _world(n, px)


# Repeated pictures on adjoining screens. Each screen hides its own cards.
# The nearest screen owns the building. Refer to that single shell for
# churches and two-storey houses, where inset copies break the openings.
bodies = []
for key, row in out['screens'].items():
    for h in row['houses']:
        if h['kind'] in ('cottage', 'hut') and h['modules']:
            m = h['modules'][0]; spot = _true_world(int(key), m['px']); w = [spot[0] + m['offset_cm'][0] / 100.0, spot[1] + m['offset_cm'][1] / 100.0]
            x_, y_ = m['px'][0] + m['offset_cm'][0] / 100.0 / SCREEN_MPP[int(key)][0], m['px'][1] + m['offset_cm'][1] / 100.0 / SCREEN_MPP[int(key)][1]
            away = math.hypot(max(0.0, -x_, x_ - 600.0), max(0.0, -y_, y_ - 400.0))        # how far off its own screen the house stands (px)
            bodies.append({'screen': int(key), 'set': h, 'world': w, 'spot': spot, 'away': away})
bodies.sort(key=lambda b: (b['away'], b['set']['id']))
owners = []
for b in bodies:
    # the same building: the same mesh where the same 1997 sprite stands (`spot`, before a house is moved onto its door; two
    # screens repeat a sprite on the same map pixel), or where the houses themselves ended up
    own = next((o for o in owners if o['set']['modules'][0]['mesh'] == b['set']['modules'][0]['mesh'] and
                min(math.hypot(o['spot'][0] - b['spot'][0], o['spot'][1] - b['spot'][1]), math.hypot(o['world'][0] - b['world'][0], o['world'][1] - b['world'][1])) < 4.0), None)
    if own is None:
        owners.append(b); continue
    mesh = own['set']['modules'][0]['mesh']
    if mesh in (CHURCH, HOUSE_440):
        # The church and two-storey house are visible from both screens.
        # A second shell can cover the doorway and show through the roof.
        secondary = b['set']
        secondary['modules'] = []
        secondary['twin_of'] = own['set']['id']
        secondary['note'] = ('West end of the church on the adjoining screen.' if mesh == CHURCH else
                             'Rear of the two-storey house on the adjoining screen.')
        row = out['screens'][str(b['screen'])]
        # All grass exclusion for this building comes from the owning screen.
        if len(row['houses']) == 1:
            row['footprints'] = []
        for origin in secondary['hide']:
            row['stands_for'][origin] = own['set']['id']
        total['twins'] += 1
        continue
    m = dict(own['set']['modules'][0]); m['px'] = _px(b['screen'], own['world']); m['offset_cm'] = [0.0, 0.0, 0.0]; m['scale'] = [round(v * 0.985, 4) for v in m['scale']]
    b['set']['modules'] = [m]; b['set']['twin_of'] = own['set']['id']
    b['set']['note'] += '; the same building as %s on the next screen: one module inside that house, no door or fence of its own' % own['set']['id']
    total['twins'] += 1

# every module off its own screen: its pixel is rewritten so that the runtime's blend of the set's screen gives the point
# the 1997 map means (a twin's module was already placed through _px)
for key, row in out['screens'].items():
    for h in row['houses']:
        if h.get('twin_of'):
            continue
        for m in h['modules']:
            if not (0.0 <= m['px'][0] < 600.0 and 0.0 <= m['px'][1] < 400.0):
                m['px'] = _px(int(key), _true_world(int(key), m['px'])); total['off_screen_modules'] += 1

dest = os.path.join(ROOT, 'Content/Dink/Data/Art/structure_sets.json')
generated = out['screens']
fit_cottages(generated, placements, _world, _px)
selection = next((arg.split('=', 1)[1] for arg in sys.argv if arg.startswith('--screens=')), None)
refresh = [kind for kind in ('escarpment','outcrops','rock-beds','low-cliffs','headlands','scarps') if '--'+kind in sys.argv]
if '--village-cottages' in sys.argv:
    if set(sys.argv[1:]) - {'--village-cottages', '--debug'}:
        raise SystemExit('Use one refresh mode at a time')
    with open(dest) as existing:
        out = json.load(existing)
    fit_cottages(out['screens'], placements, _world, _px)
elif '--kernsin-house' in sys.argv:
    if set(sys.argv[1:]) - {'--kernsin-house', '--debug'}:
        raise SystemExit('Use one refresh mode at a time')
    # An older assembly may have fences and a neighbouring cottage built
    # against a different world scale. Leave those placements as published.
    with open(dest) as existing:
        published = json.load(existing)
    rear = out['screens']['586']
    previous = published['screens']['586']
    if (len(rear['houses']) != 1 or rear['stands_for'] != {'S586_P04': 'S618_cottage2'}
            or len(previous['houses']) != 1 or set(previous['stands_for']) != {'S586_P04'}
            or any(f['rect_cm'] != [-610, -485, 610, 585] for f in previous['footprints'])):
        raise SystemExit('Check the rear of the Kernsin house')
    previous.update(rear)

    def kernsin(data):
        row = data['screens']['618']
        house, = (h for h in row['houses'] if h.get('door') == 'S618_P11')
        body, = (m for m in house['modules'] if m['mesh'] == HOUSE_440)
        clearance, = (f for f in row['footprints'] if f['rect_cm'] == [-610, -485, 610, 585])
        return house, body, clearance

    home, body, clearance = kernsin(published)
    _, fresh, grass = kernsin(out)
    body.update(fresh)
    clearance.update(grass)
    home['note'] = 'Two-storey thatched cottage shared with 586. The south step marks the S618_P11 door.'
    out = published
elif '--pond-footing' in sys.argv:
    # The stone house S465_R2 of Goodheart town stands with its west wall at the head of the pond: the water ran flat into
    # the masonry (audit of 23 Dec 2026, plain bug 4). The 1997 map lets the player walk there (the pond tiles carry no
    # hardness), so nothing tall may stand in it: a low stone apron lies along the foot of the wall instead. Deeply buried
    # grey field boulders show 8 to 12 cm of their crowns, long axis along the wall, and flat slabs of the bank's sandstone
    # (the escarpment talus, pressed to under 9 cm) slump a step further out. Visual only, added to the published file.
    if refresh or selection is not None:
        raise SystemExit('Use one refresh mode at a time')
    with open(dest) as existing:
        out = json.load(existing)
    with open(os.path.join(ROOT, 'Content/Dink/Data/Art/town_houses.json')) as f:
        run = next(h for h in json.load(f)['screens']['465']['houses'] if h['id'] == 'S465_R2')
    n = 465; sx, sy = SCREEN_MPP.get(n, (0.1, 0.1))
    rng = random.Random(465)
    S_ = '/Game/Dink/Photoreal/Structures/'
    HEIGHT = {'SM_Boulder_Field_B_PR': 0.854, 'SM_Boulder_Field_C_PR': 0.48}
    face = run['start_px'][0]                                # the wall's west face in map pixels
    mods = []; y = run['start_px'][1] + 0.3 / sy
    while y < run['end_px'][1] - 0.2 / sy:
        big = rng.random() < 0.55
        mesh = 'SM_Boulder_Field_B_PR' if big else 'SM_Boulder_Field_C_PR'
        size = rng.uniform(0.5, 0.7) if big else rng.uniform(0.6, 0.85)
        length = (1.72 if big else 1.19) * size
        zs = size * rng.uniform(0.8, 1.0)
        proud = rng.uniform(8.0, 12.0)                       # centimetres of crown above the ground
        mods.append({'mesh': S_ + mesh, 'px': [round(face - rng.uniform(0.1, 0.24) / sx, 2), round(y + length / 2 / sy, 2)],
                     'offset_cm': [0.0, 0.0, round(proud - HEIGHT[mesh] * zs * 100.0, 1)], 'yaw': round(90 + rng.uniform(-12, 12), 1),
                     'scale': [round(size, 3), round(size * rng.uniform(0.85, 1.05), 3), round(zs, 3)]})
        if rng.random() < 0.7:                               # a flat slab slumped a step further out
            k = rng.choice((1, 2, 3)); sc = rng.uniform(0.6, 0.95)
            mods.append({'mesh': S_ + 'SM_Escarpment_Talus_%02d_PR' % k, 'px': [round(face - rng.uniform(0.55, 1.0) / sx, 2), round(y + rng.uniform(0.2, 0.8) * length / sy, 2)],
                         'offset_cm': [0.0, 0.0, -1.5], 'yaw': round(rng.uniform(0, 360), 1), 'scale': [round(sc, 3), round(sc, 3), round(rng.uniform(0.3, 0.4), 3)]})
        y += (length + rng.uniform(0.0, 0.12)) / sy
    row = out['screens'].setdefault(str(n), {'houses': []})
    row['houses'] = [h for h in row['houses'] if h['id'] != 'S465_footing']
    row['houses'].append({'id': 'S465_footing', 'kind': 'footing', 'hide': [], 'modules': mods,
                          'note': 'Low stone apron at the foot of the stone house wall at the head of the town pond; walkable, under 12 cm.'})
    print('pond footing: %d stones' % len(mods))
elif '--cave-dressing' in sys.argv:
    if refresh or selection is not None:
        raise SystemExit('Use one refresh mode at a time')
    with open(dest) as existing:
        out = json.load(existing)
    total = collections.Counter()
    for screen, runs in CAVES.items():
        for house in out['screens'][str(screen)]['houses']:
            if house['kind'] == 'cave':
                more = cave_dressing(screen, runs, CAVE_LAMPS.get(str(screen), []))
                house['modules'] = [m for m in house['modules'] if not m['mesh'].startswith(CAVE_KIT)] + more
                total.update(m['mesh'][len(CAVE_KIT):] for m in more)
    print('cave dressing:', dict(total))
elif '--castle-dressing' in sys.argv:
    # The published curtain walls of Goodheart were laid out at an earlier export and reviewed there (the player blockers
    # follow them): a fresh generation moves every module a few pixels. This mode moves nothing: it reads the published
    # castle sets, drops any earlier dressing and adds a pier over each joint of two neighbouring wall modules and the
    # overlays of castle_dressing(). A buttress stands only where the ground 1 to 1.5 m before the field face is solid.
    if refresh or selection is not None:
        raise SystemExit('Use one refresh mode at a time')
    with open(dest) as existing:
        out = json.load(existing)
    dressing = (CASTLE_PIER, CASTLE_BUTTRESS, CASTLE_PATCH, CASTLE_ARCH)
    added = collections.Counter()
    for key, row in out['screens'].items():
        n = int(key); sx, sy = SCREEN_MPP.get(n, (0.1, 0.1))
        solid = np.zeros((400, 600), bool)
        for k in BLOCKING:
            for x0, y0, x1, y1 in (COLLISION.get('SCR_%03d' % n) or {}).get(k) or []:
                solid[max(0, y0):y1, max(0, x0):x1] = True
        for house in row['houses']:
            if house['kind'] != 'castle':
                continue
            walls = [m for m in house['modules'] if m['mesh'] == CASTLE['wall'] and m['scale'][0] > 0.5 and m['scale'][2] >= 1.0 and not house.get('twin_of')]
            house['modules'] = [m for m in house['modules'] if m['mesh'] not in dressing]
            if 'stands for its pictures' in house.get('note', ''):
                continue
            rng = random.Random(4099 * n + len(walls))
            runs = []
            for m in walls:                                # consecutive modules of one run: same yaw and scale, one module apart
                prev = runs[-1][-1] if runs else None
                if prev is not None and abs(prev['yaw'] - m['yaw']) < 1.5 and abs(prev['scale'][0] - m['scale'][0]) < 0.02 and \
                        abs(math.hypot((m['px'][0] - prev['px'][0]) * sx, (m['px'][1] - prev['px'][1]) * sy) - CASTLE_PITCH * m['scale'][0]) < 0.12 * CASTLE_PITCH:
                    runs[-1].append(m)
                else:
                    runs.append([m])
            for run in runs:
                a_ = math.radians(run[0]['yaw']); tx, ty = math.cos(a_) / sx, math.sin(a_) / sy     # map pixels per metre along the wall
                fx, fy = math.sin(a_) / sx, -math.cos(a_) / sy                                        # ... and out of its field face (-Y)
                step = CASTLE_PITCH * run[0]['scale'][0] / 1.012

                def clear(i, t):
                    for d in (-0.8, 0.0, 0.8):
                        for o in (1.0, 1.5):
                            xi = int(round(run[i]['px'][0] + (t + d) * tx + o * fx)); yi = int(round(run[i]['px'][1] + (t + d) * ty + o * fy))
                            if not (0 <= yi < 400 and 0 <= xi < 600 and solid[yi, xi]):
                                return False
                    return True
                for mesh, i, t in castle_dressing(rng, len(run), clear):
                    t = step / 2 if t is None else t
                    m = run[i]
                    house['modules'].append({'mesh': mesh, 'px': [round(m['px'][0] + t * tx, 2), round(m['px'][1] + t * ty, 2)], 'offset_cm': list(m['offset_cm']),
                                             'yaw': m['yaw'], 'scale': [1.0, 1.0, m['scale'][2]]})
                    added[mesh.split('_')[-1]] += 1
    # A corner without a tower or a stub: the two runs meet on their middle lines, and on the outside a wedge as wide as the walls are thick stood
    # open, a black slit into the hollow modules (the ice castle, seen from 112). A pier across the corner closes it, as wide as the wedge.
    ends, covers = [], []
    for key, row in out['screens'].items():
        for house in row['houses']:
            if house['kind'] != 'castle' or house.get('twin_of') or 'stands for its pictures' in house.get('note', ''):
                continue
            for m in house['modules']:
                at = _world(int(key), m['px'])
                if m['mesh'] == CASTLE['wall'] and m['scale'][0] > 0.35:
                    a_ = math.radians(m['yaw']); half = CASTLE_PITCH * m['scale'][0] / 2.0
                    for sign in (-1.0, 1.0):
                        u = (sign * math.cos(a_), sign * math.sin(a_))                # out of the module's end
                        ends.append(((at[0] + half * u[0], at[1] + half * u[1]), u, house, int(key), m))
                elif m['mesh'] == CASTLE['wall']:
                    covers.append((at, 2.5))
                elif m['mesh'] in (CASTLE['tower'], CASTLE['gate']):
                    covers.append((at, 3.2 * m['scale'][0]))
    for i, (p, u, house, n, m) in enumerate(ends):
        for q, v, _, _, other in ends[i + 1:]:
            if m is other or math.dist(p, q) > 0.4 or any(math.dist(p, c) < reach for c, reach in covers):
                continue
            t_ = (u[0] - v[0], u[1] - v[1])                                          # the direction of the wall through the corner
            turn = math.degrees(math.acos(max(-1.0, min(1.0, -(u[0] * v[0] + u[1] * v[1])))))
            if turn < 8.0:
                continue
            wide = 2.0 * 1.3 * math.sin(math.radians(turn / 2.0)) + 0.35
            house['modules'].append({'mesh': CASTLE_PIER, 'px': _px(n, ((p[0] + q[0]) / 2.0, (p[1] + q[1]) / 2.0)), 'offset_cm': list(m['offset_cm']),
                                     'yaw': round(math.degrees(math.atan2(t_[1], t_[0])) % 360.0, 2), 'scale': [round(max(1.0, wide / 1.2), 3), 1.0, max(m['scale'][2], other['scale'][2])]})
            added['corner'] += 1
            covers.append((p, 0.5))
    print('castle dressing: ' + ', '.join('%s %d' % kv for kv in sorted(added.items())))
elif refresh:
    if selection is not None or len(refresh)!=1:
        raise SystemExit('Use one refresh mode at a time')
    kind, = refresh
    with open(dest) as existing:
        out = json.load(existing)
    retained = out['screens']
    for key,row in list(retained.items()):
        if not any(h['kind']==kind for h in row['houses']):
            continue
        row['houses'] = [h for h in row['houses'] if h['kind'] != kind]
        if not row['houses'] and not row['stands_for'] and not row['footprints']:
            del retained[key]
    for key,row in generated.items():
        for house in row['houses']:
            if house['kind']==kind:
                retained.setdefault(key, {'houses':[], 'footprints':[], 'stands_for':{}})['houses'].append(house)
    out['screens'] = dict(sorted(retained.items(), key=lambda item:int(item[0])))
elif selection is not None:
    requested = {str(int(n)) for n in selection.split(',')}
    with open(dest) as existing:
        published = json.load(existing)
    missing = requested.difference(out['screens'])
    if missing:
        raise SystemExit('No generated sets for screens ' + ', '.join(sorted(missing)))
    published['screens'].update({key: out['screens'][key] for key in requested})
    published['screens'] = dict(sorted(published['screens'].items(), key=lambda item: int(item[0])))
    out = published
    print('Refreshed screens ' + ', '.join(sorted(requested, key=int)) + '. Counts below cover the full generation.')
with open(dest, 'w') as output:
    json.dump(out, output, indent=1)
print('structures: %d screens; %s; skipped %d dressed screens -> %s' % (len(generated), ', '.join('%s %d' % kv for kv in sorted(total.items())), len(SKIP_SCREENS), os.path.relpath(dest, ROOT)))
