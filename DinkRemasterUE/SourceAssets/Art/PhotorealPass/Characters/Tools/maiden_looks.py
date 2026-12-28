"""The maidens' own faces and fringes (23 Dec 2026): one stage after maiden_fit.py, on the assembled four-level file.

    blender -b -t 4 <Characters>/NPC/Maiden/SK_Maiden_Photoreal.blend --python-exit-code 1 --python maiden_looks.py -- Maiden
        the base: lays the fringe on the brow (see fringe()), saves the file in place. Repeatable: the first run keeps
        every vertex's place in the attribute `dink_rest`, later runs start from it.
    blender -b -t 4 <Characters>/NPC/Maiden/SK_Maiden_Photoreal.blend --python-exit-code 1 --python maiden_looks.py -- MaidenBlue
        a twin (MaidenBlue / MaidenBrown / MaidenRed): the base with a face and a fringe of her own, saved as
        NPC/<Twin>/SK_<Twin>_Photoreal.blend (objects SK_<Twin>_Photoreal_LOD0-3; the material slots keep the base's
        names, the twin's instances hang on them). export_char.py then writes NPC/<Twin>/Export, and the row
        `geometry` of NPC/variants.json (npc_variants.py) tells the importer to give the twin that mesh.

Until this stage the three women and the girl shared one face, and their fringe was a row of parallel strips that
stood off the forehead and ended in square tips (cast audit of 23 Dec 2026, #3). Here
  * a fringe card is laid on the skin from its root down, narrowed to a point, turned by the look's sweep and cut to
    the look's length, each lock a little different;
  * a face is the base's moved by smooth fields that are functions of the place only (jaw, chin, cheeks, nose, eyes,
    brows, lips), applied alike to skin, eyes, teeth, brows, lashes and hair, so nothing parts. No vertex is added or
    removed: UVs, weights, the 89 bones and the triangle counts are the base's."""
import bpy, sys, math, hashlib
import numpy as np
from pathlib import Path
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from garment_fit import pieces

CHARS = Path(__file__).resolve().parent.parent
argv = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else []
LOOK = argv[0] if argv else 'Maiden'

# sweep: degrees a lock turns towards +x (her left) as (constant, per metre of x, random); length: share of the grown
# length (mean, random); tip_z: no lock ends below this height (the brows lie at 1.682-1.711); part: (half width, rise)
# of a parting in the middle of the forehead where the locks stay short; width: gain on the card width
FRINGE = {
    'Maiden': dict(sweep=(0, 300, 9), length=(.92, .16), tip_z=1.692, part=(0, 0), width=.95),
    'MaidenBlue': dict(sweep=(0, 340, 8), length=(.95, .14), tip_z=1.689, part=(0, 0), width=.9),          # a full straight fringe to the brows
    'MaidenBrown': dict(sweep=(0, 900, 10), length=(.9, .2), tip_z=1.694, part=(.026, .040), width=1.0),    # parted in the middle, combed to both sides
    'MaidenRed': dict(sweep=(34, 80, 9), length=(1.05, .18), tip_z=1.690, part=(0, 0), width=.95),         # swept to her left
}
# the fields, millimetres and shares (see face()); the base keeps the sculpted head of cfg/head.json
FACE = {
    'Maiden': {},
    # slim and calm: narrower jaw and nose, a longer chin, smaller eyes, the inner brows down
    'MaidenBlue': dict(jaw=-.085, chin=2.4, nose_w=-.11, eye=-.08, brow_in=-1.8, brow_out=.6, corner=.9, cheek=-1.2, face_w=-.035),
    # round and sturdy: wide jaw and cheeks, short chin, broad upturned nose, small eyes set wider, full lips
    'MaidenBrown': dict(jaw=.08, chin=-2.8, cheek=2.8, nose_w=.15, nose_up=1.8, eye=-.12, eye_dx=1.0, lips=1.3, brow_in=-2.8, brow_out=-.8, face_w=.02),
    # long and sharp: a long pointed chin, hollow cheeks, a longer nose, arched brows, a thin mouth
    'MaidenRed': dict(jaw=-.06, chin=4.6, chin_w=-.12, cheek=-2.0, nose_len=2.4, nose_w=-.05, eye=-.04, eye_dx=-.7, brow_in=-1.0, brow_out=2.0, lips=-.6, face_w=-.05),
}


def smooth(lo, hi, v):
    t = np.clip((v - lo) / (hi - lo), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def rnd(key, n=1):
    """n numbers in 0..1 that depend on the text only (the same lock gets the same numbers on every run)"""
    h = hashlib.sha256(key.encode()).digest()
    return [int.from_bytes(h[4 * i:4 * i + 4], 'little') / 2 ** 32 for i in range(n)]


def rest(mesh):
    """the places of the fitted base; kept on the first run"""
    n = len(mesh.vertices)
    att = mesh.attributes.get('dink_rest')
    co = np.empty(n * 3, np.float32)
    if att is None:
        mesh.vertices.foreach_get('co', co)
        att = mesh.attributes.new('dink_rest', 'FLOAT_VECTOR', 'POINT')
        att.data.foreach_set('vector', co)
    else:
        att.data.foreach_get('vector', co)
    return co.reshape(-1, 3).astype(np.float64)


def landmarks(mesh, co, slots):
    eyes = np.zeros(len(co), bool)
    for p in mesh.polygons:
        if slots[p.material_index] == 'Eyes':
            eyes[list(p.vertices)] = True
    e = co[eyes & (co[:, 2] > 1.64) & (co[:, 2] < 1.70)]      # the eyeballs (the teeth share the slot or not: they are lower)
    left, right = e[e[:, 0] > 0], e[e[:, 0] < 0]
    return dict(eye_l=left.mean(0), eye_r=right.mean(0), eye_r_m=float(np.percentile(np.linalg.norm(left - left.mean(0), axis=1), 90)))


def face(co, lm, f):
    """the look's face: co (n, 3) of the head's skin, eyes and hair -> moved copy"""
    if not f:
        return co
    out = co.copy(); x, y, z = co[:, 0], co[:, 1], co[:, 2]
    front = smooth(.035, -.03, y)                     # 1 on the face, 0 behind the ears: the hair on the back stays
    mm = .001
    g = lambda c, s: np.exp(-(((co - np.array(c)) / np.array(s)) ** 2).sum(1) / 2)
    side = np.sign(x)
    # the whole face narrower or wider between brow and jaw (the skull above and the neck below keep their width)
    out[:, 0] += x * f.get('face_w', 0) * smooth(1.715, 1.685, z) * smooth(1.545, 1.575, z) * front
    # jaw and chin
    out[:, 0] += x * f.get('jaw', 0) * np.exp(-((z - 1.598) / .030) ** 2 / 2) * front
    out[:, 0] += x * f.get('chin_w', 0) * np.exp(-((z - 1.572) / .016) ** 2 / 2) * smooth(-.04, -.09, y)
    drop = smooth(1.628, 1.570, z) * smooth(1.500, 1.558, z)      # below the mouth, running out down the neck
    out[:, 2] -= f.get('chin', 0) * mm * drop * smooth(.02, -.05, y)
    # cheeks: out along the face's own slope
    c = g((0, -.094, 1.622), (1, .028, .024)) * np.exp(-((np.abs(x) - .050) / .020) ** 2 / 2)
    out[:, 0] += side * f.get('cheek', 0) * mm * c * .8; out[:, 1] -= f.get('cheek', 0) * mm * c * .6
    # nose
    n = g((0, -.128, 1.634), (.017, .020, .017))
    out[:, 0] += x * f.get('nose_w', 0) * n
    tip = g((0, -.138, 1.630), (.013, .013, .012))
    out[:, 1] -= f.get('nose_len', 0) * mm * tip; out[:, 2] += f.get('nose_up', 0) * mm * tip
    # eyes: the ball, the lids and the lashes grow or shrink together about the ball's centre, then move apart
    for key, s in (('eye_l', 1), ('eye_r', -1)):
        c = lm[key]; d = co - c; r = np.linalg.norm(d, axis=1)
        w = smooth(.036, .019, r)
        out += d * (f.get('eye', 0) * w)[:, None]
        out[:, 0] += s * f.get('eye_dx', 0) * mm * w
    # brows (skin and brow cards alike): inner and outer ends up or down
    ez = float(lm['eye_l'][2])
    out[:, 2] += f.get('brow_in', 0) * mm * g((0, -.118, ez + .026), (1, .03, .011)) * np.exp(-((np.abs(x) - .019) / .012) ** 2 / 2)
    out[:, 2] += f.get('brow_out', 0) * mm * g((0, -.100, ez + .028), (1, .03, .011)) * np.exp(-((np.abs(x) - .050) / .013) ** 2 / 2)
    # mouth
    out[:, 1] -= f.get('lips', 0) * mm * g((0, -.126, 1.598), (.020, .012, .009))
    out[:, 2] += f.get('corner', 0) * mm * g((0, -.112, 1.598), (1, .02, .008)) * np.exp(-((np.abs(x) - .024) / .008) ** 2 / 2)
    return out


def fringe(obj, co, slots, style):
    """Lay the fringe cards of one level on the forehead. co: (n, 3) after the face field, changed in place."""
    mesh = obj.data
    uv = np.zeros((len(mesh.vertices), 2))
    data = mesh.uv_layers.active.data
    for loop in mesh.loops:
        uv[loop.vertex_index] = data[loop.index].uv
    layer = np.zeros(len(mesh.vertices), np.float32)
    mesh.attributes['hl'].data.foreach_get('value', layer)
    skin = [p.vertices[:] for p in mesh.polygons if slots[p.material_index] == 'Skin' and all(co[v][2] > 1.60 for v in p.vertices)]
    tree = BVHTree.FromPolygons([Vector(c) for c in co], skin)
    cs, kx, jit = style['sweep']; lmean, lvar = style['length']; pw, ph = style['part']
    done = 0; miss = []; grow = []
    for tag, vs in pieces(mesh):
        ids = [v.index for v in vs]
        if tag != 'Hair' or len(ids) > 14 or len(ids) < 4 or abs(float(layer[ids].mean()) - 3) > .4:
            continue
        p = co[ids]; c = p.mean(0)
        if c[1] > -.066 or c[2] < 1.690 or abs(c[0]) > .074 or uv[ids][:, 1].min() < .249 or np.ptp(p[:, 2]) < .012:
            continue
        v0 = .25 if uv[ids][:, 1].mean() < .625 else .625
        t = np.clip((uv[ids][:, 1] - v0) / .375, 0, 1)
        if p[t > .5][:, 2].mean() > p[t <= .5][:, 2].mean():
            t = 1 - t                                  # the root is the higher end
        rows = sorted(set(np.round(t, 2)))
        if len(rows) < 3:
            continue
        cen = np.array([p[np.round(t, 2) == r].mean(0) for r in rows])
        seg = np.linalg.norm(np.diff(cen, axis=0), axis=1); total = float(seg.sum())
        half = [p[np.round(t, 2) == r] - cen[i] for i, r in enumerate(rows)]
        w0 = max(float(np.linalg.norm(h, axis=1).max()) for h in half)
        axis = max(half[0], key=lambda h: float(h @ h)); axis = axis / max(float(np.linalg.norm(axis)), 1e-9)
        key = '%s %.3f %.3f %.3f' % (LOOK, cen[0][0], cen[0][1], cen[0][2])
        r1, r2, r3, r4 = rnd(key, 4)
        x0 = float(cen[0][0])
        ang = math.radians(cs + kx * x0 + jit * (2 * r1 - 1))
        ang = max(-1.1, min(1.1, ang))
        # where this lock ends: most reach the look's line just above the brows, a few stop short of it. The grown
        # cards were rooted far back on the crown and used their length up before the hairline, so the length is
        # solved for the end, not kept.
        ztip = style['tip_z'] + (ph * math.exp(-(x0 / pw) ** 2) if pw else 0.0) + .004 * r4 + lvar * .09 * r2 ** 2
        length = total * lmean
        loc, nrm, _, _ = tree.find_nearest(Vector(cen[0]))
        lift0 = max(.0006, float((Vector(cen[0]) - loc).dot(nrm)))
        lift1 = .0007 + .0016 * r3
        for attempt in range(9):
            path = [cen[0]]; sides = [None]
            for i in range(1, len(rows)):
                q = Vector(path[-1]); loc, nrm, _, _ = tree.find_nearest(q)
                down = Vector((0, 0, -1)); down = (down - nrm * down.dot(nrm)).normalized()
                d = down * math.cos(ang) + nrm.cross(down) * math.sin(ang)
                q = q + d * (seg[i - 1] / total * length)
                loc, nrm, _, _ = tree.find_nearest(q)
                k = i / (len(rows) - 1)
                path.append(np.array(loc + nrm * (lift0 + (lift1 - lift0) * min(1.0, k * 1.6))))
                sides.append(np.array(nrm.cross(d).normalized()))
            sides[0] = sides[1]
            low = path[-1][2]
            if abs(low - ztip) < .0012:
                break
            length *= min(2.2, max(.3, (path[0][2] - ztip) / max(path[0][2] - low, 1e-4)))
            if length > total * 6:
                length = total * 6
        for i, r in enumerate(rows):
            k = i / (len(rows) - 1)
            w = w0 * style['width'] * (1 - .25 * k) * (1 - smooth(.45, 1.0, k) * .93)      # a lock: a little narrower down its length, a point at the end
            sel = [j for j in range(len(ids)) if round(float(t[j]), 2) == r]
            for n_, j in enumerate(sel):
                sign = 0.0 if len(sel) == 1 else (1.0 if half[i][n_] @ axis >= 0 else -1.0)
                co[ids[j]] = path[i] + sides[i] * sign * w
        done += 1; miss.append(path[-1][2] - ztip); grow.append(length / total)
    print('[PR] fringe ends above their mark mm', np.round(np.percentile(np.array(miss) * 1000, [0, 50, 90, 100]), 1).tolist(), 'length gain', np.round(np.percentile(grow, [0, 50, 100]), 2).tolist())
    return done


def build():
    lods = [bpy.data.objects['SK_Maiden_Photoreal_LOD%d' % i] for i in range(4)]
    for obj in lods:
        mesh = obj.data
        assert mesh.get('dink_maiden_fitted'), 'run maiden_fit.py first'
        slots = [m.name.split('_PR_')[-1].split('.')[0] for m in mesh.materials]
        co = rest(mesh)
        head = np.zeros(len(co), bool)
        for p in mesh.polygons:
            if slots[p.material_index] in ('Skin', 'Eyes', 'Hair'):
                head[list(p.vertices)] = True
        lm = landmarks(mesh, co, slots)
        moved = face(co, lm, FACE[LOOK])
        co = np.where(head[:, None], moved, co)
        delta = float(np.abs(co - rest(mesh)).max())
        n = fringe(obj, co, slots, FRINGE[LOOK])
        assert n > (20 if obj.name.endswith('LOD0') else 4), (obj.name, n)
        mesh.vertices.foreach_set('co', co.reshape(-1).astype(np.float32)); mesh.update()
        mesh['dink_maiden_look'] = LOOK
        print('[PR] look', LOOK, obj.name, 'fringe locks', n, 'largest face move mm', round(delta * 1000, 2),
              'eyes', np.round(lm['eye_l'], 3).tolist(), np.round(lm['eye_r'], 3).tolist())
    bpy.context.preferences.filepaths.save_version = 0
    if LOOK == 'Maiden':
        bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath, compress=True)
        return
    for obj in lods:
        obj.name = obj.name.replace('SK_Maiden_', 'SK_%s_' % LOOK); obj.data.name = obj.name
        obj.data.attributes.remove(obj.data.attributes['dink_rest'])
    for c in bpy.data.collections:
        c.name = c.name.replace('SK_Maiden_', 'SK_%s_' % LOOK)
    out = CHARS / 'NPC' / LOOK / ('SK_%s_Photoreal.blend' % LOOK)
    bpy.ops.wm.save_as_mainfile(filepath=str(out), compress=True, relative_remap=True)
    print('[PR] look saved', out)


build()
