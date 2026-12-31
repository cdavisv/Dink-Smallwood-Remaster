"""Decal texture sets for the photoreal pass: blood splats (glossy wet blood: gore stays) and burn marks (a black scorch on the ground).
Each set is a 2 x 2 atlas of four variants, 1024 px (the blood 2048 px, painted by blood_splats.py): T_Decal_<Name>_BC (sRGB + alpha), _N (linear, OpenGL +Y), _ORM (linear;
R ambient occlusion, G roughness, B metallic 0). Writes Props/Decals/decals.json and a preview.   python3 -I decals.py"""
import json, os, sys
import numpy as np
from PIL import Image
HERE = os.path.dirname(os.path.abspath(__file__)); OUT = os.path.join(os.path.dirname(HERE), 'Decals'); os.makedirs(OUT, exist_ok=True)
sys.path.insert(0, HERE); import blood_splats  # noqa: E402
C = 512                                                    # one variant cell of the burn marks


def noise(rng, n, cells):
    a = rng.random((cells + 3, cells + 3)).astype(np.float32)
    im = Image.fromarray(a, 'F').resize((n * (cells + 3) // cells, n * (cells + 3) // cells), Image.BICUBIC)
    return np.asarray(im)[:n, :n]


def fbm(rng, n, cells, oct=4):
    s = np.zeros((n, n), np.float32); a = 0.5
    for o in range(oct):
        s += a * noise(rng, n, cells * 2 ** o); a *= 0.5
    return s / (1 - 0.5 ** oct)


def ss(x, a, b):
    t = np.clip((x - a) / (b - a), 0, 1); return t * t * (3 - 2 * t)


def normal(h, k):
    gy, gx = np.gradient(h); n = np.stack([-gx * k, gy * k, np.ones_like(h)], -1); n /= np.linalg.norm(n, axis=2)[..., None]; return n * 0.5 + 0.5


def srgb(x):
    x = np.clip(x, 0, 1); return np.where(x <= 0.0031308, x * 12.92, 1.055 * x ** (1 / 2.4) - 0.055)


def burn(rng):
    """One scorch mark as a signed field (> 0 inside the black heart, in units of its radius): a ragged star, as the 1997
    pictures 158 draw a burn (a black blot with spikes of soot thrown out of it), not a round pit."""
    y, x = np.mgrid[0:C, 0:C].astype(np.float32); cx, cy = C / 2 + rng.uniform(-12, 12), C / 2 + rng.uniform(-12, 12)
    r = np.hypot(x - cx, y - cy); th = np.arctan2(y - cy, x - cx)
    lob = sum(rng.uniform(0.05, 0.16) * np.cos(k * th + rng.uniform(0, 6.28)) for k in (2, 3, 5)); R0 = rng.uniform(80, 100)
    spikes = np.zeros_like(r)
    for _ in range(int(rng.integers(9, 15))):                                   # soot thrown out along rays: broad and short, blurred (long thin ones read as spilt ink)
        a0 = rng.uniform(0, 6.28); w = rng.uniform(0.12, 0.34); ln = rng.uniform(0.04, 0.20)
        d = np.abs(np.angle(np.exp(1j * (th - a0)))); spikes = np.maximum(spikes, ln * np.clip(1 - (d / w) ** 1.6, 0, 1))
    edge = R0 * (1 + lob + spikes) + 46 * (fbm(rng, C, 7) - 0.5) + 16 * (fbm(rng, C, 28) - 0.5)
    return (edge - r) / R0


def burn_set(rng):
    """Four scorch marks on the ground. Black char in the heart, soot spikes, a brown singed rim that breaks up into the
    ground; ash only as sparse fine flecks; hardly any relief and no gloss. The first version (a round pit of crazed
    plates with wide ash patches) read in the game as a pale grey cracked slab lying on the grass."""
    n = 2 * C; D = np.zeros((n, n), np.float32)
    for j in range(2):
        for i in range(2):
            D[j * C:(j + 1) * C, i * C:(i + 1) * C] = burn(rng)
    yy, xx = np.mgrid[0:n, 0:n].astype(np.float32); f1 = fbm(rng, n, 20); f2 = fbm(rng, n, 80); f3 = fbm(rng, n, 220, oct=2)
    heart = ss(D + 0.9 * (f1 - 0.5) + 0.5 * (f2 - 0.5), -0.25, 0.75)                                 # solid black
    soot = ss(D + 0.5 * (f2 - 0.5), -0.34, 0.02)                                 # the singed rim, torn by fine noise
    char = np.array([0.006, 0.0055, 0.005]); singe = np.array([0.020, 0.011, 0.005]); ash = np.array([0.055, 0.052, 0.048])
    col = singe[None, None] * (0.7 + 0.6 * f1)[..., None]
    col = col + (char - col) * heart[..., None]
    col = col * (0.8 + 0.4 * f3)[..., None]                                      # granular char, no plates
    fleck = ss(f3 + 0.35 * f2, 1.02, 1.12) * heart * 0.55                        # sparse fine ash
    col = col + (ash - col) * np.clip(fleck, 0, 1)[..., None]
    edge = ss(np.minimum(np.minimum(xx % C, C - 1 - xx % C), np.minimum(yy % C, C - 1 - yy % C)), 2, 30)
    # smoke stain: soot thins out over more than a radius, so the burn sits in the wall or the ground instead of on it
    halo = ss(D + 0.45 * (f1 - 0.5) + 0.25 * (f2 - 0.5), -1.25, 0.25) ** 1.5 * 0.88
    alpha = np.clip(np.maximum(np.maximum(heart * 0.96, soot * (0.40 + 0.6 * f2)), halo), 0, 1) * edge
    h = -0.25 * ss(D, -0.05, 0.5) + 0.10 * f3 * heart                             # a shallow hollow, fine grain
    rough = np.ones_like(D)
    ao = 1 - 0.2 * heart
    return col, alpha, normal(h, 4.0), np.stack([np.clip(ao, 0, 1), rough, np.zeros_like(rough)], -1)


def save(name, col, alpha, nrm, orm):
    f = {}
    for key, arr, mode in (('BC', np.concatenate([srgb(col), alpha[..., None]], -1), 'RGBA'), ('N', nrm, 'RGB'), ('ORM', orm, 'RGB')):
        p = 'T_Decal_%s_%s.png' % (name, key); Image.fromarray((np.clip(arr, 0, 1) * 255 + 0.5).astype(np.uint8), mode).save(os.path.join(OUT, p), optimize=True); f[key] = p
    return f


rng = np.random.default_rng(1997); state = rng.bit_generator.state          # where the first blood set left the generator: the burn marks stay as they are
state['state']['state'] = 64968001740227584158880984185692931940; state['has_uint32'] = 0; state['uinteger'] = 806559433; rng.bit_generator.state = state
sets = {}
bc = blood_splats.paint(); sets['BloodSplat'] = save('BloodSplat', *bc)
bu = burn_set(rng); sets['BurnHole'] = save('BurnHole', *bu)
man = {'schema': 'dink-decals/1', 'folder': 'DinkRemasterUE/SourceAssets/Art/PhotorealPass/Props/Decals', 'sets': [
    {'name': 'BloodSplat', 'class': 'blood_splat (46 placements)', 'files': sets['BloodSplat'], 'resolution_px': 2048, 'specular': 0.05, 'atlas': '2 x 2 variants, 1024 px cells; pick one cell per placement, random yaw',
     'size_m': 'one cell covers about 0.9 x 0.9 m (the pool is 0.25-0.35 m across)', 'material': 'deferred decal, translucent blend: base colour = BC.rgb, opacity = BC.a, normal = N (OpenGL: flip green), roughness = ORM.G (0.4 damp centre to 0.9 dried rim: soil drinks blood, a mirror finish read as lacquer), metallic 0, specular 0.05 (at 0.5 it turned white against the sun); no emissive',
     'known_weaknesses': 'procedural; four variants only (two fell, two were flung)'},
    {'name': 'BurnHole', 'class': 'burn_hole_decal (26 placements)', 'files': sets['BurnHole'], 'resolution_px': 1024, 'specular': 0.0, 'atlas': '2 x 2 variants, 512 px cells',
     'size_m': 'one cell covers about 1.2 x 1.2 m (the charred pit is 0.5-0.6 m across)', 'material': 'deferred decal, translucent blend: base colour = BC.rgb, opacity = BC.a (scorch halo fades out), normal = N (a shallow hollow), specular 0 (manifest row "specular": a lit black decal with the default specular is grey in the sun), roughness = ORM.G, AO = ORM.R, metallic 0; optional faint ember emissive is not authored',
     'known_weaknesses': 'procedural: a flat scorch (black heart, soot spikes, singed rim), no burnt debris and no depth; four variants only'}]}
json.dump(man, open(os.path.join(OUT, 'decals.json'), 'w'), indent=1)
# preview on a dirt-brown ground, lit from the upper left, with a crude specular so the wet gloss shows
prev = []
for (col, alpha, nrm, orm) in (tuple(m[::2, ::2] for m in bc), bu):
    g = np.array([0.2, 0.15, 0.1]) * (0.8 + 0.4 * fbm(rng, 2 * C, 60))[..., None]; n = nrm * 2 - 1
    L = np.array([-0.5, 0.5, 0.7]); L /= np.linalg.norm(L); Hv = L + np.array([0, 0, 1.0]); Hv /= np.linalg.norm(Hv)
    dif = np.clip(n @ L, 0, 1)[..., None]; sp = (np.clip(n @ Hv, 0, 1) ** (2 / np.clip(orm[..., 1], 0.05, 1) ** 2))[..., None] * (1 - orm[..., 1:2]) * 0.6
    lit = col * (0.35 + 0.9 * dif) + sp; out = g * (0.35 + 0.9 * L[2]) * (1 - alpha[..., None]) + lit * alpha[..., None]
    prev.append((srgb(out) * 255).astype(np.uint8))
Image.fromarray(np.concatenate(prev, 1)).save(os.path.join(OUT, 'preview.png'))
print('decals written', list(sets))
