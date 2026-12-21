"""Lake ice, second look (30 Nov 2026). The first Ice set (14 Nov) was drawn for a parallax material that master does not
have: eleven fracture sheets, sixty hairlines and bubble clouds on a 4 m tile, its H the depth of each thing inside the
ice. In master's layer material that read as a white net (the 4 m tile repeating), the cracks pushed spikes through the
bank (H is the height blend there), and nothing was glossy. This set is for the material as it is:

  * a 30 m tile with fractures of several lengths, clustered bubbles and wind-blown frost;
  * H is flat and at the bottom, so every neighbouring layer (snow, bank earth, rock) lies OVER the ice edge with its
    own relief and the ice never spikes into the bank;
  * the ORM's blue channel (metallic, 0 in every other set) is 1: `Scripts/import_environment_materials.py` reads it as
    the "glossy sheet" flag (no roughness floor, full specular, no far lookup, no macro drift, no detail normal).
"""
import sys
import numpy as np
from PIL import Image, ImageDraw
from tl import *
bs = sys.modules.get('__main__')
R, PAL, recipe = bs.R, bs.PAL, bs.recipe


def _cracks(seed, count, length, width, wander, branch=0.0, fade=0.0):
    """periodic image of meandering crack lines; length as a fraction of the tile, width in px (drawn 4x, reduced)"""
    r = np.random.default_rng(seed)
    K = 2                                                             # supersampling of the drawing
    M = N * K
    im = Image.new('L', (M * 3, M * 3), 0)
    d = ImageDraw.Draw(im)
    step = 10 * K

    def run(x, y, a, steps, w, lvl):
        pts = [(x, y)]
        for i in range(steps):
            a += r.normal(0, wander)
            if r.uniform() < 0.01:
                a += r.choice([-1, 1]) * r.uniform(0.25, 0.7)         # a kink where the sheet broke round a flaw
            x += np.cos(a) * step; y += np.sin(a) * step
            pts.append((x, y))
            if branch and lvl == 0 and r.uniform() < branch:
                run(x, y, a + r.choice([-1, 1]) * r.uniform(0.5, 1.1), int(steps * r.uniform(0.08, 0.2)), max(w * 0.6, 1), 1)
        for ox in (0, M, 2 * M):
            for oy in (0, M, 2 * M):
                d.line([(px + ox, py + oy) for px, py in pts], fill=255, width=max(int(round(w * K)), 1), joint='curve')
    for i in range(count):
        run(r.uniform(0, M), r.uniform(0, M), r.uniform(0, 2 * np.pi), int(length * M / step * r.uniform(0.6, 1.2)), width, 0)
    a = np.asarray(im.crop((M, M, 2 * M, 2 * M)).resize((N, N), Image.BOX), np.float32) / 255.0
    if fade:
        a = a * np.clip(0.75 + fade * fbm(seed + 77, 0.3, 0.04, 1.2), 0.15, 1.0)     # a crack is not equally open along its length
    return a


@recipe
def Ice():
    T = 30.0
    major = _cracks(501, 7, 0.47, 1.6, 0.021, branch=0.018, fade=0.36)
    minor = _cracks(502, 28, 0.072, 0.68, 0.045, fade=0.65)
    line = np.clip(gblur(major, 0.48) * 1.2, 0, 1)                     # the crack itself, about 2 cm
    halo = np.clip(gblur(major, 3.6) * 4.5, 0, 1)                        # the milky plane that hangs under it
    hair = np.clip(gblur(minor, 0.5) * 1.1, 0, 1)
    milk = cover(fbm(485, 0.42, 0.018, 1.67), 0.36, 1.85)                   # cloudy, air-rich ice: broad and soft
    r = np.random.default_rng(483)
    bub = np.zeros((N, N), np.float32)
    bub[r.uniform(size=(N, N)) > 0.9976] = 1.0
    bub = np.clip(gblur(bub * cover(fbm(484, 0.09, 0.015, 1.4), 0.12, 0.4), 0.9) * 7.0, 0, 1)
    # only a little longer than wide: the layer material mixes in a quarter-turned lookup of the tile, and long streaks
    # would cross each other there
    f = fbm(486, 0.135, 0.003, 1.45, aniso=(1.0, 0.48)) + 0.23 * fbm(487, 0.012, 0.002, 1.0)
    frost = cover(f, 0.005, 1.15) ** 1.4                                # thin wisps of blown snow lying on the sheet
    # clear ice over deep water under a blue sky; in the game the snow screens' exposure lifts it (50, 96, 142 came out pale cyan)
    body = srgb2lin(np.array([38, 78, 113], np.float32) / 255.0)
    cloudy = srgb2lin(np.array([93, 135, 160], np.float32) / 255.0)
    white = srgb2lin(np.array([226, 236, 242], np.float32) / 255.0)
    bc = body * (1 + 0.115 * fbm(488, 1.0, 0.12, 1.8))[..., None]
    bc = bc + (cloudy - bc) * (milk * 0.5)[..., None]
    for m, k in ((halo, 0.24), (hair, 0.4), (bub, 0.3), (line, 0.69)):
        bc = bc + (white - bc) * (m * k)[..., None]
    bc = bc + (white * np.float32(0.97) - bc) * (frost * 0.7)[..., None]
    surf = frost * (0.0012 + 0.0004 * fbm(490, 0.01, 0.002, 0.8)) - line * 0.0003      # the sheet is flat: grain only where snow lies
    n = normal_from_height(surf, T / N)
    rough = np.clip(0.07 + 0.03 * milk + 0.12 * line + 0.6 * frost + 0.012 * fbm(491, 0.05, 0.004, 1.0), 0.05, 1)
    s = {'bc': np.clip(bc, 0, None).astype(np.float32), 'n': n,
         'h': np.zeros((N, N), np.float32), 'ao': np.ones((N, N), np.float32), 'rough': rough, 'used': []}
    info = write_set('Ice', s, T, ['ice'], seed=41,
                     note='Lake ice with branching stress fractures, fine hairlines, clouds of trapped air and windblown frost across a 30 m field. The height channel lets the banks overlap the ice. ORM blue marks the glossy surface.',
                     weaknesses='The underwater fractures use colour and roughness without true refraction. At distance the smallest hairlines merge into the ice.')
    # ORM blue: the glossy-sheet flag of the terrain material (metallic is not an output of M_Env_Terrain)
    d = os.path.join(TERRAIN, 'Ice')
    orm = np.asarray(Image.open(os.path.join(d, 'T_Terrain_Ice_ORM.png')).convert('RGB')).copy()
    orm[..., 2] = 255
    Image.fromarray(orm, 'RGB').save(os.path.join(d, 'T_Terrain_Ice_ORM.png'))
    Image.fromarray(np.zeros((N, N), np.uint16)).save(os.path.join(d, 'T_Terrain_Ice_H.png'))
    Image.fromarray(np.full((512, 512, 3), 128, np.uint8), 'RGB').save(os.path.join(d, 'T_Terrain_Ice_Macro.png'))
    info['height_range_m'] = 0.0
    info['height_note'] = 'H is 0 everywhere: the ice is the lowest layer of every height blend'
    info['colour_spaces']['ORM'] = 'linear; R AO, G roughness, B = 1: glossy sheet flag of M_Env_Terrain (0 in every other set)'
    info['colour_spaces']['Macro'] = 'flat mid grey: a frozen sheet has no field-scale value drift'
    json.dump(info, open(os.path.join(d, 'set.json'), 'w'), indent=1)
    return info
