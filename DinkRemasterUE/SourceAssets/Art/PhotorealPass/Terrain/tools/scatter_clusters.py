"""Build surf clams and sea stars at two detail levels using the original scatter atlases.

Run from DinkRemasterUE with Blender. Supply -- --clams to replace only the surf
clams or -- --starfish to refresh the sea stars without exporting the clams.
"""
import bpy, os, json, math, sys
from mathutils import Matrix

HERE = os.path.dirname(os.path.abspath(__file__)); TER = os.path.dirname(HERE); OUT = os.path.join(TER, 'Scatter')


sys.path.insert(0, HERE)
import surf_clams
from pathlib import Path
from refit_pebbles import portable_paths


def load(name):
    """-> {0: mesh, 1: mesh} of one delivered scatter FBX (world transform applied, metres)"""
    before = set(bpy.data.objects)
    bpy.ops.import_scene.fbx(filepath=os.path.join(OUT, name + '.fbx'))
    out = {}
    for o in set(bpy.data.objects) - before:
        if o.type == 'MESH' and o.name[:len(name) + 5] in (name + '_LOD0', name + '_LOD1'):
            o.data.transform(o.matrix_world); o.matrix_world = Matrix.Identity(4); out[int(o.name[len(name) + 4])] = o
        else:
            bpy.data.objects.remove(o)
    assert set(out) == {0, 1}, (name, out)
    return out


def place(src, M, coll):
    o = src.copy(); o.data = src.data.copy(); coll.objects.link(o); o.data.transform(M); return o


def one_material(o):
    """one slot named as the texture set's material: a second FBX import names its copy MI_..._001, and the importer maps slots by name"""
    first = o.data.materials[0]
    base = bpy.data.materials.get(first.name.split('.')[0]) or first
    o.data.polygons.foreach_set('material_index', [0] * len(o.data.polygons))
    o.data.materials.clear(); o.data.materials.append(base)


def tris(o):
    o.data.calc_loop_triangles(); return len(o.data.loop_triangles)


def export(name, lods):
    for o in bpy.context.view_layer.objects:
        o.select_set(False)
    for o in lods:
        o.hide_set(False); o.select_set(True)
    bpy.context.view_layer.objects.active = lods[0]
    bpy.ops.export_scene.fbx(filepath=os.path.join(OUT, name + '.fbx'), use_selection=True, apply_unit_scale=True, global_scale=1.0, apply_scale_options='FBX_SCALE_ALL',
                             axis_forward='Y', axis_up='Z', bake_space_transform=False, use_triangles=True, mesh_smooth_type='FACE',
                             use_tspace=False, add_leaf_bones=False, bake_anim=False, path_mode='STRIP', object_types={'MESH', 'EMPTY'})


def main():
    clams_only = '--clams' in sys.argv
    stars_only = '--starfish' in sys.argv
    if stars_only and clams_only:
        raise ValueError('Choose one family or leave both options out')
    scene_path = os.path.join(OUT, 'Scatter_Clusters.blend')
    if clams_only or stars_only:
        bpy.ops.wm.open_mainfile(filepath=scene_path)
        if stars_only:
            for obj in list(bpy.data.objects):
                if obj.name.startswith('SM_Starfish_'):
                    data = obj.data
                    bpy.data.objects.remove(obj, do_unlink=True)
                    bpy.data.meshes.remove(data)
            src = {n: load(n) for n in ('SM_Starfish_A', 'SM_Starfish_B')}
            for levels in src.values():
                for obj in levels.values():
                    obj.hide_set(True)
    else:
        bpy.ops.wm.read_factory_settings(use_empty=True)
        src = {n: load(n) for n in ('SM_ClamShell_Closed', 'SM_ClamShell_Open', 'SM_Starfish_A', 'SM_Starfish_B')}
        for levels in src.values():
            for o in levels.values():
                o.hide_set(True)
    sc = bpy.context.scene
    sc.unit_settings.system = 'METRIC'
    sc.unit_settings.scale_length = 1.0
    man_path = os.path.join(TER, 'manifest.json'); man = json.load(open(man_path)); rows = {r['name']: r for r in man['scatter_meshes']}
    recs = []
    # (name, [(source, x, y, yaw degrees, scale, tilt degrees, sink as a share of the shell's height)])
    C, O = 'SM_ClamShell_Closed', 'SM_ClamShell_Open'
    clusters = [
        ('SM_ClamShell_Cluster_A', [(C, -0.09, 0.03, 25, 1.75, 6, 0.22), (O, 0.07, 0.06, 140, 1.45, -4, 0.12), (C, 0.03, -0.10, 250, 1.35, 9, 0.30), (C, 0.16, -0.05, 80, 1.1, -7, 0.25)]),
        ('SM_ClamShell_Cluster_B', [(O, -0.05, -0.04, 310, 1.7, 3, 0.10), (C, 0.10, 0.02, 190, 1.55, -8, 0.28), (C, -0.14, 0.09, 60, 1.2, 10, 0.2), (O, 0.02, 0.14, 15, 1.2, 5, 0.15)]),
        ('SM_ClamShell_Cluster_C', [(C, -0.05, 0.0, 100, 1.9, 5, 0.25), (C, 0.09, 0.05, 330, 1.45, -6, 0.2), (O, 0.044, -0.108, 215, 1.35, 4, 0.1)]),
    ]
    for name, parts in (() if stars_only else clusters):
        lods = []
        if clams_only:
            coll = bpy.data.collections[name]
            for level in (0, 1):
                old = bpy.data.objects[f'{name}_LOD{level}']
                data = old.data
                bpy.data.objects.remove(old, do_unlink=True)
                bpy.data.meshes.remove(data)
        else:
            coll = bpy.data.collections.new(name)
            sc.collection.children.link(coll)
        for level in (0, 1):
            obj = surf_clams.build(name, parts, level)
            coll.objects.link(obj)
            lods.append(obj)
        bpy.context.view_layer.update()
        counts = [tris(obj) for obj in lods]
        assert 0 < counts[1] < counts[0] <= 1500
        export(name, lods)
        recs.append(dict(rows[C], name=name, fbx=f'Scatter/{name}.fbx',
                         dimensions_m=[round(x, 4) for x in lods[0].dimensions],
                         lod0_triangles=counts[0], lod1_triangles=counts[1],
                         source_blend='Scatter/Scatter_Clusters.blend', status='interim',
                         checks={'note': 'Run Scripts/PhotorealQA/check_surf_clams.py for both detail levels.'},
                         derived_from=sorted({p[0] for p in parts}),
                         review='Scripts/PhotorealQA/surf_clams.txt',
                         known_weaknesses='Several shells stand in for one large sprite. The sand contact is flat at the cluster pivot, so slopes can obscure the lower edges.'))
    if not clams_only:
        notes = json.loads((Path(HERE)/'scatter_notes.json').read_text())['Starfish']
        for source in json.loads((Path(OUT)/'scatter_Starfish.json').read_text()):
            row = rows[source['name']]
            row.update(source)
            row.update(notes)
    for s in (() if clams_only else ('SM_Starfish_A', 'SM_Starfish_B')):
        name = s.replace('SM_Starfish_', 'SM_Starfish_Large_')
        coll = bpy.data.collections.get(name)
        if not coll:
            coll = bpy.data.collections.new(name)
            sc.collection.children.link(coll)
        lods = []
        for lod in (0, 1):
            o = place(src[s][lod], Matrix.Scale(2.1, 4), coll)
            o.name = f'{name}_LOD{lod}'
            o.data.name = o.name
            one_material(o)
            lods.append(o)
        export(name, lods)
        portable_paths(Path(OUT)/(name+'.fbx'))
        recs.append(dict(rows[s], name=name, fbx=f'Scatter/{name}.fbx',
                         dimensions_m=[round(x,4) for x in lods[0].dimensions],
                         lod0_triangles=tris(lods[0]), lod1_triangles=tris(lods[1]),
                         source_blend='Scatter/Scatter_Clusters.blend', derived_from=[s]))
    replacements = {row['name']: row for row in recs}
    man['scatter_meshes'] = [replacements.pop(row['name'], row) for row in man['scatter_meshes']]
    man['scatter_meshes'].extend(replacements.values())
    with open(man_path, 'w') as output:
        json.dump(man, output, indent=1)
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=scene_path, relative_remap=True, compress=True)
    for r in recs:
        print('CLUSTER', r['name'], r['dimensions_m'], r['lod0_triangles'], r['lod1_triangles'])


main()
