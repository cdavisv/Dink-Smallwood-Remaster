"""Fill the empty space between the pieces of a baked colour map with the colour of the nearest cloth.

    python3 -I fill_gutter.py <map or folder> [...]        folders: every T_*_{Outfit,Gear}_BC.png in them

The bakes leave a flat middle grey (128) outside a margin of twelve texels. That grey was seen: in the small mips a seam
texel is an average over the margin and beyond, and where a garment was fitted, stretched or thinned after the bake a face
can reach past the margin. Both drew pale shards and hairlines at armholes, hems and boot tops on every figure (28 Dec 2026).
A map without the grey is left alone, so a second run changes nothing. Push and pull: known texels are averaged down a
pyramid, the holes are filled on the way back up from the next coarser level."""
import sys
from pathlib import Path
import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None


def fill(a, hole):
    """a: float HxWx3 (power of two, square), hole: bool -> a with the holes filled"""
    w = (~hole).astype(np.float32)[..., None]; levels = [(a * w, w)]
    while levels[-1][0].shape[0] > 1:
        c, k = levels[-1]; n = c.shape[0] // 2; c2 = c.reshape(n, 2, n, 2, -1).sum((1, 3)); k2 = k.reshape(n, 2, n, 2, 1).sum((1, 3)); s = np.maximum(k2, 1.0); levels.append((c2 / s, k2 / s))      # weights stay 0..1, colours stay premultiplied
    c, k = levels[-1]; up = c / np.maximum(k, 1e-6)
    for c, k in reversed(levels[:-1]):
        b = np.repeat(np.repeat(up, 2, 0), 2, 1)
        if b.shape[0] <= 1024: b = (b + np.roll(b, 1, 0) + np.roll(b, 1, 1) + np.roll(np.roll(b, 1, 0), 1, 1)) / 4      # no steps of the coarse level
        up = np.where(k > 0, c / np.maximum(k, 1e-6), b)
    return up


def gutter(path):
    im = Image.open(path)
    if im.mode != 'RGB' or im.size[0] != im.size[1] or im.size[0] & (im.size[0] - 1): return None
    a = np.asarray(im, np.float32); hole = np.abs(a - 128).max(2) <= 1.5
    if hole.mean() < 0.01: return None
    # only the open space: a grey texel inside a piece has cloth all round it
    solid = hole.copy()
    for ax in (0, 1):
        for s in (1, -1): solid &= np.roll(hole, s, ax)
    grow = solid
    for _ in range(3): grow = grow | np.roll(grow, 1, 0) | np.roll(grow, -1, 0) | np.roll(grow, 1, 1) | np.roll(grow, -1, 1)      # with the texels at its edge that are half grey
    near = grow                                      # slivers of the same grey that the margin closed round, and its half tones
    for _ in range(max(6, 14 * im.size[0] // 2048)): near = near | np.roll(near, 1, 0) | np.roll(near, -1, 0) | np.roll(near, 1, 1) | np.roll(near, -1, 1)
    sliver = near & (a.max(2) - a.min(2) < 15) & (a.max(2) > 96) & (a.min(2) < 176)
    for _ in range(2): sliver = sliver | (near & (np.roll(sliver, 1, 0) | np.roll(sliver, -1, 0) | np.roll(sliver, 1, 1) | np.roll(sliver, -1, 1)))
    grow = grow | sliver; out = fill(a, grow); out = np.where(grow[..., None], out, a); Image.fromarray(np.clip(out + .5, 0, 255).astype(np.uint8)).save(path, optimize=True); return float(solid.mean())


if __name__ == '__main__':
    for arg in sys.argv[1:]:
        p = Path(arg)
        for f in (sorted(p.glob('T_*_Outfit_BC.png')) + sorted(p.glob('T_*_Gear_BC.png')) if p.is_dir() else [p]):
            r = gutter(f); print('gutter', f.name, 'nothing to fill' if r is None else f'{r:.3f} filled', flush=True)
