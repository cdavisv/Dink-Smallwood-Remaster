"""Blast holes in a lath-and-plaster wall (Nadine's room, screen 066: 1997 sprites 158/2 and 158/3, black star-shaped scorch
with a charred brown heart). The plaster is blown off down to the laths, some laths are burnt through, the break edge shows
fresh plaster and soot spikes fan out over the wall. Writes WallKits/Decals/T_Wall_BlastHole_<A|B>_{BC,N,ORM}.png (512 px,
BC carries the opacity in alpha; N is OpenGL +Y).   python3 -I wall_blast_decals.py"""
import os
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(os.path.dirname(HERE), 'Decals'); os.makedirs(OUT, exist_ok=True)
C = 512


def noise(rng, n, cells):
    a = rng.random((cells + 3, cells + 3)).astype(np.float32)
    im = Image.fromarray(a, 'F').resize((n * (cells + 3) // cells, n * (cells + 3) // cells), Image.BICUBIC)
    return np.asarray(im)[:n, :n]


def fbm(rng, n, cells, octaves=4):
    s = np.zeros((n, n), np.float32); a = 0.5
    for o in range(octaves):
        s += a * noise(rng, n, cells * 2 ** o); a *= 0.5
    return s / (1 - 0.5 ** octaves)


def blur(a, k):
    n = a.shape[0]; small = Image.fromarray(a.astype(np.float32), 'F').resize((max(2, int(n / k)),) * 2, Image.BOX)
    return np.asarray(small.resize((n, n), Image.BICUBIC))


def ss(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def srgb(x):
    x = np.clip(x, 0, 1); return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def blob(rng, x, y, cx, cy, R, chips):
    """signed distance (px, < 0 inside) of an angular broken outline: plaster breaks in straight-sided chips"""
    dx, dy = x - cx, y - cy; r = np.hypot(dx, dy); th = np.arctan2(dy, dx)
    knots = np.sort(rng.uniform(0, 2 * np.pi, chips)); radii = R * rng.uniform(0.72, 1.22, chips)
    t = (th % (2 * np.pi)); i = np.searchsorted(knots, t) % chips; j = (i - 1) % chips
    a0, a1 = knots[j], knots[i]; span = (a1 - a0) % (2 * np.pi); span = np.where(span == 0, 2 * np.pi, span); u = ((t - a0) % (2 * np.pi)) / span
    # straight edge between two polar knots: radius of the chord at this angle
    p0 = radii[j][..., None] * np.stack([np.cos(a0), np.sin(a0)], -1); p1 = radii[i][..., None] * np.stack([np.cos(a1), np.sin(a1)], -1)
    edge = p0 * (1 - u[..., None]) + p1 * u[..., None]
    return r - np.hypot(edge[..., 0], edge[..., 1])


def spikes(rng, x, y, cx, cy, R, count):
    """soot thrown out along rays: 0..1"""
    dx, dy = x - cx, y - cy; r = np.hypot(dx, dy); th = np.arctan2(dy, dx); s = np.zeros_like(r)
    for _ in range(count):
        a = rng.uniform(0, 2 * np.pi); L = R * rng.uniform(1.3, 2.5); w = rng.uniform(0.10, 0.30)
        d = np.abs(((th - a + np.pi) % (2 * np.pi)) - np.pi)
        s = np.maximum(s, (1 - ss(d, 0.0, w * (1.15 - 0.75 * np.clip(r / L, 0, 1)))) * (1 - ss(r, 0.55 * L, L)))
    return s


def make(name, seed, lobes):
    rng = np.random.default_rng(seed)
    y, x = np.mgrid[0:C, 0:C].astype(np.float32)
    sd = np.full((C, C), 1e9, np.float32); soot = np.zeros((C, C), np.float32); heart = np.zeros((C, C), np.float32)
    for cx, cy, R in lobes:
        sd = np.minimum(sd, blob(rng, x, y, cx, cy, R, int(rng.integers(9, 13))))
        soot = np.maximum(soot, spikes(rng, x, y, cx, cy, R, int(rng.integers(13, 19))))
        heart = np.maximum(heart, 1 - ss(np.hypot(x - cx, y - cy), 0.2 * R, 0.95 * R))
    grain = fbm(rng, C, 6); fine = fbm(rng, C, 40, 3)
    sd = sd + (grain - 0.5) * 9.0
    hole = 1 - ss(sd, -1.2, 1.2)                             # plaster gone
    rim = (1 - hole) * (1 - ss(sd, 2.0, 9.0 + 8.0 * grain))  # the broken edge: thickness of the coat, seen at an angle
    soft = blur(sd, 16)
    mott = fbm(rng, C, 5, 5)
    near = 1 - ss(soft, 2.0, 30.0 + 70.0 * mott)             # heavy soot hugging the break, uneven
    halo = np.clip(np.maximum(soot * ss(mott + 0.5 * fine, 0.42, 0.75) * 0.9, near), 0, 1) * (1 - hole)
    halo = halo * (0.72 + 0.28 * fine)
    # laths: riven strips 3.4 cm on 4.6 cm centres (0.26 cm per px), nailed level, some burnt through near the heart
    pitch, width = 17.5, 12.5
    row = np.floor((y + 5.0 + 3.0 * (noise(rng, C, 3) - 0.5)) / pitch); v = ((y + 5.0) / pitch - row) * pitch
    lath = ss(v, 0.6, 2.2) * (1 - ss(v, width - 1.6, width))
    burnt = ss(heart * (0.2 + 1.5 * fbm(rng, C, 5, 4)) + 0.12 * np.sin(row * 12.9898), 0.60, 0.72)
    scorch = ss(heart * (0.6 + 1.2 * mott), 0.12, 0.5)       # wood blackens towards the burnt-through part
    lath = lath * (1 - burnt)
    char = fbm(rng, C, 28, 3)                                # alligatored char on the wood
    wood = np.stack([0.060 + 0.050 * char, 0.034 + 0.026 * char, 0.020 + 0.012 * char], -1) * (1 - 0.8 * scorch)[..., None]
    ember = heart[..., None] * np.array([0.075, 0.032, 0.012], np.float32) * (0.4 + 0.6 * char[..., None])   # the 1997 brown heart
    cavity = np.array([0.006, 0.005, 0.005], np.float32)
    inside = cavity + lath[..., None] * (wood + ember)
    plaster = np.stack([0.50 + 0.12 * fine, 0.46 + 0.11 * fine, 0.39 + 0.10 * fine], -1) * ((0.45 + 0.55 * ss(sd, 2.0, 8.0)) * (0.3 + 0.7 * ss(mott, 0.35, 0.6)))[..., None]
    sootc = np.array([0.012, 0.011, 0.010], np.float32)
    outside = plaster * rim[..., None] + sootc * (1 - rim[..., None])
    rgb = inside * hole[..., None] + outside * (1 - hole[..., None])
    alpha = np.clip(hole + rim + halo * (1 - rim), 0, 1)
    # hairline cracks running out of the break
    crack = np.zeros((C, C), np.float32)
    for cx, cy, R in lobes:
        for _ in range(4):
            a = rng.uniform(0, 2 * np.pi); px, py = cx + np.cos(a) * R * 0.9, cy + np.sin(a) * R * 0.9; n = int(rng.integers(50, 120))
            for k in range(n):
                a += rng.normal(0, 0.035) + (rng.random() < 0.04) * rng.normal(0, 0.5); px += np.cos(a); py += np.sin(a)
                if 2 <= px < C - 2 and 2 <= py < C - 2: crack[int(py), int(px)] = max(crack[int(py), int(px)], 1.0 - k / n)
    crack = (crack + 0.5 * blur(crack, 2)) * (1 - hole)
    crack = np.clip(crack, 0, 1)
    rgb = rgb * (1 - 0.8 * crack[..., None]); alpha = np.clip(np.maximum(alpha, crack * 0.8), 0, 1)
    border = np.minimum(np.minimum(x, C - 1 - x), np.minimum(y, C - 1 - y)); alpha = alpha * ss(border, 2.0, 22.0)
    # height: wall face 1, laths 0.45, cavity 0
    h = (1 - hole) * (1.0 - 0.25 * rim * 0 ) + hole * (0.45 * lath) - 0.12 * crack
    h = np.asarray(Image.fromarray(h.astype(np.float32), 'F').resize((C, C), Image.BILINEAR))
    gy, gx = np.gradient(h); n = np.stack([-gx * 5.0, gy * 5.0, np.ones_like(h)], -1); n /= np.linalg.norm(n, axis=2)[..., None]
    ao = np.clip(1 - hole * (0.75 - 0.4 * lath) - 0.3 * halo * (1 - rim), 0.05, 1)
    rough = np.clip(0.93 - 0.08 * lath * hole + 0.02 * fine, 0, 1)
    Image.fromarray((np.dstack([srgb(rgb), alpha]) * 255 + 0.5).astype(np.uint8), 'RGBA').save(os.path.join(OUT, f'T_Wall_BlastHole_{name}_BC.png'))
    Image.fromarray((np.clip(n * 0.5 + 0.5, 0, 1) * 255 + 0.5).astype(np.uint8), 'RGB').save(os.path.join(OUT, f'T_Wall_BlastHole_{name}_N.png'))
    Image.fromarray((np.dstack([ao, rough, np.zeros_like(ao)]) * 255 + 0.5).astype(np.uint8), 'RGB').save(os.path.join(OUT, f'T_Wall_BlastHole_{name}_ORM.png'))


make('A', 661, [(256, 250, 92)])                               # 158/2: one burst
make('B', 662, [(196, 190, 92), (322, 318, 100)])              # 158/3: two bursts run together, upper left to lower right
# preview on a plaster-grey ground
tiles = []
for name in 'AB':
    im = np.asarray(Image.open(os.path.join(OUT, f'T_Wall_BlastHole_{name}_BC.png')).convert('RGBA')).astype(np.float32) / 255
    bg = np.ones((C, C, 3), np.float32) * np.array([0.72, 0.70, 0.64]); tiles.append(bg * (1 - im[..., 3:]) + im[..., :3] * im[..., 3:])
Image.fromarray((np.hstack(tiles) * 255).astype(np.uint8)).save(os.path.join(OUT, 'preview_blast.png'))
print('BLAST DECALS OK')
