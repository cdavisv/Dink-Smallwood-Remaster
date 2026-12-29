"""The wide tiles of a hair atlas are dense to their last row, so a broad card (a beard's `core`, the under layer) ended in a straight
cut (the old man's beard, 28 Dec 2026). Every strand of the wide tiles now ends at a length of its own.
   python3 card_ends.py <T_X_PR_Hair_BC.png ...>    alpha only, in place, once"""
import sys, zlib, pathlib, numpy as np
from PIL import Image
for p in map(pathlib.Path, sys.argv[1:]):
    im = np.array(Image.open(p).convert('RGBA')); n = im.shape[0]; y0, y1 = n // 2, n * 3 // 4; rng = np.random.default_rng(zlib.crc32(p.name.encode())); a = im[y0:y1, :n // 2, 3].astype(float); h, w = a.shape
    end = np.empty(w); x = 0
    while x < w:                                        # a strand is a few pixels wide; most reach far down, some stop at half
        k = int(rng.integers(2, 6) * n / 2048 + .5); end[x:x + k] = 1 - .52 * rng.random() ** 1.6; x += k
    lock = np.interp(np.arange(w), np.linspace(0, w, w * 2048 // n // 28), rng.random(w * 2048 // n // 28)); end -= .16 * lock      # and whole locks differ too
    t = (np.arange(h)[:, None] + .5) / h; a *= np.clip((end[None] - t) / .03 + .5, 0, 1); im[y0:y1, :n // 2, 3] = a.round(); Image.fromarray(im).save(p, optimize=True); print(p.name, n, 'mean end', round(float(end.mean()), 2))
