"""_raw/*.png (item_icons_render.py) and the game's own fire flipbooks -> T_Item_<name>.png, 256 px with straight alpha.
  python3 item_icons_finish.py [sheet.png]"""
import sys
from pathlib import Path

import numpy as np
from PIL import Image, ImageFilter

HERE = Path(__file__).resolve().parent
ART = HERE.parents[1]
FX = HERE.parent / 'FableF/missile_fx'
SIZE = 512
NAMES = ('fst', 'sw1', 'sw2', 'sw3', 'b1', 'b2', 'b3', 'axe', 'bom', 'eli', 'nut', 'pig', 'bt', 'fb', 'sfb', 'ice', 'p1')


def raw(name):
    return Image.open(HERE / '_raw' / (name + '.png')).convert('RGBA')


def frame(path, n, cols):
    im = Image.open(path).convert('RGBA')
    w = im.width // cols
    return im.crop((n % cols * w, n // cols * w, n % cols * w + w, n // cols * w + w))


def boxed(im, fill=.96):
    im = im.crop(im.getchannel('A').point(lambda a: 255 if a > 14 else 0).getbbox())
    k = SIZE * fill / max(im.size)
    im = im.resize((round(im.width * k), round(im.height * k)), Image.LANCZOS)
    out = Image.new('RGBA', (SIZE, SIZE))
    out.alpha_composite(im, ((SIZE - im.width) // 2, (SIZE - im.height) // 2))
    return out


def graded(im, gain=(1, 1, 1), alpha=1.):
    a = np.asarray(im).astype(float)
    a[..., :3] *= gain
    a[..., 3] *= alpha
    return Image.fromarray(np.clip(a, 0, 255).astype('uint8'))


def glow(centre, radius, colour, strength):
    y, x = np.mgrid[:SIZE, :SIZE]
    d = np.hypot(x - centre[0], y - centre[1]) / radius
    a = np.zeros((SIZE, SIZE, 4))
    a[..., :3] = colour
    a[..., 3] = 255 * strength * np.clip(1 - d, 0, 1) ** 2.2
    return Image.fromarray(a.astype('uint8'))


def halo(im, colour, radius, strength):
    a = im.getchannel('A').filter(ImageFilter.GaussianBlur(radius)).point(lambda v: min(255, int(v * strength)))
    out = Image.new('RGBA', im.size, colour + (0,))
    out.putalpha(a)
    out.alpha_composite(im)
    return out


def make(name):
    if name == 'fb':
        return boxed(frame(FX / 'Fireball_Back/T_FX_Fireball_Back_Flipbook.png', 13, 6))
    if name == 'sfb':       # the comet of 437/2: its head at the lower left
        comet = frame(ART / 'VFX/Textures/T_VFX_Fireball_Core_4x4.png', 8, 4)
        return graded(boxed(comet.rotate(180 + 38, Image.BICUBIC, expand=True)), (1.0, .80, .72))
    if name == 'b3':        # the wooden bow with its arrow on fire
        im = raw('b1')
        trail = Image.open(ART / 'VFX/Textures/T_VFX_Fireball_Trail.png').convert('RGBA')
        trail = trail.resize((600, 190), Image.LANCZOS)
        a = np.asarray(trail).astype(float)
        t = np.linspace(0, 1, 600)
        a[..., 3] *= np.clip(t / .16, 0, 1) * np.clip((1 - t) / .22, 0, 1)
        layer = Image.new('RGBA', (SIZE, SIZE))
        flame = Image.fromarray(a.astype('uint8')).rotate(45, Image.BICUBIC, expand=True)
        layer.alpha_composite(flame.crop((0, 0, flame.width, flame.height)).resize((SIZE - 60, SIZE - 60)), (60, 0))
        im.alpha_composite(graded(layer, alpha=.93))
        return im
    im = raw(name)
    if name == 'bom':       # the lit end of the fuse
        im = Image.new('RGBA', im.size)
        im.alpha_composite(raw(name).resize((440, 440), Image.LANCZOS), (8, SIZE - 440 - 4))
        ys, xs = np.nonzero(np.asarray(im.getchannel('A')) > 60)
        end = (float(xs[ys < ys.min() + 30].max()), float(ys.min() + 8))
        im.alpha_composite(glow(end, 96, (255, 140, 30), .8))
        im.alpha_composite(glow(end, 46, (255, 240, 190), 1.))
        return im
    if name == 'sw3':       # 1997 draws it shining
        return halo(boxed(im, .88), (255, 236, 170), 16, 1.25)
    return im


if __name__ == '__main__':
    done = []
    for name in NAMES:
        im = make(name).resize((256, 256), Image.LANCZOS)
        im.save(HERE / f'T_Item_{name}.png', optimize=True)
        done.append(im)
    if len(sys.argv) > 1:
        sheet = Image.new('RGBA', (9 * 200, 2 * 260), (40, 40, 50, 255))
        for i, im in enumerate(done):
            sheet.alpha_composite(im.resize((190, 190), Image.LANCZOS), (i % 9 * 200, i // 9 * 260))
            sheet.alpha_composite(im.resize((40, 40), Image.LANCZOS), (i % 9 * 200 + 75, i // 9 * 260 + 205))
        sheet.save(sys.argv[1])
