"""Colour, normal and packed (occlusion, roughness, metal) map of a simulated garment from its bake maps.

    python3 robe_paint.py <Name> <out folder> [twin]      a twin (LOOK's `twins`): the same cloth in its own dye, only the colour map"""
import numpy as np, sys, os
from PIL import Image
A = sys.argv[1:]; NAME = A[0]; C = C_ = os.path.dirname(os.path.dirname(os.path.abspath(__file__))); W = os.environ.get('DINK_ROBE_WORK') or os.path.join(C, '../../../../Saved/RobeWork'); os.makedirs(W, exist_ok=True); OUT = A[1] if len(A) > 1 else f'{W}/tex'; os.makedirs(OUT, exist_ok=True)
L = lambda k: np.load(f'{W}/maps/{NAME}_{k}.npy'); N, AO, POS, INF = (L(k).astype(np.float32) for k in ('N', 'AO', 'pos', 'inf')); ppm = float(L('ppm')[0]); SZ = N.shape[0]
LOOK = dict(OldMan=dict(cloth=(.150, .088, .050), hood=(.150, .088, .050), rope=(.44, .33, .19), fade=(.255, .175, .118), mud=(.105, .080, .058), dirt=.9, seed=7,
    patches=[('f', (.135, .47), (.058, .068), .13, (.115, .078, .055)), ('f', (-.115, .74), (.040, .046), -.2, (.175, .105, .06)), ('b', (-.13, .60), (.055, .05), .1, (.12, .07, .042)), ('s', (.375, 1.20), (.040, .055), .1, (.118, .08, .056))]),
    # the merchants of people/merchant, colours read off the 1997 pictures: coat, trousers and boots change, the grey-brown shawl and the belt stay
    Merchant=dict(cloth=(.028, .062, .165), hood=(.185, .155, .125), fade=(.075, .125, .235), hose=(.135, .095, .055), boot=(.040, .033, .027), mud=(.105, .080, .058), dirt=.35, seed=11, patches=[], rope=(.4, .3, .2), belt=(.080, .060, .046), pouch=(.150, .080, .040), shawl_fade=(.31, .27, .225), hose_fade=(.23, .18, .12),
        twins=dict(MerchantGreen=dict(cloth=(.040, .092, .026), fade=(.110, .170, .075), boot=(.030, .036, .024)),
                   MerchantPurple=dict(cloth=(.066, .026, .140), fade=(.150, .085, .235), hose=(.045, .085, .180), hose_fade=(.10, .16, .27), boot=(.038, .028, .040)),
                   MerchantRed=dict(cloth=(.225, .024, .016), fade=(.330, .085, .055), hose=(.045, .085, .180), hose_fade=(.10, .16, .27), boot=(.052, .032, .021)))),
    # the gnomes of people/gnome, pictures 561-569 (purple) and 571-579 (blue): dark starry tunic, brighter hat and shoulder cape with gold stars and trimming, yellow (tan) sleeves
    Gnome=dict(cloth=(.026, .018, .088), hood=(.046, .027, .195), fade=(.070, .053, .175), shawl_fade=(.105, .075, .31), sleeve=(.56, .335, .045), sleeve_fade=(.74, .52, .14), hose=(.150, .070, .030), hose_fade=(.23, .125, .06), boot=(.070, .030, .016), mud=(.105, .080, .058), dirt=.35, seed=23, patches=[], rope=(.4, .3, .2), belt=(.200, .088, .028), pouch=(.115, .055, .025), gold=(.72, .43, .075), star=(.80, .56, .16),
        twins=dict(GnomeBlue=dict(cloth=(.016, .024, .062), hood=(.050, .098, .215), fade=(.045, .065, .130), shawl_fade=(.125, .20, .36), sleeve=(.40, .255, .135), sleeve_fade=(.56, .41, .26), boot=(.100, .030, .016), hose=(.125, .055, .035)))))[NAME]
TWIN = A[2] if len(A) > 2 else ''
if TWIN: LOOK.update(LOOK['twins'][TWIN])
mask = N[..., 3] > .5; mask &= POS[..., 3] > .5; ii = np.nonzero(mask); P = POS[ii][:, :3]; dist = INF[ii][:, 0]; part = np.rint(INF[ii][:, 1]).astype(int); zz = INF[ii][:, 2]; rng = np.random.default_rng(LOOK['seed'])
print('texels', len(P), 'ppm', ppm)
sst = lambda a, b, x: (lambda t: t * t * (3 - 2 * t))(np.clip((x - a) / (b - a), 0, 1))
def vn(p, s, seed):      # value noise in the pattern's own space: no seams
    r = np.random.default_rng(seed); T = r.random((32, 32, 32)).astype(np.float32); q = p / s + 100.3 * (seed % 7 + 1); i = np.floor(q).astype(int); f = (q - i).astype(np.float32); f = f * f * (3 - 2 * f); o = 0
    for a in (0, 1):
        for b in (0, 1):
            for c in (0, 1): o = o + (f[:, 0] if a else 1 - f[:, 0]) * (f[:, 1] if b else 1 - f[:, 1]) * (f[:, 2] if c else 1 - f[:, 2]) * T[(i[:, 0] + a) % 32, (i[:, 1] + b) % 32, (i[:, 2] + c) % 32]
    return o * 2 - 1
fbm = lambda s, seed, k=3: sum(vn(P, s / 2 ** i, seed + i) * .5 ** i for i in range(k)) / sum(.5 ** i for i in range(k))
def full(v, fill=0.): a = np.full((SZ, SZ) + v.shape[1:], fill, np.float32); a[ii] = v; return a
def blur(a, s):      # masked gaussian by boxes
    m = mask.astype(np.float32); m = m[..., None] if a.ndim == 3 else m; a = a * m
    def box(x, r):
        for ax in (0, 1): c = np.cumsum(np.concatenate([np.zeros_like(np.take(x, [0], ax)), x], ax), ax); n = x.shape[ax]; hi = np.minimum(np.arange(n) + r + 1, n); lo = np.maximum(np.arange(n) - r, 0); x = (np.take(c, hi, ax) - np.take(c, lo, ax)) / (2 * r + 1)
        return x
    r = max(1, int(s)); x, y = a.astype(np.float64), m.astype(np.float64)
    for _ in range(3): x, y = box(x, r), box(y, r)
    return (x / np.maximum(y, 1e-4)).astype(np.float32)
GNOME = NAME == 'Gnome'; COAT = NAME != 'OldMan'; hose = COAT & (part == 7); leather = COAT & np.isin(part, (3, 6, 8, 9)); brass = COAT & (part == 5); shawl_ = COAT & np.isin(part, (1, 2)); rope = (part >= 3) & ~hose; cane = part == 4
# ---- normal of the folds; a texel that looks into the cloth is a bake through a fold: flat again
n = N[..., :3] * 2 - 1; bad = (n[..., 2] < .25) & mask; print('bad normals', int(bad.sum())); g = np.zeros((SZ, SZ), np.float32)
b4 = blur(bad.astype(np.float32), 3) > .02; n[b4 & mask] = [0, 0, 1]; n = np.where(b4[..., None], blur(n, 4), n); n[~mask] = [0, 0, 1]
# ---- wool: fuzz, slubs along the grain, a trace of the weave
tex = np.random.default_rng(5); fz = tex.normal(size=(SZ, SZ)).astype(np.float32); im = lambda a: np.asarray(a, np.float32)
def smear(a, ky, kx):
    c = np.zeros((SZ, SZ), np.float32); c[:ky, :kx] = 1 / (ky * kx); o = np.fft.irfft2(np.fft.rfft2(a) * np.fft.rfft2(c), s=a.shape); return im(o / o.std())
warp = smear(fz, 34, 2); weft = smear(tex.normal(size=(SZ, SZ)), 2, 26); fuzz = smear(tex.normal(size=(SZ, SZ)), 2, 2); clump = smear(tex.normal(size=(SZ, SZ)), 9, 7)
wool = (.42 * warp + .36 * weft + .5 * fuzz + .45 * clump)[ii]; h = np.where(rope, .10 * fuzz[ii], .075 * wool)      # millimetres
# ---- colour
C = lambda c: np.array(c, np.float32)[None]; base = np.where((part == 2)[:, None], C(LOOK['hood']), C(LOOK['cloth'])); base = np.where(rope[:, None], C(LOOK['rope']), base)
fcol = np.broadcast_to(C(LOOK['fade']), base.shape).copy()
if COAT:
    base = np.where((part == 1)[:, None], C(LOOK['hood']), base)
    for k_, c_ in ((3, 'belt'), (6, 'pouch'), (7, 'hose'), (8, 'boot')): base = np.where((part == k_)[:, None], C(LOOK[c_]), base)
    base = np.where((part == 9)[:, None], C((.055, .040, .028)), base); fcol[shawl_] = LOOK['shawl_fade']; fcol[hose] = LOOK['hose_fade']
    if GNOME:
        sys.path.insert(0, C_ + '/Tools'); from robe_cut import dyed; from townsfolk import TOWNSFOLK
        m_ = np.full((SZ, SZ), np.nan, np.float32)
        for q in L('arm').astype(np.float64):      # the sleeves by the low robe's own faces
            x_, y_ = q[:, 0] * SZ - .5, (1 - q[:, 1]) * SZ - .5; x0, x1, y0, y1 = int(max(x_.min() - 2, 0)), int(min(x_.max() + 3, SZ)), int(max(y_.min() - 2, 0)), int(min(y_.max() + 3, SZ)); gy, gx = np.mgrid[y0:y1, x0:x1]; d_ = (y_[1] - y_[2]) * (x_[0] - x_[2]) + (x_[2] - x_[1]) * (y_[0] - y_[2])
            if abs(d_) < 1e-9: continue
            a_ = ((y_[1] - y_[2]) * (gx - x_[2]) + (x_[2] - x_[1]) * (gy - y_[2])) / d_; b_ = ((y_[2] - y_[0]) * (gx - x_[2]) + (x_[0] - x_[2]) * (gy - y_[2])) / d_; c_ = 1 - a_ - b_; in_ = np.minimum(np.minimum(a_, b_), c_) > -.02; near_ = (np.minimum(np.minimum(a_, b_), c_) > -1.0) & np.isnan(m_[y0:y1, x0:x1]); v_ = np.clip(a_ * q[0, 2] + b_ * q[1, 2] + c_ * q[2, 2], 0, 1); m_[y0:y1, x0:x1] = np.where(in_ | near_, v_, m_[y0:y1, x0:x1])
        arm_ = (part == 0) & (np.abs(P[:, 0]) < 1) & (np.where(np.isnan(m_[ii]), dyed(P), m_[ii]) > .5); base[arm_] = LOOK['sleeve']; fcol[arm_] = LOOK['sleeve_fade']
    h = np.where(shawl_, (.09 if GNOME else .17) * (.5 * wool + .5 * clump[ii]), np.where(hose, .10 * wool, h))      # the shawl is thick and hairy
big = fbm(.33, 11); mid = fbm(.06, 21); col = base * (1 + .20 * big + .10 * mid + .055 * wool)[:, None]
nz = blur(n[..., :2], 6); div = (np.gradient(nz[..., 0], axis=1) - np.gradient(nz[..., 1], axis=0)); ridge = blur(div, 5)[ii]; ridge = ridge / (np.abs(ridge).std() + 1e-6); cloth = ~rope
fade = np.clip(.16 + .30 * big + .24 * np.clip(ridge, -1, 2) + (.35 * sst(1.25, 1.55, zz) + .25 * (part == 2)) * (not COAT) + (.12 * shawl_ + .22 * hose * np.exp(-((zz - .50) / .10) ** 2)), 0, .85) * cloth
col = col * (1 - .62 * fade[:, None]) + .62 * fade[:, None] * fcol * (1 + .06 * wool[:, None])
rough = .90 + .03 * mid - .02 * fade
# patches with whip stitches
for side, (cx, cz), (rx, rz), ang, pc in LOOK['patches']:
    sel = cloth & (part == 0) & ((P[:, 1] < -.10) if side == 'f' else (P[:, 1] > .07) if side == 'b' else (P[:, 1] > .0)); q = np.stack([P[:, 0] - cx, P[:, 2] - cz], 1); ca, sa = np.cos(ang), np.sin(ang); q = q @ np.array([[ca, -sa], [sa, ca]]); wob = .004 * vn(P, .03, 77)
    e = np.maximum(np.abs(q[:, 0]) - rx, np.abs(q[:, 1]) - rz) + wob; ins = sel & (e < 0); col[ins] = (C(pc) * (1 + .16 * mid[:, None] + .08 * wool[:, None]))[ins]; h[sel] += (.9 * sst(.0006, -.0018, e))[sel]; col[sel] *= (1 - .45 * np.exp(-((e - .001) / .0022) ** 2))[sel, None]
    al = np.where(np.abs(q[:, 0]) - rx > np.abs(q[:, 1]) - rz, q[:, 1], q[:, 0]); ph = np.abs(((al / .0105 + .25 * np.sin(al * 90)) % 1) - .5); st = np.exp(-(ph / .13) ** 4) * sst(.0052, .0036, np.abs(e + .0008)); col[sel] = (col * (1 - st[:, None]) + st[:, None] * C((.21, .165, .11)))[sel]; h[sel] += (.55 * st)[sel]
# hem: turned up and sewn, worn at the very edge
hem = cloth & (part < 2) & (dist < .05); w_ = np.where(part == 1, .016, .022); ln = np.exp(-((dist - w_) / .0016) ** 2); along = (P[:, 0] * np.cos(3) + np.arctan2(P[:, 1] + .03, P[:, 0]) * .27); dash = (np.abs((along / .0085) % 1 - .5) < .30)
h[hem] += (.75 * sst(w_ + .002, w_ - .001, dist) - .55 * ln)[hem]; col[hem] *= (1 - .30 * ln - .12 * sst(w_, w_ - .004, dist) * 0)[hem, None]; sd = (ln * dash)[:, None] * .5; col[hem] = (col * (1 - sd) + sd * C((.20, .15, .10)))[hem]; h[hem] += (.45 * ln * dash)[hem]
edge = np.exp(-dist / .0035) * (.6 + .4 * vn(P, .012, 31)) * (part < 2) * cloth; col = col * (1 - .5 * edge[:, None]) + .5 * edge[:, None] * fcol
# dirt of the road at the hem, grease on the cuffs and at the belly
d_ = LOOK['dirt']; mud = d_ * (part == 0) * (not COAT) * np.clip(sst(.52, .12, P[:, 2] + .13 * fbm(.10, 41, 4)) * 1.15, 0, 1) * (np.abs(P[:, 0]) < .40); spl = d_ * (part == 0) * (not COAT) * sst(.35, .62, vn(P, .011, 51)) * sst(.62, .2, P[:, 2]) * .7; m_ = np.clip(np.maximum(mud * (.72 + .28 * vn(P, .02, 53)), spl), 0, .92)[:, None]
col = col * (1 - m_) + m_ * C(LOOK['mud']) * (1 + .25 * vn(P, .008, 57)[:, None]); h += .14 * m_[:, 0] * vn(P, .004, 59); rough = rough * (1 - .3 * m_[:, 0]) + .3 * m_[:, 0] * .97
cuff = (part == 0) * (np.abs(P[:, 0]) > .33) * (np.abs(P[:, 0]) < 1) * np.exp(-dist / .035); col *= (1 - (.18 if COAT else .38) * cuff)[:, None]; rough -= .10 * cuff
r_ = rope & ~leather & ~brass; col[r_] *= (1 + .10 * fuzz[ii][r_] + .18 * vn(P, .05, 61)[r_])[:, None]
if cane.any():      # ash wood with the bark off, dark in its grooves, polished by the hand, an iron shoe at the foot
    zc = zz; ring = np.sin(P[:, 0] * 900 + 6 * vn(P, .02, 71)); wood = C((.215, .135, .072)) * (1 + .22 * vn(P, .012, 73) + .16 * vn(P * [1, 1, .15], .0022, 75) + .10 * vn(P, .05, 77))[:, None]; gl = np.clip(-ridge, 0, 2)[:, None]; col = np.where(cane[:, None], wood * (1 - .28 * gl), col); rough = np.where(cane, .62 + .10 * vn(P, .02, 79), rough); h = np.where(cane, .10 * vn(P * [1, 1, .15], .0016, 81), h)
metal = np.zeros(len(P), np.float32)
if COAT:
    body = (part == 0) & (np.abs(P[:, 0]) < .30)
    # the front closes to his right: the edge of the upper panel, its stitching, and a buttonhole under every button
    pl = body & (not GNOME) & (P[:, 1] < -.10) & (P[:, 2] > 1.035) & (P[:, 2] < 1.50); x_ = P[:, 0] + .016 + .0015 * vn(P, .05, 91); h[pl] += (1.1 * sst(-.0008, .0010, x_) - .5 * np.exp(-((x_ - .0075) / .0010) ** 2))[pl]; col[pl] *= (1 - .55 * np.exp(-((x_ + .0006) / .0014) ** 2))[pl, None]
    st = np.exp(-((x_ - .0075) / .0009) ** 2) * (np.abs((P[:, 2] / .0062) % 1 - .5) < .30); col[pl] = (col * (1 - .5 * st[:, None]) + .5 * st[:, None] * fcol)[pl]
    # a woven tape along hem, slits and cuffs: a shade darker, edged with an ochre thread
    tape = (part == 0) & (not GNOME) & (dist < .017) & (np.abs(P[:, 0]) < 1); tx = np.sin(dist * 2 * np.pi / .0028) * .5; col[tape] *= (.66 + .10 * tx)[tape, None]; h[tape] += (.35 + .10 * tx)[tape]
    for q in (.0162, .0030): t_ = np.exp(-((dist - q) / .0011) ** 2) * (part == 0) * (not GNOME) * (np.abs(P[:, 0]) < 1); tw = .55 + .45 * np.sin((P[:, 0] + P[:, 2] + P[:, 1]) * 2 * np.pi / .0045); col = col * (1 - .75 * t_[:, None]) + (.75 * t_ * tw)[:, None] * C((.34, .215, .075)); h += .30 * t_ * tw
    if GNOME:      # gold braid on hem, cuffs, cape and brim; stars in gold thread
        hr_ = TOWNSFOLK[NAME]['hat']; tl = np.radians(hr_['tilt']); q = P - np.array(hr_['to']); q = q @ np.array([[1, 0, 0], [0, np.cos(tl), -np.sin(tl)], [0, np.sin(tl), np.cos(tl)]]); rh = np.hypot(q[:, 0], q[:, 1]) / hr_['r']; hat = part == 2
        lip = hat & (rh > 1.27) & (q[:, 2] > .104 + .010 * vn(P, .3, 201)); foot = hat & (rh < 1.10) & (np.abs(q[:, 2] - .075) < .017)
        br = lip | foot | ((part == 1) & (dist < .011)) | ((part == 0) & (dist < .020) & (np.abs(P[:, 0]) < 1)); tw = np.sin((P[:, 0] + 1.3 * P[:, 1] + P[:, 2]) * 2 * np.pi / .0085) * np.sin((P[:, 0] - 1.1 * P[:, 1] + .8 * P[:, 2]) * 2 * np.pi / .0085)
        col[br] = (C(LOOK['gold']) * (.80 + .22 * tw + .12 * vn(P, .02, 203))[:, None])[br]; h[br] += (.55 + .22 * tw)[br]; rough[br] = .62
        rs = np.random.default_rng(41); got = []; free = ~br & (dist > .035)
        for sel, n_s, r0, r1, gap in ((hat & (rh < 1.02) & (q[:, 2] > .13), 38, .012, .034, .024), (hat & (rh > 1.18) & (q[:, 2] < .10), 13, .013, .020, .05), ((part == 1), 26, .007, .012, .045), ((part == 0) & ~arm_ & (np.abs(P[:, 0]) < 1), 120, .006, .0135, .05)):
            ix = np.nonzero(sel & free)[0]; PS = P[ix]; tries = 0; k_ = 0
            while k_ < n_s and tries < n_s * 30:
                tries += 1; c_ = PS[rs.integers(len(PS))]; R_ = rs.uniform(r0, r1)
                if any(np.linalg.norm(c_ - a_) < R_ + b_ + gap for a_, b_ in got): continue
                nr = np.nonzero(((PS - c_) ** 2).sum(1) < (R_ * 1.25) ** 2)[0]
                if len(nr) < 60: continue
                v = PS[nr] - c_; e_, U_ = np.linalg.eigh(np.cov(v[::max(1, len(v) // 400)].T)); nn_ = U_[:, 0]; ok_ = np.abs(v @ nn_) < .35 * R_; nr = nr[ok_]; v = v[ok_]; up = np.array([0, 0, 1.]) - nn_ * nn_[2]; up /= np.linalg.norm(up) + 1e-9; sd_ = np.cross(up, nn_); th = np.arctan2(v @ sd_, v @ up) + rs.uniform(-.35, .35); rr = np.linalg.norm(v, axis=1) / R_
                f5 = np.abs(((th / (2 * np.pi / 5)) + .5) % 1 - .5) * (2 * np.pi / 5); edge_ = np.cos(np.pi / 5) * .50 / (np.cos(np.pi / 5) * .50 * np.cos(f5) + np.sin(f5) * (1 - .5 * np.cos(np.pi / 5)) / np.sin(np.pi / 5) * .5 + 1e-6); edge_ = .42 / np.maximum(.42 * np.cos(f5) + np.sin(f5) * (1 - .42 * np.cos(np.pi / 5)) / np.sin(np.pi / 5), 1e-6)
                w_ = sst(1.04, .94, rr / edge_); ray = .85 + .15 * np.sign(np.sin(rr * R_ / .0011)); g_ = ix[nr]; col[g_] = col[g_] * (1 - w_[:, None]) + w_[:, None] * C(LOOK['star']) * (ray * (1.06 - .35 * f5))[:, None]; h[g_] += w_ * (.55 + .12 * ray); rough[g_] = rough[g_] * (1 - w_) + .55 * w_; got.append((c_, R_)); k_ += 1
            print('stars', k_, 'of', n_s)
    # leather: pores and fine creases, rubbed lighter on what stands out, dark in its hollows; the road's dust on the boots
    cre = np.abs(vn(P, .0060, 93)) ** .5; po_ = vn(P, .0017, 95); cr2 = np.abs(vn(P * [1, 1, 2.2], .021, 97)) ** .45; rub = np.clip(.26 * ridge * (.6 + .8 * vn(P, .009, 98)) + .30 * vn(P, .03, 99), 0, 1.)
    lc = base * (1 + .28 * vn(P, .07, 101) + .14 * vn(P, .012, 103) + .10 * po_)[:, None] * (.72 + .30 * np.minimum(cre, 1) * np.minimum(cr2 * 1.1, 1))[:, None]; lc = lc * (1 + .85 * rub[:, None]) + .018 * rub[:, None]
    col = np.where(leather[:, None], lc, col); h = np.where(leather, .10 * np.minimum(cre, .6) + .16 * np.minimum(cr2, .5) + .025 * po_, h); rough = np.where(leather, .60 + .10 * vn(P, .02, 105) - .10 * np.clip(rub, 0, 1) + .12 * (part == 9), rough)
    du = (part == 8) * sst(.15, .015, zz + .05 * vn(P, .04, 107)) * (.55 + .45 * vn(P, .012, 109)) * .55 + (part == 9) * .5; du = np.clip(du, 0, .8)[:, None]; col = col * (1 - du) + du * C((.135, .108, .078)); rough = rough + .22 * du[:, 0]
    # brass, dull, brighter on its edges
    bc_ = C((.46, .30, .105)) * (.62 + .30 * np.clip(.6 + .4 * ridge, 0, 1.4) + .14 * vn(P, .006, 111))[:, None]; col = np.where(brass[:, None], bc_, col); rough = np.where(brass, .42 + .10 * vn(P, .004, 113), rough); metal = np.where(brass, .92, 0); h = np.where(brass, .02 * po_, h)
ao = AO[..., 0]; aos = blur(ao, 2)[ii]; ao_ = np.clip(.42 + .58 * np.clip(aos * 1.25, 0, 1), 0, 1); col *= (.62 + .38 * np.clip(aos * 1.3, 0, 1))[:, None]      # the gathers hold a little dirt and shade of their own
H = full(h) / 1000 * ppm; H = np.where(mask, H, blur(H, 3)); dx = (np.roll(H, -1, 1) - np.roll(H, 1, 1)) / 2; dy = (np.roll(H, 1, 0) - np.roll(H, -1, 0)) / 2      # rows run down, v runs up
gm = blur(mask.astype(np.float32), 1); n2 = np.stack([n[..., 0] / np.maximum(n[..., 2], .2) - dx, n[..., 1] / np.maximum(n[..., 2], .2) - dy, np.ones_like(dx)], -1); n2 /= np.linalg.norm(n2, axis=-1, keepdims=True)
def gutter(a):      # colours grow over the empty part of the sheet
    o = a.copy(); k = mask.copy()
    for s in (1, 1, 1, 1, 2, 2, 4, 4, 8, 16, 32, 64, 128):
        for dy_, dx_ in ((0, s), (0, -s), (s, 0), (-s, 0)): r = np.roll(k, (dy_, dx_), (0, 1)) & ~k; o[r] = np.roll(o, (dy_, dx_), (0, 1))[r]; k |= r
    return o
srgb = lambda x: np.where(x <= .0031308, 12.92 * x, 1.055 * np.clip(x, 1e-6, 1) ** (1 / 2.4) - .055)
def save(k, a): Image.fromarray((np.clip(gutter(a), 0, 1) * 255 + .5).astype(np.uint8)).save(f'{OUT}/T_{TWIN or NAME}_PR_Outfit_{k}.png', optimize=True)
save('BC', srgb(full(np.clip(col, .004, .9))))
if TWIN: print('painted', TWIN, col.mean(0)); sys.exit()
save('N', n2 * .5 + .5); save('ORM', full(np.stack([ao_, np.clip(rough, .3 if COAT else .5, 1), metal], 1))); print('painted', col.mean(0))
