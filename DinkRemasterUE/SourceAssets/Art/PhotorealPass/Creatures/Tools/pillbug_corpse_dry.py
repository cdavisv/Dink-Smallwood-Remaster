"""The dead pillbug without its modelled puddle (30 Dec 2026): the flat lobed pool, its drops and its streaks lay on the ground as a
smooth plastic sheet over the blood that the game projects there (Props/tools/blood_splats.py). The shell, the clots and the spilled
guts stay. Run after `pillbug.py corpse`; takes the saved SM_Pillbug_Corpse.blend, removes every gore island lower than 2.6 cm, exports.
    blender -b -t 3 --python pillbug_corpse_dry.py
"""
import bpy, json, os, sys
import numpy as np
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
from crlib import *  # noqa: E402,F403
import bmesh  # noqa: E402
DST = OUT / 'Pillbug'  # noqa: F405
bpy.ops.wm.open_mainfile(filepath=str(DST / 'SM_Pillbug_Corpse.blend')); sc = bpy.context.scene
obs = sorted((o for o in bpy.data.objects if o.name.startswith('SM_Pillbug_Corpse_LOD')), key=lambda o: o.name); lods = []
for ob in obs:
    slot = next(i for i, m in enumerate(ob.material_slots) if 'Gore' in m.name); bm = bmesh.new(); bm.from_mesh(ob.data); bm.faces.ensure_lookup_table(); seen = set(); gone = []; was = len(bm.faces)
    for f in bm.faces:
        if f.index in seen or f.material_index != slot: continue
        isle = []; todo = [f]; seen.add(f.index)
        while todo:
            g = todo.pop(); isle.append(g)
            for v in g.verts:
                for h in v.link_faces:
                    if h.index not in seen and h.material_index == slot: seen.add(h.index); todo.append(h)
        if max(v.co.z for g in isle for v in g.verts) < .026: gone += isle
    bmesh.ops.delete(bm, geom=gone, context='FACES'); bm.to_mesh(ob.data); bm.free(); ob.data.update(); bpy.context.view_layer.update()
    lods.append({'name': ob.name, 'triangles': tri_count(ob)}); log(ob.name, 'faces', was, '->', len(ob.data.polygons), 'size', [round(v, 2) for v in ob.dimensions])  # noqa: F405
f = DST / 'pillbug_corpse_build.json'; info = json.loads(f.read_text()); info.update(lods=lods, dimensions_m=list(obs[0].dimensions)); f.write_text(json.dumps(info, indent=1))
bpy.ops.wm.save_as_mainfile(filepath=str(DST / 'SM_Pillbug_Corpse.blend'), relative_remap=False, compress=True)
from dinkasset import export_ue  # noqa: E402
for o in obs:
    for v in o.data.vertices: v.co *= 100
sc.unit_settings.scale_length = .01
for m in bpy.data.materials:
    if m.node_tree: m.node_tree.nodes.clear()
for o in obs:
    proxy = type('ExportAsset', (), {'renders': [o], 'collision': [], 'armatures': [], 'sockets': []})()
    with export_ue.unhidden([o]): export_ue.export_fbx(proxy, str(DST / 'Export' / (o.name + '.fbx')), 'all', 'Armature')
