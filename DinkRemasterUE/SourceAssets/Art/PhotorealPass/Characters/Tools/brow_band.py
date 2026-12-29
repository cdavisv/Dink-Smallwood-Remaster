"""The brows and lower lashes of the hair atlases, painted hair by hair (28 Dec 2026).
The groom packed 600 hairs of a quarter of a millimetre into each brow, two and a half times its area: from close a solid dark shape. A real
brow is some 250 fine hairs with skin between them, denser along the middle, every hair a shade of its own and lighter to its tip.
The strip keeps its layout (hair_groom.py: u along the brow, the left brow above the right one), so meshes and cards stay as they are.
    brow_band.py <Name> [<Name> ...]      (brow_band.json keeps the first colour, so it can run again)"""
import sys, math, shutil
from pathlib import Path
import numpy as np
from PIL import Image, ImageDraw

CH = Path(__file__).resolve().parent.parent
# hairs per brow, length factor, share of pale hairs, lift of the colour
LOOK = {'Dink': (240, 1.0, .10, 1.0), 'Milder': (250, .95, .10, 1.0), 'Seth': (330, 1.05, .06, 1.25), 'Peasant': (300, 1.0, .08, 1.2), 'Merchant': (280, 1.0, .10, 1.1),
        'Mother': (190, .9, .12, 1.0), 'Maiden': (190, .9, .12, 1.0), 'OldMan': (300, 1.25, .30, 1.0), 'King': (300, 1.2, .25, 1.05), 'Gnome': (320, 1.3, .30, 1.0)}
SPAN, HALF, TH = 54.0, 11.5, 4.8      # mm: brow length, half height of its card, half thickness of the brow


def ss(a, b, x):
    t = min(max((x - a) / (b - a), 0), 1); return t * t * (3 - 2 * t)


def paint(name):
    tex = next(d for d in (CH / name / 'Textures', CH / 'NPC' / name / 'Textures') if d.is_dir()); pre = f'T_{name}_PR_Hair_'
    n, lf, pale, lift = LOOK[name]; maps = {k: np.array(Image.open(tex / (pre + k + '.png'))) for k in ('BC', 'FLOW', 'MSK', 'N', 'ORM')}
    H, W = maps['BC'].shape[:2]; bw, bh = W // 2, H // 4; q = 3 if W <= 2048 else 2; rng = np.random.default_rng(sum(map(ord, name)))
    old = maps['BC'][H - bh:, :bw]; base = np.median(old[old[..., 3] > 200][:, :3], axis=0) * lift
    if name in STATE: base = np.array(STATE[name]) * lift
    else: STATE[name] = [float(x) for x in base / lift]
    size = (bw * q, bh * q); col = Image.new('RGB', size, tuple(int(x) for x in np.clip(base, 0, 255))); alp = Image.new('L', size, 0); flow = Image.new('RGB', size, (128, 255, 255)); msk = Image.new('RGB', size, (0, 0, 0))
    D = [ImageDraw.Draw(i) for i in (col, alp, flow, msk)]; mm = size[0] / (1.25 * SPAN); mv = size[1] / 2 / (2 * HALF)
    for side in (0, 1):      # 0: the left brow (upper half of the strip)
        k = 0
        while k < n:
            s, w = rng.uniform(-.02, .97), rng.uniform(-1, 1)
            if rng.random() < abs(w) ** 2 * .85 or rng.random() < .55 * ss(.75, 1.05, s) or rng.random() < .12 * (1 - ss(0, .15, s)): continue
            th = TH * (1 - .72 * ss(.4, 1, s)) * (.55 + .45 * ss(0, .12, s)); x, z = s * SPAN, w * th
            a = math.radians(78 - 50 * ss(0, .2, s)) if s < .2 else math.radians(-26 * w + 6)
            a += rng.normal(0, .15); L = lf * (9.0 - 3.5 * min(max(s, 0), 1)) * rng.uniform(.6, 1.15) * (1 - .5 * ss(.8, 1, s)); bend = rng.normal(-.25, .18)
            fine = rng.random() < .35; w0 = rng.uniform(.09, .12) if fine else rng.uniform(.13, .18)
            shade = math.exp(rng.normal(0, .24)) * (rng.uniform(1.35, 1.7) if rng.random() < pale else 1.0); hue = 1 + rng.normal(0, .04, 3); r_ = int(rng.integers(40, 255)); P = []
            for i in range(8):
                t = i / 7; P.append((x, z, t, a + bend * t)); x += math.cos(a + bend * t) * L / 7; z += math.sin(a + bend * t) * L / 7
            for (x0, z0, t0, a0), (x1, z1, t1, _) in zip(P, P[1:]):
                nx, nz = -math.sin(a0), math.cos(a0); q4 = []
                for px, pz, t, sg in ((x0, z0, t0, 1), (x1, z1, t1, 1), (x1, z1, t1, -1), (x0, z0, t0, -1)):
                    h = .5 * w0 * (1 - .8 * t ** 1.5) * sg; q4.append(((px + nx * h + .10 * SPAN) * mm, ((side + .5) * size[1] / 2) - (pz + nz * h) * mv))
                c = np.clip(base * shade * hue * (.85 + .4 * t0), 0, 255); D[0].polygon(q4, fill=tuple(int(v) for v in c)); D[1].polygon(q4, fill=int(255 * (1 - .45 * t0) * (.8 if fine else 1)))
                D[2].polygon(q4, fill=(int(128 + 127 * math.cos(a0)), int(128 + 127 * math.sin(a0)), 255)); D[3].polygon(q4, fill=(r_, 200, int(20 + 200 * t0)))
            k += 1
    a = np.asarray(alp, float) / 255
    def down(im, weight):      # colour averaged by coverage, so no fringe of the ground colour
        v = np.asarray(im, float); s = lambda z: z.reshape(bh, q, bw, q, -1).mean((1, 3)); w = s(weight[..., None]); return np.where(w > .003, s(v * weight[..., None]) / np.maximum(w, 1e-6), np.asarray(im.getpixel((0, 0)), float))
    cov = a.reshape(bh, q, bw, q).mean((1, 3)); y0 = H - bh
    maps['BC'][y0:, :bw, :3] = np.clip(down(col, a), 0, 255).round(); maps['BC'][y0:, :bw, 3] = np.clip(cov * 255, 0, 255).round()
    maps['FLOW'][y0:, :bw, :3] = down(flow, a).round(); maps['MSK'][y0:, :bw, :3] = down(msk, a).round(); maps['N'][y0:, :bw, :3] = (128, 128, 255); maps['ORM'][y0:, :bw, :3] = (215, 115, 0)
    # lower lashes (the lower half of the right strip): sparse and fine; at full strength their inner tufts were black specks under the eye
    if name not in THIN:
        low = maps['BC'][y0:, bw:, 3]; yy, xx = np.mgrid[0:bh, 0:bw]; own = (yy > .49 * bh) & ~((xx > .49 * bw) & (xx < .74 * bw) & (yy < .62 * bh))      # not the outer tuft of the upper lashes above them
        low[own] = (low[own] * .42).round(); THIN.append(name)
    for k, v in maps.items(): Image.fromarray(v).save(tex / (pre + k + '.png'))
    print('[PR] brow_band', name, W, 'hairs', n, 'colour', base.round().tolist(), 'coverage of the brow', round(float(cov[cov > .02].mean()), 2))


import json
F = CH / 'Tools' / 'brow_band.json'; J = json.loads(F.read_text()) if F.exists() else {'colour': {}, 'lashes_thinned': []}; STATE, THIN = J['colour'], J['lashes_thinned']      # the strip's first colour and what has been done, so a second run changes nothing more
for name in sys.argv[1:]: paint(name)
F.write_text(json.dumps(J, indent=1) + '\n')
