"""The gnome's armholes (28 Dec 2026). The gold sleeve goes through the purple tunic in the source, so the bake left a torn edge: purple rags
on the sleeve, gold rags on the shoulder. Every texel of the robe near an arm is painted again by where it lies on the body: gold on the arm
beyond a clean ring round the shoulder, purple inside it, with a stitched shadow line on the ring. Only the hue changes; light and weave stay.

    blender -b -t 4 --python-exit-code 1 --python gnome_sleeve.py -- [out.png]      after stage `pack`; a second run changes nothing"""
import bpy, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from prlib import OUT, log, args
from PIL import Image
DIR = OUT / 'NPC/Gnome'; TEX = DIR / 'Textures/T_Gnome_PR_Outfit_BC.png'
bpy.ops.wm.open_mainfile(filepath=str(DIR / 'Work/gnome_packed.blend')); o = bpy.data.objects['Robe']; arm = next(x for x in bpy.data.objects if x.type == 'ARMATURE'); me = o.data
A = np.asarray(Image.open(TEX).convert('RGB')).astype(np.float32) / 255; H, Wd = A.shape[:2]
co = np.array([v.co[:] for v in me.vertices]); names = [g.name for g in o.vertex_groups]; aw = {s: np.zeros(len(co)) for s in 'lr'}
for v in me.vertices:
    for g in v.groups:
        n = names[g.group]
        if n.startswith(('upperarm', 'lowerarm', 'hand')): aw[n[-1]][v.index] += g.weight
me.calc_loop_triangles(); uvl = me.uv_layers.active.data
S = np.full((H, Wd), np.nan, np.float32); AW = np.zeros((H, Wd), np.float32)
for s in 'lr':
    P0 = np.array(arm.data.bones['upperarm_' + s].head_local); P1 = np.array(arm.data.bones['lowerarm_' + s].head_local); ln = np.linalg.norm(P1 - P0); ax = (P1 - P0) / ln
    for t in me.loop_triangles:
        vi = list(t.vertices); c = co[vi]; d = (c - P0) @ ax
        if np.linalg.norm(c - P0, axis=1).min() > ln * 1.2 or d.max() < -.16: continue
        uv = np.array([uvl[l].uv[:] for l in t.loops]); px = uv[:, 0] * Wd - .5; py = (1 - uv[:, 1]) * H - .5
        x0, x1 = int(np.floor(px.min())) - 1, int(np.ceil(px.max())) + 1; y0, y1 = int(np.floor(py.min())) - 1, int(np.ceil(py.max())) + 1
        gx, gy = np.meshgrid(np.arange(max(x0, 0), min(x1, Wd - 1) + 1), np.arange(max(y0, 0), min(y1, H - 1) + 1)); det = (py[1] - py[2]) * (px[0] - px[2]) + (px[2] - px[1]) * (py[0] - py[2])
        if abs(det) < 1e-9 or not gx.size: continue
        a = ((py[1] - py[2]) * (gx - px[2]) + (px[2] - px[1]) * (gy - py[2])) / det; b = ((py[2] - py[0]) * (gx - px[2]) + (px[0] - px[2]) * (gy - py[2])) / det; k = 1 - a - b
        e = 1.5 / max(np.sqrt(abs(det)), 1.0); m = (a > -e) & (b > -e) & (k > -e)
        S[gy[m], gx[m]] = (a * d[0] + b * d[1] + k * d[2])[m]; w = aw[s][vi]; AW[gy[m], gx[m]] = (a * w[0] + b * w[1] + k * w[2])[m]
known = np.isfinite(S); r, g, b = A[..., 0], A[..., 1], A[..., 2]; gold = known & (r > b * 1.35) & (r > .35) & (g > .28); purp = known & (b > r * 1.25)
best = min(((int((gold & ~((AW > .42) & (S > s0))).sum() + (purp & (AW > .42) & (S > s0)).sum()), s0) for s0 in np.arange(-.06, .16, .004))); s0 = best[1]
want = (AW > .42) & (S > s0); lum = A @ np.array([.3, .59, .11], np.float32); mg = np.median(A[gold & (AW > .8)], 0); mp = np.median(A[purp & (AW < .2)], 0); lg = mg @ [.3, .59, .11]; lp = mp @ [.3, .59, .11]
out = A.copy(); a1 = gold & ~want; a2 = purp & want
out[a1] = mp * np.clip(lum[a1] / lg, .75, 1.2)[:, None]; out[a2] = mg * np.clip(lum[a2] / lp, .85, 1.12)[:, None]
line = known & (AW > .3) & (np.abs(S - s0) < .006); out[line] *= (.55 + .45 * np.clip(np.abs(S[line] - s0) / .006, 0, 1))[:, None] if (a1.sum() + a2.sum()) > 2000 else 1.0
dst = args()[0] if args() else str(TEX); Image.fromarray((np.clip(out, 0, 1) * 255 + .5).astype(np.uint8)).save(dst, optimize=True)
log('gnome sleeves: ring at', round(float(s0), 3), 'm from the shoulder; gold to purple', int(a1.sum()), 'purple to gold', int(a2.sum()), 'known', int(known.sum()), dst)
