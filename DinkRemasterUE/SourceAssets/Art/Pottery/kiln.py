"""Procedural shared surfaces for wheel-thrown ceramics and chased table metal.

UV rows run from the turned foot through the shoulder to the inner bowl.
The top fifth belongs to metal. All colours use the same normal and ORM data.
"""

import bpy
import numpy as np

SIZE = 1024
MAPS = {k: 'Textures/T_Kiln_Wheel_' + k + '.png' for k in ('BC', 'N', 'ORM')}
# Linear reflectance multipliers on a warm, lightly speckled ground.
TINTS = {
    'Cream': (1.0, 0.94, 0.79),
    'Celadon': (0.34, 0.57, 0.31),
    'Honey': (0.87, 0.42, 0.17),
    'Cobalt': (0.096, 0.25, 0.53),
    'Oxblood': (0.5, 0.065, 0.041),
    'Plum': (0.31, 0.076, 0.27),
    'Sage': (0.19, 0.29, 0.088),
    'Slate': (0.15, 0.23, 0.265),
    'Pewter': (0.71, 0.79, 0.83),
    'Brass': (1.0, 0.62, 0.195),
}


def name(key):
    return 'MI_Kiln_' + key


def surface():
    rng = np.random.default_rng(448)
    y, x = np.mgrid[:SIZE, :SIZE] / SIZE

    def noise(w, h):
        # Cylindrical value noise. U always joins, even along fine throwing lines.
        grid = rng.normal(size=(h + 1, w))
        u, v = x * w, y * h
        i, j = u.astype(int), v.astype(int)
        a, b = u - i, v - j
        a, b = a * a * (3 - 2 * a), b * b * (3 - 2 * b)
        return (grid[j, i] * (1 - a) + grid[j, (i + 1) % w] * a) * (1 - b) + (
            grid[j + 1, i] * (1 - a) + grid[j + 1, (i + 1) % w] * a
        ) * b

    def gate(d, width=0.0014):
        s = np.clip(d / width + 0.5, 0, 1)
        return s * s * (3 - 2 * s)

    tau = 2 * np.pi
    dust = rng.normal(size=x.shape)
    fine = noise(395, 421)
    oxide = noise(62, 86)
    kiln = noise(11, 9) + 0.6 * noise(31, 28) + 0.42 * oxide + 0.18 * fine
    warp = 0.001 * noise(5, 5) + 0.0005 * noise(12, 11)
    v = y + warp
    metal = gate(y - 0.8)
    foot = 1 - gate(v - 0.068 - 0.002 * noise(25, 9) - 0.0008 * fine)
    pit = gate(dust + fine * 0.57 + 0.34 * oxide - 2.76, 0.75)
    wheel = np.sin(tau * (104 * v + 0.08 * noise(7, 43))) + 0.5 * np.sin(tau * 179 * v) + noise(2, 146)
    lip = np.exp(-(((v - 0.467) / 0.009) ** 2))
    slip = np.zeros_like(v)
    cut = np.zeros_like(v)
    # Paired comb lines around the foot, shoulder and lip and fine bands on the inside.
    for level in (
        0.089,
        0.098,
        0.316,
        0.324,
        0.375,
        0.383,
        0.439,
        0.456,
        0.511,
        0.538,
        0.546,
        0.835,
        0.849,
        0.931,
        0.945,
        0.968,
    ):
        dist = v - level
        cut += np.exp(-((dist / 0.0019) ** 2))
        slip += np.exp(-(((dist + 0.003) / 0.0018) ** 2))
    wave = v - 0.35 - 0.014 * np.sin(tau * 14 * x + 0.1 * kiln)
    slip += np.exp(-((wave / 0.0036) ** 2))
    cut += 0.65 * np.exp(-(((wave - 0.004) / 0.002) ** 2))
    spots = np.sin(14 * tau * x)
    slip += gate(1 - (np.cos(14 * tau * x) * 2.8) ** 2 - ((v - 0.35 + 0.009 * spots) / 0.004) ** 2, 0.48)
    slip *= np.clip(0.84 + 0.12 * oxide + 0.10 * fine, 0, 1)
    grain = 0.6 * fine + 0.4 * dust
    h = 0.14 * wheel + 0.047 * grain + 0.25 * kiln - 0.52 * pit - 0.61 * cut + 0.12 * slip
    h += metal * (0.16 * noise(75, 17) + 0.11 * noise(4, 310))
    dx = np.roll(h, -1, axis=1) - np.roll(h, 1, axis=1)
    dy = np.roll(h, -1, axis=0) - np.roll(h, 1, axis=0)
    normals = np.stack((-0.25 * dx, -0.25 * dy, np.ones_like(dx)), axis=-1)
    normals /= np.linalg.norm(normals, axis=-1, keepdims=True)
    rough = (
        0.315
        + 0.032 * kiln
        + 0.018 * grain
        + 0.075 * pit
        + 0.16 * cut
        + 0.052 * slip
        + 0.35 * foot
        + 0.055 * metal
    )
    occlusion = 1 - 0.094 * cut - 0.19 * pit - 0.25 * gate(y - 0.59, 0.18) * (1 - metal) - 0.13 * foot
    val = (
        0.61
        + 0.044 * kiln
        + 0.018 * grain
        + 0.009 * wheel
        - 0.25 * pit
        - 0.185 * cut
        + 0.22 * slip
        + 0.11 * lip
        + 0.25 * metal
        - 0.065 * foot
    )
    yield 'BC', np.stack((val + 0.05 * foot, val * 0.955 - 0.07 * foot, val * 0.88 - 0.146 * foot), axis=-1)
    yield 'N', 0.5 + 0.5 * normals
    yield 'ORM', np.stack((occlusion, rough, metal * 0.94), axis=-1)


def generate(root):
    (root / 'Textures').mkdir(exist_ok=True)
    for channel, samples in surface():
        img = bpy.data.images.new('Kiln_' + channel, SIZE, SIZE, alpha=False, float_buffer=False)
        img.colorspace_settings.name = 'Non-Color'
        rgba = np.ones((SIZE, SIZE, 4), dtype=np.float32)
        rgba[:, :, :3] = np.clip(samples, 0, 1)
        img.pixels.foreach_set(rgba.ravel())
        img.file_format = 'PNG'
        img.filepath_raw = str(root / MAPS[channel])
        img.save()
        bpy.data.images.remove(img)
