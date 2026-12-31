"""A build of other girth on the mannequin skeleton (the gnome is stouter, the girl slighter than the figure they are made
from): every vertex moves by the bones that carry it, the bones stay where they are, so the shared clips play as before.

    stout(o, arm, co, girth, cloth=None) -> co

`girth`: trunk = {bone: (sideways, front to back)} scales about the spine at that bone; limbs = {thigh | calf | upperarm |
lowerarm: scale about the bone's axis} (twist bones go with their bone); hands = scale of the whole hand about the wrist;
feet = length and width about the ankle; hem = dict(z0, z1, drop): cloth (the `cloth` mask) comes down by `drop` at z1,
stretching from z0, and below z1 the drop runs out to the ground. Used by townsfolk_grow.py and girl_build.py."""
import numpy as np


def stout(o, arm, co, girth, cloth=None):
    if not girth: return co
    B = arm.data.bones; M = np.array(arm.matrix_world)
    def P(v): return (M[:3, :3] @ np.array(v)) + M[:3, 3]
    rule = {}
    for name, (sx, sy) in girth.get('trunk', {}).items():
        if name in B: rule[name] = ('trunk', P(B[name].head_local), sx, sy)
    for stem, g in girth.get('limbs', {}).items():
        for sd in ('l', 'r'):
            b = B[f'{stem}_{sd}']; a = P(b.head_local)
            child = next((ch for ch in b.children if 'twist' not in ch.name and 'corrective' not in ch.name), None)
            c = P(child.head_local) if child is not None else P(b.tail_local)
            ax = (c - a) / np.linalg.norm(c - a); rule[b.name] = ('limb', a, ax, g)
            for ch in b.children:
                if 'twist' in ch.name: rule[ch.name] = ('limb', a, ax, g)
    for sd in ('l', 'r'):
        if girth.get('hands'):
            h = B[f'hand_{sd}']; hp = P(h.head_local)
            for b in [h] + list(h.children_recursive): rule[b.name] = ('ball', hp, girth['hands'])
        if girth.get('feet'):
            f = B[f'foot_{sd}']; fp = P(f.head_local)
            for b in [f] + list(f.children_recursive): rule[b.name] = ('foot', fp, girth['feet'])
    gi = {g.index: rule[g.name] for g in o.vertex_groups if g.name in rule}
    out = co.copy()
    for v in o.data.vertices:
        tot = sum(g.weight for g in v.groups)
        if tot <= 0: continue
        p = co[v.index]; d = np.zeros(3)
        for g in v.groups:
            r = gi.get(g.group)
            if r is None or g.weight <= 0: continue
            if r[0] == 'trunk': q = np.array([p[0] * r[2], r[1][1] + (p[1] - r[1][1]) * r[3], p[2]])
            elif r[0] == 'limb':
                rel = p - r[1]; along = (rel @ r[2]) * r[2]; q = r[1] + along + (rel - along) * r[3]
            elif r[0] == 'ball': q = r[1] + (p - r[1]) * r[2]
            else: q = np.array([r[1][0] + (p[0] - r[1][0]) * r[2], r[1][1] + (p[1] - r[1][1]) * r[2], p[2]])
            d += (q - p) * g.weight / tot
        out[v.index] = p + d
    HEM = girth.get('hem')
    if HEM and cloth is not None and cloth.any():
        z = out[:, 2]; t = np.clip((HEM['z0'] - z) / (HEM['z0'] - HEM['z1']), 0, 1); t = t * t * (3 - 2 * t); t = np.where(z < HEM['z1'], np.clip(z / HEM['z1'], 0, 1), t)
        out[:, 2] = np.where(cloth, z - HEM['drop'] * t, z)
    return out


def carry(targets, sources, arm, girth):
    """`targets` (meshes without weights that sit on the hero: his body volume, his boots) take the weights of the nearest points of `sources` and are made stout by them;
    returns nothing: the meshes are changed. The groups stay on them."""
    from mathutils.kdtree import KDTree
    pts, ws = [], []
    for s in sources:
        nm = {g.index: g.name for g in s.vertex_groups}
        for v in s.data.vertices:
            w = {nm[g.group]: g.weight for g in v.groups if g.weight > 1e-3 and nm[g.group] in arm.data.bones}
            if sum(w.values()) > .5: pts.append(v.co[:]); ws.append(w)
    kd = KDTree(len(pts))
    for i, p in enumerate(pts): kd.insert(p, i)
    kd.balance()
    for o in targets:
        o.vertex_groups.clear(); co = np.array([v.co[:] for v in o.data.vertices]); gr = {}
        for i, p in enumerate(co):
            acc = {}
            for _, j, d in kd.find_n(p, 8):
                q = 1 / (d + .004) ** 2
                for b, w in ws[j].items(): acc[b] = acc.get(b, 0) + w * q
            tot = sum(acc.values())
            for b, w in acc.items():
                if w / tot > .01: gr.setdefault(b, []).append((i, w / tot))
        for b, l in gr.items():
            g = o.vertex_groups.new(name=b)
            for i, w in l: g.add([i], w, 'REPLACE')
        co = stout(o, arm, co, girth); o.data.vertices.foreach_set('co', co.ravel()); o.data.update()
