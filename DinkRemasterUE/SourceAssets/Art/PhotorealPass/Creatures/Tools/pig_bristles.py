#!/usr/bin/env python3
"""The pig's bristle cards: T_Pig_BristleCards_BC / _N / _ORM.png, four cells side by side (0 and 3 sparse coat, 1 the crest, 2 short coat
and lashes), roots at the bottom. Fine bent hairs of uneven length, white to straw with dark ones between; no third-party pixels.

usage: python3 -I pig_bristles.py      (numpy, Pillow)
"""
from pathlib import Path

import numpy as np
from PIL import Image

T = Path(__file__).resolve().parents[1] / 'Pig' / 'Textures'
SZ, SS = 1024, 3
CELLS = ((15, .45, .97, .9), (30, .55, .98, 1.15), (17, .30, .62, .8), (19, .35, .92, .85))      # hairs, shortest, longest, thickness


def main():
    n = SZ * SS; rng = np.random.default_rng(407); col = np.zeros((n, n, 3), np.float32); al = np.zeros((n, n), np.float32); hx = np.zeros((n, n), np.float32); yy = np.arange(n)
    for c, (k, lo, hi, th) in enumerate(CELLS):
        x0 = c * n / 4
        for _ in range(k):
            L = rng.uniform(lo, hi) * n; root = x0 + rng.uniform(.16, .84) * n / 4; lean = rng.normal(0, .045) * n / 4 * 2; bend = rng.normal(0, .10) * n / 4; w0 = rng.uniform(1.6, 2.7) * SS * th
            tone = rng.uniform(.62, 1.05); base = np.array(((.86, .78, .66), (.74, .62, .45), (.30, .20, .13))[rng.choice(3, p=(.55, .33, .12))]) * tone
            for y in range(int(L)):
                t = y / L; x = root + lean * t + bend * t * t; w = w0 * (1 - .75 * t ** 1.5) / 2; r = n - 1 - y
                a, b = int(np.floor(x - w)), int(np.ceil(x + w)) + 1; xs = np.arange(max(a, int(x0) + 2), min(b, int(x0 + n / 4) - 2)); cov = np.clip(w + .5 - np.abs(xs - x), 0, 1) * min(1, (1 - t) * 6)
                m = cov > .02; xs = xs[m]; cov = cov[m]; s = (xs - x) / max(w, .5); shade = .78 + .22 * np.sqrt(np.clip(1 - s * s, 0, 1)) - .30 * (1 - t) ** 6
                col[r, xs] = col[r, xs] * (1 - cov[:, None]) + (base * shade[:, None]) * cov[:, None]; hx[r, xs] = hx[r, xs] * (1 - cov) + np.clip(s, -1, 1) * cov; al[r, xs] = np.maximum(al[r, xs], cov)
    f = lambda a: a.reshape(SZ, SS, SZ, SS, *a.shape[2:]).mean((1, 3)); A = f(al); C = f(col * al[..., None]) / np.maximum(A, 1e-3)[..., None]; H = f(hx * al)
    for c in range(4):      # the empty texels take the cell's mean colour: no dark fringe in the small mips
        q = slice(c * SZ // 4, (c + 1) * SZ // 4); m = A[:, q] > .05; mean = C[:, q][m].mean(0); C[:, q] = np.where((A[:, q] > .05)[..., None], C[:, q], mean)
    A = np.clip(A * 1.5, 0, 1); nx = np.clip(H * .55, -.8, .8); u8 = lambda a: (np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)
    Image.fromarray(np.dstack([u8(C), u8(A)]), 'RGBA').save(T / 'T_Pig_BristleCards_BC.png')
    Image.fromarray(u8(np.dstack([nx * .5 + .5, np.full_like(nx, .5), np.sqrt(1 - nx * nx) * .5 + .5]))).save(T / 'T_Pig_BristleCards_N.png')
    Image.fromarray(u8(np.dstack([np.ones_like(A), np.full_like(A, .52), np.zeros_like(A)]))).save(T / 'T_Pig_BristleCards_ORM.png'); print('coverage', round(float((A > .33).mean()), 3))


if __name__ == '__main__':
    main()
