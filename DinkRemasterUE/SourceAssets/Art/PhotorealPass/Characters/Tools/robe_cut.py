"""Measures of the simulated clothes that more than one step needs (robe_sim.py cuts by them, robe_build.py and robe_pack.py read what is trunk and what is sleeve)."""
import numpy as np
# the gnome's tunic: height, half width, front, back of the trunk's pattern (his girth: townsfolk.py)
TUNIC = np.array([(1.545, .115, -.060, .115), (1.505, .185, -.095, .170), (1.45, .255, -.150, .225), (1.36, .280, -.215, .250), (1.22, .275, -.270, .235), (1.10, .265, -.315, .190), (1.00, .262, -.318, .172),
                  (.90, .272, -.310, .178), (.75, .300, -.318, .205), (.55, .338, -.335, .245), (.34, .372, -.352, .285)])
HEM = .395      # below the knee, above the boot tops: the short man of the pictures shows boots, no long shins


def half(z): return np.interp(z, TUNIC[::-1, 0], TUNIC[::-1, 1])
def sleeve(p, a=-.012, b=.050):      # how much of a point of the pattern is sleeve
    t = np.clip((np.abs(p[:, 0]) - half(p[:, 2]) - a) / (b - a), 0, 1); return t * t * (3 - 2 * t) * np.clip((p[:, 2] - .93) / .05, 0, 1)
def dyed(p):      # how much of it is yellow sleeve: the cloth that hangs between the arm and the side belongs to the dark tunic (shoulder and elbow of the hanging arm: .19, 1.436 and .35, 1.209)
    s = np.stack([np.abs(p[:, 0]) - .19, p[:, 2] - 1.436], 1); t = np.clip((s @ [.576, -.817] - .28) / .14, 0, 1); d = s @ [-.817, -.576] - .050 - .14 * t * t * (3 - 2 * t)
    return sleeve(p) * np.clip(.5 - d / .03, 0, 1)
