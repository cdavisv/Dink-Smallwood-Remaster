"""Mother's maps, 28 Dec 2026: the crown of the hair gets strand and lock relief and a quiet parting instead of a zigzag; the two false ridges on
the shoulders of the dress go, weave and stitching stay.   python3 mother_maps.py <Textures in> <out dir>   (not on its own output)
   python3 mother_maps.py --dress <T_X_PR_Outfit_BC.png ...>   the shoulders of the other women's colour maps, in place, once
   python3 mother_maps.py --yoke <T_X_PR_Outfit_*.png ...>    the shoulder panels in the tone of the bodice (Mother BC/N/ORM, the girl's BC), in place, once. The maidens and the matron are then made new from Mother's map: npc_variants.py MaidenRed,... (their white trim is painted over it; --yoke on a trimmed map smears it)"""
import sys, pathlib, numpy as np
from PIL import Image
def G(a, s):
    r = int(3 * s + 1); k = np.exp(-.5 * (np.arange(-r, r + 1) / s) ** 2); k /= k.sum()
    for ax in (0, 1):
        p = [(0, 0)] * a.ndim; p[ax] = (r, r); b = np.pad(a, p, 'edge'); n = b.shape[ax]; f = np.fft.rfft(b, axis=ax); sh = [1] * a.ndim; sh[ax] = -1
        K = np.zeros(n); K[:r + 1] = k[r:]; K[-r:] = k[:r]; b = np.fft.irfft(f * np.fft.rfft(K).reshape(sh), n, axis=ax); a = np.take(b, range(r, n - r), ax)
    return a


def bil(a, x, y):
    h, w = a.shape[:2]; x = np.clip(x, 0, w - 1.001); y = np.clip(y, 0, h - 1.001); i, j = x.astype(int), y.astype(int); u, v = x - i, y - j
    if a.ndim == 3: u, v = u[..., None], v[..., None]
    return (a[j, i] * (1 - u) + a[j, i + 1] * u) * (1 - v) + (a[j + 1, i] * (1 - u) + a[j + 1, i + 1] * u) * v


def shoulders(a, normal):
    """the two false ridges out of one dress map (any size of the shared pattern); a: float array, changed in place"""
    f = a.shape[0] / 4096
    for x0, y0, x1, y1, pts in ((1700, 1660, 2000, 1920, [(1766, 1745), (1762, 1790), (1832, 1748), (1842, 1800), (1862, 1840), (1890, 1868), (1850, 1870)]), (2330, 1770, 2580, 1960, [(2385, 1900), (2400, 1868), (2440, 1838), (2505, 1828), (2392, 1925)])):
        sl = slice(int(y0 * f), int(y1 * f)), slice(int(x0 * f), int(x1 * f)); p = a[sl]; Y, X = np.mgrid[sl] / f; D = np.full(X.shape, 1e9)
        for (ax, ay), (bx, by) in zip(pts, pts[1:]):
            if x0 == 1700 and (ax, ay) == (1762, 1790): continue
            u = np.clip(((X - ax) * (bx - ax) + (Y - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2), 0, 1); D = np.minimum(D, np.hypot(X - ax - u * (bx - ax), Y - ay - u * (by - ay)))
        keep = 1 - (D < 24).astype(float); base = G(p * keep[..., None], 16 * f) / np.maximum(G(keep, 16 * f), 1e-3)[..., None]; m = np.clip((27 - D) / 8, 0, 1)[..., None]
        a[sl] = p * (1 - m) + (base + np.clip(p - G(p, 3.2 * f), *((-26, 26) if normal else (-5, 5)))) * m


def yoke(a, normal):
    """the shoulder panels take the tone of the front and back panels they are sewn to; no false slope along the seams. Once per map"""
    f = a.shape[0] / 4096; b = lambda y0, y1, x0, x1: (slice(int(y0 * f), int(y1 * f)), slice(int(x0 * f), int(x1 * f)))
    tone = np.array([127.5, 127.5, 255.]) if normal else a[b(450, 560, 60, 700)].reshape(-1, 3).mean(0)
    for (y0, y1, x0, x1), soft in (((1500, 2050, 1650, 2720), (0, 0, 14, 0)), ((360, 480, 20, 760), (0, 60, 0, 0)), ((1180, 1300, 20, 760), (0, 60, 0, 0))):
        sl = b(y0, y1, x0, x1); p = a[sl]; Y, X = np.mgrid[sl] / f; m = np.ones(X.shape)
        if soft[1]: m *= np.clip((y1 - Y) / soft[1], 0, 1)
        if soft[2]: m *= np.clip((X - x0) / soft[2], 0, 1)
        lo = G(p, 9 * f); base = tone if normal or y0 == 1500 else lo * .35 + tone * .65
        a[sl] = p * (1 - m[..., None]) + (base + np.clip(p - lo, *((-30, 30) if normal else (-14, 14)))) * m[..., None]


if sys.argv[1] == '--yoke':                             # any dress map of the pattern, in place, once
    for p in map(pathlib.Path, sys.argv[2:]):
        a = np.array(Image.open(p).convert('RGB'), float); yoke(a, p.stem.endswith('_N')); Image.fromarray(np.clip(a, 0, 255).round().astype(np.uint8)).save(p, optimize=True); print(p.name, a.shape[0])
    sys.exit()
if sys.argv[1] == '--dress':                            # the other women's colour maps
    for p in map(pathlib.Path, sys.argv[2:]):
        a = np.array(Image.open(p).convert('RGB'), float); shoulders(a, False); Image.fromarray(np.clip(a, 0, 255).round().astype(np.uint8)).save(p, optimize=True); print(p.name, a.shape[0])
    sys.exit()
I, O = map(pathlib.Path, sys.argv[1:3]); O.mkdir(exist_ok=True); rng = np.random.default_rng(7)
# ---- hair crown
X0, Y0, X1, Y1 = 300, 150, 1750, 1600; bcI = Image.open(I / 'T_Mother_PR_Hair_BC.png'); bc = np.array(bcI, float); c = bc[Y0:Y1, X0:X1, :3] / 255
h, w = c.shape[:2]; yy, xx = np.mgrid[:h, :w].astype(float); L = c @ [.3, .59, .11]
def orient(l, s):
    gy, gx = np.gradient(G(l, 1.2)); return .5 * np.arctan2(2 * G(gx * gy, s), G(gx * gx, s) - G(gy * gy, s)) + np.pi / 2      # along the strands
th = orient(L, 14); cx = 1024 - X0 + 8.
for side in (-1, 1):                                    # the zigzag band is filled with the hair next to it, carried along the strands
    d = (xx - cx) * side; m = np.clip((44 - d) / 14, 0, 1) * (d > -1) * np.clip((yy - 560) / 80, 0, 1); q = np.clip(xx + side * 62, 0, w - 1)
    a = bil(np.cos(th), q, yy), bil(np.sin(th), q, yy); slope = np.clip(a[1] / np.where(abs(a[0]) < .25, .25 * np.sign(a[0] + 1e-9), a[0]), -1.6, 1.6)
    c = c * (1 - m[..., None]) + bil(c, xx + side * 46, yy + side * 46 * slope) * m[..., None]
line = cx + 2.5 * np.sin(yy / 90) + 1.2 * np.sin(yy / 31); L = c @ [.3, .59, .11]; th = orient(L, 9)
def lic(noise, n, step=2.):                             # locks: noise smeared along the strands
    s = np.zeros_like(noise)
    for sg in (-1, 1):
        x, y = xx.copy(), yy.copy(); px, py = np.cos(th) * sg, np.sin(th) * sg
        for _ in range(n):
            s += bil(noise, x, y); vx, vy = bil(np.cos(th), x, y), bil(np.sin(th), x, y); f = np.sign(vx * px + vy * py + 1e-9); vx, vy = vx * f, vy * f; x += vx * step; y += vy * step; px, py = vx, vy
    return (s - s.mean()) / s.std()
lock = lic(G(rng.standard_normal((h, w)), 7), 45); fine = lic(G(rng.standard_normal((h, w)), 2.2), 35)
strand = (L - G(L, 6)) / (G(L, 6) + 1e-3); shade = np.clip(1 + .17 * lock + .10 * fine, .48, 1.35) * (1 + .8 * np.clip(strand, -.6, .6))
part = np.exp(-.5 * ((xx - line) / 5.5) ** 2) * np.clip((yy - 420) / 200, 0, 1); near = np.exp(-.5 * ((xx - line) / 26) ** 2) * np.clip((yy - 420) / 200, 0, 1)
new = c * shade[..., None] * (1 - .22 * near)[..., None]; new = new * (1 - .55 * part[..., None]) + np.array([.40, .26, .17]) * .55 * part[..., None]
e = np.array([(xx - cx) / 610, (yy - 640) / 590]); inside = np.clip((1.06 - np.hypot(*e)) / .12, 0, 1)[..., None]; old = bc[Y0:Y1, X0:X1, :3] / 255
bc[Y0:Y1, X0:X1, :3] = np.clip(new * inside + old * (1 - inside), 0, 1) * 255; Image.fromarray(bc.round().astype(np.uint8), bcI.mode).save(O / 'T_Mother_PR_Hair_BC.png')
H = 2.6 * lock + 1.5 * fine + 5 * strand - 7 * part; gy, gx = np.gradient(G(H, .8)); n = np.dstack([-gx, gy, np.full_like(gx, 1.6)]); n /= np.linalg.norm(n, axis=2, keepdims=True)
N = np.array(Image.open(I / 'T_Mother_PR_Hair_N.png').convert('RGB'), float); N[Y0:Y1, X0:X1] = N[Y0:Y1, X0:X1] * (1 - inside) + (n * .5 + .5) * 255 * inside
Image.fromarray(N.round().astype(np.uint8)).save(O / 'T_Mother_PR_Hair_N.png')
# ---- dress shoulders
for t in ('BC', 'N', 'ORM'):
    a = np.array(Image.open(I / f'T_Mother_PR_Outfit_{t}.png').convert('RGB'), float); shoulders(a, t == 'N'); Image.fromarray(np.clip(a, 0, 255).round().astype(np.uint8)).save(O / f'T_Mother_PR_Outfit_{t}.png')
