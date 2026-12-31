"""The duck's last loose flight feathers (once, on the finished figure): in the resting pose the lowest primaries of each folded wing hung
out below the tail like straws. They go, on every mesh and level.

    blender -b <Duck>/SK_Duck.blend --python Tools/duck_stray.py -- <out.blend in the same folder>
"""
import sys

import bmesh
import bpy
import numpy as np

arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE'); act = bpy.data.actions['Duck_Idle']; arm.animation_data_create(); arm.animation_data.action = act; arm.animation_data.action_slot = act.slots[0]; bpy.context.scene.frame_set(30)
for o in [o for o in bpy.data.objects if o.type == 'MESH' and '_LOD' in o.name and 'Head_LOD' not in o.name]:
    slots = [i for i, m in enumerate(o.data.materials) if m and 'FeatherCards' in m.name]; tips = {g.index for g in o.vertex_groups if g.name.startswith('wingtip')}
    if not slots: continue
    e = o.evaluated_get(bpy.context.evaluated_depsgraph_get()); co = np.array([v.co for v in e.to_mesh().vertices]); wt = [sum(g.weight for g in v.groups if g.group in tips) > .8 for v in o.data.vertices]; bm = bmesh.new(); bm.from_mesh(o.data); seen = set(); cut = []; low = []
    for f0 in bm.faces:
        if f0.material_index not in slots or f0 in seen: continue
        st = [f0]; card = []; seen.add(f0)
        while st:
            f = st.pop(); card.append(f)
            for d in f.edges:
                for g in d.link_faces:
                    if g not in seen and g.material_index in slots: seen.add(g); st.append(g)
        vs = sorted({v.index for f in card for v in f.verts})
        if not all(wt[v] for v in vs): continue
        p = co[vs]; low.append((round(float(p[:, 2].min()), 3), round(float(p[:, 0].min()), 3), round(float(p[:, 1].mean()), 3)))
        if p[:, 2].min() < .136: cut += card
    n = len(cut); print('STRAY', o.name, 'wing tip cards', len(low), 'faces off', n, sorted(low)[:8]); bmesh.ops.delete(bm, geom=cut, context='FACES'); bm.to_mesh(o.data); bm.free(); e.to_mesh_clear()
arm.animation_data.action = None; bpy.context.scene.frame_set(1)
if sys.argv[-1].endswith('.blend'): bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
