"""The parts file of a townsman who keeps the clothes of his Unclaimed source (a robe: townsfolk.py `body='port'`).

    NPC_PORT_ONLY=1 blender -b -t 4 --python npc_port.py -- <Name> <abs>/NPC/<Name>/Work      the source on the mannequin rig, no export
    blender -b -t 4 --python townsfolk_port_pack.py -- <Name>

Reads NPC/<Name>/Work/SK_<Name>_Photoreal.blend (npc_port.py: every LOD of the Unclaimed figure carried onto the
89-bone rig by its own skin weights); writes NPC/<Name>/Work/<name>_packed.blend, the input of dink_06_assemble.py:
the clothes of LOD0 only, with the weights of the port (`weights: keep`). The ported skin, eyes and modelled hair go, and so
does every piece of the outfit that lies inside a `drop` box of the row (the old man's beard, a slab of clay in the
outfit's atlas): head, hands, hair and beard come from the head, skin and groom stages. Pieces inside a `gear` box
(shoes, a cane) go to the Gear slot, which shows the same texture files as the Outfit slot."""
import bpy, sys, os
import numpy as np
sys.path.insert(0, os.path.dirname(__file__))
from prlib import OUT, log, args, save_blend
from townsfolk import TOWNSFOLK
NAME = args()[0]; ROW = TOWNSFOLK[NAME]; DIR = OUT / 'NPC' / NAME; n_ = NAME.lower()
bpy.ops.wm.open_mainfile(filepath=str(DIR / 'Work' / f'SK_{NAME}_Photoreal.blend'))
D = bpy.data.objects; lod0 = D[f'SK_{NAME}_Photoreal_LOD0']
for o in list(D):
    if o.type == 'MESH' and o is not lod0: bpy.data.objects.remove(o, do_unlink=True)
import bmesh
bm = bmesh.new(); bm.from_mesh(lod0.data); bm.faces.ensure_lookup_table()
slot = {i: (m.material.name.split('_PR_')[-1] if m.material else '') for i, m in enumerate(lod0.material_slots)}
seen = set(); kinds = {'drop': [], 'gear': [], 'outfit': []}; report = []


def inside(lo, hi, box): return all(lo[k] >= box[2 * k] and hi[k] <= box[2 * k + 1] for k in range(3))


for f0 in bm.faces:
    if f0.index in seen: continue
    st = [f0]; comp = []; seen.add(f0.index)
    while st:      # one connected piece
        f = st.pop(); comp.append(f)
        for e in f.edges:
            for g in e.link_faces:
                if g.index not in seen: seen.add(g.index); st.append(g)
    P = np.array([v.co[:] for f in comp for v in f.verts]); lo, hi = P.min(0), P.max(0); sl = slot[comp[0].material_index]
    kind = 'drop' if sl != 'Outfit' or any(inside(lo, hi, b) for b in ROW.get('drop', ())) else 'gear' if any(inside(lo, hi, b) for b in ROW.get('gear', ())) else 'outfit'
    kinds[kind].extend(comp); report.append((kind, sl, len(comp), [round(float(x), 2) for x in lo], [round(float(x), 2) for x in hi]))
for r in sorted(report, key=lambda r: -r[2])[:20]: log('piece', *r)
bmesh.ops.delete(bm, geom=kinds['drop'], context='FACES'); bmesh.ops.delete(bm, geom=[v for v in bm.verts if not v.link_faces], context='VERTS')
gear = set(kinds['gear']); bm.faces.ensure_lookup_table()
for f in bm.faces: f.select = f in gear
bm.to_mesh(lod0.data); bm.free(); lod0.data.update()
bpy.context.view_layer.objects.active = lod0; lod0.select_set(True)
bpy.ops.object.mode_set(mode='EDIT'); bpy.ops.mesh.separate(type='SELECTED'); bpy.ops.object.mode_set(mode='OBJECT')
parts = [o for o in bpy.context.selected_objects if o.type == 'MESH']
other = next((o for o in parts if o is not lod0), None)
lod0.name = 'Robe'; lod0.data.name = 'Robe'; lod0['fabric'] = ROW.get('fabric', 'wool'); lod0['mat'] = 'outfit'; lod0['weights'] = 'keep'
if other is not None: other.name = 'Shoes'; other.data.name = 'Shoes'; other['fabric'] = 'leather_boot'; other['mat'] = 'gear'; other['weights'] = 'keep'
def hang_skirt(o, xw=.12, leg_max=.94, calf_max=.42, calf_back=.78, band=.10):
    """A robe's skirt hangs as one cloth between the legs (28 Dec 2026). By the weights of the source each half followed its own leg, calf and
    all: in a step the front opened to the knee and the hem stood out in a flap behind. Below the hips the skirt takes the dress weights of
    gearlib.skirt_weights (pelvis at the top, the thighs blended across the body, a share of the calf at the hem, more of it behind)."""
    from gearlib import sstep
    arm = next(x for x in D if x.type == 'ARMATURE'); zw = arm.data.bones['pelvis'].head_local.z + .02; me = o.data; n = len(me.vertices)
    co = np.array([v.co[:] for v in me.vertices]); names = [g.name for g in o.vertex_groups]; W = np.zeros((n, len(names)))
    for v in me.vertices:
        for g in v.groups: W[v.index, g.group] = g.weight
    for need in ('pelvis', 'thigh_l', 'thigh_r', 'calf_l', 'calf_r'):
        if need not in names: o.vertex_groups.new(name=need); names.append(need); W = np.hstack([W, np.zeros((n, 1))])
    ix = {k: i for i, k in enumerate(names)}; armw = sum(W[:, i] for k, i in ix.items() if k.startswith(('upperarm', 'lowerarm', 'hand', 'clavicle', 'index', 'middle', 'ring', 'pinky', 'thumb')))
    zh = float(np.percentile(co[armw < .05, 2], .5)); t = np.clip((zw - co[:, 2]) / (zw - zh), 0, 1); L = sstep(.04, .38, t) * leg_max; wl = sstep(-xw, xw, co[:, 0])
    kb = sstep(.60, .36, co[:, 2]) * (calf_max + (calf_back - calf_max) * sstep(-.06, .10, co[:, 1])); S = np.zeros_like(W)
    S[:, ix['pelvis']] = 1 - L; S[:, ix['thigh_l']] = L * wl * (1 - kb); S[:, ix['thigh_r']] = L * (1 - wl) * (1 - kb); S[:, ix['calf_l']] = L * wl * kb; S[:, ix['calf_r']] = L * (1 - wl) * kb
    f = (sstep(zw, zw - band, co[:, 2]) * (armw < .05))[:, None]; W = W * (1 - f) + S * f
    small = np.argsort(W, axis=1)[:, :-4]; np.put_along_axis(W, small, 0.0, axis=1); W /= np.maximum(W.sum(1, keepdims=True), 1e-9)
    for i, k in enumerate(names):
        g = o.vertex_groups[k]; g.remove(list(range(n)))
        for v in np.nonzero(W[:, i] > 1e-4)[0]: g.add([int(v)], float(W[v, i]), 'REPLACE')
    log('skirt hangs from', round(zw, 3), 'to', round(zh, 3), 'vertices', int((f > 0).sum()))


if ROW.get('skirt') is not None:
    import skirt_ring; skirt_ring.rebuild(lod0, **ROW.get('cloth', {})); hang_skirt(lod0, **ROW['skirt'])
def shoe_weights(o):
    """Shoes and boots by their place (28 Dec 2026): shaft on the calf, everything below the ankle on the foot, the toes on the ball. The weights
    carried over from the source tore the sole from the upper in every step."""
    from gearlib import sstep
    co = np.array([v.co[:] for v in o.data.vertices]); z, y = co[:, 2], co[:, 1]; f = sstep(.215, .105, z + .30 * (y + .02)); b = f * sstep(-.115, -.175, y)
    for g in list(o.vertex_groups): o.vertex_groups.remove(g)
    for sd, on in (('l', co[:, 0] > 0), ('r', co[:, 0] <= 0)):
        for bone, w in (('calf_', 1 - f), ('foot_', f - b), ('ball_', b)):
            g = o.vertex_groups.new(name=bone + sd)
            for v in np.nonzero(on & (w > 1e-3))[0]: g.add([int(v)], float(w[v]), 'REPLACE')
    log('shoes weighted by place', len(co))


def trousers(o, cut, top=9.):
    """Trousers under a robe follow their own legs, not the skirt's hang, and end inside the boots (28 Dec 2026): their feet stuck out of the boots in
    every step. A piece of the robe that reaches the ground beside the skirt is the trousers; everything of it below `cut` goes,
    and everything above `top`, which no step uncovers (the seat came through the back of the robe)."""
    from gearlib import sstep
    me = o.data; par = list(range(len(me.vertices)))
    def f(x):
        while par[x] != x: par[x] = par[par[x]]; x = par[x]
        return x
    for e in me.edges: par[f(e.vertices[0])] = f(e.vertices[1])
    comp = {}
    for v in me.vertices: comp.setdefault(f(v.index), []).append(v.index)
    idx = np.array(sorted(i for c in comp.values() if min(me.vertices[i].co.z for i in c) < .10 for i in c)); assert len(idx), 'no trousers'
    co = np.array([me.vertices[i].co[:] for i in idx]); z = co[:, 2]; l = sstep(-.05, .05, co[:, 0]); up = sstep(.80, .98, z); kn = sstep(.56, .44, z); W = {'pelvis': up}
    for sd, w in (('l', l), ('r', 1 - l)): W['thigh_' + sd] = (1 - up) * w * (1 - kn); W['calf_' + sd] = (1 - up) * w * kn
    for g in o.vertex_groups: g.remove([int(i) for i in idx])
    for b, w in W.items():
        g = o.vertex_groups.get(b) or o.vertex_groups.new(name=b)
        for i, x in zip(idx, w):
            if x > 1e-3: g.add([int(i)], float(x), 'REPLACE')
    on = set(idx.tolist()); b = bmesh.new(); b.from_mesh(me); dead = [q for q in b.faces if all(v.index in on and (v.co.z < cut or v.co.z > top) for v in q.verts)]; n = len(dead)
    bmesh.ops.delete(b, geom=dead, context='FACES'); bmesh.ops.delete(b, geom=[v for v in b.verts if not v.link_faces], context='VERTS'); b.to_mesh(me); b.free(); me.update(); log('trousers follow the legs, points', len(idx), 'faces cut inside the boots and under the robe', n)


if ROW.get('trousers_cut'): trousers(lod0, *ROW['trousers_cut'])
if other is not None: shoe_weights(other)
extra = []
if ROW.get('undersleeve'):
    # The hero's skin ends at the wrist: inside a wide sleeve the hands hung in the air. An under-sleeve per arm: a narrow
    # tube of the robe's own cloth from the heel of the hand up the forearm into the sleeve, rigid on the forearm bone,
    # its far end closed. It is short (it must not reach the elbow, where it came out through the bent sleeve) and takes
    # one texel of the sleeve's own cloth.
    import math
    from mathutils import Vector
    us = ROW['undersleeve']; arm = next(o for o in D if o.type == 'ARMATURE'); me0 = lod0.data
    rco = np.array([v.co[:] for v in me0.vertices]); ruv = np.zeros((len(me0.vertices), 2)); uvl0 = me0.uv_layers.active.data
    for l in me0.loops: ruv[l.vertex_index] = uvl0[l.index].uv[:]
    for sd in ('l', 'r'):
        E = np.array(arm.data.bones['lowerarm_' + sd].head_local); Wp = np.array(arm.data.bones['hand_' + sd].head_local); ax = (Wp - E) / np.linalg.norm(Wp - E)
        a = np.cross(ax, [0.0, 0.0, 1.0]); a /= np.linalg.norm(a); b = np.cross(ax, a); NS = 10; NR = 5; verts = []; faces = []
        for k in range(NR + 1):
            t = k / NR; c = Wp + ax * (us['over'] - (us['over'] + us['length']) * t); r = us['r0'] + (us['r1'] - us['r0']) * t ** .8
            if k == 0: r *= .94      # the cuff closes on the hand a little
            for j in range(NS):
                ph = 2 * math.pi * j / NS; verts.append(tuple(c + (a * math.cos(ph) + b * math.sin(ph)) * r * (1 + .05 * math.sin(3 * ph + k))))
        for k in range(NR):
            for j in range(NS):
                q = (k * NS + j, k * NS + (j + 1) % NS, (k + 1) * NS + (j + 1) % NS, (k + 1) * NS + j); faces.append(q if sd == 'r' else tuple(reversed(q)))
        cap = tuple(range(NR * NS, NR * NS + NS)); faces.append(cap if sd == 'r' else tuple(reversed(cap)))
        m_ = bpy.data.meshes.new('UnderSleeve_' + sd); m_.from_pydata(verts, [], faces); m_.update(); o_ = bpy.data.objects.new('UnderSleeve_' + sd, m_); bpy.context.scene.collection.objects.link(o_)
        # faces must look outwards whatever the handedness of the frame
        ctr = np.mean(np.array(verts), axis=0); flip = sum(1 for p in m_.polygons[:NS] if (np.array(p.center) - ctr - ax * ((np.array(p.center) - ctr) @ ax)) @ np.array(p.normal) < 0) > NS / 2
        if flip: m_.flip_normals()
        side_ok = (rco[:, 0] > .15) if Wp[0] > 0 else (rco[:, 0] < -.15); idx = np.nonzero(side_ok)[0]; uvl = m_.uv_layers.new(name=me0.uv_layers.active.name)
        mid = E + (Wp - E) * .45; one = int(idx[np.argmin(((rco[idx] - mid) ** 2).sum(1))])      # ONE texel of the sleeve's own cloth, at the middle of the forearm: the nearest-vertex UVs put pale texels of other islands on the tube (a light peg at the elbow in the game)
        for l in m_.loops: uvl.data[l.index].uv = tuple(ruv[one])
        for p in m_.polygons: p.use_smooth = True
        o_['fabric'] = ROW.get('fabric', 'wool'); o_['mat'] = 'outfit'; o_['rigidw'] = 'lowerarm_%s:1.0' % sd; extra.append(o_)
        log('under-sleeve', sd, 'faces', len(m_.polygons), 'from the hand', us['over'], 'up the forearm', us['length'], 'flipped', flip)
for o in (lod0, other):
    if o is None: continue
    for m in list(o.modifiers): o.modifiers.remove(m)
    o.hide_render = False
    log('part', o.name, 'faces', len(o.data.polygons), 'groups', len(o.vertex_groups))
save_blend(filepath=str(DIR / 'Work' / f'{n_}_packed.blend'))
log('packed', NAME, {k: len(v) for k, v in kinds.items()})
