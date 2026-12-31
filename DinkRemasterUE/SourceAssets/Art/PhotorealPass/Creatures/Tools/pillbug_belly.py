"""The pillbug's belly is dull and dusty (28 Dec 2026): its membranes were as glossy as wet glass (roughness 0.14 to 0.36) and mirrored the
sky as a pale blue glow under the shell. Raises the roughness of the membranes in the atlas and rubs soil into their colour.

    python3 -I pillbug_belly.py            (after pillbug.py final; run once: the change is noted in pillbug_build.json)"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image, ImageFilter

D = Path(__file__).resolve().parent.parent / 'Pillbug'; note = D / 'pillbug_build.json'; rec = json.loads(note.read_text()) if note.is_file() else {}
if rec.get('belly') and '--look' not in sys.argv: raise SystemExit('pillbug_belly: already done')
bi = Image.open(D / 'Textures/T_Pillbug_Atlas_BC.png').convert('RGB'); oi = Image.open(D / 'Textures/T_Pillbug_Atlas_ORM.png').convert('RGB')
bc = np.asarray(bi, np.float32) / 255; orm = np.asarray(oi, np.float32) / 255; S = bc.shape[0]
# the membranes are the pale grey-tan of pillbug.py `mc` (blue to red about 0.84); the inner sides of the plates are soil brown (0.64), the shell is blue (above 1).
# The weight follows the colour itself, so it ends where the membrane ends; the thin pale rims of the shell plates are left out by width. The rows of leg parts lie above and right of the big islands.
ss = lambda a, b_, x: np.clip((x - a) / (b_ - a), 0, 1) ** 2 * (3 - 2 * np.clip((x - a) / (b_ - a), 0, 1))
yy, xx = np.mgrid[0:S, 0:S] / S; r, g, b = np.moveaxis(np.asarray(bi.filter(ImageFilter.GaussianBlur(3)), np.float32) / 255, -1, 0); q = b / np.maximum(r, 1e-3)
soft = ss(.71, .79, q) * (1 - ss(.95, 1.0, q)) * ss(.28, .36, r) * (g > r * .82); core = Image.fromarray(np.uint8(255 * ((soft > .6) & (yy > .25) & (xx < .745))))
wide = core.filter(ImageFilter.MinFilter(17)).filter(ImageFilter.MaxFilter(121)).filter(ImageFilter.GaussianBlur(10)); w = (soft * np.clip(np.asarray(wide, np.float32) / 255 * 2, 0, 1))[..., None]; picked = [int((w > .5).sum())]
w = np.asarray(Image.fromarray(np.uint8(255 * w[..., 0])).filter(ImageFilter.GaussianBlur(2)), np.float32)[..., None] / 255
print('membrane pixels', picked[0])
if '--look' in sys.argv: Image.fromarray(np.uint8(255 * np.clip(bc * (.25 + .75 * w) + w * [.2, 0, 0], 0, 1))).resize((900, 900)).save(sys.argv[-1]); raise SystemExit
rng = np.random.default_rng(3); f = np.zeros((S, S), np.float32)
for cells, amp in ((12, .45), (40, .3), (140, .25)): f += amp * np.asarray(Image.fromarray(rng.random((cells, cells)).astype(np.float32)).resize((S, S), Image.BICUBIC))
f = np.clip((f - .35) * 3.0, 0, 1)[..., None]; soil = np.array([.36, .29, .21], np.float32)
out = bc * (1 - w) + w * ((bc * .60) * (1 - .6 * f) + soil * .75 * .6 * f); rough = orm.copy(); rough[..., 1] = orm[..., 1] * (1 - w[..., 0]) + w[..., 0] * np.clip(.58 + .22 * f[..., 0] + .35 * (orm[..., 1] - .25), 0, 1)
Image.fromarray(np.uint8(255 * np.clip(out, 0, 1) + .5)).save(D / 'Textures/T_Pillbug_Atlas_BC.png', optimize=True); Image.fromarray(np.uint8(255 * np.clip(rough, 0, 1) + .5)).save(D / 'Textures/T_Pillbug_Atlas_ORM.png', optimize=True)
rec['belly'] = 'pillbug_belly.py, 28 Dec 2026: %d membrane pixels dulled (roughness 0.58 and up) and soiled' % picked[0]; note.write_text(json.dumps(rec, indent=1) + '\n')
