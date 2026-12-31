"""Rebuild the split logs, retain their solved contact profiles and wrap shared wood maps."""

import json
import math
from pathlib import Path
import subprocess
import sys

import bmesh
import bpy

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from finish_tools import common, library_material, publish, read, update_geometry
from mathutils import Vector, geometry
from random import Random

NAME = 'SM_Woodpile_Split_01'


def components(mesh):
    links = [set() for v in mesh.vertices]
    for edge in mesh.edges:
        a, b = edge.vertices
        links[a].add(b)
        links[b].add(a)
    seen = set()
    for i in range(len(links)):
        if i in seen:
            continue
        todo = [i]
        group = set()
        while todo:
            j = todo.pop()
            if j in group:
                continue
            group.add(j)
            todo.extend(links[j] - group)
        seen.update(group)
        yield sorted(group)


GRID = 18  # Each piece gets three UV0 cells: sides, first end and second end.
SURFACES = ('MI_S440_Cordwood', 'MI_S440_CutEnds')


def rack(asset):
    # Preserve the unexpanded master prisms independently of the new rolled rims.
    if 'rack_profiles' not in asset.coll:
        mesh = asset.renders[0].data
        rest = mesh.attributes['rack_rest']
        raw = [[tuple(rest.data[i].vector) for i in g] for g in components(mesh)]
        if len(raw) != 106 or sum(map(len, raw)) != 2216:
            raise ValueError('Expected the original rack_rest profiles')
        asset.coll['rack_profiles'] = json.dumps(raw)
    raw = json.loads(asset.coll['rack_profiles'])
    profiles = [[(round(x, 7), round(z, 7)) for x, y, z in g[:len(g)//2]] for g in raw[4:]]
    result = subprocess.run(
        ['uv', 'run', '--script', str(ROOT / 'settle_firewood.py')],
        input=json.dumps(profiles), capture_output=True, text=True,
    )
    if result.returncode:
        raise RuntimeError(result.stderr)
    solution = json.loads(result.stdout)
    print('WOODPILE COVERAGE', solution['coverage'], flush=True)
    for group, (cx, cz, tx, tz, angle) in zip(raw[4:], solution['poses'], strict=True):
        a, b = math.cos(angle) * solution['scale'], math.sin(angle) * solution['scale']
        for v in group:
            dx, dz = v[0] - cx / 100, v[2] - cz / 100
            v[0], v[2] = tx / 100 + a*dx - b*dz, tz / 100 + b*dx + a*dz
    return [[Vector(v) for v in g] for g in raw]


def distant_contours(pieces):
    """Drop arc samples only where no adjacent billet rests on that edge."""
    sections = [g[:len(g)//2] for g in pieces]
    keep = []
    for i, section in enumerate(sections):
        # Keep the endpoints of every cleft and all axis extrema.
        corners = {0, len(section)-1, 1} if len(section) in (8, 11) else set()
        for axis in range(3):
            for extreme in (min, max):
                corners.add(extreme(range(len(section)), key=lambda k: section[k][axis]))
        keep.append(corners)
    # Preserve both ends of each supporting edge and the vertex resting on it.
    for i, a in enumerate(sections[4:], 4):
        for j, b in enumerate(sections[4:], 4):
            if i == j or any(min(p[d] for p in a) > max(p[d] for p in b) + .0003 for d in (0, 2)):
                continue
            for k, pt in enumerate(a):
                v = Vector((pt.x, 0, pt.z))
                for n, p in enumerate(b):
                    q = b[n-1]
                    foot, t = geometry.intersect_point_line(v, Vector((q.x, 0, q.z)), Vector((p.x, 0, p.z)))
                    if 0 <= t <= 1 and (v-foot).length < .0003:
                        keep[i].add(k)
                        keep[j].update(((n-1) % len(b), n))
    for group, selected in zip(sections, keep):
        while len(selected) < math.ceil(len(group)*.63):
            # Split the longest remaining chord at the furthest available sample.
            def loss(i):
                left = next(group[(i-k) % len(group)] for k in range(1, len(group))
                            if (i-k) % len(group) in selected)
                right = next(group[(i+k) % len(group)] for k in range(1, len(group))
                             if (i+k) % len(group) in selected)
                return (group[i] - geometry.intersect_point_line(group[i], left, right)[0]).length
            selected.add(max(sorted(set(range(len(group))) - selected), key=loss))
    return [sorted(s) for s in keep]


def close_contours(pieces, distant):
    """Remove at most one nearly straight, non-bearing sample per billet."""
    result = []
    for i, (group, fixed) in enumerate(zip(pieces, distant, strict=True)):
        section = group[:len(group)//2]
        ids = list(range(len(section)))
        if i >= 4:
            def sagitta(k):
                chord = geometry.intersect_point_line(
                    section[k], section[k-1], section[(k+1) % len(section)])[0]
                return (section[k]-chord).length
            candidates = [k for k in ids if k not in fixed]
            if candidates:
                k = min(candidates, key=sagitta)
                if sagitta(k) < .0022:
                    ids.remove(k)
        result.append(ids)
    return result


def build(obj, level, pieces, contours, materials):
    mesh = bmesh.new()
    uv = mesh.loops.layers.uv.new('UVMap')
    mask = mesh.loops.layers.uv.new('Weathering')

    def face(vertices, cell, coords, light, smooth=False):
        f = mesh.faces.new(vertices)
        f.material_index = int(cell % 3 != 0)
        f.smooth = smooth
        for loop, (u, v) in zip(f.loops, coords, strict=True):
            if not (0 < u < 1 and 0 < v < 1):
                raise ValueError((cell, u, v))
            loop[uv].uv = ((cell % GRID + u)/GRID, (cell // GRID + v)/GRID)
            loop[mask].uv = light, 0.

    for index, group in enumerate(pieces):
        rng = Random(44000 + index)
        rim = Random(43000 + index)
        count = len(group)//2
        ids = contours[index]
        axis = 0 if index < 2 else 2 if index < 4 else 1
        first = group[:count]
        centre = sum(first, Vector())/count
        # A quarter retains the pith at the intersection of its split planes.
        # A half has it at the midpoint of the chord, a round at its centre.
        pith = first[0] if count == 8 else (first[0]+first[-1])/2 if count == 11 else centre
        radius = max((v-pith).length for v in first)
        across, up = [a for a in range(3) if a != axis]
        direction = (group[count]-group[0]).normalized()
        theta = rng.uniform(0, math.tau)
        scale = rng.uniform(.354, .411)/radius
        c, s = math.cos(theta)*scale, math.sin(theta)*scale
        weather = rng.uniform(.72, 1.55)
        cell = 3*index
        rings = []
        for end in range(2):
            # Both pole ends show. Only the +Y ends of the billets face
            # the yard. The flat rear caps close the mesh against the wall.
            bevel = level == 0 and (index < 4 or end == 0)
            outer, cap = [], []
            shift = direction * (1-2*end) * rng.uniform(.0038, .0082)
            for k in ids:
                pt = group[k + end*count]
                # Keep the full bearing surface behind the rim.
                outer.append(mesh.verts.new(pt + shift if bevel else pt))
            if bevel:
                inset = rim.uniform(.049, .084)
                for k in ids:
                    pt = group[k + end*count]
                    cap.append(mesh.verts.new(pt + (centre-first[k])*inset))
            else:
                cap = outer

            def cut(vertices, brightness):
                coords = []
                for v in vertices:
                    x, z = (v.co-pith)[across], (v.co-pith)[up]
                    coords.append((.545 + c*x - s*z, .49 + s*x + c*z))
                face(vertices, cell+end+1, coords, brightness)

            cut(cap, weather)
            if bevel:
                for j, k in enumerate(ids):
                    split = (count in (8, 11) and k == 0) or (count == 8 and k == 1)
                    cut([outer[j-1], outer[j], cap[j], cap[j-1]],
                        weather * (1.14 if split else rim.uniform(.30, .66)))
            rings.append(outer)

        # The upper strip of Deadwood is exposed, checked timber. The lower
        # field is continuous bark. Keep fibres parallel to the billet axis.
        x0, y0 = rng.uniform(.008, .029), rng.uniform(.061, .082)
        width, height = rng.uniform(.935, .96), rng.uniform(.638, .653)
        if index < 4:
            width, height, y0 = .19, .615, .097
        if rng.random() < .5:
            x0, width = 1-x0, -width
        if rng.random() < .5:
            y0, height = y0+height, -height
        start, stop = {8: (1, 7), 11: (0, 10)}.get(count, (0, count))
        for j, k in enumerate(ids):
            prev = ids[j-1]
            edge = [rings[0][j-1], rings[0][j], rings[1][j], rings[1][j-1]]
            if count in (8, 11) and (k == 0 or prev < start):
                u = .035 if k == 0 else .535
                face(edge, cell, [(u,.797), (u+.43,.797), (u+.43,.97), (u,.97)], weather*1.46)
            else:
                u = x0 + width*(prev-start)/(stop-start)
                v = x0 + width*((k or count)-start)/(stop-start)
                face(edge, cell, [(u,y0), (v,y0), (v,y0+height), (u,y0+height)], weather*1.24, True)

    bmesh.ops.triangulate(mesh, faces=mesh.faces[:])
    bmesh.ops.recalc_face_normals(mesh, faces=mesh.faces[:])
    for e in mesh.edges:
        if not e.is_manifold:
            raise ValueError('Open edge in ' + obj.name)
        if any(not f.smooth for f in e.link_faces):
            e.smooth = False
    old = obj.data
    result = bpy.data.meshes.new(obj.name)
    mesh.to_mesh(result)
    mesh.free()
    for mat in materials:
        result.materials.append(mat)
    result.update()
    obj.data = result
    if not old.users:
        bpy.data.meshes.remove(old)
    result.name = obj.name


def assemble():
    manifest = read('art_manifest.json')
    blend = ROOT / manifest['source']
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    bpy.context.preferences.filepaths.save_version = 0
    asset, = [a for a in common.find_assets() if a.name == NAME]
    row = manifest['assets'][NAME]
    pieces = rack(asset)
    distant = distant_contours(pieces)
    close = close_contours(pieces, distant)
    materials = []
    for name, source in zip(SURFACES, ('MI_Veg_Deadwood', 'MI_Veg_DeadwoodEnd')):
        maps = manifest['materials'][source]['textures']
        mat = library_material(manifest, name, maps, 'Photoreal/Vegetation/Textures',
                               .93, GRID, wear_uv1=True)
        tree = mat.node_tree
        mapping = tree.nodes.get('Grain scale')
        if mapping is None:
            mapping = tree.nodes.new('ShaderNodeMapping')
            mapping.name = 'Grain scale'
            tex = tree.nodes.new('ShaderNodeTexCoord')
            tree.links.new(tex.outputs['UV'], mapping.inputs['Vector'])
        mapping.inputs['Scale'].default_value = (GRID, GRID, 1)
        for node in tree.nodes:
            if node.type == 'TEX_IMAGE':
                tree.links.new(mapping.outputs['Vector'], node.inputs['Vector'])
                node.image.name = Path(node.image.filepath).stem
        materials.append(mat)
    if len(asset.renders) != 3 or row['pieces'] != len(pieces)-4:
        raise ValueError('Unexpected rack')
    for level, obj in enumerate(asset.renders):
        if obj.name != f'{NAME}_LOD{level}':
            raise ValueError(obj.name)
        build(obj, level, pieces, distant if level == 2 else close, materials)
    bpy.context.view_layer.update()
    if any(abs(x-y) > 1e-5 for x,y in zip(row['dimensions_m'], asset.renders[0].dimensions)):
        raise ValueError('Rack dimensions changed')
    asset.coll['dink_nanite'] = 'no'
    asset.coll['dink_source'] = ('102 split and round billets from finish_firewood.py on two bearers. '
                                 'Shared Vegetation pine_bark and TreeEnd003 maps.')
    row.update(nanite=False, materials=list(SURFACES),
               description='102 billets with rolled bark rims, riven faces and radial end grain')
    row.pop('bake', None)
    manifest['materials'].pop('MI_S440_Woodpile_Split_01', None)
    update_geometry(manifest, asset)
    publish(manifest, [asset], blend, shared_maps=True)


if __name__ == '__main__':
    assemble()
