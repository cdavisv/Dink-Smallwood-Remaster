#!/usr/bin/env python3
"""What the game draws the slimes with: T_Slime_<Colour>_Opaque_BC.png and T_Slime_<Colour>_Glow.png.

The bake (slime.py) carries the see-through share of the gel in the alpha of T_Slime_<Colour>_BC; the game draws the gel solid
with the subsurface shading model instead. Opaque_BC is the baked colour without that alpha. Glow is the subsurface colour: the
light that comes through the body, the lit gel colour where the gel is clear, dark where grit, soil and spots stop it.
Pure Python (Pillow, numpy); no Blender. Until 30 Dec 2026 this file recoloured a pale bake.

usage: python3 -I slime_opaque.py
"""
from pathlib import Path

import numpy as np
from PIL import Image

TEX = Path(__file__).resolve().parents[1] / 'Slime' / 'Textures'
GLOW = {'Blue': (.0045, .0095, .036), 'Green': (.034, .024, .0014), 'Red': (.032, .0040, .0018)}      # linear; the engine adds it to the lit colour (ten times as much drew them as boiled sweets)


def main():
    for colour, glow in GLOW.items():
        im = np.asarray(Image.open(TEX / f'T_Slime_{colour}_BC.png').convert('RGBA'), dtype=np.float32) / 255.0
        Image.fromarray((im[..., :3] * 255 + .5).astype(np.uint8)).save(TEX / f'T_Slime_{colour}_Opaque_BC.png')
        lin = np.array(glow, np.float32) * (1 - .92 * im[..., 3:4])
        srgb = np.where(lin <= .0031308, lin * 12.92, 1.055 * np.clip(lin, 1e-6, 1) ** (1 / 2.4) - .055)
        Image.fromarray((srgb * 255 + .5).astype(np.uint8)).resize((1024, 1024), Image.LANCZOS).save(TEX / f'T_Slime_{colour}_Glow.png')
        print(colour, 'mean', [round(float(v), 3) for v in im[..., :3].reshape(-1, 3).mean(axis=0)])


if __name__ == '__main__':
    main()
