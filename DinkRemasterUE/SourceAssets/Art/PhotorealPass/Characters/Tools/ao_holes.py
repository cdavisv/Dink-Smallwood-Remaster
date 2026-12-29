"""Baked occlusion holes in skin maps: a few triangles of a bake come out as fully shaded with a knife-sharp edge (the grey triangle on the women's necks, 28 Dec 2026).
   python3 ao_holes.py <T_X_PR_Skin_ORM.png ...>          lists them (position in 4096 space, size, depth, share of the rim that is a hard step)
   python3 ao_holes.py --fix=x,y[/x,y...] <T_X_PR_Skin_ORM.png>   fills those of the list, named by position, from their rim, in place (look first: nostrils, ears and island edges are listed too)
A hole is small, much darker than all of its rim and steps there within two pixels; creases, nostrils and lids fade in and stay."""
import sys, pathlib, numpy as np
from PIL import Image
fix = [tuple(map(int, q.split(','))) for a in sys.argv if a.startswith('--fix=') for q in a[6:].split('/')]
for p in [pathlib.Path(a) for a in sys.argv[1:] if not a.startswith('--')]:
    im = np.array(Image.open(p).convert('RGB')); a = im[..., 0].astype(float); n = a.shape[0]; f = n / 4096; pad = max(2, round(3 * f)); q = np.pad(a, pad, 'edge')
    step = np.zeros((n, n), bool)                       # pixels that lie 60 levels under something two or three pixels away
    for dy, dx in ((0, pad), (0, -pad), (pad, 0), (-pad, 0)): step |= q[pad + dy:pad + dy + n, pad + dx:pad + dx + n] - a > 60
    seen = np.zeros((n, n), bool); done = 0
    for y, x in zip(*np.nonzero(step)):
        if seen[y, x]: continue
        lim = a[y, x] + 45; comp = [(y, x)]; mine = {(y, x)}; rim = []; k = 0
        while k < len(comp) and len(comp) < 9000 * f * f:
            cy, cx = comp[k]; k += 1
            for b in ((cy + 1, cx), (cy - 1, cx), (cy, cx + 1), (cy, cx - 1)):
                if b in mine or not (0 <= b[0] < n and 0 <= b[1] < n): continue
                if a[b] <= lim: mine.add(b); comp.append(b)
                else: rim.append(b)
        c = np.array(comp); seen[c[:, 0], c[:, 1]] = True
        if len(comp) >= 9000 * f * f or len(comp) < 60 * f * f or not rim: continue
        r = np.array(rim); o = np.sign(r - c.mean(0)).astype(int) * pad; far = np.clip(r + o, 0, n - 1); inside = np.median(a[c[:, 0], c[:, 1]]); out = a[far[:, 0], far[:, 1]]; hard = float((out - inside > 60).mean())
        if hard < .9: continue
        y0, x0 = c.min(0); y1, x1 = c.max(0); at = int(c[:, 1].mean() / f), int(c[:, 0].mean() / f)
        if fix and not any(abs(at[0] - u) < 14 and abs(at[1] - w) < 14 for u, w in fix): continue
        print(p.name, 'at', *at, 'size', int((x1 - x0) / f), int((y1 - y0) / f), 'inside', int(inside), 'rim', int(np.median(out)), 'hard', round(hard, 2)); done += 1
        if fix:
            g = pad + 2; sl = slice(max(0, y0 - g), y1 + g + 1), slice(max(0, x0 - g), x1 + g + 1); m = np.zeros((n, n), bool); m[c[:, 0], c[:, 1]] = True; s = m[sl].copy()
            for _ in range(pad): t = s.copy(); t[1:] |= s[:-1]; t[:-1] |= s[1:]; t[:, 1:] |= s[:, :-1]; t[:, :-1] |= s[:, 1:]; s = t
            v = a[sl].copy(); v[s] = np.median(out)
            for _ in range(400): w = np.pad(v, 1, 'edge'); v[s] = ((w[:-2, 1:-1] + w[2:, 1:-1] + w[1:-1, :-2] + w[1:-1, 2:]) / 4)[s]
            a[sl] = v
    if fix and done: im[..., 0] = np.clip(a, 0, 255).round(); Image.fromarray(im).save(p, optimize=True)
    print(p.name, n, done, 'holes', 'filled' if fix and done else '')
