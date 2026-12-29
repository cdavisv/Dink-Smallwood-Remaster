"""A bake ray that meets a thin double shell (hat brim, petals, hem, hair card) from behind writes a normal that points into the surface: the
game shades it black. A surface seen from behind has the opposite normal, so those texels are turned over. Safe to run again.
    python3 normals_out.py [Corpse_X ...]      (default: every body of the kit)"""
import sys, pathlib, numpy as np
from PIL import Image
K = pathlib.Path(__file__).resolve().parents[1]


def out(rgb):
    """0..1 or 0..255 normals, any shape (..., 3): the same array with inward normals turned over"""
    top = 1.0 if rgb.dtype.kind == 'f' else 255; bad = rgb[..., 2] < top * .498; rgb[bad] = top - rgb[bad]; return bad.mean()


if __name__ == '__main__':
    for d in [K / n for n in sys.argv[1:]] or sorted(p.parent for p in K.glob('*/T_*_PR_N.png')):
        f = d / f'T_{d.name}_PR_N.png'; a = np.array(Image.open(f).convert('RGB')); n = out(a)
        if n: Image.fromarray(a).save(f, optimize=True)
        print(d.name, 'turned over %.3f' % n)
