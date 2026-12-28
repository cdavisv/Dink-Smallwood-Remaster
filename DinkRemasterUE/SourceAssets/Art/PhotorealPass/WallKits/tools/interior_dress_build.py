"""Interior dressing modules added on 23 Dec 2026 (art-rooms): wall heads that meet the ceiling, curves at the indoor layout
scale, further face variants, ceiling timbers and wall-foot rubble. Reuses the kit code of wallkit_build.py (same pivots, UVs,
vertex colours and materials) without rebuilding the existing modules.
  blender -b -t 4 --python interior_dress_build.py [-- only,names]
Writes SM_*.fbx beside the kit, InteriorDress.blend, and merges its rows into modules.json and manifest.json."""
import bpy, bmesh, os, sys, json, math
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
src = open(os.path.join(HERE, 'wallkit_build.py')).read()
assert src.rstrip().endswith('main()')
src = src.rstrip()[:-len('main()')]
# a free bend (the indoor curves are quarter ellipses) beside the kit's circular one
src = src.replace("        me = bpy.data.meshes.new(self.name + '_LOD0')",
                  "        if getattr(self, 'bend_fn', None):\n            V = self.bend_fn(P)\n        me = bpy.data.meshes.new(self.name + '_LOD0')")
assert 'self.bend_fn(P)' in src
K = {'__file__': os.path.join(HERE, 'wallkit_build.py'), '__name__': 'wallkit'}
exec(compile(src, 'wallkit_build.py', 'exec'), K)
Module, SEG, DH, DT, CAP = K['Module'], K['SEG'], K['DH'], K['DT'], K['CAP']
PH, PT, POST, SILL, PLATE = K['PH'], K['PT'], K['POST'], K['SILL'], K['PLATE']
SL_MAIN, SL_SECOND, T_MASON, T_TIMBER, T_PLASTER = K['SL_MAIN'], K['SL_SECOND'], K['T_MASON'], K['T_TIMBER'], K['T_PLASTER']
TAG_SHEET, TAG_TIMBER, TAG_STONE = K['TAG_SHEET'], K['TAG_TIMBER'], K['TAG_STONE']
stone, course, dungeon_run, grime_fn, patch_b, vnoise = K['stone'], K['course'], K['dungeon_run'], K['grime_fn'], K['patch_b'], K['vnoise']
frame, panel, peg = K['frame'], K['panel'], K['peg']
OUT = K['OUT']
ONLY = set(sys.argv[sys.argv.index('--') + 1].split(',')) if '--' in sys.argv else None

HEAD_TOP = 5.06            # the masonry rooms' ceiling plane is at 5.0 m (indoor.dungeon.dress.ceiling_cm): the head runs 6 cm into it
CORBEL = 4.42              # underside of the corbel table
PX = 0.0675                # indoor dungeon layout, metres per 1997 pixel


# ------------------------------------------------------------------ dungeon wall head: upper wall, corbel table and wall plate up to the ceiling
def head(m, x0, x1, ends=(True, True)):
    """stands on a 3 m dungeon wall (module space, z 3.0 .. HEAD_TOP): the wall goes on above the coping, which reads as a
    string course, to a row of two-step corbels on both faces carrying a projecting course of long stones that meets the ceiling"""
    y = DT / 2 - 0.03
    z0 = DH - 0.03
    nx = max(2, int(round((x1 - x0) / 0.25)))
    xs = np.linspace(x0, x1, nx + 1)
    for facing in (-1, 1):
        m.sheet(x0, x1, z0, HEAD_TOP, facing * y, facing, SL_MAIN, T_MASON, nx, 7, 0.008, xs=xs)
    m.strip([[x, -y, HEAD_TOP] for x in xs], [[x, y, HEAD_TOP] for x in xs], SL_MAIN, T_MASON)
    m.strip([[x, y, z0] for x in xs], [[x, -y, z0] for x in xs], SL_MAIN, T_MASON)
    for (xe, fl) in ((xs[0], False), (xs[-1], True)):
        col_a = [[xe, y, z0 + (HEAD_TOP - z0) * k / 7] for k in range(8)]; col_b = [[xe, -y, z0 + (HEAD_TOP - z0) * k / 7] for k in range(8)]
        m.strip(col_b, col_a, SL_MAIN, T_MASON) if not fl else m.strip(col_a, col_b, SL_MAIN, T_MASON)
    n = max(2, int(round((x1 - x0) / 0.62)))
    step = (x1 - x0) / n
    for s in (-1, 1):
        for i in range(n):
            xc = x0 + (i + 0.5) * step + float(m.rng.normal(0, 0.012))
            w = 0.22 + float(m.rng.normal(0, 0.012))
            for (pr, za, zb) in ((0.12, CORBEL, CORBEL + 0.18), (0.24, CORBEL + 0.175, CORBEL + 0.36)):
                ya, yb = sorted([s * (y - 0.06), s * (y + pr + float(m.rng.normal(0, 0.006)))])
                stone(m, [xc - w / 2, ya, za], [xc + w / 2, yb, zb], 0.024, 0.004)
        ya, yb = sorted([s * (y - 0.08), s * (y + 0.28)])
        course(m, x0, x1, ya, yb, CORBEL + 0.355, HEAD_TOP, 0.55, 1.05, bevel=0.02, jitter=0.004, hvar=0.0, gap=0.014)


def head_grime(seed):
    def g(P, tags):
        z = P[:, 2]
        n = vnoise(P, seed + 3, 1.7); n2 = vnoise(P, seed + 7, 0.9)
        soot = np.clip(0.18 + 0.55 * (z - DH) / (HEAD_TOP - DH) + 0.25 * n, 0, 1)      # darker towards the ceiling, unevenly
        damp = np.clip(0.9 * n2 + 0.75 * np.clip((z - CORBEL + 0.5) / 1.0, 0, 1) - 0.25, 0, 1) * 0.8   # seepage under the ceiling
        return np.stack([damp, soot, np.zeros_like(z), np.ones_like(z)], -1)
    return g


# ------------------------------------------------------------------ indoor curves: quarter ellipses on the 1997 footprint
def ellipse_bend(a, b, sx, sy, turn=0):
    """centre line: starts at the E-W leg's open end heading along x, ends at the N-S leg's end. Param x = arc length from the
    E-W end, param y = across the wall (front face -y = the concave, room side). Local frame of the quarter: E-W end at
    (0, b) ... N-S end at (a, 0), centre of the ellipse at (0, 0); sx, sy mirror it into the corner wanted."""
    th = np.linspace(0.0, math.pi / 2, 721)
    cx, cy = a * np.sin(th), b * np.cos(th)
    s = np.concatenate([[0.0], np.cumsum(np.hypot(np.diff(cx), np.diff(cy)))])
    L = float(s[-1])
    def f(P):
        t = np.interp(P[:, 0], s, th)
        x, y = a * np.sin(t), b * np.cos(t)
        tx, ty = a * np.cos(t), -b * np.sin(t)
        n = np.hypot(tx, ty); tx, ty = tx / n, ty / n
        # inward normal (towards the ellipse centre = the room side) is (-ty, tx) rotated: for this parametrisation (ty, -tx)
        nx, ny = ty, -tx
        X = x + nx * (-P[:, 1]); Y = y + ny * (-P[:, 1])
        X, Y = X * sx, Y * sy
        for _ in range(turn % 4):           # quarter turns anticlockwise seen from above (Blender), undoing the family row's yaw_offset
            X, Y = -Y, X
        return np.stack([X, Y, P[:, 2]], -1)
    return f, L


CURVES = {  # name: (a px, b px, sx, sy, frame, turn)  x east, y north. The family rows of frames 7, 8 and 10 turn their mesh by
    # yaw_offset -90, 180 and 90 degrees (Unreal yaw, clockwise from above): the mesh is built turned back by that much
    'NE': (85.5, 50.0, 1, 1, 7, 3),   # wall comes from the west along the north side, turns south
    'NW': (84.5, 50.0, -1, 1, 8, 2),
    'SE': (84.5, 63.0, 1, -1, 9, 0),  # wall comes from the west along the south side, turns north
    'SW': (84.5, 63.0, -1, -1, 10, 1),
}


def flip_if_mirrored(m, sx, sy):
    if sx * sy < 0:
        m.F = [f[::-1] for f in m.F]; m.UV = [u[::-1] for u in m.UV]


def dungeon_extra():
    out = []
    box = lambda L, H=DH: [([0, -DT / 2, 0], [L, DT / 2, H])]
    def mk(name, length=SEG, height=DH):
        return Module('SM_Wall_Dungeon_' + name, length, height)
    m = mk('Straight_C'); dungeon_run(m, 0, SEG); m.col_fn = grime_fn(DH, 41, 0.45, 1.0); m.ucx = box(SEG)
    out.append((m, ['dungeon_wall_stone'], 'frames 1-4 (third face)', 'third face of the straight run: other coping, plinth and quoin stones, dry foot, soot down to 2 m', 'masonry'))
    m = mk('Straight_D'); dungeon_run(m, 0, SEG)
    m.col_fn = grime_fn(DH, 42, 2.3, 0.6, None, 0.75); m.ucx = box(SEG)
    out.append((m, ['dungeon_wall_stone'], 'frames 1-4 (fourth face)', 'fourth face: damp risen over two metres in uneven tongues', 'masonry'))
    m = mk('Head', SEG, HEAD_TOP); head(m, 0, SEG); m.col_fn = head_grime(51)
    out.append((m, [], 'none: the 1997 picture has no ceiling', 'wall head for the indoor set: stands on a straight module (same pivot, z 3.0 to 5.06 m): upper wall, corbel table and wall plate course that meet the 5 m ceiling of the masonry rooms', 'masonry'))
    m = mk('Head_B', SEG, HEAD_TOP); head(m, 0, SEG); m.col_fn = head_grime(52)
    out.append((m, [], 'none', 'second wall head (other corbels and plate stones)', 'masonry'))
    m = mk('Head_Half', SEG / 2, HEAD_TOP); head(m, 0, SEG / 2); m.col_fn = head_grime(53)
    out.append((m, [], 'none', 'wall head over the 1.25 m half run', 'masonry'))
    R = SEG; L = R * math.pi / 2
    m = mk('Head_Curve', L, HEAD_TOP); head(m, 0, L); m.col_fn = head_grime(54); m.bend_R = R
    out.append((m, [], 'none', 'wall head over SM_Wall_Dungeon_Curve (same bend, same pivot)', 'masonry'))
    for key, (a, b, sx, sy, fr, turn) in CURVES.items():
        bend, L = ellipse_bend(a * PX, b * PX, sx, sy, turn)
        m = mk('Curve_' + key, L); dungeon_run(m, 0, L, nx=44)
        m.col_fn = grime_fn(DH, 60 + fr, 0.9, 0.7); m.bend_fn = bend; flip_if_mirrored(m, sx, sy)
        out.append((m, ['dungeon_wall_stone_curve'], 'frame %d at the indoor layout scale (0.0675 m per pixel)' % fr,
                    'quarter-ellipse wall on the 1997 footprint of the %s corner: centre line %.2f m east-west by %.2f m north-south, 0.75 m thick, built turned back by the yaw_offset of the family row (frame 7: -90, 8: 180, 10: 90 degrees) so that it stands in place. Bound per origin (actor_meshes / instance_meshes) on the indoor dungeon screens' % (key, a * PX, b * PX), 'masonry'))
        m = mk('Head_Curve_' + key, L, HEAD_TOP); head(m, 0, L); m.col_fn = head_grime(70 + fr); m.bend_fn = bend; flip_if_mirrored(m, sx, sy)
        out.append((m, [], 'none', 'wall head over SM_Wall_Dungeon_Curve_%s' % key, 'masonry'))
    # rubble at a wall foot: a low dust mound against the wall with fallen stones, nothing over 30 cm (walked through: no collision)
    for vi, (nst, rad) in enumerate(((9, 0.75), (14, 1.05), (6, 0.55))):
        m = Module('SM_Dungeon_Rubble_' + 'ABC'[vi], 2 * rad, 0.35); r = m.rng
        ring = 14; verts = [[0.0, 0.10, 0.10 + 0.05 * vi % 2]]
        for k in range(ring):
            a_ = 2 * math.pi * k / ring; rr = rad * (1.0 + r.normal(0, 0.09))
            verts.append([rr * math.cos(a_), max(-0.02, rr * math.sin(a_) * 0.55 + 0.25), 0.0])
        mid = []
        for k in range(ring):
            a_ = 2 * math.pi * k / ring; rr = rad * 0.5 * (1.0 + r.normal(0, 0.08))
            mid.append([rr * math.cos(a_), max(0.0, rr * math.sin(a_) * 0.5 + 0.2), 0.06 + abs(r.normal(0, 0.012))])
        verts += mid
        faces = [[0, 1 + ring + k, 1 + ring + (k + 1) % ring] for k in range(ring)] + [[1 + ring + k, 1 + k, 1 + (k + 1) % ring, 1 + ring + (k + 1) % ring] for k in range(ring)]
        faces.append([1 + k for k in range(ring)][::-1])
        m.add(verts, faces, SL_MAIN, T_MASON * 0.4, uvoff=r.uniform(0, 1, 2), tag=TAG_STONE)
        for k in range(nst):
            a_ = r.uniform(0, 6.28); rr = rad * r.uniform(0.0, 0.95) ** 0.8
            bx = rr * math.cos(a_); by = max(0.06, rr * math.sin(a_) * 0.55 + 0.25)
            sz = r.uniform(0.09, 0.26) * (1.0 - 0.35 * rr / rad)
            zb = max(0.0, 0.05 * (1 - rr / rad))
            stone(m, [bx - sz * 0.7, by - sz * 0.45, zb], [bx + sz * 0.7, by + sz * 0.45, zb + sz * r.uniform(0.4, 0.7)], 0.02, 0.01,
                  rot=(r.uniform(0, 3.14), r.normal(0, 0.25), r.normal(0, 0.25)))
        base = grime_fn(0.35, 80 + vi, 0.3, 0.1, None, 1.0)
        m.col_fn = (lambda P, tags, base=base: np.concatenate([np.clip(base(P, tags)[:, :1] + 0.35, 0, 1), np.zeros((len(P), 1)), np.zeros((len(P), 1)), np.ones((len(P), 1))], 1))
        m.cls = 'kit_piece'
        out.append((m, [], 'none', 'wall-foot rubble %s for the indoor set: fallen stones on a dust mound, at most 0.3 m high, the wall side at y = 0; visual only, no collision' % 'ABC'[vi], 'masonry'))
    return out


# ------------------------------------------------------------------ plaster variants and ceiling timbers
def shutter_bay(m, a, b, zb, zt):
    """a small shuttered window in a plaster bay: rails, jamb studs and two ledged board leaves, closed"""
    z1, z2 = 1.18, 2.02
    m.beam([a - 0.004, -PT / 2 + 0.004, z1 - 0.10], [b + 0.004, PT / 2 - 0.004, z1], 0.010, 0.003, 3)
    m.beam([a - 0.004, -PT / 2 + 0.004, z2], [b + 0.004, PT / 2 - 0.004, z2 + 0.10], 0.010, 0.003, 3)
    panel(m, a, b, zb, z1 - 0.10); panel(m, a, b, z2 + 0.10, zt)
    wa, wb = a + 0.17, b - 0.17
    if wa - a > 0.05:
        panel(m, a, wa - 0.07, z1, z2); panel(m, wb + 0.07, b, z1, z2)
    m.beam([wa - 0.07, -PT / 2 + 0.006, z1], [wa, PT / 2 - 0.006, z2], 0.008, 0.002, 3)
    m.beam([wb, -PT / 2 + 0.006, z1], [wb + 0.07, PT / 2 - 0.006, z2], 0.008, 0.002, 3)
    mid = (wa + wb) / 2
    for (la, lb) in ((wa + 0.006, mid - 0.004), (mid + 0.004, wb - 0.006)):
        nb = 3; bw = (lb - la) / nb
        for i in range(nb):
            m.beam([la + i * bw + 0.002, -0.018, z1 + 0.006], [la + (i + 1) * bw - 0.002, 0.018, z2 - 0.006], 0.004, 0.0015, 3, hew=0.001)
        for s in (-1, 1):
            for zc in (z1 + 0.16, z2 - 0.16):
                ya, yb = sorted([s * 0.016, s * 0.042])
                m.beam([la + 0.02, ya, zc - 0.035], [lb - 0.02, yb, zc + 0.035], 0.004, 0.001, 2, hew=0.001)
    for s in (-1, 1):       # iron-dark turn latch as a small block across the meeting stiles
        ya, yb = sorted([s * 0.04, s * 0.055])
        m.block([mid - 0.06, ya, (z1 + z2) / 2 - 0.015], [mid + 0.06, yb, (z1 + z2) / 2 + 0.015], SL_SECOND, T_TIMBER, 0.003, 0.0, own_uv=True, tag=TAG_TIMBER)


def plaster_extra(rows):
    out = []
    ucx = lambda L: [([0, -PT / 2 - 0.02, 0], [L, PT / 2 + 0.02, PH])]
    mid = SEG / 2 + POST / 2
    def mk(name):
        return Module('SM_Wall_Plaster_' + name, SEG, PH, rows)
    m = mk('Straight_C'); frame(m, 0, SEG, [(0.0, POST), (mid - POST / 2, POST)])
    m.col_fn = grime_fn(PH, 21, 1.1, 1.1, patch_b([(1.9, 0.5, 0.45, 0), (0.55, 2.35, 0.3, 0)]), 1.25, plaster=True); m.ucx = ucx(SEG)
    out.append((m, ['int_wall_plaster'], 'frames 26-30 (third face)', 'third face of the plain run: damp risen to a metre, a fallen patch at the foot of the right bay and one under the plate, heavier soot', 'plaster'))
    m = mk('Straight_D')
    zb, zt = SILL, PH - PLATE
    m.beam([0, -PT / 2 - 0.012, 0], [SEG, PT / 2 + 0.012, SILL], 0.012, 0.003, 7)
    m.beam([0, -PT / 2 - 0.022, zt], [SEG, PT / 2 + 0.022, PH], 0.014, 0.004, 7)
    for (px, pw) in ((0.0, POST), (mid - POST / 2, POST)):
        m.beam([px, -PT / 2, zb - 0.005], [px + pw, PT / 2, zt + 0.005], 0.012, 0.004, 8)
        for z in (zb + 0.07, zt - 0.07):
            peg(m, px + pw * 0.5, z)
    panel(m, POST, mid - POST / 2, zb, zt)
    shutter_bay(m, mid + POST / 2, SEG, zb, zt)
    m.col_fn = grime_fn(PH, 22, 0.5, 0.8, plaster=True); m.ucx = ucx(SEG)
    out.append((m, ['int_wall_plaster'], 'frames 26-30 (authored: the 1997 walls have no windows)', 'plain run with a small shuttered window in the right bay (0.8 m opening, sill 1.18 m): rails, jamb studs, two ledged board leaves, closed, on both faces', 'plaster'))
    def dark(seed, lo=0.45):
        def g(P, tags):
            n = vnoise(P, seed, 1.3)
            return np.stack([np.clip(lo + 0.25 * n, 0, 1), np.clip(0.5 + 0.3 * vnoise(P, seed + 1, 0.8), 0, 1), np.zeros(len(P)), np.ones(len(P))], -1)
        return g
    for name, sec, note in (('Beam', (0.24, 0.30), 'tie beam'), ('Joist', (0.11, 0.16), 'joist')):
        for v in 'AB':
            m = Module('SM_Ceil_%s_Oak_%s' % (name, v), 5.0, sec[1], rows)
            m.beam([0.0, -sec[0] / 2, -sec[1]], [5.0, sec[0] / 2, 0.0], 0.022 if name == 'Beam' else 0.012, 0.012 if name == 'Beam' else 0.006, 14, hew=0.004 if name == 'Beam' else 0.002)
            m.col_fn = dark(90 + ord(v) + len(name)); m.cls = 'kit_piece'; m.no_clamp = True
            out.append((m, [], 'none: the 1997 picture has no ceiling', 'ceiling %s for the indoor set: hewn oak, %d x %d cm, 5 m long along +X from the pivot, top face on z = 0 (hung under the ceiling plane, scaled along X to the span); dark, sooted, no limewash' % (note, sec[0] * 100, sec[1] * 100), 'timber'))
    return out


def main():
    bpy.ops.wm.read_factory_settings(use_empty=True)
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'; sc.unit_settings.scale_length = 1.0
    rows = K['timber_rows']()
    K['STONE_WIN'].extend(K['stone_windows']())
    mats = {
        'plaster': K['blend_material']('MI_Wall_Plaster', 'PlasterWall', 'PlasterWallBroken', 'B', (0.30, 0.29, 0.20, 1), 0.95),
        'timber': K['timber_material'](),
        'masonry': K['blend_material']('MI_Wall_DungeonMasonry', 'DungeonMasonry', 'DungeonMasonryDamp', 'R', None, 0.0),
    }
    mods = dungeon_extra() + plaster_extra(rows)
    recs = []
    for (m, fams, frames, note, kind) in mods:
        if ONLY and m.name not in ONLY:
            continue
        slots = {'masonry': ['masonry'], 'plaster': ['plaster', 'timber'], 'timber': ['timber']}[kind]
        if kind == 'timber':
            m.FM = [0] * len(m.FM)
        curved = bool(m.bend_R or getattr(m, 'bend_fn', None))
        m.clamp = not curved and not getattr(m, 'no_clamp', False) and 'Rubble' not in m.name
        if curved:
            m.cls = 'kit_piece'
        st = m.build(sc.collection)
        for ob in (m.ob, m.lod1):
            for s in slots:
                ob.data.materials.append(mats[s])
        for o in bpy.context.view_layer.objects:
            o.select_set(False)
        for o in [m.ob, m.lod1] + m.ucx_obs:
            o.hide_render = False; o.select_set(True)
        bpy.context.view_layer.objects.active = m.ob
        fbx = os.path.join(OUT, m.name + '.fbx')
        bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, apply_unit_scale=True, global_scale=1.0, apply_scale_options='FBX_SCALE_ALL',
                                 axis_forward='Y', axis_up='Z', bake_space_transform=False, use_triangles=True, mesh_smooth_type='EDGE',
                                 use_tspace=False, add_leaf_bones=False, bake_anim=False, path_mode='STRIP', object_types={'MESH', 'EMPTY'}, colors_type='LINEAR')
        m.lod1.hide_render = True; m.lod1.hide_viewport = True
        bb = np.array([list(v.co) for v in m.ob.data.vertices])
        plasterish = kind == 'plaster'
        rec = {'name': m.name, 'class': m.cls, 'fbx': os.path.basename(fbx),
               'pivot': 'grid_wall (left end x=0, thickness centred on y=0, floor z=0, runs +X, front faces -Y)' if not curved and kind != 'timber' and 'Rubble' not in m.name else 'see dresses',
               'module_length_m': round(m.length, 3), 'height_m': round(m.height, 3), 'thickness_m': 0.19 if plasterish else (round(float(bb[:, 1].max() - bb[:, 1].min()), 3) if kind == 'timber' else DT),
               'families': fams, 'sprite_family': '31 inside/innwalls/walls/inn-' if plasterish else ('80 inside/stnwalls/stonw-' if kind == 'masonry' else 'none'), 'sprite_frames': frames,
               'dresses': note, 'materials': [mats[s].name for s in slots],
               'uv_channels': {'0': 'as the kit: world-planar tiling per set, timbers and dressed stones mapped inside one board or block', '1': 'UVGrime as the kit'},
               'vertex_colour': 'Grime (linear), as the kit', 'source_blend': 'InteriorDress.blend',
               'bounds_min_m': [round(float(x), 3) for x in bb.min(0)], 'bounds_max_m': [round(float(x), 3) for x in bb.max(0)], **st,
               'status': 'finished', 'known_weaknesses': 'added 23 Dec 2026 for the indoor set; judged in the game at the play camera only'}
        recs.append(rec)
        print('MODULE', m.name, st, rec['bounds_min_m'], rec['bounds_max_m'])
    bpy.ops.wm.save_as_mainfile(filepath=os.path.join(OUT, 'InteriorDress.blend'), compress=True)
    for fn, key in (('modules.json', None), ('manifest.json', 'modules')):
        p = os.path.join(OUT, fn); d = json.load(open(p))
        lst = d if key is None else d[key]
        names = {r['name'] for r in recs}
        lst[:] = [r for r in lst if r['name'] not in names] + recs
        json.dump(d, open(p, 'w'), indent=1)
    print('DRESS DONE', len(recs))


main()
