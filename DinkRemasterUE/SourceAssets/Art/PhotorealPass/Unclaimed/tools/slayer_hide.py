"""The slayer's hide in the colours of his pictures (641-649), 28 Dec 2026.

    python3 -I slayer_hide.py        repaints T_Slayer_PR_BC.png once (a map that is no longer teal is left alone); then corpse_blood.py Slayer

The bake drew him turquoise with orange blotches, a painted toy beside the grey land. The pictures show a dark, mossy
olive hide, slate-blue glints on the plates, raw rust along ribs and tail, and tan horn. Shading, seams, horn, teeth and
eyes of the bake stay; only the hide's tones change, and the black between the pieces is filled."""
import os, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0, os.path.join(HERE, '..', '..', 'Characters', 'Tools'))
from fill_gutter import fill
P = os.path.join(HERE, '..', 'slayer', 'Slayer', 'T_Slayer_PR_BC.png'); a = np.asarray(Image.open(P).convert('RGB'), np.float64) / 255; S = a.shape[0]; rng = np.random.default_rng(641)
lin = lambda c: np.where(c <= .04045, c / 12.92, ((c + .055) / 1.055) ** 2.4); srgb = lambda c: np.where(c <= .0031308, c * 12.92, 1.055 * np.maximum(c, 1e-9) ** (1 / 2.4) - .055); f = np.fft.fftfreq(S)[:, None], np.fft.rfftfreq(S)[None]


def noise(r):
    q = np.fft.irfft2(np.fft.rfft2(rng.normal(size=(S, S))) * np.exp(-2 * np.pi ** 2 * r * r * (f[0] ** 2 + f[1] ** 2)), (S, S)); return q / q.std()


R, G, B = a[..., 0], a[..., 1], a[..., 2]; hole = a.max(2) < .012; teal = np.clip(((G + B) / 2 - R) / np.maximum(a.max(2), .02) / .35, 0, 1)
if np.mean(teal[~hole] > .5) < .15: print('the hide is not teal any more, nothing to do'); sys.exit(0)
hi, lo = a.max(2), a.min(2); sat = (hi - lo) / np.maximum(hi, .02); hue_warm = (R > G) & (G > B)
horn = np.clip((hi - .50) / .10, 0, 1) * hue_warm; tooth = np.clip((hi - .62) / .08, 0, 1) * (sat < .35); eye = ((R > .5) & (G < .30)).astype(float); keep = np.maximum(np.maximum(horn, tooth), eye)
rust = np.clip((R - G) / np.maximum(hi, .02) / .28, 0, 1) * (1 - keep); belly = np.clip(1 - teal - rust, 0, 1)
L = lin(a) @ np.array([.2126, .7152, .0722]); skin = ~hole & (keep < .2)
def tone(c, w):      # keep the bake's light and dark, bring its mean to the new colour
    m = skin & (w > .6); q = np.clip(L / np.median(L[m]), .05, 3.0) ** .85; return np.array(c)[None, None] * q[..., None]
big, mid, fine = noise(46), noise(15), noise(3.5); glint = np.clip(.55 * mid + .45 * fine - .85, 0, 1)[..., None]; raw = np.clip(.6 * big + .5 * mid - .95, 0, 1)[..., None]
moss = tone((.046, .052, .024), teal) * (1 - .85 * glint) + tone((.060, .082, .098), teal) * .85 * glint; moss = moss * (1 - .8 * raw) + tone((.125, .038, .022), teal) * .8 * raw
rst = tone((.125, .052, .026), rust); bel = tone((.120, .105, .062), belly) * (1 - .5 * raw) + tone((.15, .055, .034), belly) * .5 * raw; w = np.dstack([teal, rust, belly]); w /= np.maximum(w.sum(2, keepdims=True), 1e-6)
hide = (moss * w[..., :1] + rst * w[..., 1:2] + bel * w[..., 2:]) * np.clip(1 + .07 * fine + .05 * mid, .7, 1.35)[..., None]
out = srgb(np.clip(hide, 0, 1)) * (1 - keep[..., None]) + a * keep[..., None] * np.where(eye[..., None] > 0, 1, np.array([.93, .90, .86])); out = fill(out.astype(np.float32), hole)
Image.fromarray((np.clip(out, 0, 1) * 255 + .5).astype(np.uint8)).save(P, optimize=True); print('repainted', os.path.normpath(P))
