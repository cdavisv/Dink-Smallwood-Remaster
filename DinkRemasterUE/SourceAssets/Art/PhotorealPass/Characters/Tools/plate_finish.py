"""Finish the steel of a figure's gear maps: worn, oiled plate instead of pale paint (Milder and the soldier, 28 Dec 2026).

    python3 -I plate_finish.py <folder>/T_<Name>_PR_Gear [seed]

The bake lays plate and mail down as an even light grey and post_tex.py then keeps only a share of the metalness (METAL_K): in
the game that read as plaster. Here every texel the ORM calls metal becomes steel: full metalness, a darker reflectance with
drifts of tarnish, hammer marks, fine scratches that run mostly one way, bright rubbed edges where the occlusion opens, brown
bloom in the laps, and a roughness that follows all of it. Leather, straps and gloves are left alone. Reads the `_BC`, `_N` and
`_ORM` maps and writes them in place; a figure that already went through (mean metalness of its steel above .8) is refused."""
import sys
import numpy as np
from PIL import Image
stem = sys.argv[1]; rng = np.random.default_rng(int(sys.argv[2]) if len(sys.argv) > 2 else 403)
bc = np.asarray(Image.open(stem + '_BC.png').convert('RGB'), np.float32) / 255; nm = np.asarray(Image.open(stem + '_N.png').convert('RGB'), np.float32) / 255 * 2 - 1; orm = np.asarray(Image.open(stem + '_ORM.png').convert('RGB'), np.float32) / 255
S = bc.shape[0]; steel = orm[..., 2] > .2
if orm[..., 2][steel].mean() > .8: raise SystemExit('already finished: ' + stem)


def noise(cells_y, cells_x=None):
    cells_x = cells_x or cells_y; a = rng.random((cells_y + 1, cells_x + 1)).astype(np.float32)
    return np.asarray(Image.fromarray(a).resize((S, S), Image.BICUBIC), np.float32)


def fbm(c, o=4): return sum(noise(min(S // 2, c * 2 ** i)) * .5 ** i for i in range(o)) / sum(.5 ** i for i in range(o))


def step(a, b, x): t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def blur(a, r):
    from PIL import ImageFilter
    return np.asarray(Image.fromarray((np.clip(a, 0, 1) * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(r)), np.float32) / 255


lum = bc.mean(2); base = lum / max(1e-3, float(np.median(lum[steel]))); mail = steel & (blur((np.abs(lum - blur(lum, 3)) > .03).astype(np.float32), 9) > .35)      # the rings: high local contrast
m = blur(mail.astype(np.float32), 6); ao = orm[..., 0]
drift = fbm(7); tarnish = step(.52, .70, fbm(11)); ham = fbm(90, 2); fine = noise(S // 2)
scr = np.zeros((S, S), np.float32)
for k, (cy, cx) in enumerate(((S // 2, 26), (S // 2, 60), (40, S // 2))):      # scratches: noise stretched along one axis, only its peaks
    scr = np.maximum(scr, step(.90, .985, noise(cy, cx)) * step(.35, .7, fbm(9, 2)) * (.9, .7, .45)[k])
edge = step(.50, .62, blur(np.linalg.norm(nm[..., :2], axis=2), 2)); lap = 1 - step(.45, .92, ao); rust = step(.62, .76, fbm(34)) * (.06 + .94 * lap)
val = (.47 + .16 * (drift - .5) + .05 * (ham - .5)) * (1 - .20 * tarnish) * (1 + .22 * scr + .25 * edge) * (1 - .55 * lap)
val = val * (1 - m) + m * (.40 * np.clip(base, .1, 1.5) ** 1.5 * (1 - .22 * tarnish) * (1 - .5 * lap))
col = val[..., None] * (np.array([.985, 1.0, 1.02], np.float32) * (1 - tarnish[..., None]) + np.array([1.02, 1.0, .965], np.float32) * tarnish[..., None]); brown = np.array([.20, .095, .045], np.float32) * (.7 + .6 * fine[..., None]); r = (.62 * rust)[..., None]; col = col * (1 - r) + brown * r
srgb = lambda x: np.where(x <= .0031308, x * 12.92, 1.055 * np.clip(x, 0, 1) ** (1 / 2.4) - .055)
rough = np.clip(.285 + .13 * (drift - .5) + .075 * tarnish + .05 * (fine - .5) - .04 * edge + .05 * scr + .04 * m, .19, .385)      # under .4: rougher metal gets its light from Lumen's coarse screen probes, which drew stair-stepped blocks on the pauldrons (23 Dec 2026)
rough = np.clip(rough + .35 * lap, 0, .9); rough = rough * (1 - r[..., 0]) + .82 * r[..., 0]
metal = np.clip(.96 - .75 * r[..., 0] - .25 * lap, 0, 1); w = steel[..., None].astype(np.float32)
gy, gx = np.gradient(ham * .9 + noise(24) * 2.2 - scr * .10); n = nm.copy(); k = 5.0 * (1 - m); n[..., 0] -= gx * k * steel; n[..., 1] += gy * k * steel; n /= np.linalg.norm(n, axis=2, keepdims=True) + 1e-6
Image.fromarray((np.clip(bc * (1 - w) + srgb(np.clip(col, 0, 1)) * w, 0, 1) * 255 + .5).astype(np.uint8)).save(stem + '_BC.png', optimize=True)
Image.fromarray((np.clip(n * .5 + .5, 0, 1) * 255 + .5).astype(np.uint8)).save(stem + '_N.png', optimize=True)
Image.fromarray((np.clip(orm * (1 - w) + np.dstack([ao, rough, metal]) * w, 0, 1) * 255 + .5).astype(np.uint8)).save(stem + '_ORM.png', optimize=True)
print('steel', round(float(steel.mean()), 3), 'of the map, mail', round(float(mail.mean()), 3), 'value', np.percentile(val[steel], (5, 50, 95)).round(2).tolist(), 'rough', np.percentile(rough[steel], (5, 50, 95)).round(2).tolist())
