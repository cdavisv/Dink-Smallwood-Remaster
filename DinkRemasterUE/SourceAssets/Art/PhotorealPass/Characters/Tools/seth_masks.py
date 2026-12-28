"""Seth: which texels belong to which garment. Rasterises the UV triangles of the assembled LOD0 mesh into
NPC/Seth/Work/mask_outfit.png (R jerkin, G mail shirt, B trousers) and mask_skin.png (R gloved hands, G head), 2048 px,
for seth_outfit.py and seth_skin_post.py (colour alone cannot tell worn leather from olive cloth at the hem).

    blender -b <Characters>/NPC/Seth/SK_Seth_Photoreal.blend --python seth_masks.py"""
import bpy, numpy as np
from pathlib import Path
N = 2048
me = bpy.data.objects['SK_Seth_Photoreal_LOD0'].data
me.calc_loop_triangles()
slot = {m.name.split('_PR_')[-1]: i for i, m in enumerate(me.materials)}
nt = len(me.loop_triangles)
tl = np.empty(nt * 3, np.int32); me.loop_triangles.foreach_get('loops', tl)
tv = np.empty(nt * 3, np.int32); me.loop_triangles.foreach_get('vertices', tv); tv = tv.reshape(-1, 3)
mi = np.empty(nt, np.int32); me.loop_triangles.foreach_get('material_index', mi)
uv = np.empty(len(me.loops) * 2, np.float32); me.uv_layers.active.data.foreach_get('uv', uv); uv = uv.reshape(-1, 2)[tl].reshape(-1, 3, 2)
co = np.empty(len(me.vertices) * 3, np.float32); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
# connected pieces (union-find over triangle vertices)
parent = np.arange(len(co))
def find(i):
    while parent[i] != i:
        parent[i] = parent[parent[i]]; i = parent[i]
    return i
for a, b, c in tv:
    ra, rb, rc = find(a), find(b), find(c); parent[rb] = ra; parent[rc] = ra
root = np.array([find(i) for i in range(len(co))]); troot = root[tv[:, 0]]
kind = np.zeros(nt, np.int8)      # 1 jerkin, 2 mail, 3 trousers, 4 hand, 5 head
for r in np.unique(troot):
    sel = troot == r; s = mi[sel][0]; c = co[root == r]; lo, hi = c.min(0), c.max(0)
    if s == slot['Outfit']:
        kind[sel] = 3 if hi[2] < 1.05 else 2 if hi[0] - lo[0] > .6 else 1
    elif s == slot['Skin']:
        kind[sel] = 4 if hi[2] < 1.3 else 5
def raster(kinds):
    img = np.zeros((N, N, 3), np.uint8)
    for ch, k in enumerate(kinds):
        for t in uv[kind == k]:
            p = t * N; mn = np.floor(p.min(0)).astype(int).clip(0, N - 1); mx = np.ceil(p.max(0)).astype(int).clip(1, N)
            ys, xs = np.mgrid[mn[1]:mx[1] + 1, mn[0]:mx[0] + 1]; xs = xs.clip(0, N - 1); ys = ys.clip(0, N - 1)
            a, b, c = p; d = (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])
            if abs(d) < 1e-9: continue
            px, py = xs + .5, ys + .5
            w1 = ((px - a[0]) * (c[1] - a[1]) - (py - a[1]) * (c[0] - a[0])) / d; w2 = ((b[0] - a[0]) * (py - a[1]) - (b[1] - a[1]) * (px - a[0])) / d
            ins = (w1 >= -.6 / max(abs(d) ** .5, 1)) & (w2 >= -.6 / max(abs(d) ** .5, 1)) & (w1 + w2 <= 1 + .6 / max(abs(d) ** .5, 1))
            img[ys[ins], xs[ins], ch] = 255
    return img[::-1]        # image rows run down, v runs up
work = Path(bpy.path.abspath('//Work'))
for name, kinds in (('mask_outfit', (1, 2, 3)), ('mask_skin', (4, 5))):
    a = raster(kinds); im = bpy.data.images.new(name, N, N, alpha=False)
    px = np.ones((N, N, 4), np.float32); px[..., :3] = a[::-1] / 255.0
    im.pixels.foreach_set(px.ravel()); im.filepath_raw = str(work / (name + '.png')); im.file_format = 'PNG'; im.save()
    print('SETH MASK', name, [round(float((a[..., i] > 0).mean()), 4) for i in range(3)])
