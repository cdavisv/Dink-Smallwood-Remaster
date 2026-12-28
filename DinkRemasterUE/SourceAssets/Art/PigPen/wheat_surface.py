"""Author an opaque wheat surface for loose feed, sacks and grain spills.

Ten columns by eight rows. Each grain gets its own upper and lower UV island.
U points toward the brush end. The ventral furrow only shows on one side.
"""

from pathlib import Path

import numpy as np
from PIL import Image

SIZE = 512
PREFIX = 'T_Farm_Wheat'


def maps():
    y, x = np.indices((SIZE, SIZE), dtype=float)
    x = (x + 0.5) * 10 / SIZE
    y = (y + 0.5) * 16 / SIZE
    # Match the half spans of the islands in build_feed_scatter.py.
    u = (x % 1 - 0.5) / 0.425
    v = (y % 1 - 0.5) / 0.345
    seed = (y.astype(int) // 2) * 10 + x.astype(int)
    rng = np.random.default_rng(43104)

    def vary(lo, hi):
        return rng.uniform(lo, hi, 80)[seed]

    belly = y.astype(int) % 2 == rng.integers(0, 2, 80)[seed]
    fibre = v + 0.05 * u * u + 0.04 * u + vary(-0.15, 0.15)
    center = v + vary(-0.25, 0.25) + 0.09 * np.sin(3 * u + vary(0, 6))
    furrow = np.exp(-((center / 0.135) ** 2) - (u / 0.86) ** 6) * belly
    shoulder = np.exp(-(((np.abs(center) - 0.22) / 0.13) ** 2) - (u / 0.82) ** 6) * belly
    germ = np.exp(-(((u + 0.68) / 0.24) ** 2) - ((v - 0.15) / 0.45) ** 2)
    brush = np.exp(-(((u - 0.82) / 0.19) ** 2))
    ridges = 0.6 * np.cos(21 * fibre) + 0.4 * np.sin(38 * fibre + u)
    dust = rng.normal(0, 0.026, u.shape)
    shade = 1 - 0.50 * furrow + 0.09 * shoulder + 0.16 * brush - 0.21 * germ + 0.042 * ridges + dust
    honey = vary(0.0, 1.0)
    straw = np.stack((181 + 53 * honey, 110 + 79 * honey, 49 + 65 * honey), axis=-1)
    bc = straw * shade[..., None] + np.array([5, 7, 9]) * brush[..., None]
    ao = 1 - 0.27 * furrow - 0.11 * germ
    rough = vary(0.65, 0.84) + 0.09 * furrow - 0.04 * shoulder + 0.025 * ridges + dust
    orm = np.stack((ao, rough, np.zeros_like(ao)), axis=-1)
    relief = -1.4 * furrow + 0.19 * shoulder + 0.05 * ridges - 0.28 * germ + 0.08 * brush + dust
    dy, dx = np.gradient(relief)
    normal = np.stack((-dx, dy, np.ones_like(dx)), axis=-1)
    normal /= np.linalg.norm(normal, axis=-1, keepdims=True)
    return {'BC': bc / 255, 'N': normal * 0.5 + 0.5, 'ORM': orm}


if __name__ == '__main__':
    out = Path(__file__).resolve().parent / 'Textures'
    out.mkdir(exist_ok=True)
    for suffix, pixels in maps().items():
        Image.fromarray(np.rint(np.clip(pixels, 0, 1) * 255).astype(np.uint8)).save(
            out / f'{PREFIX}_{suffix}.png'
        )
