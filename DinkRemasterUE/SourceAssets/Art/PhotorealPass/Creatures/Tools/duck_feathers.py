#!/usr/bin/env python3
"""The duck's feather cards: T_Duck_FeatherCards{,_Bloody}_BC / _N / _ORM.png, 4 x 2 cells, quill down.
  0 1 2 3  flight feathers, coverts, tail;  4 5 6  round contour feathers with a downy root;  7  a down tuft
Rounded tips, barbs as fine lines, a thin flat shaft that ends before the tip. The first cards had a thick raised shaft, coarse ridges and
pointed tips: laid like shingles, the shafts read as zips. Replaces the pixels of duck_plumage.py `maps`. No third-party pixels.

usage: python3 -I duck_feathers.py <Duck folder>      (numpy, Pillow)
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image

T = Path(sys.argv[1]) / 'Textures'; S = 2048; SS = 2; W, H = S // 4 * SS, S // 2 * SS
# half width of the vane (share of the cell), its left share, where it is widest (0 quill .. 1 tip), roundness of the tip, how far up the down goes
CELLS = ((.40, .34, .55, 2.0, .06), (.50, .44, .58, 2.2, .07), (.66, .48, .62, 2.6, .09), (.52, .50, .62, 2.4, .07), (.86, .50, .62, 3.0, .34), (.80, .50, .60, 2.8, .44), (.78, .50, .64, 3.0, .26))
np.seterr(divide='ignore', invalid='ignore')
ss = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))


def noise1(rng, n):
    g = rng.random(n + 3)
    return lambda q: (lambda i, f: g[i] * (1 - f) + g[i + 1] * f)(np.clip(np.floor(q * n).astype(int), 0, n + 1), np.clip(q * n, 0, n + 1) - np.clip(np.floor(q * n), 0, n + 1))


def vane(k, rng):
    hw, left, wide, tip, down = CELLS[k]; y, x = np.mgrid[0:H, 0:W].astype(np.float32); a = 1 - (y + .5) / H; u = ((x + .5) / W - .5) * 2; bend = .035 * np.sin(a * 2.4 + k) * hw; u = u - bend + bend[-1:, :]
    a0 = (a - .035) / (.985 - .035); side = u > 0; share = np.where(side, 1 - left, left) * 2; e = np.abs(u)
    prof = np.where(a0 < wide, np.clip(np.sin(np.clip(a0 / wide, 0, 1) * np.pi / 2), 0, 1) ** .75, np.clip(1 - np.clip((a0 - wide) / (1 - wide), 0, 1) ** tip, 0, 1) ** (1 / 1.9)); w = np.maximum(hw * share * prof, 1e-4) * (a0 > 0)
    slope = .62 if k < 4 else .50; q = a0 - e * slope * .5 * (1 + .35 * e)      # which barb this texel belongs to: they leave the shaft forward and curve on
    fine, mid, big = noise1(rng, 210), noise1(rng, 60), noise1(rng, 11); qs = np.clip(q * .8 + .12 + side * .003, 0, 1)
    edge = w * (1 - .045 * fine(qs) - .05 * (mid(qs) - .3) - .02 * big(qs)); al = np.clip((edge - e) * W / 2 / 1.6 + .5, 0, 1)
    for _ in range(int(rng.integers(1, 4)) if k < 7 else 0):      # a barb group parts here and there: narrow, closing towards the shaft
        q0 = rng.uniform(.30, .62); s0 = rng.random() < .5; d = np.abs(q - q0) / np.maximum(.006 * ss(.35, 1, e / w), 1e-5); al *= np.where((side == s0) & (e > .35 * w), np.clip(d - .4, 0, 1), 1)
    dn = ss(down + .08, down - .12, a0 - .10 * (mid(qs) - .5)); loose = np.clip((fine(np.clip(qs * 1.0, 0, 1)) + .5 * mid(qs) - .62 * dn * (.35 + .65 * e / w)) * 5, 0, 1); al = al * (1 - dn) + al * loose * dn      # the root is down: separate soft barbs
    shw = (.016 * (1 - .75 * a0) + .003) * (1 if k < 4 else .72); shaft = np.exp(-(u / shw) ** 2) * ss(.96, .80, a0); quill = (np.abs(u) < shw * 1.2) & (a0 < down * .5 + .03) & (a > .008); al = np.maximum(al, quill)
    line = .5 * fine(qs) + .3 * mid(qs) + .2 * noise1(rng, 420)(qs)
    c = np.array((.905, .895, .865), np.float32) * (1 + .085 * (line - .5) + .05 * (big(qs) - .5))[..., None]; c *= (1 - .17 * ss(.62, .10, a0) - .05 * ss(.6, 1.0, e / w) * ss(.92, .70, a0))[..., None]
    c = c * (1 - .30 * shaft[..., None]) + np.array((.80, .755, .66)) * .30 * shaft[..., None]; c *= np.array((1.0, .985, .955)) ** ss(.75, .2, a0)[..., None]
    h = .10 * line * W / 512 - .9 * (e / np.maximum(w, .05)) ** 2 * 6 * hw + .55 * shaft
    return np.clip(al, 0, 1), c, h, 1 - .22 * ss(.62, .25, a0), .52 + .10 * (1 - line) + .08 * dn - .10 * shaft


def tuft(rng):
    al = np.zeros((H, W), np.float32); c = np.zeros((H, W, 3), np.float32) + (.93, .92, .895); ys = np.arange(H)
    for _ in range(120):
        L = rng.uniform(.45, .95) * H; x0 = W * (.5 + rng.normal(0, .035)); fan = rng.normal(0, .19) * W; curl = rng.normal(0, .07) * W; t = np.clip(ys / L, 0, 1); xs = x0 + fan * t + curl * t * t * np.sin(t * 5); w = 1.5 * SS * (1 - .65 * t); tone = rng.uniform(.86, 1.02)
        for y in range(int(L)):
            i = np.arange(max(int(xs[y] - 3 * SS), 0), min(int(xs[y] + 3 * SS) + 1, W)); v = np.clip(w[y] - np.abs(i - xs[y]) + .5, 0, 1) * min(1, (1 - t[y]) * 5) * .9; r = H - 1 - y; m = v > al[r, i]; c[r, i[m]] = np.array((.93, .92, .895)) * tone; al[r, i] = np.maximum(al[r, i], v)
    return al, c, np.zeros_like(al), np.ones_like(al), np.full_like(al, .62)


def main():
    A, C, Hh, O, R = (np.zeros((2 * H, 4 * W) + s, np.float32) for s in ((), (3,), (), (), ()))
    for k in range(8):
        r, c = divmod(k, 4); s = np.s_[r * H:(r + 1) * H, c * W:(c + 1) * W]; A[s], C[s], Hh[s], O[s], R[s] = vane(k, np.random.default_rng(90 + k)) if k < 7 else tuft(np.random.default_rng(97))
    f = lambda a: a.reshape(S, SS, S, SS, *a.shape[2:]).mean((1, 3)); a, c, h, o, r = map(f, (A, C, Hh, O, R)); u8 = lambda v: (np.clip(v, 0, 1) * 255 + .5).astype(np.uint8)
    n = np.zeros((S, S, 3), np.float32); n[..., 2] = 1
    for j in range(8):
        y, x = divmod(j, 4); s = np.s_[y * S // 2:(y + 1) * S // 2, x * S // 4:(x + 1) * S // 4]; gy, gx = np.gradient(h[s]); g = np.stack([np.clip(-gx * 1.6, -.45, .45), np.clip(gy * 1.6, -.45, .45), np.ones_like(gx)], -1); g[a[s] < .05] = (0, 0, 1); n[s] = g / np.linalg.norm(g, axis=-1, keepdims=True)
    lum = c @ np.array((.3, .59, .11), np.float32); lin = np.array((.105, .0050, .0045)) * (lum / .85)[..., None] ** 2.2; red = np.where(lin <= .0031308, lin * 12.92, 1.055 * lin ** (1 / 2.4) - .055)      # soaked: dark arterial red, wet
    for v, col, rough in (('', c, r), ('_Bloody', red, r * .45)):
        Image.fromarray(np.dstack([u8(col), u8(a)]), 'RGBA').save(T / f'T_Duck_FeatherCards{v}_BC.png', optimize=True); Image.fromarray(u8(n * .5 + .5)).save(T / f'T_Duck_FeatherCards{v}_N.png', optimize=True); Image.fromarray(u8(np.dstack([o, rough, np.zeros_like(o)]))).save(T / f'T_Duck_FeatherCards{v}_ORM.png', optimize=True)
    print('feather cards', S, 'coverage', [round(float((a[j // 4 * S // 2:(j // 4 + 1) * S // 2, j % 4 * S // 4:(j % 4 + 1) * S // 4] > .33).mean()), 2) for j in range(8)])


if __name__ == '__main__':
    main()
