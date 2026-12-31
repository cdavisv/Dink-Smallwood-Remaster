"""Sample signed terrain heights in world centimetres for placement checks."""
from functools import lru_cache

import numpy as np
from PIL import Image

from check_shore_plants import ENV, read


@lru_cache(maxsize=1)
def terrain(screen_id):
    land = read(ENV/'landforms.json')
    width, height = land['grid']
    screen = next(s for s in land['screens'] if s['screen'] == screen_id)
    x, y = screen['atlas']
    with Image.open(ENV/land['atlas']) as im:
        grid = (np.asarray(im.crop((x, y, x+width, y+height)), dtype=float)-32768)/10
    return grid, np.asarray(screen['corners'])*100, land['grid_px']


def elevation(screen_id, point):
    # Invert the four-corner map and sample the signed heights with
    # the same Catmull-Rom kernel as DinkLandforms::SampleGrid.
    grid, (nw, ne, sw, se), step = terrain(screen_id)
    a, b, c = ne-nw, sw-nw, nw-ne-sw+se
    x, y = .5, .5
    for _ in range(4):
        delta = point[:2] - (nw+a*x+b*y+c*x*y)
        x, y = [x, y] + np.linalg.solve(np.column_stack((a+c*y, b+c*x)), delta)
    x, y = x*600/step, y*400/step
    x, y = np.clip([x, y], 0, np.asarray(grid.shape[::-1])-1)
    i, j = int(x), int(y)

    def cubic(vals, t):
        a, b, c, d = vals
        return b + .5*t*((c-a)+t*((2*a-5*b+4*c-d)+t*(3*b-a-3*c+d)))

    cols = np.clip(np.arange(i-1, i+3), 0, grid.shape[1]-1)
    rows = np.clip(np.arange(j-1, j+3), 0, grid.shape[0]-1)
    return cubic(cubic(grid[np.ix_(rows, cols)].T, x-i), y-j)
