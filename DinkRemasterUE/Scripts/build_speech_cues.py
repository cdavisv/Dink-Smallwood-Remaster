"""Bake jaw and lip curves from the shipped dialogue takes. Run with NumPy and libsndfile."""
import argparse
import base64
import csv
import ctypes as ct
import ctypes.util
import json
from pathlib import Path

import numpy as np

ROOT = Path(__file__).resolve().parents[1]
VOICES = ROOT / 'SourceAssets/Audio/Voice'
DATA = ROOT / 'Content/Dink/Data/Audio'
RATE = 40


class Info(ct.Structure):
    _fields_ = [('frames', ct.c_int64), ('rate', ct.c_int), ('channels', ct.c_int),
                ('format', ct.c_int), ('sections', ct.c_int), ('seekable', ct.c_int)]


def decoder():
    lib = ct.CDLL(ct.util.find_library('sndfile') or 'libsndfile.so.1')
    lib.sf_open.argtypes = (ct.c_char_p, ct.c_int, ct.POINTER(Info))
    lib.sf_open.restype = ct.c_void_p
    lib.sf_readf_float.argtypes = (ct.c_void_p, ct.c_void_p, ct.c_int64)
    lib.sf_readf_float.restype = ct.c_int64
    lib.sf_close.argtypes = (ct.c_void_p,)
    return lib


def read(lib, path):
    info = Info()
    stream = lib.sf_open(bytes(path), 0x10, ct.byref(info))
    if not stream:
        raise RuntimeError(f'Cannot decode {path.name}')
    try:
        samples = np.empty((info.frames, info.channels), np.float32)
        count = lib.sf_readf_float(stream, samples.ctypes.data, info.frames)
        if count < info.rate // 10 or not np.isfinite(samples[:count]).all():
            raise ValueError(path.name)
        return samples[:count].mean(axis=1), info.rate
    finally:
        lib.sf_close(stream)


def curves(samples, rate):
    # Measure the voice every 25 ms through an overlapping 45 ms Hann window.
    # High-frequency consonants alone should not open the jaw like a vowel.
    size = int(rate * .045) // 2 * 2
    padded = np.pad(samples, size // 2)
    starts = np.arange(0, len(samples), rate / RATE).astype(int)
    frames = np.lib.stride_tricks.sliding_window_view(padded, size)[starts]
    spectrum = np.abs(np.fft.rfft(frames * np.hanning(size), n=1 << (size - 1).bit_length())) ** 2
    bins = np.linspace(0., rate / 2, spectrum.shape[1])

    def band(low, high):
        return spectrum[:, (bins >= low) & (bins < high)].sum(axis=1)

    low, mid, back, front = band(85, 390), band(390, 950), band(950, 1550), band(1550, 3000)
    energy = low + mid + back + front
    peak = max(float(np.percentile(energy, 95)), 1.e-5)
    level = np.clip((10 * np.log10(energy / peak + 1.e-8) + 34) / 34, 0., 1.)
    opening = np.sqrt(mid / (low + mid + 1.e-6))
    jaw = level ** 1.4 * (.39 + .61 * opening)
    # A low second resonance favours a rounded mouth. Bright vowels favour
    # spread lips. Normalise to the take so different voices retain contrast.
    colour = np.log((front + peak * .0003) / (back + peak * .0003))
    voiced = colour[level > .45]
    centre = np.median(voiced) if len(voiced) else 0.
    lips = np.tanh((colour - centre) * .85) * level * .86

    def smooth(x):
        return np.convolve(x, [.09, .23, .36, .23, .09], mode='same')

    # Two bytes per frame. 128 on the second axis means relaxed lips.
    result = np.column_stack((255 * smooth(jaw), 128 + 127 * smooth(lips)))
    result[[0, -1]] = (0, 128)
    return np.clip(np.rint(result), 0, 255).astype('uint8')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--check', action='store_true')
    args = parser.parse_args()
    sources = json.loads((DATA / 'voice.json').read_text())['lines']
    with (VOICES / 'voice_lines.csv').open(encoding='utf-8-sig') as f:
        cast = {r['id']: r['kind'] for r in csv.DictReader(f)}
    lib = decoder()
    out = {}
    for key, line in sorted(sources.items()):
        if cast[key] != 'dialogue':
            continue
        samples, hz = read(lib, VOICES / line['voice'] / (key + '.mp3'))
        if abs(len(samples) / hz - line['duration_s']) > .12:
            raise ValueError('Duration mismatch for ' + key)
        out[key] = base64.b64encode(curves(samples, hz).tobytes()).decode('ascii')
    fallback = sorted(k for k, v in cast.items() if v == 'dialogue' and k not in sources)
    payload = json.dumps(dict(schema='dink-speech/1', hz=RATE, fallback=fallback, lines=out), indent=1) + '\n'
    path = DATA / 'speech.json'
    if args.check:
        if path.read_text() != payload:
            raise SystemExit('Rebuild speech.json from voice.json')
    else:
        path.write_text(payload)
    print(f'{len(out)} dialogue tracks from {len(sources)} voice entries')


if __name__ == '__main__':
    main()
