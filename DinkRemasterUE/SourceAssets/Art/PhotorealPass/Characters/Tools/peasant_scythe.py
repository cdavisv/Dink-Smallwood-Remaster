"""The countryman's scythe (28 Dec 2026). In the pictures 411-419 a long curved blade stands on his pole, sweeping back behind him and
curling up; the photoreal figure carried the bare pole.

    python3 -I peasant_scythe.py maps                                                        steel into a free field of his gear maps
    blender -b -t 4 NPC/Peasant/SK_Peasant_Photoreal.blend --python peasant_scythe.py        blade, tang and two rings on all four LODs

The pole is brought down to the height of the hat brim as drawn. The blade takes the pole's weights. A second run replaces it."""
import sys, os
from pathlib import Path
import numpy as np
RECT = (478, 792, 790, 1072); SIZE = 2048; CH = Path(os.path.abspath(__file__)).parent.parent      # texels: x0, y0, x1, y1


def paint():
    from PIL import Image
    pad = 8; x0, y0, x1, y1 = RECT[0] - pad, RECT[1] - pad, RECT[2] + pad, RECT[3] + pad; h, w = y1 - y0, x1 - x0; rng = np.random.default_rng(41); fy, fx = np.fft.fftfreq(h)[:, None], np.fft.rfftfreq(w)[None]
    def noise(rx, ry):
        a = np.fft.irfft2(np.fft.rfft2(rng.normal(size=(h, w))) * np.exp(-2 * np.pi ** 2 * (fx * fx * rx * rx + fy * fy * ry * ry)), (h, w)); return a / a.std()
    v = np.clip((np.arange(h) - pad) / (h - 2 * pad), 0, 1)[:, None]; e = 1 - np.abs(2 * v - 1)      # one face above the other, their honed edges meet in the middle: e = 0 at the back rib, 1 at the edge
    hone = np.clip((e - .80 + .02 * noise(14, 3)) / .08, 0, 1); rust = np.clip(.55 * noise(13, 9) + .5 * noise(4, 4) - .55 + .9 * (1 - e) ** 2, 0, 1) * (1 - hone); brush = noise(22, .8)
    steel = np.array([.400, .410, .425])[None, None] * (1 + .055 * brush + .05 * noise(30, 20))[..., None]; col = steel * (1 - hone[..., None]) + np.array([.70, .71, .72]) * (1 + .03 * brush[..., None]) * hone[..., None]
    col = col * (1 - .8 * rust[..., None]) + np.array([.235, .125, .070]) * (1 + .15 * noise(3, 3)[..., None]) * .8 * rust[..., None]
    H = .35 * brush * (1 - rust) + .8 * rust * noise(2, 2); gx, gy = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) * .06, (np.roll(H, -1, 0) - np.roll(H, 1, 0)) * .06; n = np.dstack([-gx, gy, np.ones_like(H)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
    orm = np.dstack([1 - .15 * rust, .44 - .16 * hone + .40 * rust + .03 * brush, .85 * (1 - .9 * rust)])
    for f, a in (('BC', col), ('N', n * .5 + .5), ('ORM', orm)):
        q = CH / 'NPC/Peasant/Textures' / ('T_Peasant_PR_Gear_%s.png' % f); im = Image.open(q).convert('RGB'); assert im.size == (SIZE, SIZE); im.paste(Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)), (x0, y0)); im.save(q, optimize=True); print('painted', q.name)


if __name__ == '__main__' and 'maps' in sys.argv: paint(); sys.exit(0)
import bpy, bmesh
sys.path.insert(0, str(Path(__file__).resolve().parent))
from prlib import log, save_blend
TOP, FIX = 1.86, 1.15      # the pole ends here; below FIX (the hands) it does not move
UV = lambda u, v: ((RECT[0] + (RECT[2] - RECT[0]) * u) / SIZE, 1 - (RECT[1] + (RECT[3] - RECT[1]) * v) / SIZE)
fold = lambda s: abs((s / .33 + 1) % 2 - 1)      # 33 cm of steel, there and back: no seam along the blade


def build(n, nw, axis):
    P, F, T = [], [], []
    def tube(G, uv):
        n0, n1 = G.shape[:2]; b = len(P); P.extend(G.reshape(-1, 3))
        for i in range(n0 - 1):
            for j in range(n1): j1 = (j + 1) % n1; F.append([b + i * n1 + j, b + i * n1 + j1, b + (i + 1) * n1 + j1, b + (i + 1) * n1 + j]); T.append([uv(i, j), uv(i, j + 1), uv(i + 1, j + 1), uv(i + 1, j)])
        for k in (0, n0 - 1): F.append([b + k * n1 + j for j in range(n1)]); T.append([uv(k, j) for j in range(n1)])
    # the blade in the upright plane behind him: from the pole's end back, up, and forward again to the point
    t = np.linspace(0, 1, n); th = np.radians(-104 + 184 * t ** .95); C = np.stack([np.full(n, axis[0]) + .012 * np.sin(np.pi * t), axis[1] + .075 + .43 * np.cos(th), TOP - .035 + .325 + .325 * np.sin(th)], 1)
    d = np.gradient(C, axis=0); s = np.r_[0, np.cumsum(np.linalg.norm(np.diff(C, axis=0), axis=1))]; d /= np.linalg.norm(d, axis=1, keepdims=True); side = np.array([1.0, 0, 0]); inn = np.cross(side, d); mid = np.array([axis[0], axis[1] + .075, TOP + .29])
    inn *= np.sign(np.sum((mid - C) * inn, 1))[:, None]; width = np.where(t < .12, .030 + .030 * t / .12, .060 * np.clip((1 - t) / .88, 0, 1) ** .55); width[-1] = .0008; rings = []
    x = np.linspace(0, 1, nw); th_ = np.where(x < .16, .0034, .0016 * (1 - x) + .0002)      # a raised back rib, then thin to the edge
    for i in range(n): f = min(1.0, width[i] / .02); c = C[i] + np.outer(x * width[i], inn[i]); o = np.outer(th_ * f, side); b = np.outer(.0030 * np.sin(np.pi * x) * f, side); rings.append(np.concatenate([c + o + b, (c - o + b)[::-1]]))
    tube(np.array(rings), lambda i, j: UV(fold(s[i]), .5 * (x[j % (2 * nw)] if j % (2 * nw) < nw else 2 - x[2 * nw - 1 - j % (2 * nw)])))
    # tang down the pole and two rings that hold it
    m = max(6, nw * 2); a = np.arange(m) / m * 2 * np.pi; r0 = .0185
    for z, hh in ((TOP - .030, .011), (TOP - .115, .011)):
        prof = [(r0 - .003, -hh), (r0 + .0045, -hh), (r0 + .006, 0), (r0 + .0045, hh), (r0 - .003, hh)]
        tube(np.array([[[axis[0] + r * np.cos(q), axis[1] + r * np.sin(q), z + k] for q in a] for r, k in prof]), lambda i, j: UV(.1 + .5 * j / m, .16 + .03 * i))
    b = [(-.007, .0135), (.007, .0135), (.007, .0205), (-.007, .0205)]; tube(np.array([[[axis[0] + p, axis[1] + q, z] for p, q in b] for z in (TOP - .150, TOP - .010)]), lambda i, j: UV(.1 + .4 * i, .10 + .02 * j))
    return np.array(P), F, T


lods = sorted((o for o in bpy.data.objects if o.type == 'MESH' and '_LOD' in o.name), key=lambda o: o.name); assert len(lods) == 4
for o, res in zip(lods, ((34, 5), (22, 4), (14, 3), (9, 3))):
    me = o.data; gear = next(i for i, m in enumerate(me.materials) if m.name.endswith('_Gear')); bm = bmesh.new(); bm.from_mesh(me); uvl = bm.loops.layers.uv.active; dl = bm.verts.layers.deform.verify(); lo, hi = UV(-.01, 1.01), UV(1.01, -.01)
    old = [f for f in bm.faces if f.material_index == gear and all(lo[0] < l[uvl].uv.x < hi[0] and lo[1] < l[uvl].uv.y < hi[1] for l in f.loops)]
    if old: bmesh.ops.delete(bm, geom=old, context='FACES'); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    pole = [v for v in bm.verts if abs(v.co.x + .297) < .034 and abs(v.co.y + .102) < .034 and any(f.material_index == gear for f in v.link_faces)]; top = max(v.co.z for v in pole); assert top > 1.8, top
    for v in pole:
        if v.co.z > FIX: v.co.z = FIX + (v.co.z - FIX) * (TOP - FIX) / (top - FIX)
    end = [v for v in pole if v.co.z > TOP - .16]; axis = np.mean([v.co[:2] for v in end], axis=0); w = dict(max(pole, key=lambda v: v.co.z)[dl].items()); P, F, T = build(*res, axis); vs = []
    for p in P:
        v = bm.verts.new(p); vs.append(v)
        for g, x in w.items(): v[dl][g] = x
    new = []
    for f, t in zip(F, T):
        q = bm.faces.new([vs[i] for i in f]); q.material_index = gear; q.smooth = True; new.append(q)
        for lp, c in zip(q.loops, t): lp[uvl].uv = c
    bmesh.ops.recalc_face_normals(bm, faces=new); bm.to_mesh(me); bm.free(); me.update(); log('scythe', o.name, 'pole from', round(top, 3), 'to', TOP, 'triangles', sum(len(f) - 2 for f in F), 'highest', round(float(P[:, 2].max()), 2), 'replaced', len(old))
save_blend(filepath=bpy.data.filepath)
