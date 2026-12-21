"""Generate the shared hand-tool PBR strips. Run with regular Python and NumPy."""

from pathlib import Path

import numpy as np
from PIL import Image

SIZE = 1024
ROOT = Path(__file__).resolve().parent


def ramp(x, a, b):
    f = np.clip((x - a) / (b - a), 0, 1)
    return f * f * (3 - 2 * f)


def paint():
    rng = np.random.default_rng(44023)
    y, x = np.mgrid[:SIZE, :SIZE].astype(np.float32)

    def noise(s, t=None):
        cells = (round(SIZE / (t or s)), round(SIZE / s))
        z = rng.standard_normal(cells, dtype=np.float32)
        return np.asarray(Image.fromarray(z).resize((SIZE, SIZE), Image.Resampling.BICUBIC))

    # Ash. Fibres run along U. Wide, meandering growth rings open into
    # fine striations at the sides. Dark sweat stains collect near the heel.
    cloud = noise(61)
    fine = noise(1)
    grit = noise(3)
    wave = noise(119, 23)
    bands = y + 5 * np.sin(0.017 * x + y * 0.025) + 3 * wave + 0.42 * noise(26, 4)
    phase = bands * 0.58 + 0.5 * noise(114, 12)
    ring = ramp(np.sin(phase), 0.18, 1) ** 2
    pores = ramp(noise(6, 1), 0.94, 1.85)
    polish = np.exp(-(((x - 155) / 97) ** 2))
    sap = (
        11 * wave
        + 7 * noise(36, 2)
        + 6 * fine
        + 9 * cloud
        + 6 * np.cos(phase)
        - 38 * ring
        - 33 * pores
        - 18 * polish
    )
    colour = np.array([131, 86, 50]) + sap[..., None] * [1, 0.88, 0.64]
    rough = 0.56 + 0.05 * ring + 0.035 * grit - 0.15 * polish
    height = 0.034 * fine + 0.036 * noise(17, 1) - 0.095 * pores - 0.046 * ring
    metal = np.zeros_like(x)
    ao = 1 - 0.14 * pores
    # Cut ends (left) and waxed leather (right).
    end = (y >= 166) & (x < 292)
    rings = np.hypot(x - 24, y * 1.24 - 317) + 2 * grit * 0.2 + 1.9 * noise(26)
    lines = ramp(np.sin(0.69 * rings), 0.41, 1)
    colour[end] = np.array([114, 72, 37]) + (9 * fine + 10 * cloud - 31 * lines)[end, None]
    height[end] = (0.057 * fine - 0.072 * lines)[end]
    leather = (y >= 166) & (x >= 292)
    creases = ramp(noise(5) + 0.25 * grit, 0.72, 1.86)
    colour[leather] = (
        np.array([90, 44, 23]) + (9 * grit + 7 * fine + 11 * cloud - 14 * creases)[leather, None]
    )
    height[leather] = (0.03 * fine + 0.053 * grit - 0.10 * creases)[leather]
    rough[leather] = (0.52 + 0.05 * cloud + 0.04 * fine)[leather]
    # Forged faces. Shallow hammer marks, dark pits and local oxide.
    # The bright bevel at the right has longitudinal grinding scratches.
    iron = y >= 314
    hammer = noise(18)
    oxide = ramp(0.77 * noise(32) + 0.52 * noise(11) + 0.29 * grit + 0.15 * fine, 1.05, 2)
    pits = ramp(0.67 * fine + 0.5 * grit + 0.32 * hammer, 1.32, 2.27)
    bevel = ramp(x + 3 * noise(16) + fine * 1.6, 896, 909)
    polished = np.maximum(bevel, 0.57 * ramp(y, 853, 904))
    grind = noise(18, 1)
    patina = 6 * cloud + 8 * hammer + 7 * grit + 5 * fine - 28 * pits
    grey = np.array([82, 87, 91]) + patina[..., None]
    steel = grey + (np.array([94, 96, 98]) + (10 * grind - 12 * cloud)[..., None]) * polished[..., None]
    rust = np.array([121, 64, 31]) + (13 * grit + 10 * fine)[..., None]
    oxide *= 0.78 * (1 - polished)
    colour[iron] = (steel + (rust - steel) * oxide[..., None])[iron]
    metal[iron] = (0.78 + 0.20 * polished - 0.74 * oxide - 0.2 * pits)[iron]
    rough[iron] = (0.49 + 0.035 * cloud + 0.046 * grit + 0.14 * oxide - 0.20 * polished)[iron]
    height[iron] = (
        (0.26 * hammer + 0.063 * grit + 0.023 * fine - 0.185 * pits) * (1 - 0.85 * polished)
        + 0.027 * grind * polished
    )[iron]
    ao[iron] = (1 - 0.31 * pits - 0.09 * oxide)[iron]

    # OpenGL tangent normal. Image rows grow opposite V.
    dy, dx = np.gradient(height)
    normals = np.stack((-dx, dy, np.ones_like(x)), axis=-1)

    # Supersample the three maps on the same grid, then normalize after filtering.
    def half(a):
        return np.stack(
            [
                np.array(
                    Image.fromarray(c.astype(np.float32)).resize(
                        (SIZE // 2, SIZE // 2), Image.Resampling.LANCZOS
                    )
                )
                for c in a.transpose(2, 0, 1)
            ],
            axis=-1,
        )

    colour = half(colour)
    normals = half(normals)
    normals /= np.linalg.norm(normals, axis=2, keepdims=True)
    return {
        'BC': colour,
        'N': 127.5 * (1 + normals),
        'ORM': 255 * half(np.stack((ao, rough, metal), axis=-1)),
    }


if __name__ == '__main__':
    for suffix, data in paint().items():
        target = ROOT / 'Textures' / f'T_S440_HandTools_{suffix}.png'
        Image.fromarray(np.clip(np.rint(data), 0, 255).astype(np.uint8)).save(target)
