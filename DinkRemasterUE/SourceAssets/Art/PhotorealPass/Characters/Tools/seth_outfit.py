"""Seth's outfit maps (NPC/Seth/Textures/T_Seth_PR_Outfit_BC/N/ORM) from the hero's baked outfit set.

The 1997 pictures (pose, seth1w-9w) show a dark red jerkin over sleeves and a collar of speckled slate blue, which reads
as a mail shirt, and dark blue-grey trousers. The hero's leather jerkin is turned dark red, his olive trousers slate
blue, and his linen shirt becomes riveted mail: rings in the colour map, the normal map and the roughness / metal map
(the hero's cloth folds stay underneath).

    python3 -I seth_outfit.py [ring pitch in texels, default 26]"""
import sys
import numpy as np
from pathlib import Path
from PIL import Image, ImageFilter
Image.MAX_IMAGE_PIXELS = None
CHARS = Path(__file__).resolve().parent.parent
SRC = CHARS / 'Dink/Textures'; DST = CHARS / 'NPC/Seth/Textures'
PITCH = float(sys.argv[1]) if len(sys.argv) > 1 else 26.0      # 28 Dec 2026: at 18 the rings were finer than the picture and the sleeves read as blue denim
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
JERKIN, TROUSERS = (0.44, 0.038, 0.042), (0.085, 0.125, 0.165)
MAIL_HI, MAIL_GAP = np.array([0.44, 0.475, 0.53], np.float32), np.array([0.020, 0.022, 0.027], np.float32)


def load(name):
    return np.asarray(Image.open(SRC / name).convert('RGB'), np.float32) / 255.0


def is_leather(a): return (a[..., 0] - a[..., 2] - 0.06) * 10.0 * (a[..., 0] > a[..., 1] + 0.015)       # the hero's brown jerkin
def is_olive(a): return (np.minimum(a[..., 0], a[..., 1]) - a[..., 2] - 0.05) * 10.0 * (a[..., 1] > a[..., 0] - 0.05)   # his trousers
def is_shirt(a): return (a[..., 2] - a[..., 0] - 0.04) * 10.0                                          # his blue shirt


def rings(size, pitch):
    """Height 0..1 of four-in-one mail: every ring passes through two of the row above and two of the row below; the rows lean by
    turns to the left and to the right, so one half of each ring lies over its neighbours and the other half under them. Drawn on
    one repeat (two rows, whole texels) and tiled over the map (28 Dec 2026; two flat lattices of touching rings read as crochet)."""
    pu, pv = int(round(pitch)), int(round(pitch * .84)); y, x = np.mgrid[0:pv, 0:pu].astype(np.float32); h = np.zeros((pv, pu), np.float32)
    ro, wire = pu * .60, pu * .115
    for j in range(-3, 5):
        lean = 1.0 if j % 2 else -1.0; cy = j * pv / 2.0
        for i in range(-2, 4):
            dx = x - (i + .5 * (j % 2)) * pu; dy = (y - cy) * 1.12; r = np.hypot(dx, dy); t = (r - ro) / wire
            up = .5 + .5 * lean * dx / ro * .9 + .06 * np.sin(np.arctan2(dy, dx) * 2)      # the lean: one side of the ring high, the other low
            h = np.maximum(h, np.where(np.abs(t) < 1, .18 + .52 * np.clip(up, 0, 1) + .30 * np.sqrt(np.clip(1 - t * t, 0, 1)), 0))
    n = size // min(pu, pv) + 2
    return np.clip(np.tile(h, (n, n))[:size, :size] / h.max(), 0.0, 1.0)


bc = load('T_Dink_PR_Outfit_BC.png'); size = bc.shape[0]
lum = (bc @ LUMA)[..., None]
out = bc.copy()
for pick, target, gain in ((is_leather, JERKIN, 3.3), (is_olive, TROUSERS, 3.8)):
    m = np.clip(pick(bc), 0, 1)[..., None]
    out = out * (1 - m) + m * (bc * 0.12 + 0.88 * np.clip(lum * gain, 0, 0.8) * np.array(target, np.float32))
mail = np.clip(is_shirt(bc), 0, 1)
def _soft(m, f): return np.asarray(Image.fromarray((m * 255).astype(np.uint8)).filter(f), np.float32) / 255
mail = np.maximum(mail, _soft(_soft(mail, ImageFilter.MaxFilter(17)), ImageFilter.MinFilter(17)))      # the shirt's pale thread and its lining lay on the mail as cream scraps: closed over
h = rings(size, PITCH)
rng = np.random.default_rng(580)
shade = np.clip(lum[..., 0] / max(float(lum[mail > 0.5].mean()), 1e-3), 0.45, 1.5)           # the shirt's baked folds and occlusion stay
steel = (MAIL_GAP[None, None, :] + (MAIL_HI - MAIL_GAP)[None, None, :] * (h ** 1.3)[..., None]) * shade[..., None]
steel *= (1.0 + rng.normal(0, 0.035, (size, size)).astype(np.float32))[..., None]
out = out * (1 - mail[..., None]) + steel * mail[..., None]
DST.mkdir(parents=True, exist_ok=True)
Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(DST / 'T_Seth_PR_Outfit_BC.png', optimize=True)

n = load('T_Dink_PR_Outfit_N.png') * 2.0 - 1.0            # OpenGL (+Y up)
gx = (np.roll(h, -1, 1) - np.roll(h, 1, 1)) * 0.5; gy = (np.roll(h, 1, 0) - np.roll(h, -1, 0)) * 0.5      # image rows run down
k = 2.2 * mail
n[..., 0] -= gx * k; n[..., 1] -= gy * k
n /= np.linalg.norm(n, axis=2, keepdims=True)
Image.fromarray(((n * 0.5 + 0.5) * 255 + 0.5).astype(np.uint8)).save(DST / 'T_Seth_PR_Outfit_N.png', optimize=True)

orm = load('T_Dink_PR_Outfit_ORM.png')
orm[..., 0] = orm[..., 0] * (1 - mail) + mail * orm[..., 0] * (0.55 + 0.45 * h)             # occlusion between the rings
orm[..., 1] = orm[..., 1] * (1 - mail) + mail * (0.62 - 0.26 * h)                           # worn ring tops are smoother
orm[..., 2] = orm[..., 2] * (1 - mail) + mail * 0.55 * (h > 0.08)                           # steel, dulled: full metal goes black under a dark sky
Image.fromarray((np.clip(orm, 0, 1) * 255 + 0.5).astype(np.uint8)).save(DST / 'T_Seth_PR_Outfit_ORM.png', optimize=True)
print('seth outfit', size, 'px, ring pitch', PITCH, 'texels, mail share', round(float(mail.mean()), 3))
