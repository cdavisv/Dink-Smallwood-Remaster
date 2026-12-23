"""Shade an eye albedo made by eye_tex.py as the lids shade a real eye: the upper lid and lashes throw a soft shadow
over the top of the ball and the white is never paper white in a face. Texture only (the eye mesh and UVs are untouched;
texture top = up, as the eyeballs of dink_04_head.py map it).
usage: eye_lid.py <T_.._Eyes_BC.png> [white=.86] [lid=.42] [src=<original BC to start from>]
Re-run from the original each time (src=), the shading is not idempotent."""
import sys, numpy as np
from PIL import Image
a = sys.argv[1:]; path = a[0]; kv = dict(x.split('=') for x in a[1:])
white = float(kv.get('white', .86)); lid = float(kv.get('lid', .42)); src = kv.get('src', path)
im = np.asarray(Image.open(src).convert('RGB'), float) / 255; N = im.shape[0]
y, x = np.mgrid[0:N, 0:N]; u = (x + .5) / N - .5; v = (y + .5) / N - .5; deg = np.hypot(u, v) / .5 * 105
def sm(a_, b_, t): t = np.clip((t - a_) / (b_ - a_), 0, 1); return t * t * (3 - 2 * t)
scl = sm(20.0, 24.0, deg)                                   # 1 on the white, 0 on the iris
out = im * (1 - scl * (1 - white))[..., None]
up = sm(.015, .16, -v) * (.55 + .45 * scl)                  # upper-lid shadow, lighter over the iris so the colour stays readable
low = sm(.10, .26, v) * .35 * scl                           # a little from the lower lid
cool = np.array([.93, .97, 1.0])                            # shadowed white goes slightly blue-grey
k = np.clip(lid * up + lid * low, 0, .8)[..., None]
out = out * (1 - k) * (1 - k * (1 - cool))
Image.fromarray((np.clip(out, 0, 1) * 255 + .5).astype(np.uint8)).save(path); print('eye_lid', path, 'white', white, 'lid', lid)
