"""The blue gnome (1997 pictures 571-579, people/gnome/blue: the wizard of the Snow Castle, sc-end.c / sc-wiz.c): a twin of
NPC/Gnome in his own colours. Writes NPC/GnomeBlue/Textures/T_GnomeBlue_PR_Outfit_BC.png and the row `GnomeBlue` of
NPC/variants.json (only that row; npc_variants.py calls row() so a full run keeps it).

1997: a steel-blue pointed hat with gold stars and a pale band at the brim, a navy cloak near black, tan sleeves where the
purple gnome's are yellow, reddish boots, the same grey beard. The outfit map is the purple gnome's (same UVs):
  - the indigo cloth of the hat (NPC/Gnome/cfg/mantle_uv.json: the hat's UV faces) turns steel blue, the rest of it navy;
  - the yellow of the sleeves and the trim turns to a tan linen; on the hat it stays gold;
  - gold five-pointed stars are painted on the hat (the base has pale specks only), kept clear of the UV seams;
  - the leather turns a shade redder.

    python3 -I gnome_blue.py        then  DINK_NPC_VARIANT=GnomeBlue DINK_PHOTOREAL_ONLY=npcs Scripts/import_photoreal_art.sh
"""
import json
import math
import numpy as np
from pathlib import Path
from PIL import Image, ImageDraw, ImageFilter

CHARS = Path(__file__).resolve().parent.parent; NPC = CHARS / 'NPC'; BASE = NPC / 'Gnome'
NAME = 'GnomeBlue'; S = 2048
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
HAT, CLOAK, SLEEVE, GOLD = (0.10, 0.175, 0.345), (0.030, 0.045, 0.105), (0.50, 0.33, 0.19), (0.95, 0.66, 0.12)


def hat_mask():
    mask = Image.new('L', (S, S), 0); d = ImageDraw.Draw(mask)
    for poly in json.loads((BASE / 'cfg/mantle_uv.json').read_text()):
        d.polygon([(u * S, (1 - v) * S) for u, v in poly], fill=255, outline=255)
    return mask


def star(d, cx, cy, r, rot, fill):
    pts = []
    for k in range(10):
        a = rot + k * math.pi / 5; rr = r if k % 2 == 0 else r * 0.42
        pts.append((cx + rr * math.sin(a), cy - rr * math.cos(a)))
    d.polygon(pts, fill=fill)


def paint():
    a = np.asarray(Image.open(BASE / 'Textures/T_Gnome_PR_Outfit_BC.png').convert('RGB').resize((S, S), Image.LANCZOS), np.float32) / 255.0
    r, g, b = a[..., 0], a[..., 1], a[..., 2]; lum = (a @ LUMA)[..., None]
    hm = hat_mask(); hat = np.asarray(hm.filter(ImageFilter.MaxFilter(9)), np.float32) / 255.0 > 0.5
    indigo = np.clip((b - np.maximum(r, g) - 0.03) * 9.0, 0, 1)[..., None]
    yellow = (np.clip((np.minimum(r, g) - b - 0.22) * 6.0, 0, 1) * np.clip((g - r * 0.62) * 8.0, 0, 1))[..., None]
    leather = (np.clip((r - b - 0.06) * 8.0, 0, 1) * np.clip((r - g - 0.03) * 12.0, 0, 1))[..., None] * (1 - yellow)
    shade = np.clip(lum / max(float(np.median(lum[indigo[..., 0] > 0.5])), 1e-3), 0.25, 2.2)       # the cloth's own folds and occlusion
    cloth = np.where(hat[..., None], np.array(HAT, np.float32), np.array(CLOAK, np.float32)) * shade
    out = a * (1 - indigo) + cloth * indigo
    ys = np.clip(lum / max(float(np.median(lum[yellow[..., 0] > 0.5])), 1e-3), 0.3, 1.5)
    tan = np.array(SLEEVE, np.float32) * ys
    out = np.where(hat[..., None], out, out * (1 - yellow) + tan * yellow)
    red = a * np.array([0.90, 0.62, 0.50], np.float32)                                                # russet leather (1997: red-brown boots)
    out = out * (1 - leather) + red * leather
    # stars on the hat: gold, a darker worn edge, never across a seam of the hat's UV islands
    inner = np.asarray(hm.filter(ImageFilter.MinFilter(31)), np.uint8) > 127
    rng = np.random.default_rng(571); ys_, xs_ = np.nonzero(inner); order = rng.permutation(len(xs_)); placed = []
    layer = Image.new('RGBA', (S, S), (0, 0, 0, 0)); d = ImageDraw.Draw(layer)
    for i in order:
        x, y = int(xs_[i]), int(ys_[i])
        if all((x - px) ** 2 + (y - py) ** 2 > 62 ** 2 for px, py in placed):
            placed.append((x, y)); rad = float(rng.uniform(9.5, 14.0)); rot = float(rng.uniform(0, 2 * math.pi))
            star(d, x, y, rad + 1.6, rot, (120, 78, 16, 255)); star(d, x, y, rad, rot, tuple(int(c * 255) for c in GOLD) + (255,))
        if len(placed) >= 90:
            break
    L4 = np.asarray(layer.filter(ImageFilter.GaussianBlur(0.7)), np.float32) / 255.0
    weave = np.clip(shade, 0.7, 1.25)                                                                 # the thread of the cloth shows through the embroidery
    out = out * (1 - L4[..., 3:4]) + L4[..., :3] * weave * L4[..., 3:4]
    dst = NPC / NAME / 'Textures' / f'T_{NAME}_PR_Outfit_BC.png'; dst.parent.mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(dst, optimize=True)
    print('gnome_blue', dst.name, 'hat texels', int(hat.sum()), 'stars', len(placed))
    return dst


def row():
    rel = f'{NAME}/Textures/T_{NAME}_PR_Outfit_BC.png'
    return {'base': 'NPC/Gnome', 'base_asset': 'SK_Gnome_Photoreal', 'animation_set': 'NpcM', 'families': [],
            'what': 'the blue gnome of pictures 571-579 (people/gnome/blue): the wizard of the Snow Castle, made by sc-end.c; steel-blue hat with gold stars, navy cloak, tan sleeves',
            'placement_scale': 0.536,
            'materials': {'MI_Gnome_PR_Outfit': {'textures': {'BC': rel}}, 'MI_Gnome_PR_Gear': {'textures': {'BC': rel}}},
            'walk_bases': [570], 'build': 'Characters/Tools/gnome_blue.py'}


if __name__ == '__main__':
    paint()
    path = NPC / 'variants.json'; data = json.loads(path.read_text())      # read at the last moment: other tools write this file
    data['variants'][NAME] = row(); path.write_text(json.dumps(data, indent=1) + '\n'); print('variants', len(data['variants']))
