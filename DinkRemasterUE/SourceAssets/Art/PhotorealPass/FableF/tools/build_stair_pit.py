"""The stair opening of an upper floor (428 frames 2 and 4) as a hole: the black board and its five painted treads are
cut out of SM_Stair_Well_L/R_PR and the opening is closed by one quad with its own material slot, MI_Stair_Pit. That
material (kit importer, materials row "procedural": "stairwell") draws the flight going down inside the floor by ray
marching a stepped box under the quad, so the treads, the risers and the walls of the well shift against the curb as the
camera moves, and sink into the dark. The room's floor mesh cannot be cut (it is a kit module shared by every room);
this is the hole seen through it.

Reads and rewrites the two FBX files in place (LODs kept). Run once after build_stairs.py:

    DINK_CPU=1 blender -b --factory-startup -t 4 --python tools/build_stair_pit.py
"""
import bpy, bmesh, os, json
import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
KIT = os.path.dirname(HERE)
RISE, GO = 3.5 / 18, 0.235                     # as build_stairs.py
PIT = 'MI_Stair_Pit'


def process(name, down_positive_x):
    folder = os.path.join(KIT, 'stairs_wood', name)
    fbx = os.path.join(folder, 'SM_%s_PR.fbx' % name)
    bpy.ops.wm.read_factory_settings(use_empty=True)
    bpy.ops.import_scene.fbx(filepath=fbx)
    obs = sorted([o for o in bpy.data.objects if o.type == 'MESH'], key=lambda o: o.name)
    mat = bpy.data.materials.new(PIT)
    rect = None
    for ob in obs:
        bpy.context.view_layer.objects.active = ob
        ob.select_set(True)
        bpy.ops.object.transform_apply(location=True, rotation=True, scale=True)
        ob.select_set(False)
        if PIT in [m.name.split('.')[0] for m in ob.data.materials if m]:
            raise SystemExit(name + ' has its pit already')
        bm = bmesh.new()
        bm.from_mesh(ob.data)
        co = np.array([v.co for v in bm.verts])
        lo, hi = co.min(0), co.max(0)
        # the opening: inside the curbs (0.09 m boards on three sides, the newel line on the fourth); found on LOD0, kept for the others
        if rect is None:
            low = [f for f in bm.faces if f.normal.z > 0.9 and 0.003 < f.calc_center_median().z < 0.007]
            pts = np.array([v.co for f in low for v in f.verts])
            rect = (pts[:, 0].min(), pts[:, 0].max(), pts[:, 1].min(), pts[:, 1].max())
            print('PIT', name, 'opening', [round(float(x), 3) for x in rect])
        x0, x1, y0, y1 = rect
        # everything of the board and the painted treads: faces wholly inside the opening and below the curb's top
        gone = [f for f in bm.faces if all(x0 - 0.002 <= v.co.x <= x1 + 0.002 and y0 - 0.002 <= v.co.y <= y1 + 0.002 and v.co.z < 0.035 for v in f.verts)]
        bmesh.ops.delete(bm, geom=gone, context='FACES')
        uv = bm.loops.layers.uv.verify()
        ob.data.materials.append(mat)
        slot = len(ob.data.materials) - 1
        z = 0.032      # level with the first tread the board carried: above every room floor the well stands on, inside the 7 cm curb
        corners = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
        vs = [bm.verts.new((x, y, z)) for x, y in corners]
        f = bm.faces.new(vs)
        f.material_index = slot
        f.normal_update()
        if f.normal.z < 0:
            f.normal_flip()
        for loop in f.loops:
            u = (loop.vert.co.x - x0) / (x1 - x0)
            loop[uv].uv = ((u if down_positive_x else 1.0 - u), (loop.vert.co.y - y0) / (y1 - y0))
        bm.to_mesh(ob.data)
        bm.free()
    bpy.ops.object.select_all(action='DESELECT')
    for o in obs:
        o.select_set(True)
    bpy.context.view_layer.objects.active = obs[0]
    bpy.ops.export_scene.fbx(filepath=fbx, use_selection=True, apply_unit_scale=True, global_scale=1.0, apply_scale_options='FBX_SCALE_ALL', axis_forward='Y', axis_up='Z',
                             bake_space_transform=False, use_triangles=True, mesh_smooth_type='FACE', use_tspace=False, add_leaf_bones=False, bake_anim=False, path_mode='STRIP',
                             object_types={'MESH', 'EMPTY'}, colors_type='NONE', use_mesh_modifiers=True)
    mp = os.path.join(folder, 'manifest.json')
    m = json.load(open(mp))
    x0, x1, y0, y1 = rect
    m['extra_materials'] = {PIT: {'procedural': 'stairwell', 'size_m': [round(float(x1 - x0), 3), round(float(y1 - y0), 3)], 'rise_m': round(RISE, 4), 'going_m': GO,
                                  'wood': [0.165, 0.092, 0.04]}}
    m['lod0_triangles'] = len(obs[0].data.polygons) if all(len(p.vertices) == 3 for p in obs[0].data.polygons) else sum(len(p.vertices) - 2 for p in obs[0].data.polygons)
    m['known_weaknesses'] = ('The hole is drawn, not cut: one quad whose material ray-marches the flight under the floor (treads, risers and the well\'s walls shift with the camera and sink into the dark). '
                             'It takes the room\'s light as a floor does, so the balusters\' shadows lie across the opening, and nothing can fall into it. ' + m.get('known_weaknesses', '').split('. ', 1)[-1] if 'There is no hole' in m.get('known_weaknesses', '') else m.get('known_weaknesses', ''))
    json.dump(m, open(mp, 'w'), indent=1)
    open(mp, 'a').write('\n')
    print('PIT done', name, [o.name for o in obs], [len(o.data.materials) for o in obs])


for n, pos in (('Stair_Well_L', True), ('Stair_Well_R', False)):
    process(n, pos)
