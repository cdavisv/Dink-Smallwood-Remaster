"""Strands on the merchant's fur mantle: short cards of the hair atlas over the painted pelt (after townsfolk_fit.py).

    blender -b -t 4 <Characters>/NPC/Merchant/SK_Merchant_Photoreal.blend --python townsfolk_fur.py -- Merchant

The mantle was a folded shell with fur painted on it: a hard, jagged paper edge over the coat and a rubber roll at the neck.
Cards of the figure's own hair atlas now grow out of it, down the slope of the shoulders, and hang past its hem. They use
slices of the WIDE tiles (hairlib.py tile_rect 32-35), which the hair's secondary motion never moves, so the pelt stays on
the cloth when the head turns. Every card carries the weights of the cloth under its root, whole, so it cannot come off it.
LOD0-2 get cards, fewer and larger ones further away; LOD3 keeps the paint.
Under the cards lies an undercoat: the pelt's own faces once more, 1.5 mm out, in the hair material. The paint is a third darker than
the strands and lit another way, so every gap between the cards was a dark hole and the mantle read as a heap of flakes. For the same
reason the cards carry the normals of the pelt under them, not their own: the mantle is shaded as one soft body (28 Dec 2026)."""
import bpy, sys, os, math
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from townsfolk_fit import sections

NAME = sys.argv[sys.argv.index('--') + 1]
arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
if arm.get('fur'): raise SystemExit('townsfolk_fur: this file already has its fur; assemble again first')
lods = sorted((o for o in bpy.data.objects if o.type == 'MESH' and '_LOD' in o.name), key=lambda o: o.name)
# cards on the pelt, on the roll, every how many metres along the hem, size factor, segments
PLAN = [(3300, 760, .0042, 1.0, 2), (1300, 330, .0085, 1.3, 1), (600, 160, .015, 1.8, 1)]


def cards(o, plan, rng):
    n_pelt, n_roll, step, k, seg = plan; me = o.data; sec = sections(o, NAME); V = []; F = []; UV = []; W = []; NO = []
    co = np.empty(len(me.vertices) * 3); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3); me.calc_loop_triangles()
    tris = np.array([t.vertices[:] for t in me.loop_triangles])
    vn = np.empty(len(co) * 3); me.vertices.foreach_get('normal', vn); vn = vn.reshape(-1, 3)
    weights = lambda i: [(g.group, g.weight) for g in me.vertices[i].groups if g.weight > 1e-4]

    def card(p, n, d, length, width, w, lift):
        """a strip from p along d (tangent), its tip lifted off the cloth and drooping"""
        d = d - n * (d @ n); d /= np.linalg.norm(d) + 1e-9; s = np.cross(n, d); b = len(V); t0 = int(rng.integers(0, 4)) * .125; sl = .022 + .012 * rng.random(); u0 = t0 + .006 + rng.random() * (.113 - sl); v0 = .25 + .14 * (.75 + .5 * rng.random()); v1 = .252
        if rng.random() < .5: u0, sl = u0 + sl, -sl
        for q in range(seg + 1):
            t = q / seg; c = p - n * .0035 + d * length * t + n * (lift * math.sin(t * math.pi * .62) + .0035 * min(1, t * 3)) + np.array([0, 0, -1.0]) * length * .10 * t * t
            h = width * (.44 - .39 * t ** 1.7) * (.42 if q == 0 and seg > 1 else 1)      # a pointed tuft: the wide tiles are dense to their end, and in the small mips a straight card was a square flake (28 Dec 2026)
            for sgn in (-1, 1): V.append(c + s * h * sgn); UV.append((u0 + sl * (.5 + .5 * sgn), v0 + (v1 - v0) * t)); W.append(w); m_ = n + .35 * d * t + .22 * s * sgn; NO.append(m_ / np.linalg.norm(m_))
        for q in range(seg): F.append((b + 2 * q, b + 2 * q + 1, b + 2 * q + 3, b + 2 * q + 2))

    for key, count in (('outer', n_pelt), ('collar', n_roll)):
        ids = np.zeros(len(co), bool); ids[[v.index for v in sec[key]]] = True; T = tris[ids[tris].all(1)]; P = co[T]; cr = np.cross(P[:, 1] - P[:, 0], P[:, 2] - P[:, 0]); area = np.linalg.norm(cr, axis=1); nrm = cr / (area[:, None] + 1e-12); cen = P.mean(1)
        axis = np.array([0.0, .012, 0.0]); out = cen - axis
        if key == 'outer': keep = (nrm @ np.array([0, 0, 1.0]) * .6 + (nrm[:, :2] * out[:, :2]).sum(1) / (np.linalg.norm(out[:, :2], axis=1) + 1e-9)) > .15          # the shell's inner side gets none
        else:
            r = np.hypot(out[:, 0], out[:, 1]); mid = np.median(r); keep = (nrm[:, :2] * out[:, :2]).sum(1) / (r + 1e-9) + nrm[:, 2] * .7 > .42                              # the roll: outside and top, not against the throat
        # the undercoat also covers the hollows of the folds, which get no tufts: their paint showed as dark nicks
        coat = keep | ((nrm[:, :2] * out[:, :2]).sum(1) / (np.linalg.norm(out[:, :2], axis=1) + 1e-9) + np.maximum(nrm[:, 2], 0) > -.35)
        # the undercoat: every face of the pelt that shows, with its own small patch of a wide tile, strands running down the slope
        for t in np.nonzero(coat)[0]:
            n = nrm[t]; dn = np.array([0, 0, -1.0]) + .55 * out[t] * (1, 1, 0) / (np.hypot(*out[t][:2]) + 1e-9); dn -= n * (dn @ n); dn /= np.linalg.norm(dn) + 1e-9; sd = np.cross(n, dn); q = P[t] - cen[t]
            a_ = q @ sd * 2.0; b_ = q @ dn * 3.2; fit = min(1, .052 / (np.abs(a_).max() + 1e-9), .045 / (np.abs(b_).max() + 1e-9)); u = int(rng.integers(0, 4)) * .125 + .0625 + (rng.random() - .5) * 2 * max(0, .054 - np.abs(a_ * fit).max()); b = len(V)
            for i in range(3): V.append(P[t][i] + vn[T[t][i]] * .0015); UV.append((u + a_[i] * fit, .375 - b_[i] * fit)); W.append(weights(int(T[t][i]))); NO.append(vn[T[t][i]])
            F.append((b, b + 1, b + 2))
        pr = area * keep; pr /= pr.sum(); pick = rng.choice(len(T), count, p=pr)
        for t in pick:
            a, b_ = rng.random(2); a, b_ = (1 - a, 1 - b_) if a + b_ > 1 else (a, b_); bc = np.array([1 - a - b_, a, b_]); p = bc @ P[t]; n = bc @ vn[T[t]]; n /= np.linalg.norm(n) + 1e-9
            down = np.array([0, 0, -1.0]) + .55 * np.array([p[0], p[1] - .012, 0]) / (np.hypot(p[0], p[1] - .012) + 1e-9); d = down + rng.normal(0, .28, 3)
            card(p, n, d, k * (.026 + .016 * rng.random()) * (1 if key == 'outer' else .62 - .3 * max(0, n[2])), k * (.0085 + .005 * rng.random()), weights(int(T[t][bc.argmax()])), (.005 + .006 * rng.random()) * k ** .5)
        if key != 'outer': continue
        # the hem: the lowest edge of the pelt all round, whatever the shell's own outline does there
        ang = np.arctan2(cen[:, 1] - .012, cen[:, 0]); low = {}
        for i in np.nonzero(keep)[0]:
            c = int((ang[i] + math.pi) / (2 * math.pi) * 180) % 180; e = P[i][P[i][:, 2].argmin()]
            if c not in low or e[2] < low[c][0][2]: low[c] = (e, nrm[i], int(T[i][P[i][:, 2].argmin()]))
        ks = sorted(low)
        for a_, b_ in zip(ks, ks[1:] + ks[:1]):
            pa, na, ia = low[a_]; pb, nb, ib = low[b_]; ln = np.linalg.norm(pb - pa)
            if ln > .08: continue
            for q in range(max(1, int(ln / step + rng.random()))):
                f = rng.random(); p = pa * (1 - f) + pb * f; n = na * (1 - f) + nb * f; n /= np.linalg.norm(n) + 1e-9; p = p + np.array([0, 0, .012 + .008 * rng.random()])
                card(p, n, np.array([0, 0, -1.0]) + rng.normal(0, .2, 3), k * (.030 + .016 * rng.random()), k * (.009 + .005 * rng.random()), weights(ia if f < .5 else ib), .004)
    return np.array(V), F, UV, W, NO


for o, plan in zip(lods, PLAN):
    V, F, UV, W, NO = cards(o, plan, np.random.default_rng(377)); m = bpy.data.meshes.new('Fur'); m.from_pydata([tuple(v) for v in V], [], F); m.update()
    uvl = m.uv_layers.new(name=o.data.uv_layers.active.name)
    for l in m.loops: uvl.data[l.index].uv = UV[l.vertex_index]
    for p in m.polygons: p.use_smooth = True
    m.normals_split_custom_set_from_vertices([tuple(x) for x in NO])
    if not o.data.has_custom_normals: o.data.normals_split_custom_set_from_vertices([v.normal[:] for v in o.data.vertices])      # a join keeps them only when both have them
    m.materials.append(next(s.material for s in o.material_slots if s.material and '_Hair' in s.material.name)); c = bpy.data.objects.new('Fur', m); bpy.context.scene.collection.objects.link(c)
    names = [g.name for g in o.vertex_groups]; groups = {}
    for i, w in enumerate(W):
        s = sum(x for _, x in w)
        for g, x in w: groups.setdefault(names[g], []).append((i, x / s))
    for g, items in groups.items():
        vg = c.vertex_groups.new(name=g)
        for i, x in items: vg.add([i], x, 'REPLACE')
    bpy.ops.object.select_all(action='DESELECT'); hidden = o.hide_get(); o.hide_set(False); c.select_set(True); o.select_set(True); bpy.context.view_layer.objects.active = o; bpy.ops.object.join(); o.hide_set(hidden)
    print('[PR] townsfolk_fur', o.name, 'faces', len(F), 'LOD triangles', sum(len(p.vertices) - 2 for p in o.data.polygons))
arm['fur'] = 1; bpy.ops.file.make_paths_relative(); bpy.ops.wm.save_mainfile(compress=True, relative_remap=True); print('[PR] townsfolk_fur saved', NAME)
