"""Black holes in the occlusion channel (red of T_X_PR_Skin_ORM) on the body: where the source body has a second layer of skin the bake saw no
sky at all, and single lost texels lie along some seams. In the game they show as grey patches (the women's left hand, 28 Dec 2026).
Only the skin below the neck is looked at; a hole takes the values around it. Roughness and metal stay as they are.
    blender -b SK_X_Photoreal.blend --python skin_ao_fix.py -- [write]"""
import bpy, os, sys, numpy as np
from PIL import Image, ImageDraw

write = 'write' in sys.argv; o = next(x for x in bpy.data.objects if x.type == 'MESH' and '_Photoreal_LOD0' in x.name); me = o.data
slot = next(i for i, s in enumerate(o.material_slots) if s.material and s.material.name.endswith('_Skin'))
path = next(bpy.path.abspath(n.image.filepath) for n in o.material_slots[slot].material.node_tree.nodes if n.type == 'TEX_IMAGE' and n.image and '_ORM' in n.image.name)
im = Image.open(path); a = np.array(im.convert('RGB')); S = a.shape[0]; head = {g.index for g in o.vertex_groups if g.name.startswith(('head', 'neck', 'jaw', 'eye'))}
face_w = np.array([sum(g.weight for g in v.groups if g.group in head) for v in me.vertices]); uv = me.uv_layers.active.data; m = Image.new('1', (S, S)); d = ImageDraw.Draw(m)
for p in me.polygons:
    if p.material_index == slot and max(face_w[v] for v in p.vertices) < .02: d.polygon([(uv[l].uv[0] * S, (1 - uv[l].uv[1]) * S) for l in p.loop_indices], fill=1)
body = np.array(m); ao = a[..., 0].astype(float); hole = body & (ao < 25)
grow = hole.copy()
for _ in range(3): g = grow.copy(); g[1:] |= grow[:-1]; g[:-1] |= grow[1:]; g[:, 1:] |= grow[:, :-1]; g[:, :-1] |= grow[:, 1:]; grow = g & body
n = int(hole.sum()); print('[PR] skin_ao_fix', path.split('/')[-1], S, 'body texels', int(body.sum()), 'holes', n, f'{100 * n / max(body.sum(), 1):.3f} %')
if write and n:
    good = body & ~grow; val = np.where(good, ao, 0.0); w = good.astype(float); todo = grow.copy()
    for _ in range(400):
        if not todo.any(): break
        sv = np.zeros_like(val); sw = np.zeros_like(w)
        for ax, s in ((0, 1), (0, -1), (1, 1), (1, -1)): sv += np.roll(val * w, s, ax); sw += np.roll(w, s, ax)
        new = todo & (sw > 0)
        if not new.any(): break      # texels with no sound skin around them
        val[new] = sv[new] / sw[new]; w[new] = 1; todo &= ~new
    fixed = grow & ~todo; a[fixed, 0] = np.clip(np.round(val[fixed]), 0, 255); Image.fromarray(a).save(path + '.part', format='PNG'); os.replace(path + '.part', path); print('[PR] skin_ao_fix written', int(fixed.sum()), 'texels')
