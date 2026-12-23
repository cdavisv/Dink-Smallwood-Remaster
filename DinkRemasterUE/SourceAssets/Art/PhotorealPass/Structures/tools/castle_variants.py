"""Curtain-wall variants and the joint pier of the castle kit (23 Dec 2026).
blender -b -t 4 --python castle_variants.py        (from Structures/Castle; DINK_PP = the PhotorealPass folder)

Every 8 m of Goodheart and of the Snow Castle was the same SM_Castle_Wall_8m: the same proud blocks and putlog holes in the
same places, with a hard vertical joint between modules. Four additions, built by the functions of castle_build.py and
exported beside its modules without rebuilding them (their FBX files and Castle.blend stay as they are):
  SM_Castle_Wall_Patch, _Buttress, _Arch   overlays that stand on a face of the wall module (a repair of larger blocks and
                        a stepped buttress on the field face, a blind relieving arch on the courtyard face). The wall module
                        itself keeps its name: Scripts/make_player_blockers.py and the walk checks know the wall by it.
  SM_Castle_Wall_Pier   a pilaster strip, 0.95 m wide and 0.22 m proud on both faces from the plinth to the corbel table:
                        Scripts/assemble_structures.py stands one over every joint between two modules of a run
Writes CastleVariants.blend and modules_variants.json; tools/castle_variants_publish.py adds the rows to the manifest."""
import os
_C = os.path.join(os.path.dirname(os.path.abspath(__file__)), 'castle_build.py')
_s = open(_C).read()
__file__ = _C
exec(_s[:_s.rindex('\nmain_castle()')])


def patch(m):
    """a repair let into the foot of the field face: four courses of larger, paler blocks, ragged at both ends"""
    y = WT_C / 2
    for k, (a, b) in enumerate(((-1.9, 1.7), (-1.6, 1.95), (-1.25, 1.3), (-0.7, 0.9))):
        course(m, a, b, -y - 0.04, -y + 0.07, 0.62 + 0.6 * k, 0.62 + 0.6 * (k + 1), 0.75, 1.25, tag=TAG_STONE + 50, bevel=0.03)
    m.ucx = [([-1.95, -y - 0.04, 0.6], [1.95, -y + 0.07, 3.0])]


def buttress(m):
    """stepped buttress on the field face: 1.5 m wide and 0.42 m proud at the foot, two weathered set-offs, dying into the wall below the corbels"""
    y = WT_C / 2
    for (z0, z1, half, out) in ((0.0, 2.3, 0.75, 0.42), (2.3, 4.3, 0.62, 0.3), (4.3, 5.7, 0.5, 0.18)):
        z = z0
        while z < z1 - 1e-6:
            h = min(0.46, z1 - z)
            course(m, -half, half, -y - out, -y + 0.06, z, z + h, 0.45, 0.8, tag=TAG_STONE + 50, bevel=0.028)
            z += h
        ash(m, [-half - 0.03, -y - out - 0.04, z1 - 0.02], [half + 0.03, -y + 0.06, z1 + 0.1], 0.03, tag=TAG_STONE + 50)       # the set-off's weathering stone
        m.streak_src.append((0.0, -y - out, z1, half + 0.1, 0.8))
    m.ucx = [([-0.75, -y - 0.42, 0], [0.75, -y + 0.06, 5.8])]


def arch(m):
    """blind relieving arch on the courtyard face: a ring of voussoirs 4.5 cm proud over a walled-up opening of smaller blocks"""
    y = WT_C / 2; cz, R = 1.2, 1.35
    for k in range(11):
        am = math.pi * (k + 0.5) / 11
        px, pz = R * math.cos(am), cz + R * math.sin(am)
        ash(m, [px - 0.19, y - 0.06, pz - 0.2], [px + 0.19, y + 0.045, pz + 0.2], 0.025, tag=TAG_STONE + 50, rot=(0.0, 0.0, math.pi / 2 - am))
    z = 0.62
    while z < cz + R - 0.3:
        half = R - 0.22 if z < cz else math.sqrt(max(0.05, (R - 0.2) ** 2 - (z + 0.2 - cz) ** 2))
        course(m, -half, half, y - 0.06, y + 0.02, z, z + 0.4, 0.35, 0.6, bevel=0.02)
        z += 0.4
    m.ucx = [([-1.6, y - 0.06, 0.6], [1.6, y + 0.05, 2.8])]


def pier(m):
    y = WT_C / 2; half = 0.475
    for sgn in (-1, 1):
        ya, yb = (-y - 0.22, -y + 0.06) if sgn < 0 else (y - 0.06, y + 0.22)
        # battered foot over the plinth, then quoin-like courses alternately long and short to the corbel table
        course(m, -half - 0.12, half + 0.12, ya - (0.12 if sgn < 0 else 0), yb + (0.12 if sgn > 0 else 0), 0.0, 0.36, 0.5, 0.75, bevel=0.03)
        course(m, -half - 0.06, half + 0.06, ya - (0.06 if sgn < 0 else 0), yb + (0.06 if sgn > 0 else 0), 0.36, 0.64, 0.5, 0.75, bevel=0.03)
        z = 0.64; i = 0; top = WALK - 0.52 if sgn < 0 else WALK - 0.08
        while z < top - 1e-6:
            h = min(float(m.rng.uniform(0.36, 0.5)), top - z)
            if top - (z + h) < 0.2:
                h = top - z
            w = half if i % 2 == 0 else half - 0.11
            if i % 3 == 2:
                course(m, -w, w, ya, yb, z, z + h, 0.4, 0.6, tag=TAG_STONE + 50, bevel=0.026)
            else:
                ash(m, [-w, ya + m.rng.normal(0, 0.006), z + 0.004], [w, yb, z + h - 0.004], 0.028, tag=TAG_STONE + 50)
            z += h; i += 1
        m.streak_src.append((0.0, ya if sgn < 0 else yb, top, half, 0.6))
    m.ucx = [([-half, -y - 0.22, 0], [half, y + 0.22, WALK])]


def variant_modules(rows):
    out = []

    def mk(name, L, H):
        m = Mod2(name, L, H, rows, 'building', 'Structures/Castle'); m.slots = ['ashlar', 'oak']; m.streak_src = []; m.floor0 = True
        m.paint.append(castle_paint(m)); return m

    def rec(m, fams, frames, note, **k):
        used = sorted(set(m.FM)); m.FM = [used.index(i) for i in m.FM]; m.slots = [m.slots[i] for i in used]
        out.append(dict(m=m, families=fams, sprite_family='67 struct/castle/castl-', sprite_frames=frames, supersedes='none (a variant of SM_Castle_Wall_8m)', dresses=note, **k))
    fit = {'pivot': 'ground centre; field face toward -Y', 'frames': 'as SM_Castle_Wall_8m: the assembler draws one of the three walls per module of a run'}
    over = {'pivot': 'ground centre of the wall thickness of the module it dresses; same yaw as that wall, moved along it', 'note': 'overlay: stands on a face of SM_Castle_Wall_8m, which stays under it'}
    m = mk('SM_Castle_Wall_Patch', 4.0, 3.0); patch(m)
    rec(m, ['castle_wall_diag'], 'none (kit piece)', 'repair of larger pale blocks at the foot of the field face, 3.9 m long, four courses', fit=over)
    m = mk('SM_Castle_Wall_Buttress', 1.6, 5.8); buttress(m)
    rec(m, ['castle_wall_diag'], 'none (kit piece)', 'stepped buttress on the field face, 1.5 m wide, 0.42 m proud at the foot, two set-offs, 5.8 m high', fit=over)
    m = mk('SM_Castle_Wall_Arch', 3.2, 2.8); arch(m)
    rec(m, ['castle_wall_diag'], 'none (kit piece)', 'blind relieving arch on the courtyard face, 2.7 m span, walled up', fit=over)
    m = mk('SM_Castle_Wall_Pier', 1.2, 7.0); pier(m)
    rec(m, ['castle_wall_diag'], 'none (kit piece)', 'pilaster strip over a wall joint: 0.95 m wide, 0.22 m proud of both faces, plinth to corbel table on the field face and to the kerb inside', fit={'pivot': 'ground centre of the wall thickness; stands across the joint of two wall modules, same yaw as the wall'})
    return out


def main_variants():
    new_scene()
    rows = board_rows('OakWeathered')
    mats = {'ashlar': wmat('MI_Struct_CastleAshlar', 'CastleAshlar', dirt=(0.30, 0.22, 0.12), pale=(0.60, 0.60, 0.52), pale_amt=0.5, dirt_amt=0.92, moss=(0.04, 0.055, 0.02)),
            'oak': wmat('MI_Struct_OakWeathered', 'OakWeathered', dirt=(0.22, 0.16, 0.11), pale=(0.46, 0.45, 0.42), pale_amt=0.55, special=True, tint=(0.80, 0.62, 0.47, 1))}
    keep = open(os.path.join(OUT, 'materials.json')).read()
    recs = export_modules(variant_modules(rows), mats, OUT, 'CastleVariants.blend')
    open(os.path.join(OUT, 'materials.json'), 'w').write(keep)          # export_modules rewrites it from the preview registry: the kit's file stays
    json.dump(recs, open(os.path.join(OUT, 'modules_variants.json'), 'w'), indent=1)
    print('CASTLE VARIANTS DONE', len(recs))


main_variants()
