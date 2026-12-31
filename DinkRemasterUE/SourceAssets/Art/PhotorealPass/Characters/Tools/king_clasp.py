"""The King's cloak clasp (rosette and ruby) set back under his beard, in all levels: it stood in front of the hair.
    blender -b -t 2 NPC/King/SK_King_Photoreal.blend --python Tools/king_clasp.py -- <out .blend in the same folder>      once"""
import bpy, sys, numpy as np
BACK = .034
for o in bpy.data.objects:
    if o.type != 'MESH' or '_LOD' not in o.name: continue
    me = o.data; P = np.array([(o.matrix_world @ v.co)[:] for v in me.vertices]); near = (np.abs(P - (-.002, .136, 1.23)) < (.026, .012, .026)).all(1); par = {v: p.material_index for p in me.polygons for v in p.vertices}
    slot = [i for i, m in enumerate(me.materials) if m.name.endswith('_Throne')]; mine = [i for i in np.flatnonzero(near) if par.get(i) in slot]
    for i in mine: w = o.matrix_world @ me.vertices[i].co; w.y += BACK; me.vertices[i].co = o.matrix_world.inverted() @ w
    print('CLASP', o.name, len(mine))
bpy.ops.wm.save_as_mainfile(filepath=sys.argv[-1])
