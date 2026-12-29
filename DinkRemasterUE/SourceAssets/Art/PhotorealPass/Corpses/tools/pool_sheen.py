"""Blood pools seen against the sun turned pale pink: thin blood that has soaked in is not a mirror. The roughness of the sheet goes from .25-.65 to
.36-.72 (thick, still wet blood stays the smoothest); the soak master carries Specular .1 (a soaked stain, not plastic). Once: the manifest remembers it.
    python3 pool_sheen.py, then make_kit_manifest.py"""
import json, pathlib, numpy as np
from PIL import Image
K = pathlib.Path(__file__).resolve().parents[1]
for p in sorted(K.glob('*/T_*_Pool_ORM.png')):
    f = p.parent / 'manifest.json'; m = json.loads(f.read_text())
    if m.get('pool_sheen'): print(p.parent.name, 'done before'); continue
    a = np.array(Image.open(p).convert('RGB')); r = a[..., 1] / 255; a[..., 1] = np.clip(.36 + (r - .25) * .9, 0, 1) * 255 + .5
    Image.fromarray(a).save(p, optimize=True); m['pool_sheen'] = 1; f.write_text(json.dumps(m, indent=1)); print(p.parent.name, 'median', round(float(np.median(r)), 2), '->', round(float(np.median(a[..., 1]) / 255), 2))
