#!/usr/bin/env python3
"""Milder's and the soldier's steel (T_Milder_PR_Gear_BC / _ORM / _N), repainted once over the bake of milder_02_build.py: worn grey plate and mail.

The bake had the plates near white (sRGB .8) at one even roughness: a mirror of the sky, read as white plastic outdoors. Here the plate is
darker, with tarnish, rubbed edges, soot in the corners, fine scratches and smudges in the roughness; mail is darker still between its rings.
Run it on the bake's own maps only (a second run darkens again).

usage: python3 -I milder_steel.py <folder of the baked maps> <folder to write>      (numpy, Pillow)
"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw, ImageFilter

SRC, DST = map(Path, sys.argv[1:3]); P = 'T_Milder_PR_Gear_'
ld = lambda r: np.asarray(Image.open(SRC / f'{P}{r}.png').convert('RGB'), np.float32) / 255
lin = lambda c: np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4); srgb = lambda c: np.where(c <= .0031308, c * 12.92, 1.055 * np.clip(c, 0, 1) ** (1 / 2.4) - .055)
ss = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
bc, orm, n = ld('BC'), ld('ORM'), ld('N') * 2 - 1; S = len(bc); rng = np.random.default_rng(409)


def blur(a, r):
    """Gaussian of radius r (three box passes; PIL blurs no float pictures)."""
    a = np.asarray(a, np.float64); w = max(int(round(r * 1.9)) // 2, 1); k = 2 * w + 1
    for ax in (0, 1):
        for _ in range(3): c = np.cumsum(np.concatenate([np.repeat(np.take(a, [0], ax), w + 1, ax), a, np.repeat(np.take(a, [-1], ax), w, ax)], ax), ax); a = (np.take(c, range(k, c.shape[ax]), ax) - np.take(c, range(c.shape[ax] - k), ax)) / k
    return a.astype(np.float32)


def noise(cells, octaves=4, sx=1, sy=1):
    out = np.zeros((S, S), np.float32); w = 0
    for k in range(octaves):
        g = rng.random((max(int(cells * sy * 2 ** k), 2), max(int(cells * sx * 2 ** k), 2))).astype(np.float32); out += np.asarray(Image.fromarray(g, 'F').resize((S, S), Image.BICUBIC)) * .55 ** k; w += .55 ** k
    return out / w


y, x = np.mgrid[0:S, 0:S] / S
sat = (bc.max(-1) - bc.min(-1)) / np.maximum(bc.max(-1), .05); metal = ss(.45, .75, orm[..., 2]) * ss(.42, .22, sat); pale = ss(.42, .55, bc.max(-1)) * ss(.24, .14, sat); metal = np.maximum(metal, pale); mail = (metal > .4) & (y > .722) & (x < .915); plate = metal * ~mail
gx = np.gradient(n[..., 0], axis=1); gy = -np.gradient(n[..., 1], axis=0); k3 = blur(gx + gy, 3); curv = np.maximum(k3 * 16 - .45, 0); pit = np.maximum(-blur(gx + gy, 5) * 18 - .25, 0)      # rounded edges out, creases in
border = blur((orm[..., 2] > .5).astype(np.float32), 5); rim = ss(.95, .62, border) * (metal > .5)      # the plate's own outline: handled, rubbed bright, dirt behind it
big, mid, fine, streak = noise(5), noise(18), noise(90, 3), noise(12, 4, 6, 1)
scr = Image.new('L', (S, S)); d = ImageDraw.Draw(scr)
for _ in range(1500):
    cx, cy = rng.random(2) * S; a = rng.normal(.4, .7) + (np.pi / 2 if rng.random() < .3 else 0); L = rng.gamma(2, 16); d.line([(cx, cy), (cx + L * np.cos(a), cy + L * np.sin(a))], fill=int(rng.uniform(40, 190)), width=1)
scr = np.asarray(scr.filter(ImageFilter.GaussianBlur(.6)), np.float32) / 255
L = lin(bc); lum = L @ np.array((.2126, .7152, .0722), np.float32); hue = L / np.maximum(lum, .02)[..., None]
tone = .27 * (.72 + .62 * mid) * (.80 + .40 * big) * (.94 + .12 * fine) * np.clip(lum / .55, .45, 1.15)
edge = np.clip(curv * .8 + rim * .60 * ss(.42, .62, mid), 0, 1); tone = tone * (1 - edge) + .42 * edge; tone = tone * (1 + .35 * scr) * (1 - .45 * np.clip(pit, 0, 1))
rust = ss(.60, .78, .6 * mid + .4 * big + .25 * np.clip(pit, 0, 1)) * (1 - edge) * .55
steel = tone[..., None] * (.55 * hue + .45 * np.array((.97, 1.0, 1.035))); steel = steel * (1 - rust[..., None]) + np.array((.105, .062, .038)) * (.7 + .6 * fine)[..., None] * rust[..., None]
ring = np.clip(lum / np.maximum(blur(lum, 5), .05), .3, 1.7); mt = .185 * (.70 + .6 * mid) * ring ** 1.5 * np.clip(blur(lum, 14) / .42, .5, 1.15); ml = mt[..., None] * (.6 * hue + .4 * np.array((.98, 1, 1.02)))
new = L * (1 - plate[..., None]) + steel * plate[..., None]; new = np.where(mail[..., None], ml, new)
R = orm[..., 1]; rp = np.clip(.36 + .22 * (streak - .5) + .20 * (mid - .5) + .10 * (fine - .5) - .08 * edge + .10 * scr + .35 * rust + .12 * np.clip(pit, 0, 1), .22, .80); rm = np.clip(.44 + .22 * (mid - .5) + .16 * (1 - np.clip(ring, 0, 1)), .3, .8)
rough = R * (1 - plate) + np.maximum(rp, R * .9) * plate; rough = np.where(mail, np.maximum(rm, R * .9), rough); M = np.maximum(orm[..., 2], pale) * (1 - .65 * rust * plate)
sv = lambda a, r: Image.fromarray((np.clip(a, 0, 1) * 255 + .5).astype(np.uint8)).save(DST / f'{P}{r}.png', optimize=True)
sv(srgb(new), 'BC'); sv(np.stack([orm[..., 0], rough, M], -1), 'ORM'); print('steel share', round(float((plate > .5).mean()), 3), 'mail', round(float(mail.mean()), 3), 'plate sRGB', srgb(new)[plate > .9].mean(0).round(2), 'rough', rough[plate > .9].mean().round(2))
