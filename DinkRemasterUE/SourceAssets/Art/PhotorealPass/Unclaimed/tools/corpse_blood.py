#!/usr/bin/env python3
"""Blood-soaked textures for the corpses that clips_bonca.py / clips_monsters.py freeze from the death pose.

The 1997 pictures of the dead bonca (551-559) and the dead slayer (645) show the body dark with blood, in a pool. The
corpse mesh keeps the living animal's UVs. The soak is laid on the body as it lies, not on the flat map (corpse_uvpos.py gives
each texel its place): large wet patches (about two thirds of the skin), most of all low down where the body lies in its
pool, runs down the sides and spatter between them, the base colour showing through at the edges. Until 30 Dec 2026 it was
painted across the flat map, and every seam of a finely cut map (the slayer's back) cut the blood into hard triangles.
Roughness drops where it is wet.

The pool is its own picture, T_<Name>_PR_BloodPool_BC.png (RGBA, seen from straight above, +X of the picture = the
animal's forward): puddles that ran together past the body on every side, a torn rim with fingers, a stain in the soil and
hundreds of thrown drops out to a body-width beyond it (Props/tools/blood_splats.py pool), dark where the blood stands. The game
projects it on the ground and the grass as the class row's corpse decal.

    python3 -I corpse_blood.py [Name ...]  writes T_<Name>_PR_Corpse_BC.png, T_<Name>_PR_Corpse_ORM.png and T_<Name>_PR_BloodPool_BC.png
"""
import os, subprocess, sys, tempfile
import numpy as np
from PIL import Image, ImageFilter

HERE = os.path.dirname(os.path.abspath(__file__)); UNC = os.path.dirname(HERE)
sys.path.insert(0, os.path.join(os.path.dirname(UNC), 'Props', 'tools')); import blood_splats  # noqa: E402  (the pools)
# family, name, 1997 picture (seed), share of the skin soaked, base colour the corpse wears (all three boncas leave the brown body of 551-559)
WHO = (('bonca_gray', 'Bonca', 551, 0.56, 'T_Bonca_PR_Brown_BC.png'), ('slayer', 'Slayer', 645, 0.60, 'T_Slayer_PR_BC.png'),
       # the goblins of 765 / 785 / 805 lie drenched: more of the skin and the clothes soaked than the animals
       ('goblin_hammer', 'Goblin_Hammer', 765, 0.68, 'T_Goblin_Hammer_PR_BC.png'), ('goblin_horned', 'Goblin_Horned', 785, 0.68, 'T_Goblin_Horned_PR_BC.png'),
       ('goblin_soldier', 'Goblin_Soldier', 805, 0.66, 'T_Goblin_Soldier_PR_BC.png'),
       # the torn dragon of 212 / 216 is red almost all over; its tears take the raw flesh painted into the texture's corner (clips_monsters.py tear)
       ('dragon', 'Dragon', 212, 0.78, 'T_Dragon_PR_BC.png'))


def noise(size, cell, rng):
    small = rng.random((size // cell + 2, size // cell + 2)).astype(np.float32)
    im = Image.fromarray((small * 255).astype(np.uint8)).resize((size + 2 * cell, size + 2 * cell), Image.BICUBIC)
    return np.asarray(im, np.float32)[:size, :size] / 255.0


def soak(size, cover, seed):
    rng = np.random.default_rng(seed)
    n = 0.5 * noise(size, 256, rng) + 0.3 * noise(size, 96, rng) + 0.15 * noise(size, 32, rng) + 0.05 * noise(size, 8, rng)
    cut = np.quantile(n, 1.0 - cover)
    wet = np.clip((n - cut) / 0.035 + 0.5, 0, 1)                       # patches with a short soft edge
    spat = (noise(size, 6, rng) > 0.78).astype(np.float32) * (noise(size, 64, rng) > 0.45)   # thrown drops between them
    spat = np.asarray(Image.fromarray((spat * 255).astype(np.uint8)).filter(ImageFilter.GaussianBlur(1.2)), np.float32) / 255.0
    return np.clip(np.maximum(wet, spat * 0.9), 0, 1), n


def noise3(P, cell, rng):
    """smooth noise at points in space, 0..1; cell in metres"""
    G = rng.random((37, 41, 31)).astype(np.float32); q = P / cell + rng.random(3) * 30; i = np.floor(q).astype(np.int64); f = (q - i).astype(np.float32); f = f * f * (3 - 2 * f); o = np.zeros(len(P), np.float32)
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1): o += G[(i[:, 0] + a) % 37, (i[:, 1] + b) % 41, (i[:, 2] + c) % 31] * (f[:, 0] if a else 1 - f[:, 0]) * (f[:, 1] if b else 1 - f[:, 1]) * (f[:, 2] if c else 1 - f[:, 2])
    return o


def places(d, name, size):
    """where on the lying body each texel of the map sits, and how far its skin looks up; texels off the islands take their neighbour's"""
    npz = os.path.join(tempfile.mkdtemp(prefix='corpse_'), 'p.npz')
    subprocess.run(['blender', '-b', '--factory-startup', '-t', '2', '--python', os.path.join(HERE, 'corpse_uvpos.py'), '--', os.path.join(d, 'SM_%s_Corpse_PR.fbx' % name), npz], check=True, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
    z = np.load(npz); V = np.concatenate([z['pos'], z['nor']], -1); T = np.stack([z['uv'][..., 0] * size, (1 - z['uv'][..., 1]) * size], -1); out = np.zeros((size, size, 6), np.float32); on = np.zeros((size, size), bool)
    for t, v in zip(T, V):
        x0, y0 = np.floor(t.min(0) - 1).astype(int).clip(0, size - 1); x1, y1 = np.ceil(t.max(0) + 1).astype(int).clip(0, size - 1); a, b, c = t; den = (b[1] - c[1]) * (a[0] - c[0]) + (c[0] - b[0]) * (a[1] - c[1])
        if abs(den) < 1e-9: continue
        X, Y = np.meshgrid(np.arange(x0, x1 + 1) + .5, np.arange(y0, y1 + 1) + .5); l0 = ((b[1] - c[1]) * (X - c[0]) + (c[0] - b[0]) * (Y - c[1])) / den; l1 = ((c[1] - a[1]) * (X - c[0]) + (a[0] - c[0]) * (Y - c[1])) / den
        e = .75 / max(.75, abs(den) ** .5); k = (l0 > -e) & (l1 > -e) & (l0 + l1 < 1 + e)
        if k.any(): yy, xx = np.nonzero(k); L = np.stack([l0[k], l1[k], 1 - l0[k] - l1[k]], -1); out[y0 + yy, x0 + xx] = L @ v; on[y0 + yy, x0 + xx] = True
    for _ in range(24):                                              # into the gutters
        for ax, sh in ((0, 1), (0, -1), (1, 1), (1, -1)):
            o2 = np.roll(on, sh, ax); g = o2 & ~on; out[g] = np.roll(out, sh, ax)[g]; on |= g
    return out, on


def soak3(d, name, size, cover, seed):
    """soak() laid on the body: the same patches and drops, by place"""
    rng = np.random.default_rng(seed); M, on = places(d, name, size); P = M[on][:, :3]; up = M[on][:, 5]; ext = np.ptp(P, axis=0); s = float(np.sort(ext)[1]) / 1.6; h = P[:, 2] / max(.05, float(np.quantile(P[:, 2], .98)))
    run = P * np.array([1, 1, .30], np.float32); side = np.clip(1 - np.abs(up) * 1.3, 0, 1)      # drawn out downwards on the flanks
    v = .42 * noise3(P, .34 * s, rng) + .26 * noise3(P, .13 * s, rng) + .16 * (noise3(run, .040 * s, rng) * side + noise3(P, .045 * s, rng) * (1 - side)) + .08 * noise3(P, .016 * s, rng) + .05 * noise3(P, .006 * s, rng) + .17 * np.clip(1.05 - h, 0, 1) ** 1.6
    cut = np.quantile(v, 1 - cover); wet = np.clip((v - cut) / .030 + .5, 0, 1); drops = np.clip((noise3(P, .011 * s, rng) - .74) / .05, 0, 1) * (noise3(P, .15 * s, rng) > .42)
    m = np.zeros((size, size), np.float32); n = np.full((size, size), float(cut) - .2, np.float32); m[on] = np.maximum(wet, drops * .9); n[on] = v; t = np.zeros((size, size), np.float32); t[on] = noise3(P, .05 * s, rng); return m, n, on, t


def grit(size, seed):
    """The dead stone giant (825) bleeds nothing: around the heap lies dark grit, a dusting of crushed stone thick under
    the blocks and thinning outwards, with chips thrown clear. RGBA float picture, seen from above."""
    from PIL import ImageDraw
    rng = np.random.default_rng(seed)
    yy, xx = np.mgrid[0:size, 0:size].astype(np.float32); r = np.hypot((xx - size / 2) / (size * 0.5), (yy - size / 2) / (size * 0.5) * 1.25)
    n = 0.6 * noise(size, 96, rng) + 0.4 * noise(size, 20, rng); dust = np.clip((0.74 + 0.25 * (n - 0.5) - r) / 0.30, 0, 1) ** 1.2 * (0.55 + 0.45 * noise(size, 6, rng))
    img = Image.new('L', (size, size), 0); dr = ImageDraw.Draw(img)
    for _ in range(900):
        t = rng.uniform(0, 6.283); rr = abs(rng.normal(0.48, 0.24)); rad = max(1.5, rng.gamma(1.8, 2.4)) * size / 1024
        if rr > 0.96: continue
        px = size / 2 + np.cos(t) * rr * size * 0.5; py = size / 2 + np.sin(t) * rr * size * 0.5 / 1.25; k = rng.uniform(0.6, 1.0)
        dr.polygon([(px + rad * np.cos(a + t) * rng.uniform(0.6, 1.2), py + rad * k * np.sin(a + t) * rng.uniform(0.6, 1.2)) for a in np.linspace(0, 6.283, 6)[:-1]], fill=255)
    chips = np.asarray(img.filter(ImageFilter.GaussianBlur(0.6 * size / 1024)), np.float32) / 255.0
    a = np.clip(np.maximum(dust * 0.85, chips * 0.97), 0, 1)
    tone = 0.075 + 0.04 * noise(size, 10, rng); rgb = np.stack([tone * 1.05, tone * 0.82, tone * 0.60], -1) * (1 - 0.35 * chips[..., None])
    return np.dstack([rgb, a])


ONLY = [n for n in sys.argv[1:] if not n.startswith('-')]      # names, none = all
for fam, name, seq, cover, wears in WHO:
    if ONLY and name not in ONLY: continue
    d = os.path.join(UNC, fam, name)
    if not os.path.exists(os.path.join(d, wears)): continue
    bc = np.asarray(Image.open(os.path.join(d, wears)).convert('RGB'), np.float32) / 255.0
    orm = np.asarray(Image.open(os.path.join(d, 'T_%s_PR_ORM.png' % name)).convert('RGB'), np.float32) / 255.0
    size = bc.shape[0]
    if name == 'Dragon': m, n = soak(size, cover, seq); on3 = np.ones_like(m, bool); tone3 = noise(size, 24, np.random.default_rng(seq + 11))   # accepted in the game on 30 Dec, and its map has large islands
    else: m, n, on3, tone3 = soak3(d, name, size, cover, seq)
    wj = os.path.join(d, 'corpse_wing_uv.json')
    if os.path.exists(wj):                                          # the wing that still stands (clips_monsters.py tear): pale skin, blood from the root
        import json; from PIL import ImageDraw
        wt = Image.new('L', (size, size), 0); dr = ImageDraw.Draw(wt)
        for t, u0, v0, u1, v1, u2, v2 in json.load(open(wj))['triangles']:
            dr.polygon([(u0 * size, (1 - v0) * size), (u1 * size, (1 - v1) * size), (u2 * size, (1 - v2) * size)], fill=int(1 + 254 * min(1.0, max(0.0, t))))
        wt = np.asarray(wt, np.float32); on = wt > 0; t = np.clip((wt - 1) / 254.0, 0, 1)
        rngw = np.random.default_rng(seq + 5); streak = noise(size, 20, rngw) * 0.6 + noise(size, 6, rngw) * 0.4
        keep = np.clip((0.58 - t) / 0.34 + (streak - 0.5) * 1.0, 0, 1)       # 1 at the root, runs and spatter to about half way, none at the tips
        spat = ((noise(size, 5, rngw) > 0.80) & (noise(size, 50, rngw) > 0.5)).astype(np.float32) * 0.8
        m = np.where(on, np.clip(np.maximum(m * keep, spat * (t < 0.85)), 0, 1), m)
        print('%s: standing wing %.1f%% of the texture, %.0f%% of it bloodied' % (name, 100 * float(on.mean()), 100 * float((m[on] > 0.5).mean())))
    # fresh blood over skin: dark where it stands thick, a little brighter at thin edges; dried rims darker still
    thick = np.clip((n - np.quantile(n[on3], 1.0 - cover * 0.6)) / 0.1, 0, 1)
    # (16 Nov, seen in the game beside the darker pools: a body at 0.54 red with a 0.16 roughness reads as a toy dipped in paint.)
    # Blood on a body is as dark as the pool it lies in, brighter only where it is thin, and it is tacky, not lacquer
    blood = np.stack([0.345 - 0.175 * thick + 0.05 * (tone3 - 0.5), 0.050 - 0.024 * thick, 0.042 - 0.018 * thick], -1)   # the pool's own reds (30 Dec)
    out = bc * (1 - 0.94 * m[..., None]) + blood * (0.94 * m[..., None])
    fw = None
    if name == 'Dragon':                                            # a cut through a limb for the wounds: clips_monsters.py FLESH_BOX
        u0, v0, sd = 0.1475, 0.9425, 0.0535; a0, b0, k = int(u0 * size), int((1 - v0 - sd) * size), int(sd * size); rng2 = np.random.default_rng(216)
        yy, xx = np.mgrid[0:k, 0:k].astype(np.float32); X = (xx - k / 2) / (k * .48); Y = (k / 2 - yy) / (k * .48); r = np.hypot(X, Y); an = np.arctan2(Y, X)
        nz = lambda c: noise(k, max(2, int(c * k / 224)), rng2); fib = .5 + .5 * np.sin(an * 26 + 9 * nz(40) + 14 * r); bund = np.clip(np.abs(np.sin(an * 4.5 + 3.2 * nz(70) + 2.2 * r)) * 3.2, 0, 1)
        mus = np.stack([.40 + .15 * fib + .10 * (nz(18) - .5), .070 + .055 * fib, .060 + .045 * fib], -1); fat = np.stack([.70 + .1 * nz(9), .47 + .1 * nz(9), .33 + 0 * r], -1)
        mus = mus * bund[..., None] + fat * .75 * (1 - bund[..., None]); rim = np.clip((r - .86 + .10 * (nz(24) - .5)) / .06, 0, 1)[..., None]; mus = mus * (1 - rim * .8) + fat * rim * .8
        b = np.clip((.205 - r) / .02, 0, 1)[..., None]; mar = np.clip((.105 - r + .03 * (nz(8) - .5)) / .03, 0, 1)[..., None]; bone = np.stack([.74 + .1 * nz(6), .64 + .1 * nz(6), .49 + .08 * nz(6)], -1) * (1 - mar) + np.array([.30, .06, .05]) * mar; fl = mus * (1 - b) + bone * b
        bl = np.clip((nz(34) * .6 + nz(12) * .4 - .52) / .10, 0, 1)[..., None] * (1 - .6 * b); fl = fl * (1 - .8 * bl) + np.array([.24, .028, .024]) * .8 * bl; fw = (a0, b0, k, .30 + .22 * (1 - bl[..., 0]))
        out[b0:b0 + k, a0:a0 + k] = fl
    Image.fromarray((np.clip(out, 0, 1) * 255).astype(np.uint8)).save(os.path.join(d, 'T_%s_PR_Corpse_BC.png' % name))
    o2 = orm.copy(); o2[..., 1] = orm[..., 1] * (1 - m) + (0.24 + 0.20 * (1 - thick)) * m; o2[..., 2] = orm[..., 2] * (1 - m)
    if fw: a0, b0, k, ro = fw; o2[b0:b0 + k, a0:a0 + k] = np.stack([np.full((k, k), .85, np.float32), ro, np.zeros((k, k), np.float32)], -1)
    Image.fromarray((np.clip(o2, 0, 1) * 255).astype(np.uint8)).save(os.path.join(d, 'T_%s_PR_Corpse_ORM.png' % name))
    pl = blood_splats.pool(seq, 2048); blood_splats.write(pl, os.path.join(d, 'T_%s_PR_BloodPool_BC.png' % name))
    print('%s: %d px, blood on %.0f%% of the skin texture; pool covers %.0f%% of its picture' % (name, size, 100 * float((m > 0.5).mean()), 100 * float((pl[..., 3] > 0.5).mean())))

gd = os.path.join(UNC, 'stone_giant', 'Stone_Giant'); gp = grit(1024, 825)
Image.fromarray((np.clip(gp, 0, 1) * 255).astype(np.uint8), 'RGBA').save(os.path.join(gd, 'T_Stone_Giant_PR_Grit_BC.png'))
print('Stone_Giant: grit covers %.0f%% of its picture (no blood: 825 has none)' % (100 * float((gp[..., 3] > 0.3).mean())))
