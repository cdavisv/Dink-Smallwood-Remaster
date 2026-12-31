"""Procedural oak, end grain, smithing and slipware for the Blender shop kit.

The long grain follows U. The small strips above it hold cut ends, wrought
iron and three runs of seven different fired glazes. Coordinates are pixels.
"""

import bpy
import numpy as np

SIZE = 2048
WOOD, END, IRON = 1376, 1512, 1616
MAPS = {k: f'Textures/T_Joinery_{k}.png' for k in ('BC', 'N', 'ORM')}
# Stock from the lowest shelf upwards. Each column also has its own slip pattern.
GLAZES = ('rbbrbrb', 'bgbbgrb', 'bbrbgbr')


def samples():
    rng = np.random.default_rng(459)
    y, x = np.mgrid[:SIZE, :SIZE].astype('f')

    def noise(w, h):
        t = rng.standard_normal((int(SIZE / h) + 2, int(SIZE / w) + 2), dtype='f')
        i, j = (x / w).astype('i'), (y / h).astype('i')
        a, b = x / w - i, y / h - j
        a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
        return (
            (t[j, i] * (1 - a) + t[j, i + 1] * a) * (1 - b) + (t[j + 1, i] * (1 - a) + t[j + 1, i + 1] * a) * b
        ).astype('f')

    def gauss(v):
        return np.exp(-v * v)

    dust = rng.standard_normal(x.shape, dtype='f')
    fine = noise(3, 2)
    cloud = noise(43, 35) + 0.45 * noise(13, 12) + 0.17 * fine
    v = y + 4.3 * noise(215, 147) + 1.2 * noise(57, 63) + 0.35 * noise(16, 17)
    knots = np.zeros_like(v)
    for _ in range(66):
        cx, cy = rng.uniform(0, SIZE), rng.uniform(0, WOOD)
        rx = rng.uniform(8, 22)
        iy, ix = np.s_[max(0, int(cy - 75)) : int(cy + 75), max(0, int(cx - 130)) : int(cx + 130)]
        u = (x[iy, ix] - cx) / rx
        t = (v[iy, ix] - cy) * 1.8 / rx
        d = u * u + t * t
        v[iy, ix] += rx * 1.35 * t * np.exp(-0.28 * d)
        knots[iy, ix] += np.exp(-1.4 * d) + 0.38 * gauss((d - 1.45) * 3)
    rays = noise(27, 1.35)
    rings = v * 0.92 + 3 * noise(243, 28) + 0.6 * noise(31, 12)
    ends = y >= WOOD
    rings = np.where(ends, np.hypot((x % 213) - 117, y - WOOD + 8) * 1.3 + 0.68 * cloud, rings)
    late = gauss((np.sin(rings * 0.49) + 0.84) * 3)
    cut = np.clip(-0.9 * rays - 0.34 * fine - 0.24 * dust - 0.98, 0, 1)
    grain = 0.22 * dust + 0.51 * rays + 0.39 * noise(8, 1.6)
    a = (
        0.462
        + 0.036 * cloud
        + 0.049 * grain
        + 0.031 * noise(211, 12)
        - 0.087 * late
        - 0.17 * knots
        - 0.127 * cut
        - 0.03 * ends
    )
    rgb = np.stack((a, 0.73 * a + 0.014 * cloud, 0.482 * a + 0.012 * cloud), axis=2)
    height = 0.26 * grain + 0.24 * cloud - 0.34 * late - 0.9 * cut - 0.55 * knots
    ao = 1 - 0.21 * cut - 0.12 * late - 0.29 * knots
    rough = 0.57 + 0.056 * grain + 0.059 * cloud + 0.07 * late
    iron = (y >= END) & (y < IRON)
    oxide = np.clip(cloud * 0.44 - 0.25, 0, 0.88)
    steel = 0.30 + 0.042 * dust + 0.055 * cloud + 0.043 * fine
    rgb[iron] = np.stack(
        (steel + 0.11 * oxide, steel * 0.97 - 0.04 * oxide, steel * 0.93 - 0.10 * oxide), axis=2
    )[iron]
    rough[iron] = (0.43 + 0.10 * oxide + 0.07 * cloud)[iron]
    height[iron] = (0.13 * dust + 0.31 * fine + 0.56 * cloud)[iron]
    ao[iron] = 0.96
    metal = iron * (0.88 - 0.49 * oxide)
    palette = {'r': (0.51, 0.183, 0.101), 'g': (0.215, 0.415, 0.256), 'b': (0.113, 0.28, 0.498)}
    for row, colours in enumerate(GLAZES):
        for i, c in enumerate(colours):
            sl = np.s_[IRON + 144 * row : IRON + 144 * (row + 1), 292 * i : 292 * (i + 1)]
            u = (x[sl] - 292 * i - 6) / 280
            t = y[sl] - IRON - 144 * row + 0.44 * cloud[sl]
            line = gauss((t - 63) / 1.3) + gauss((t - 83) / 1.3) + gauss(t - 29) + gauss(t - 105)
            pattern = gauss((t - 73 - 5 * np.sin(2 * np.pi * (8 + i % 4) * u)) / 1.25)
            if (row + i) % 2:
                pattern += gauss((t - 73 + 5 * np.sin(2 * np.pi * (8 + i % 4) * u)) / 1.25)
            slip = np.clip(line + 0.65 * pattern, 0, 1) * (1 - 0.087 * fine[sl])
            speck = np.clip(dust[sl] + 0.5 * fine[sl] - 2.45, 0, 1)
            value = 1 + 0.081 * cloud[sl] + 0.031 * dust[sl] - 0.31 * speck + 0.35 * gauss((t - 109) / 3)
            clay = (t < 23) | (t > 119)
            colour = np.where(clay[:, :, None], (0.57, 0.366, 0.195), palette[c])
            rgb[sl] = colour * value[:, :, None] + slip[:, :, None] * (0.39, 0.32, 0.17)
            height[sl] = (
                0.18 * np.sin(t * 1.32)
                + 0.14 * cloud[sl]
                + 0.31 * slip
                + 0.061 * dust[sl]
                - 0.61 * speck
                + 0.18 * clay * fine[sl]
            )
            rough[sl] = 0.248 + 0.036 * cloud[sl] + 0.052 * slip + 0.39 * clay
            ao[sl] = 1 - 0.16 * speck - 0.29 * gauss((t - 11) / 11) - 0.29 * gauss((t - 117) / 4)
    yield 'BC', rgb
    dy, dx = np.gradient(height)
    normal = np.stack((-0.55 * dx, -0.55 * dy, np.ones_like(x)), axis=2)
    yield 'N', 0.5 + 0.5 * normal / np.linalg.norm(normal, axis=2, keepdims=True)
    yield 'ORM', np.stack((ao, rough, metal), axis=2)


def generate(root):
    (root / 'Textures').mkdir(exist_ok=True)
    for k, s in samples():
        img = bpy.data.images.new('Joinery_' + k, SIZE, SIZE, alpha=False, float_buffer=False)
        img.colorspace_settings.name = 'Non-Color'
        rgba = np.ones((SIZE, SIZE, 4), dtype='f')
        rgba[:, :, :3] = np.clip(s, 0, 1)
        img.pixels.foreach_set(rgba.ravel())
        img.file_format = 'PNG'
        img.filepath_raw = str(root / MAPS[k])
        img.save()
        bpy.data.images.remove(img)
