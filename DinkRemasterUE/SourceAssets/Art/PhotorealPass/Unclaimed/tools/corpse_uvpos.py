"""The corpse mesh as numbers, for corpse_blood.py: the UV triangles and where their corners lie (metres, the body on the ground at z 0).
    blender -b --factory-startup --python corpse_uvpos.py -- <SM_x_Corpse_PR.fbx> <out.npz>"""
import bpy, sys, numpy as np
src, out = sys.argv[sys.argv.index('--') + 1:][:2]
for o in list(bpy.data.objects): bpy.data.objects.remove(o)
bpy.ops.import_scene.fbx(filepath=src); U, P, N = [], [], []
for o in bpy.data.objects:
    if o.type != 'MESH': continue
    me = o.data; me.calc_loop_triangles(); uv = me.uv_layers[0].data; mw = o.matrix_world; co = [mw @ v.co for v in me.vertices]; nr = [mw.to_3x3() @ v.normal for v in me.vertices]
    for t in me.loop_triangles: U.append([uv[i].uv[:] for i in t.loops]); P.append([co[i][:] for i in t.vertices]); N.append([nr[i].normalized()[:] for i in t.vertices])
np.savez(out, uv=np.array(U, np.float32), pos=np.array(P, np.float32), nor=np.array(N, np.float32)); print('UVPOS', len(U), np.array(P).reshape(-1, 3).min(0).round(2), np.array(P).reshape(-1, 3).max(0).round(2))
