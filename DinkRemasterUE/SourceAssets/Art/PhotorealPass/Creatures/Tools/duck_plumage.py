"""The duck's plumage, second pass on the finished figure (once): a sleek neck and feathers that read one by one.

    python3 -I Tools/duck_plumage.py maps <Duck folder>                         feather cards: shade from the covered root to the light tip
    blender -b <Duck>/SK_Duck.blend --python Tools/duck_plumage.py -- neck <Duck folder>       the neck's own map: relief as soft as down
    blender -b <Duck>/SK_Duck.blend --python Tools/duck_plumage.py -- <out.blend in the same folder>     neck cards off (all meshes, all levels)

The body's cards stay. On the neck they were as large as on the breast and stood off like scales; the skin below has the
small feathers of the neck modelled and baked (duck.py contour), as the head shows them."""
import sys
ARG = sys.argv[sys.argv.index('--') + 1:] if '--' in sys.argv else sys.argv[1:]
if ARG[0] == 'maps':
    import numpy as np
    from pathlib import Path
    from PIL import Image
    T = Path(ARG[1]) / 'Textures'; st = lambda v, a, b: (lambda t: t * t * (3 - 2 * t))(np.clip((v - a) / (b - a), 0, 1))
    for v in ('', '_Bloody'):
        bc = np.asarray(Image.open(T / f'T_Duck_FeatherCards{v}_BC.png').convert('RGBA'), np.float32) / 255; orm = np.asarray(Image.open(T / f'T_Duck_FeatherCards{v}_ORM.png').convert('RGB'), np.float32) / 255
        bc, orm = bc.copy(), orm.copy(); S = len(bc); H, W = S // 2, S // 4; y, x = np.mgrid[0:H, 0:W]; t = y / H          # 0 = tip, 1 = quill
        for r in (0, 1):
            for c in range(4):
                if (r, c) == (1, 3): continue        # the down tuft
                s = np.s_[r * H:(r + 1) * H, c * W:(c + 1) * W]; al = bc[s][..., 3] > .5; half = np.maximum(al.sum(1), 1)[:, None] / 2; mid = (al * x).sum(1)[:, None] / np.maximum(al.sum(1), 1)[:, None]; e = np.clip(np.abs(x - mid) / half, 0, 1)
                k = 1 - .13 * st(t, .30, .74)                      # covered part: light comes through the feathers above, softly
                k *= 1 - .06 * st(e, .55, .95) * st(t, .10, .35)   # the vane's sides dip under the neighbours
                k *= 1 - .07 * np.exp(-(((x - mid) / (W * .018)) ** 2)) * st(t, .06, .2)      # quill
                k *= 1 + .05 * (1 - st(t, .02, .16)); warm = np.array((1.0, .985, .955)) ** st(t, .1, .6)[..., None]
                bc[s][..., :3] *= k[..., None] * warm; orm[s][..., 0] *= 1 - .22 * st(t, .26, .7)
        Image.fromarray((bc.clip(0, 1) * 255 + .5).astype(np.uint8)).save(T / f'T_Duck_FeatherCards{v}_BC.png', optimize=True); Image.fromarray((orm.clip(0, 1) * 255 + .5).astype(np.uint8)).save(T / f'T_Duck_FeatherCards{v}_ORM.png', optimize=True)
    sys.exit()
import bpy, bmesh, random
if ARG[0] == 'neck':      # the baked feathers of the neck were ridges like bark once the cards were off
    import numpy as np
    from pathlib import Path
    from PIL import Image, ImageDraw, ImageFilter
    T = Path(ARG[1]) / 'Textures'; o = bpy.data.objects['SK_Duck_LOD0']; me = o.data; S = Image.open(T / 'T_Duck_Atlas_N.png').size[0]; m = Image.new('L', (S, S)); d = ImageDraw.Draw(m); U = me.uv_layers.active.data
    body = [i for i, x in enumerate(me.materials) if x and x.name == 'MI_Duck_Feather']; ramp = lambda v, a, b: min(max((v - a) / (b - a), 0), 1)
    for p in sorted((p for p in me.polygons if p.material_index in body), key=lambda p: p.center.z):
        c = o.matrix_world @ p.center; w = ramp(c.z, .225, .265) * (1 - ramp(c.z, .355, .385)) * (c.x > .02)
        if w > 0: q = [(U[l].uv[0] * S, (1 - U[l].uv[1]) * S) for l in p.loop_indices]; d.polygon(q, fill=int(255 * w)); d.line(q + q[:1], fill=int(255 * w), width=9)
    k = np.asarray(m.filter(ImageFilter.GaussianBlur(6)), np.float32)[..., None] / 255; print('NECK share', k.mean().round(4))
    def soft(name, r, keep, base=None):
        im = Image.open(T / name).convert('RGB'); a = np.asarray(im, np.float32); b = np.asarray(im.filter(ImageFilter.GaussianBlur(r)), np.float32); return a, b + (a - b) * keep
    a, b = soft('T_Duck_Atlas_N.png', 10, .72); n = (b / 127.5 - 1) * np.array((.72, .72, 1)); n /= np.linalg.norm(n, axis=-1, keepdims=True); Image.fromarray((a * (1 - k) + (n + 1) * 127.5 * k).clip(0, 255).round().astype(np.uint8)).save(T / 'T_Duck_Atlas_N.png', optimize=True)
    for name in ('T_Duck_Atlas_BC.png', 'T_Duck_Atlas_ORM.png'): a, b = soft(name, 8, .7); Image.fromarray((a * (1 - k) + b * k).clip(0, 255).round().astype(np.uint8)).save(T / name, optimize=True)
    sys.exit()
FROM, TO = .238, .285      # neck height over which the cards thin out, rest pose (metres above the ground)
for o in [o for o in bpy.data.objects if o.type == 'MESH' and '_LOD' in o.name and 'Head_LOD' not in o.name]:
    slot = [i for i, m in enumerate(o.data.materials) if m and m.name == 'MI_Duck_FeatherCards']
    if not slot: continue
    bm = bmesh.new(); bm.from_mesh(o.data); seen = set(); cut = []; total = 0; rng = random.Random(28)
    for f0 in bm.faces:
        if f0.material_index != slot[0] or f0 in seen: continue
        st = [f0]; card = []; seen.add(f0)
        while st:
            f = st.pop(); card.append(f)
            for e in f.edges:
                for g in e.link_faces:
                    if g not in seen and g.material_index == slot[0]: seen.add(g); st.append(g)
        total += 1; p = sum((f.calc_center_median() for f in card), f0.calc_center_median() * 0) / len(card); p = o.matrix_world @ p; lim = FROM + (TO - FROM) * rng.random()
        if p.x > .035 and p.z > lim: cut += card
    n = len(cut); bmesh.ops.delete(bm, geom=cut, context='FACES'); bm.to_mesh(o.data); bm.free(); print('PLUMAGE', o.name, 'cards', total, 'faces off', n)
bpy.ops.wm.save_as_mainfile(filepath=ARG[0])
