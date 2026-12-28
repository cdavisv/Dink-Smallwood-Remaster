#!/usr/bin/env python3
"""Colour regrade of finished terrain sets, 23 Dec 2026 (in-game review: audit items 3, 8, 11).

  python3 -I tools/regrade.py RockyGrass [ScorchedSoil ...]

Works on the set's installed BC (and Macro where the recipe says so) and records the grade in set.json and
manifest.json under `regrade`, so a set is never graded twice. Deterministic. The same numbers are noted beside the
recipes in build_sets2.py: a rebuild from the scans has to run this afterwards.

RockyGrass: in the game the meadow layer under the grass carpet is multiplied by grass.ground_tint (0.55, 0.62, 0.42)
and carries standing grass; RockyGrass has neither, so its patches read as pale sand cut-outs in a lawn. The turf part
of the texture takes the same kind of tint and the stones keep a neutral grey a little under their scan value: the
layer's mean luminance lands within 15 % of the tinted meadow and the difference stays in content (stones, thin turf).
"""
import json, sys
from pathlib import Path
import numpy as np
from PIL import Image

ROOT = Path(__file__).resolve().parent.parent


def to_lin(a): return np.where(a <= 0.04045, a / 12.92, ((a + 0.055) / 1.055) ** 2.4)
def to_srgb(a): return np.where(a <= 0.0031308, a * 12.92, 1.055 * np.clip(a, 0, None) ** (1 / 2.4) - 0.055)
def smooth(lo, hi, x):
    t = np.clip((x - lo) / (hi - lo), 0.0, 1.0)
    return t * t * (3 - 2 * t)


def rocky_grass(lin):
    r, g, b = lin[..., 0], lin[..., 1], lin[..., 2]
    mx = lin.max(axis=2) + 1e-6
    green = (g - 0.5 * (r + b)) / mx                    # 0 on grey stone and bare earth, about 0.3 on grass
    turf = smooth(0.02, 0.16, green)[..., None]
    stone = np.array([0.66, 0.66, 0.64]); grass = np.array([0.56, 0.66, 0.44])
    return lin * (stone * (1 - turf) + grass * turf)


def periodic_noise(n, seed, lo, hi, aniso=(1.0, 1.0)):
    """Tileable noise in 0..1: white noise band-passed in the Fourier domain (features of n/hi .. n/lo pixels)."""
    rng = np.random.default_rng(seed)
    f = np.fft.fft2(rng.standard_normal((n, n)))
    ky, kx = np.meshgrid(np.fft.fftfreq(n) * n, np.fft.fftfreq(n) * n, indexing='ij')
    k = np.hypot(kx * aniso[0], ky * aniso[1])
    f *= np.exp(-(k / hi) ** 2) * (1 - np.exp(-(k / lo) ** 2))
    a = np.real(np.fft.ifft2(f))
    a = (a - a.mean()) / (a.std() + 1e-9)
    return a


def scorched_macro(_):
    """The Macro map of ScorchedSoil (one repeat per 34 m in the game: tile 4 m / MacroTileScale 0.118). The stock map is
    three octaves of even noise, which the material's weights average to a faint mottle: the Darklands read as one
    plane. Here the three channels carry one designed field, so the material's +-40 % value and warm/cool drift shows
    at full swing: broad lighter and darker reaches (10-15 m), wind-laid drifts of pale ash a few metres long, and
    dark charred blots of 1-3 m."""
    n = 512                                                            # 6.6 cm per pixel in the game
    broad = periodic_noise(n, 8101, 1.0, 2.6)
    drift = periodic_noise(n, 8102, 1.5, 4.2, aniso=(1.0, 0.42))       # 3-5 m long, 1-2 m wide, laid west-east by the wind
    blots = periodic_noise(n, 8103, 4.0, 9.0)
    grain = periodic_noise(n, 8104, 14.0, 34.0)
    ash = smooth(0.45, 2.1, drift + 0.5 * broad + 0.15 * grain)                      # pale
    char = smooth(0.9, 2.3, blots + 0.2 * grain) * (1 - ash)         # dark
    v = 0.47 + 0.13 * broad + 0.36 * ash - 0.42 * char + 0.025 * grain
    v = np.clip(v, 0.0, 1.0)
    # R carries the value field, G a little more of the ash, B a little more of the char: the material's
    # (0.5, 0.32, 0.18) weights keep almost the whole swing, and the roughness drift follows the ash
    out = np.stack([v, np.clip(v + 0.06 * ash, 0, 1), np.clip(v - 0.06 * char, 0, 1)], axis=2)
    return out


GRADES = {'RockyGrass': ('BC', rocky_grass, 'turf x (0.56, 0.66, 0.44), stones x (0.66, 0.66, 0.64) in linear light, by greenness'),
          'ScorchedSoil': ('Macro', scorched_macro, 'Macro redrawn: broad value reaches, wind-laid ash drifts, charred blots (one field in all three channels)')}


def main(names):
    manifest_path = ROOT / 'manifest.json'
    manifest = json.loads(manifest_path.read_text())
    for name in names:
        kind, fn, note = GRADES[name]
        set_path = ROOT / name / 'set.json'
        row = json.loads(set_path.read_text())
        if row.get('regrade'):
            print(f'{name}: already regraded ({row["regrade"]}), skipped'); continue
        bc = ROOT / row['files'][kind]
        a = np.asarray(Image.open(bc).convert('RGB')).astype(np.float64) / 255.0
        out = to_srgb(np.clip(fn(to_lin(a)), 0, 1)) if kind == 'BC' else fn(a)
        Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8), 'RGB').save(bc, optimize=True)
        row['regrade'] = note
        set_path.write_text(json.dumps(row, indent=1))
        for s in manifest['sets']:
            if s['name'] == name: s['regrade'] = note
        print(f'{name}: {kind} mean {a.reshape(-1, 3).mean(0).round(3)} -> {out.reshape(-1, 3).mean(0).round(3)}')
    manifest_path.write_text(json.dumps(manifest, indent=1))


if __name__ == '__main__':
    main(sys.argv[1:])
