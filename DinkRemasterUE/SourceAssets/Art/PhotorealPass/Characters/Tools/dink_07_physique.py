"""Stage 7: the hero's builds. Adds the shape keys Physique_Scrawny and Physique_Brawny (see physique.py) to all four
LODs of SK_Dink_Photoreal.blend, writes Dink/physique_report.json (tape measurements of the three builds) and saves.
Re-running replaces the keys. blender -b -P dink_07_physique.py [-- <blend rel to the Characters folder>]"""
import bpy, sys, os, json
sys.path.insert(0, os.path.dirname(__file__))
from prlib import *
import physique as PH
a = args(); blend = OUT / (a[0] if a else 'Dink/SK_Dink_Photoreal.blend')
bpy.ops.wm.open_mainfile(filepath=str(blend))
arm = bpy.data.objects['Armature']; heads = {b.name: list(b.head_local) for b in arm.data.bones}
FACE = None
if blend.name == 'SK_Dink_Photoreal.blend':     # the hero's face follows his build a little (physique.FACE)
    eye = json.loads((blend.parent / 'Work/dink_head.blend.json').read_text())['eyes']['1'][0]
    _o = next(o for o in bpy.data.objects if o.type == 'MESH' and o.name.endswith('_LOD0')); _c = co_np(_o.data)
    _skin = np.unique([i for f in _o.data.polygons if _o.material_slots[f.material_index].material.name.endswith('_Skin') for i in f.vertices])
    _m = _c[_skin]; _m = _m[(np.abs(_m[:, 0]) < .008) & (_m[:, 2] > 1.5)]
    FACE = {'eye': np.array(eye), 'nose': _m[np.argmin(_m[:, 1])]}; log('FACE', {k: v.round(4).tolist() for k, v in FACE.items()})
def pack_parts(me, co):
    """(vertices of the backpack with its flap and clasps, vertices of its straps): the pieces check_hero_pack_poses.py names."""
    from garment_fit import pieces
    bag, strap = [], []
    for slot, vs in pieces(me):
        i = np.array([v.index for v in vs]); low, top = co[i, 2].min(), co[i, 2].max()
        if slot != 'Gear' or top <= 1.16 or np.abs(co[i, 0]).min() >= .26 or low < 1.0: continue
        if top > 1.5: strap.append(i)
        elif low < 1.28 and top > 1.32: bag.append(i)
    return (np.concatenate(bag), np.concatenate(strap)) if bag and strap else (None, None)
def carry_pack(co, d, bag, strap, lift=0.):
    """The pack is a box: it rides out or in with the back as one piece; its straps follow the body and meet it."""
    if bag is None: return d
    d = d.copy(); front = bag[co[bag, 1] <= np.quantile(co[bag, 1], .3)]
    ride = np.array([0, d[front, 1].max(), np.median(d[front, 2])]); d[bag] = ride
    kd = KDTree(len(bag))
    for n, i in enumerate(bag): kd.insert(co[i], n)
    kd.balance(); near = np.array([kd.find(co[i])[2] for i in strap])
    w = 1 - PH._ss(near, .003, .02); back = np.maximum(d[strap, 1], ride[1])     # never less far out than the vest under them
    d[strap, 1] = d[strap, 1] * (1 - w) + back * w; d[strap, 2] = d[strap, 2] * (1 - w) + ride[2] * w
    # off the chest and the back by a hair (never sideways: the big arm swings past there)
    d[strap, 1] += lift * np.sign(co[strap, 1] - .02) * (1 - w)
    return d
report = {'schema': 'dink-hero-physique/1', 'keys': [PH.KEY % b for b in PH.BUILDS], 'lods': [], 'tape_cm': {}}
for lod in range(4):
    ob = next(o for o in bpy.data.objects if o.type == 'MESH' and o.name.endswith('_LOD%d' % lod)); me = ob.data
    if me.shape_keys:
        for k in list(me.shape_keys.key_blocks)[::-1]: ob.shape_key_remove(k)
    co = co_np(me); W = PH.weights_of(ob); BAG = pack_parts(me, co) if FACE else (None, None); ob.shape_key_add(name='Basis', from_mix=False); row = {'mesh': ob.name, 'vertices': len(co)}
    for b in PH.BUILDS:
        d = PH.field(co, W, heads, b, FACE) * PH.KEY_STRENGTH.get(b, 1.0); d = carry_pack(co, d, *BAG, lift=.002 if b == 'Brawny' else 0.); k = ob.shape_key_add(name=PH.KEY % b, from_mix=False)
        k.data.foreach_set('co', np.asarray(co + d, np.float32).ravel()); k.value = 0.0; k.slider_min = 0.0; k.slider_max = 1.0
        mag = np.linalg.norm(d, axis=1)
        row[b] = {'moved_vertices': int((mag > 1e-5).sum()), 'max_mm': round(float(mag.max()) * 1000, 2), 'mean_mm': round(float(mag[mag > 1e-5].mean()) * 1000, 2)}
        if lod == 0:
            zero = np.zeros(len(co)); H = lambda n: np.array(heads[n])
            if not report['tape_cm']:
                # the tape is laid on the SAME vertices for every build: slices are chosen on the exported mesh
                g = lambda *n: sum((W.get(x, zero) for x in n), zero.copy())
                up = lambda A, B, t: H(A) + (H(B) - H(A)) * t
                torso = (g('pelvis', 'spine_01', 'spine_02', 'spine_03', 'spine_04', 'spine_05', 'clavicle_l', 'clavicle_r') > .5) & (co[:, 1] < .12)   # pack left out
                import re as _re; _t = open(os.path.join(os.path.dirname(os.path.abspath(__file__)), 'dink_armband.py')).read(); RX = [int(v) for v in _re.search(r'^RECT = \((\d+), (\d+), (\d+), (\d+)\)', _t, _re.M).groups()]
                uv_ = me.uv_layers.active.data; bare = np.ones(len(co), bool); g_up = g('upperarm_l', 'upperarm_twist_01_l', 'upperarm_twist_02_l') > .5      # the red cloth round the arm is not arm
                for l_ in me.loops:
                    u_, v_ = uv_[l_.index].uv
                    if RX[0] - 8 < u_ * 4096 < RX[2] + 8 and RX[1] - 8 < (1 - v_) * 4096 < RX[3] + 8 and g_up[l_.vertex_index]: bare[l_.vertex_index] = False
                def ring(mask, origin, axis, half=.006):
                    u = np.asarray(axis, float); u = u / np.linalg.norm(u); return (mask & (np.abs((co - origin) @ u) < half), np.asarray(origin, float), u)
                RINGS = {'chest_girth': ring(torso, [0, 0, 1.33], [0, 0, 1]), 'waist_girth': ring(torso, [0, 0, 1.06], [0, 0, 1]),
                         'neck_girth': ring((g('neck_01', 'neck_02') > .15) & (g('head') < .5), up('neck_01', 'head', .45), H('head') - H('neck_01'), .012),
                         'upper_arm_girth': ring((g('upperarm_l', 'upperarm_twist_01_l', 'upperarm_twist_02_l') > .5) & bare, up('upperarm_l', 'lowerarm_l', .45), H('lowerarm_l') - H('upperarm_l')),
                         'forearm_girth': ring(g('lowerarm_l', 'lowerarm_twist_01_l', 'lowerarm_twist_02_l') > .5, up('lowerarm_l', 'hand_l', .25), H('hand_l') - H('lowerarm_l')),
                         'thigh_girth': ring(g('thigh_l', 'thigh_twist_01_l', 'thigh_twist_02_l') > .5, up('thigh_l', 'calf_l', .35), H('calf_l') - H('thigh_l')),
                         'calf_girth': ring(g('calf_l', 'calf_twist_01_l', 'calf_twist_02_l') > .5, up('calf_l', 'foot_l', .3), H('foot_l') - H('calf_l'))}
                SH = (np.linalg.norm(co - H('upperarm_l'), axis=1) < .10) | (np.linalg.norm(co - H('upperarm_r'), axis=1) < .10)
                def tape(c):
                    out = {'shoulder_width': round(float(c[SH, 0].max() - c[SH, 0].min()) * 100, 1)}
                    for name, (sel, origin, u) in RINGS.items(): out[name] = round(PH.girth(c, sel, origin, u, half=1.0) * 100, 1)
                    out['height'] = round(float(c[:, 2].max()) * 100, 1); return out
                report['tape_cm']['Farmhand'] = tape(co)
            report['tape_cm'][b] = tape(co + d)
    report['lods'].append(row)
    if BAG[0] is not None: log('pack', len(BAG[0]), 'straps', len(BAG[1]))
    log('LOD%d' % lod, json.dumps(row))
report['tape_note'] = 'Measured over the clothes on LOD0 in the rest pose (convex girths in cm; the pack and the armband are left out). Farmhand is the exported mesh.'
(OUT / 'Dink/physique_report.json').write_text(json.dumps(report, indent=1) + '\n')
log('TAPE', json.dumps(report['tape_cm']))
if blend.name == 'SK_Dink_Photoreal.blend':
    from dink_blink import build_blink
    build_blink(blend.parent)
save_blend()
log('PHYSIQUE DONE')
