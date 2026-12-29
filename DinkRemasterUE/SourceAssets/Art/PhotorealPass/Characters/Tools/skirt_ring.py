"""New cloth for the skirt of a ported robe (28 Dec 2026).

The robes of the old man and the gnome come from a source whose skirt is a tube of 40 columns with a wrap-over pleat modelled into
the front: standing, the pleat reads as a slit to the hip, and every step opens it. The tube's texture layout is an even grid, so the
skirt is built again on the same grid: from the belt down smooth rings that widen to the hem, with soft folds that grow towards the
hem, three columns and two rows for each old one, a turned hem and a closed underside. The colour, normal and packed maps stay."""
import bpy
import numpy as np
from prlib import log


def sstep(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def rebuild(o, tris=1040, belt=1.0, keep=.90, free=.72, flare=(1.04, .96, .94), depth=.017, seed=3, nc=3, nr=2):
    me = o.data; co = np.array([v.co[:] for v in me.vertices]); uvl = me.uv_layers.active.data; names = [g.name for g in o.vertex_groups]
    par = np.arange(len(co))
    def root(a):
        while par[a] != a: par[a] = par[par[a]]; a = par[a]
        return a
    for p in me.polygons:
        a = root(p.vertices[0])
        for b in p.vertices[1:]: par[root(b)] = a
    comp = {}
    for p in me.polygons: comp.setdefault(root(p.vertices[0]), []).append(p.index)
    size = lambda fs: sum(len(me.polygons[f].vertices) - 2 for f in fs)
    cand = [fs for fs in comp.values() if abs(size(fs) - tris) < 12]; assert len(cand) == 1, [size(fs) for fs in comp.values()]
    faces = cand[0]; span = np.array([np.ptp([uvl[l].uv[:] for l in me.polygons[f].loop_indices], axis=0) for f in faces]); du, dv = np.median(span, axis=0)
    side = [f for f, s in zip(faces, span) if abs(s[0] - du) < .25 * du and abs(s[1] - dv) < .25 * dv and abs(me.polygons[f].normal.z) < .8]      # not the caps
    # row and column of every point of the tube, from its texture coordinates
    pts = {}
    for f in side:
        for l in me.polygons[f].loop_indices: pts.setdefault(me.loops[l].vertex_index, []).append(uvl[l].uv[:])
    U = np.array([u for q in pts.values() for u, _ in q]); V = np.array([v for q in pts.values() for _, v in q]); u0, v0 = U.min(), V.min(); nu = int(round(np.ptp(U) / du)) + 1; nv = int(round(np.ptp(V) / dv))
    G = np.full((nu, nv), -1)
    for vi, q in pts.items(): G[int(round((q[0][0] - u0) / du)), int(round((q[0][1] - v0) / dv)) % nv] = vi
    assert (G >= 0).all(), ('holes in the grid', int((G < 0).sum()), nu, nv)
    us = u0 + np.arange(nu) * du; P = co[G]
    if P[0, :, 2].mean() < P[-1, :, 2].mean(): P = P[::-1]; G = G[::-1]; us = us[::-1]      # row 0 at the top
    zm = P[:, :, 2].mean(1); r0 = int(np.argmin(np.abs(zm - belt))); P = P[r0:]; Gk = G[r0:]; us = us[r0:]; zm = zm[r0:]
    W = np.zeros(P.shape[:2] + (len(names),))
    for i in range(P.shape[0]):
        for j in range(nv):
            for g in me.vertices[int(Gk[i, j])].groups: W[i, j, g.group] = g.weight
    def finer(A):      # columns nc-fold round the ring, rows nr-fold
        nx = np.roll(A, -1, 1); A = np.stack([A + (nx - A) * k / nc for k in range(nc)], 2).reshape(A.shape[0], -1, A.shape[2])
        return np.concatenate([np.stack([A[:-1] + (A[1:] - A[:-1]) * k / nr for k in range(nr)], 1).reshape(-1, A.shape[1], A.shape[2]), A[-1:]])
    old, W = finer(P), finer(W); R, C = old.shape[:2]; uu = np.interp(np.arange(R) / nr, np.arange(len(us)), us)
    # the shape: the ring at `keep` leads, its angles go straight down, its half-axes open evenly to the hem
    k = int(np.argmin(np.abs(zm - keep))) * nr; ring = old[k]; cy = 0.5 * (ring[:, 1].min() + ring[:, 1].max()); th = np.unwrap(np.arctan2(ring[:, 1] - cy, ring[:, 0])); s = np.sign(th[-1] - th[0])
    even = th[0] + s * np.arange(C) / C * 2 * np.pi; ext = lambda r: np.array([np.abs(r[:, 0]).max(), cy - r[:, 1].min(), r[:, 1].max() - cy]); e0, e1 = ext(ring), ext(old[-1]) * np.array(flare)
    zk, zh = ring[:, 2].mean(), old[-1][:, 2].min(); rng = np.random.default_rng(seed); ph = rng.uniform(0, 6.28, 5); new = old.copy()
    for i in range(k, R):
        t = (i - k) / (R - 1 - k); a = th * (1 - t) + even * t; e = e0 + (e1 - e0) * t ** .9; c, n = np.cos(a), np.sin(a)
        fold = .50 * np.cos(9 * a + ph[0] + .5 * t) + .32 * np.cos(14 * a + ph[1] - .4 * t) + .30 * np.cos(5 * a + ph[2]) + .16 * np.cos(23 * a + ph[3])
        r = 1 + depth * (.12 + .88 * t ** 1.1) * (fold + .35 * np.abs(fold)) / e.mean()
        x, y = e[0] * c * r, cy + np.where(n < 0, e[1], e[2]) * n * r; z = old[i][:, 2] * (1 - t) + (zk + (zh - zk) * t) * t + .004 * t * np.cos(5 * a + ph[4]); w = float(sstep(keep, free, z.mean()))
        new[i] = old[i] * (1 - w) + np.stack([x, y, z], 1) * w
    # what the figure wears under it stays under it: where a shirt or a hip reaches further out, the skirt gives way (smoothly, never a pimple)
    from mathutils.bvhtree import BVHTree
    from mathutils import Vector
    mine = set(faces); rest = BVHTree.FromPolygons([v.co for v in me.vertices], [tuple(p.vertices) for p in me.polygons if p.index not in mine and p.center.z > .35 * zk]); need = np.zeros((R, C))
    for i in range(1, R):
        for j in range(C):
            q = new[i, j]; c0 = np.array([0, cy, q[2]]); v = q - c0; r_ = np.linalg.norm(v); v /= r_; h = rest.ray_cast(Vector(q + v * .05), Vector(-v), .05 + .06)      # from outside in: the outermost thing under or just over the cloth
            if h[0] is not None: need[i, j] = max(0.0, .11 - h[3] - .06 + .006)
    if need.max() > 0:
        for _ in range(3): need = np.maximum(need, .5 * (np.roll(need, 1, 1) + np.roll(need, -1, 1)))
        wide = need.copy()
        for k_ in range(1, 6): wide = np.maximum(wide, np.maximum(np.roll(need, k_, 1), np.roll(need, -k_, 1)) * (1 - k_ / 6)); wide[1:] = np.maximum(wide[1:], .8 * wide[:-1]); wide[1:-1] = np.maximum(wide[1:-1], .8 * wide[2:])
        out_ = new - np.array([0, cy, 0]); out_[..., 2] = 0; out_ /= np.linalg.norm(out_, axis=2, keepdims=True); new = new + out_ * wide[..., None]; log('skirt gives way by up to', round(float(wide.max()) * 1000, 1), 'mm')
    hem = new[-1]; mid = hem.mean(0); turn = [mid + (hem - mid) * [.955, .955, 1] + [0, 0, .002], mid + (hem - mid) * [.93, .93, 1] + [0, 0, .030]]
    # write: the old tube below the belt and its underside go, the new one comes
    rows = [new] + [q[None] for q in turn]; Q = np.concatenate(rows).reshape(-1, 3); WQ = np.concatenate([W, W[-1:], W[-1:]]).reshape(-1, W.shape[2]); uq = np.r_[uu, uu[-1] - np.sign(uu[-1] - uu[0]) * np.array([.12, .30]) * du]
    gone = {int(v) for v in Gk[1:].ravel()}; import bmesh; bm = bmesh.new(); bm.from_mesh(me); bm.verts.ensure_lookup_table(); bm.faces.ensure_lookup_table(); lay = bm.loops.layers.uv.active; dl = bm.verts.layers.deform.verify()
    top = {int(v) for v in Gk[0]}; mat = bm.faces[side[0]].material_index
    dead = [f for f in (bm.faces[i] for i in faces) if any(v.index in gone for v in f.verts)]; bmesh.ops.delete(bm, geom=dead, context='FACES')
    bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
    vs = [bm.verts.new(q) for q in Q]
    for v, w in zip(vs, WQ):
        for g in np.nonzero(w > 1e-4)[0]: v[dl][int(g)] = float(w[g])
    total = len(uq); vv = v0 + np.arange(C + 1) / C * nv * dv; fl = []
    for i in range(total - 1):
        for j in range(C):
            j1 = (j + 1) % C; f = bm.faces.new((vs[i * C + j], vs[i * C + j1], vs[(i + 1) * C + j1], vs[(i + 1) * C + j])); f.material_index = mat; f.smooth = True; fl.append(f)
            for lp, q in zip(f.loops, ((uq[i], vv[j]), (uq[i], vv[j + 1]), (uq[i + 1], vv[j + 1]), (uq[i + 1], vv[j]))): lp[lay].uv = q
    ctr = bm.verts.new(Q[-C:].mean(0) + [0, 0, .01]); wc = WQ[-C:].mean(0)
    for g in np.nonzero(wc > 1e-3)[0]: ctr[dl][int(g)] = float(wc[g])
    for j in range(C):
        j1 = (j + 1) % C; f = bm.faces.new((vs[(total - 1) * C + j], vs[(total - 1) * C + j1], ctr)); f.material_index = mat; f.smooth = True; fl.append(f); um = uq[-1] - np.sign(uu[-1] - uu[0]) * .3 * du
        for lp, q in zip(f.loops, ((uq[-1], vv[j]), (uq[-1], vv[j + 1]), (um, vv[j] + .5 * dv / nc))): lp[lay].uv = q
    bm.normal_update(); f = fl[C * (R // 2)]; c = f.calc_center_median()
    if f.normal.x * c.x + f.normal.y * (c.y - cy) < 0: bmesh.ops.reverse_faces(bm, faces=fl)
    bm.to_mesh(me); bm.free(); me.update()
    log('new skirt', nu, 'rows', nv, 'columns ->', R, 'x', C, 'from z', round(float(zm[0]), 3), 'to', round(float(zh), 3), 'axes', e0.round(3).tolist(), e1.round(3).tolist(), 'faces out', len(dead), 'in', len(fl))
