"""Draw the wanted man's face into the portrait box of T_Notice_Wanted_PR_BC.png (23 Dec 2026).
python3 -I draw_face.py <clean BC.png> <out BC.png>

The first bake printed a blank head-and-shoulders silhouette; the 1997 poster (sprite 462 frame 2) shows a face. This
draws a woodcut portrait in the sheet's own ink over the hatched box: a hooded man with a broken nose, heavy brows, a
scar and a stubbled jaw. The texture is stored upside down (V flipped), the printed face on the right half and its
show-through on the left: the drawing is made upright at 4x, flipped, and pasted into both boxes (the left one faint)."""
import sys
from PIL import Image, ImageDraw, ImageFilter, ImageChops

src, dst = sys.argv[1:3]
K = 4
W, H = 276 * K, 328 * K
INK = (58, 48, 38)
PAPER = (203, 186, 148)
im = Image.new('L', (W, H), 0)          # ink coverage
d = ImageDraw.Draw(im)


def P(x, y):
    return (x * W / 100.0, y * H / 100.0)


def line(pts, w=1.0, fill=255):
    d.line([P(*p) for p in pts], fill=fill, width=int(w * K * 1.6), joint='curve')


def blob(pts, fill=255):
    d.polygon([P(*p) for p in pts], fill=fill)


# background: diagonal hatching, as the old box had
for k in range(-100, 100, 3):
    line([(k, 0), (k + 100, 100)], 0.35, 120)
# shoulders and cloak
blob([(4, 100), (8, 86), (22, 78), (38, 74), (62, 74), (78, 78), (92, 86), (96, 100)])
# neck
blob([(40, 62), (60, 62), (62, 78), (38, 78)], 0)
line([(40, 62), (38, 77)], 1.1); line([(60, 62), (62, 77)], 1.1)
for x in (44, 48, 52, 56):
    line([(x, 68), (x + 1, 76)], 0.4, 170)
# hood (dark) behind the head
blob([(50, 4), (30, 8), (18, 22), (15, 44), (20, 62), (30, 72), (40, 66), (60, 66), (70, 72), (80, 62), (85, 44), (82, 22), (70, 8)])
# face (paper) with a heavy jaw
face = [(50, 14), (38, 16), (30, 24), (28, 38), (30, 50), (35, 60), (43, 66), (50, 67.5), (57, 66), (65, 60), (70, 50), (72, 38), (70, 24), (62, 16)]
blob(face, 0)
d.line([P(*p) for p in face + [face[0]]], fill=255, width=int(1.2 * K * 1.6))
# hood's shadow across the brow
blob([(31, 23), (38, 17), (50, 15), (62, 17), (69, 23), (66, 27), (58, 24), (50, 23.5), (42, 24), (34, 27)], 235)
# brows, drawn down to a scowl
blob([(33, 33), (46, 35.5), (46.5, 38), (33, 35.5)]); blob([(67, 33), (54, 35.5), (53.5, 38), (67, 35.5)])
# eyes: lids, iris, bag
for sx in (-1, 1):
    cx = 50 + sx * 10.5
    line([(cx - 5, 41), (cx - 1.5, 39.4), (cx + 2.5, 39.6), (cx + 5, 41.2)], 0.9)
    line([(cx - 4.5, 41.6), (cx, 43), (cx + 4.5, 41.8)], 0.5)
    d.ellipse([P(cx - 1.7, 39.6), P(cx + 1.7, 43)], fill=255)
    d.ellipse([P(cx - 0.2, 40.2), P(cx + 0.6, 41)], fill=0)
    line([(cx - 4, 44.6), (cx, 45.6), (cx + 4, 44.6)], 0.4, 170)
# broken nose
line([(48.6, 38), (47.6, 44), (49.2, 48), (46.2, 52.4), (48.4, 53.6), (50.4, 53), (53, 53.8), (54.6, 52.2), (53, 49)], 0.9)
blob([(46.8, 52.2), (48.4, 51.6), (49, 53), (47.6, 53.4)]); blob([(52, 52.4), (53.6, 51.8), (54, 53), (52.6, 53.4)])
# scar from the left brow across the cheek
line([(36, 30), (38, 40), (37, 50), (40, 56)], 0.55)
for y in (34, 39, 44, 49, 53):
    line([(35.6 + (y - 30) * 0.08, y), (39.6 + (y - 30) * 0.08, y + 0.8)], 0.35)
# mouth turned down, lower lip, chin
line([(42, 59.2), (45, 58.2), (50, 58.6), (55, 58.2), (58, 59.4)], 1.0)
line([(46, 61), (50, 61.6), (54, 61)], 0.5, 200)
line([(47, 65), (50, 65.6), (53, 65)], 0.4, 170)
# cheek lines and stubble
line([(40, 50), (41.4, 55), (41, 58)], 0.45, 190); line([(60, 50), (58.6, 55), (59, 58)], 0.45, 190)
import random
rng = random.Random(7)
for _ in range(420):
    x = rng.uniform(31, 69); y = rng.uniform(52, 67)
    if abs(x - 50) < 7 and 56 < y < 60:
        continue
    if abs(x - 50) > 19 - max(0, y - 58) * 1.3:
        continue
    line([(x, y), (x + rng.uniform(-0.5, 0.5), y + rng.uniform(0.9, 1.7))], 0.28, 220)
# shading under the hood on one side (hatch)
for k in range(7):
    line([(64.5 + k * 0.5, 29 + k * 2.6), (68.8, 30.5 + k * 3.0)], 0.25, 150)
# ear ring glint and hood fold lines
line([(22, 30), (19, 46), (23, 60)], 0.5, 0); line([(78, 30), (81, 46), (77, 60)], 0.5, 0)
# cloak clasp and folds
line([(30, 82), (26, 100)], 0.5, 0); line([(70, 82), (74, 100)], 0.5, 0); line([(44, 80), (50, 86), (56, 80)], 0.6, 0)
d.ellipse([P(47.5, 83.5), P(52.5, 88.5)], fill=0); d.ellipse([P(48.6, 84.6), P(51.4, 87.4)], fill=255)
# frame of the box
d.rectangle([0, 0, W - 1, H - 1], outline=255, width=int(1.3 * K * 1.6))
im = im.resize((276, 328), Image.LANCZOS).filter(ImageFilter.GaussianBlur(0.45))
# printing is never even: break the ink a little
noise = Image.effect_noise((276, 328), 26).filter(ImageFilter.GaussianBlur(0.8))
im = ImageChops.multiply(im, noise.point(lambda v: min(255, int(150 + v * 0.75))))

tex = Image.open(src).convert('RGBA')
alpha = tex.getchannel('A')
rgb = tex.convert('RGB')
for x0, strength, mirror in ((630, 0.92, False), (116, 0.92, True)):
    box = (x0, 618, x0 + 276, 618 + 328)
    # the sheet's own tone: the strip of bare paper beside the box, stretched over it and blurred (the old print is dark)
    paper = rgb.crop((x0 - 34, 618, x0 - 10, 618 + 328)).resize((276, 328), Image.BILINEAR).filter(ImageFilter.GaussianBlur(6))
    patch = Image.composite(Image.new('RGB', (276, 328), INK), paper, im.point(lambda v: int(v * strength)))
    patch = patch.transpose(Image.FLIP_TOP_BOTTOM)
    if mirror:
        patch = patch.transpose(Image.FLIP_LEFT_RIGHT)
    rgb.paste(patch, box)
out = rgb.convert('RGBA'); out.putalpha(alpha)
out.save(dst)
print('face drawn', dst)
