"""Preview sheet of the room furnishings on a plaster-coloured wall (Cycles, CPU).
    blender -b _build/RoomFurnish.blend --python room_furnish_review.py -- <out folder> [name-filter]"""
import bpy, sys, os, math
from mathutils import Vector
a = sys.argv[sys.argv.index('--') + 1:]; out = a[0]; flt = a[1] if len(a) > 1 else ''
sc = bpy.context.scene; sc.render.engine = 'CYCLES'; sc.cycles.device = 'CPU'; sc.cycles.samples = 48; sc.cycles.use_denoising = True
sc.render.threads_mode = 'FIXED'; sc.render.threads = 8; sc.render.resolution_x, sc.render.resolution_y = 760, 760; sc.view_settings.view_transform = 'AgX'
names = [c.name for c in bpy.data.collections if c.name.startswith('SM_Room')]
for o in sc.objects: o.hide_render = True
def mat(n, c):
    m = bpy.data.materials.new(n); m.use_nodes = True; m.node_tree.nodes['Principled BSDF'].inputs['Base Color'].default_value = (*c, 1); m.node_tree.nodes['Principled BSDF'].inputs['Roughness'].default_value = 0.95; return m
bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0.016, 2), rotation=(math.pi / 2, 0, 0)); bpy.context.object.data.materials.append(mat('w', (0.42, 0.38, 0.30)))
bpy.ops.mesh.primitive_plane_add(size=8, location=(0, 0, 0)); bpy.context.object.data.materials.append(mat('f', (0.12, 0.06, 0.035)))
for loc, e, c, r in (((-1.6, -2.4, 2.6), 90, (1, 0.72, 0.42), 0.12), ((2.2, -3.2, 2.4), 60, (1, 0.9, 0.8), 0.8)):
    l = bpy.data.lights.new('l', 'POINT'); l.energy = e; l.color = c; l.shadow_soft_size = r; o = bpy.data.objects.new('l', l); o.location = loc; sc.collection.objects.link(o)
cam = bpy.data.objects.new('c', bpy.data.cameras.new('c')); sc.collection.objects.link(cam); sc.camera = cam; cam.data.lens = 50
for n in names:
    if flt and flt not in n: continue
    ob = bpy.data.objects[n + '_LOD0']; ob.hide_render = False
    bb = [ob.matrix_world @ Vector(v) for v in ob.bound_box]; lo = Vector([min(v[i] for v in bb) for i in range(3)]); hi = Vector([max(v[i] for v in bb) for i in range(3)]); c = (lo + hi) / 2; sz = (hi - lo).length
    d = Vector((0.45, -1.0, 0.12)) if hi.z > 0.3 else Vector((0.25, -0.9, 0.95))
    cam.location = c + d.normalized() * sz * 1.45; cam.rotation_euler = (c - cam.location).to_track_quat('-Z', 'Y').to_euler()
    sc.render.filepath = os.path.join(out, n + '.png'); bpy.ops.render.render(write_still=True); ob.hide_render = True
