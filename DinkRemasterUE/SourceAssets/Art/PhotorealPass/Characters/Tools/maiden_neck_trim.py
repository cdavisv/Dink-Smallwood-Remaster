"""The neckline's white band of the maidens' trim mask (maiden_trim.py), measured again on the finished dress: the collar tool
gave the dress a new, even neckline, and a band measured on the old one ran up and down along it. Only the neckline's
part of the mask is new; sleeve bands and stripes stay.

    blender -b -t 2 NPC/Maiden/SK_Maiden_Photoreal.blend --python Tools/maiden_neck_trim.py
    then npc_variants.py MaidenRed,MaidenBlue,MaidenBrown"""
import bpy, numpy as np
from pathlib import Path
from PIL import Image
WIDE, SOFT = .0125, .0022; F = Path(bpy.data.filepath).parent / 'Textures/T_Maiden_PR_Outfit_Trim.png'
mask = np.asarray(Image.open(F).convert('RGB'), np.float32) / 255; mask = mask.copy(); S = len(mask)
o = bpy.data.objects['SK_Maiden_Photoreal_LOD0']; me = o.data; P = np.array([(o.matrix_world @ v.co)[:] for v in me.vertices]); key = {}; W = [key.setdefault(tuple(p.round(4)), i) for i, p in enumerate(P)]
fit = [i for i, m in enumerate(me.materials) if 'Outfit' in m.name]; cnt = {}; nb = {}
for p in me.polygons:
    if p.material_index in fit:
        v = [W[i] for i in p.vertices]
        for a, b in zip(v, v[1:] + v[:1]):
            if a != b: k = (min(a, b), max(a, b)); cnt[k] = cnt.get(k, 0) + 1
for (a, b), n in cnt.items():
    if n == 1: nb.setdefault(a, []).append(b); nb.setdefault(b, []).append(a)
best = None; seen = set()
for s in nb:
    st = [s]; L = []
    while st:
        v = st.pop()
        if v not in seen: seen.add(v); L.append(v); st += nb[v]
    if len(L) > 12 and abs(P[L][:, 0].mean()) < .03 and (best is None or P[L][:, 2].mean() > P[best][:, 2].mean()): best = L
ring = np.concatenate([P[a] + (P[b] - P[a]) * np.linspace(0, 1, 24)[:, None] for a in best for b in nb[a] if a < b]); print('NECK ring', len(best), ring.mean(0).round(3))
sl = np.zeros((S, S), bool); sl[int(.32 * S):int(.525 * S), int(.27 * S):int(.408 * S)] = True; mask[..., 0] *= sl      # the sleeve bands' own corner of the atlas stays
me.calc_loop_triangles(); U = me.uv_layers.active.data; n = 0
for t in me.loop_triangles:
    if t.material_index not in fit: continue
    p = P[list(t.vertices)]
    if np.linalg.norm(p[:, None] - ring[None, ::6], axis=2).min() > WIDE + .06: continue
    q = np.array([(U[l].uv[0] * S, (1 - U[l].uv[1]) * S) for l in t.loops]); M = np.array([q[1] - q[0], q[2] - q[0]]).T
    if abs(np.linalg.det(M)) < 1e-6: continue
    lo = np.floor(q.min(0) - 3).astype(int).clip(0, S); hi = np.ceil(q.max(0) + 3).astype(int).clip(0, S); yy, xx = np.mgrid[lo[1]:hi[1], lo[0]:hi[0]]
    w = (np.stack([xx + .5, yy + .5], -1) - q[0]) @ np.linalg.inv(M).T; near = np.minimum(np.minimum(w[..., 0], w[..., 1]), 1 - w.sum(-1)); size = np.sqrt(abs(np.linalg.det(M))); ok = near * size > -1.5
    if not ok.any(): continue
    x = p[0] + w[..., :1] * (p[1] - p[0]) + w[..., 1:] * (p[2] - p[0]); d = np.full(ok.shape, 9.); d[ok] = np.sqrt(((x[ok][:, None] - ring[None]) ** 2).sum(-1).min(1)); v = np.clip((WIDE + SOFT / 2 - d) / SOFT, 0, 1)
    b = mask[lo[1]:hi[1], lo[0]:hi[0], 0]; b[ok] = np.maximum(b[ok], v[ok]); n += 1
Image.fromarray((mask * 255 + .5).astype(np.uint8)).save(F, optimize=True); print('NECK pieces', n, 'linen', mask[..., 0].mean().round(4))
