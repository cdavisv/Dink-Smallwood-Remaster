"""Blend weights for the existing Stonebrook path kit's top UV island.

The face spans eight metres in V and two in the first quarter of U.
Use a periodic profile so adjacent lengths meet even on the long street.
The terrain shader adds nonrepeating centimetre-scale wear in world space.
"""

import math
import struct

SIZE = 128


def soil(u, v):
    """Return the fraction of EarthPath. The rest of the surface is MeadowTurf."""
    phase = math.tau * v
    # The outside 20 cm of the kit can already be missing at a bend.
    offset = 0.034 * math.sin(phase) + 0.014 * math.sin(phase * 3 + 0.4)
    reach = 0.381 + 0.018 * math.sin(phase * 2 + 1.1) + 0.009 * math.sin(phase * 5)
    across = 4 * u - 0.5
    distance = abs(across - offset)
    falloff = min(1.0, max(0.0, (reach - distance) / 0.219))
    pressure = falloff * falloff * (3.0 - 2.0 * falloff)
    # Two scuffed tracks, with sparse grass coming through between them.
    centre = math.exp(-((distance / 0.061) ** 2))
    return pressure * (0.86 - centre * (0.335 + 0.093 * math.sin(phase * 2 - 0.5)))


def write_mask(path):
    # Uncompressed, top-origin TGA. Unreal expects BGR bytes in its importer.
    header = struct.pack("<BBBHHBHHHHBB", 0, 0, 2, 0, 0, 0, 0, 0, SIZE, SIZE, 24, 32)
    data = bytearray(header)
    for y in range(SIZE):
        for x in range(SIZE):
            earth = round(255 * soil(x / (SIZE - 1), y / (SIZE - 1)))
            data.extend((0, 255 - earth, earth))
    path.write_bytes(data)
