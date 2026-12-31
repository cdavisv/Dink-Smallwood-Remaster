"""The women's shared body carries a second layer of skin in two places (left hand's back: three loose faces; right wrist: seven faces turned
inside out), on every level. The spare faces spoil the shading there: a grey patch on the hand (seen in the game, 28 Dec 2026).
This takes the spare faces out and gives the skin around them its own smooth normals again. A clean mesh is left as it is.
    blender -b SK_X_Photoreal.blend --python skin_layers.py"""
import bpy, bmesh, collections, numpy as np


def edges_of(me, skin, key):
    E = collections.defaultdict(list)
    for p in me.polygons:
        if p.material_index in skin:
            for a, b in p.edge_keys:
                if key[a] != key[b]: E[tuple(sorted((key[a], key[b])))].append(p.index)
    return E


def spare(me, skin, key):
    """Faces of the small pieces that meet the body along edges of three faces and are loose or face inwards."""
    E = edges_of(me, skin, key); par = {p.index: p.index for p in me.polygons if p.material_index in skin}
    def root(x):
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    for f in E.values():
        if len(f) == 2: par[root(f[0])] = root(f[1])
    piece = collections.defaultdict(list)
    for i in par: piece[root(i)].append(i)
    out = []
    for r, faces in piece.items():
        if len(faces) > 40: continue
        own = [E[k] for i in faces for k in {tuple(sorted((key[a], key[b]))) for a, b in me.polygons[i].edge_keys if key[a] != key[b]}]
        if not any(len(f) > 2 for f in own): continue
        n = np.mean([me.polygons[i].normal[:] for i in faces], 0); body = {j for f in own if len(f) > 2 for j in f if len(piece[root(j)]) > 40}
        if not body: continue
        if any(len(f) == 1 for f in own) or n @ np.mean([me.polygons[j].normal[:] for j in body], 0) < 0: out += faces
    return out


total = 0
for o in [x for x in bpy.data.objects if x.type == 'MESH' and '_Photoreal_LOD' in x.name]:
    me = o.data; skin = {i for i, s in enumerate(o.material_slots) if s.material and s.material.name.endswith('_Skin')}
    key = [tuple(float(z) for z in np.round(v.co, 5)) for v in me.vertices]; drop = spare(me, skin, key)
    if not drop: continue
    near = {key[v] for i in drop for v in me.polygons[i].vertices}; keep = np.zeros(len(me.loops) * 3); me.corner_normals.foreach_get('vector', keep)
    a = me.attributes.new('keep_n', 'FLOAT_VECTOR', 'CORNER'); a.data.foreach_set('vector', keep)
    bm = bmesh.new(); bm.from_mesh(me); bm.faces.ensure_lookup_table(); bmesh.ops.delete(bm, geom=[bm.faces[i] for i in drop], context='FACES'); bm.to_mesh(me); bm.free()
    keep = np.zeros(len(me.loops) * 3); me.attributes['keep_n'].data.foreach_get('vector', keep); keep = keep.reshape(-1, 3)
    key = [tuple(float(z) for z in np.round(v.co, 5)) for v in me.vertices]; mean = collections.defaultdict(lambda: np.zeros(3)); fix = []
    for p in me.polygons:
        if p.material_index not in skin: continue
        for l in p.loop_indices:
            k = key[me.loops[l].vertex_index]
            if k in near: mean[k] += np.array(p.normal) * p.area; fix.append((l, k))
    for l, k in fix: keep[l] = mean[k] / max(np.linalg.norm(mean[k]), 1e-12)
    me.attributes.remove(me.attributes['keep_n']); me.normals_split_custom_set(keep.tolist()); me.update()
    left = sum(len(f) > 2 for f in edges_of(me, skin, key).values()); total += len(drop)
    print('[PR] skin_layers', o.name, 'spare faces out', len(drop), 'edges of three faces left', left); assert left == 0, (o.name, left)
if total: bpy.context.preferences.filepaths.save_version = 0; bpy.ops.wm.save_mainfile()
else: print('[PR] skin_layers clean')
