"""Fit the merchant's rolled mantle and the farmer's neckerchief after assembly.

Use run_townsfolk.sh Merchant body,export or run_townsfolk.sh Peasant body,export.
Distances are in metres on the shared mannequin in its rest pose.
"""
import math
from pathlib import Path
import sys

import bmesh
import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.geometry import barycentric_transform

sys.path.insert(0, str(Path(__file__).resolve().parent))
from garment_fit import bind, pieces, smooth


class Drape:
    """Move the reduced meshes through the same deformation as the full garment."""

    def __init__(self, mesh, vertices, shape):
        self.base = [v.co.copy() for v in mesh.vertices]
        self.target = {v.index: shape(i) for i, v in enumerate(sorted(vertices, key=lambda v: v.index))}
        self.faces = [t.vertices[:] for t in mesh.loop_triangles if t.vertices[0] in self.target]
        self.tree = BVHTree.FromPolygons(self.base, self.faces, all_triangles=True)

    def position(self, vertex, lod):
        if not lod:
            return self.target[vertex.index]
        hit, _, face, _ = self.tree.find_nearest(vertex.co)
        tri = self.faces[face]
        return vertex.co + barycentric_transform(hit, *(self.base[i] for i in tri),
                                                  *(self.target[i]-self.base[i] for i in tri))


def collar_point(i):
    # Twenty cross sections, each with seven vertices on the closed roll.
    # Lower the front under the chin and pull in the back to meet the cape.
    a, b = i//7 * math.tau/20, i%7 * math.tau/7
    dx, dy = math.cos(a), math.sin(a)
    radius = .018*math.cos(b)
    height = 1.552+.017*dy-.011*dy**2-.019*smooth(.15, 1, -dy)
    return Vector(((.100+radius)*dx, .010+(.101+radius)*dy-.009*smooth(.81, 1., dy),
                   height+.017*math.sin(b)))


def neck(obj, v, z, amount=1.):
    factor = .52*smooth(1.43, 1.557, z)
    bind(obj, v, {'spine_05': 1-factor, 'neck_01': factor}, amount)


def merchant(obj, lod, groups, patterns):
    collar = groups['collar']
    if not lod:
        assert len(collar) == 20*7
        patterns['collar'] = Drape(obj.data, collar, collar_point)
    for v in collar:
        if lod == 3 and v.co.y > 0:
            # The last reduction has long triangles spanning adjacent folds.
            # Use a continuous shear here to preserve their orientation.
            x, y, z = v.co
            v.co = Vector((1.20*x, .005+1.31*y, z+.009+.58*y))
        else:
            v.co = patterns['collar'].position(v, lod)
        neck(obj, v, v.co.z)

    for layer in ('outer', 'shirt'):
        for v in groups[layer]:
            x, y, z = v.co
            x = abs(x)
            if z < 1.335 or x > .15:
                continue
            # Raise the fur behind the neck to support the roll.
            back = (.006+.017*(1-smooth(0, .061, x)))*smooth(1.45, 1.539, z)
            v.co.y += back*smooth(.022, .049, y)*(1-smooth(.045, .082, x))
            # The cloth originally sank behind the throat at the clavicles.
            # Ease the chest forward in two layers and lower it for a nod.
            front = (1-smooth(.074, .138, x))*(1-smooth(-.002, .023, y))*smooth(1.34, 1.47, z)
            if front < .001:
                continue
            depth = .089-.027*smooth(0, .087, x)+.014*smooth(1.522, 1.564, z)
            surface = -depth + (.006 if layer == 'shirt' else 0)
            v.co.y += min(0, surface-y)*front*(.70 if layer == 'outer' else .82)
            v.co.z -= .021*front*smooth(1.425, 1.541, z)
            neck(obj, v, z, smooth(1.355, 1.49, z)*(1-smooth(.046, .123, x)))


def scarf_point(i):
    # Keep the 36 by 10 roll's texture seams. Gather the cloth to a
    # low knot in front, with diagonal folds winding around the neck.
    a, b = i//10 * math.tau/36, i%10 * math.tau/10
    c, s = math.cos(a), math.sin(a)
    knot = max(0, c)**24
    fold = 1+.10*math.sin(3*b+4*a)+.045*math.sin(5*b-8*a)
    shoulder = s*s*(1-.65*c)
    r = (.021+.008*knot)*math.cos(b)*fold
    height = 1.520+.032*shoulder-.032*max(0, c)**2-.015*knot+.002*math.sin(3*a+.7)
    return Vector(((.097+r)*s, .009-(.088+r+.007*knot)*c,
                   height+(.021+.008*knot)*fold*math.sin(b)-.49*r*shoulder))


def peasant(obj, lod, groups, patterns):
    roll = groups['collar']
    if not lod:
        assert len(roll) == 36*10
        patterns['collar'] = Drape(obj.data, roll, scarf_point)
    # Follow the nape with both garments, preserving their clearance.
    for layer, depth in (('shirt', .010), ('outer', .013)):
        for v in groups[layer]:
            x, y, z = v.co
            nape = smooth(1.41, 1.49, z)*smooth(.045, .072, y)*(1-smooth(.134, .165, abs(x)))
            v.co.y += depth*nape
            v.co.z += .003*nape
    for v in roll:
        v.co = patterns['collar'].position(v, lod)
        neck(obj, v, v.co.z, .60)
    # The two tails should sit proud of the coat, with one overlapping
    # the other below the knot. Keep the asymmetric hem and the weave.
    for layer in ('long', 'short'):
        for v in groups[layer]:
            x, y, z = v.co
            t = smooth(1.33, 1.474, z)
            v.co.y -= .007+.018*t+(.011*t if layer == 'long' else 0)
            v.co.x += (.003 if layer == 'long' else -.003)*(1-t)
            neck(obj, v, z, .45*t)


def sections(obj, name):
    result = {}
    for tag, vs in pieces(obj.data):
        lo = min(v.co.z for v in vs)
        hi = max(v.co.z for v in vs)
        if tag == 'Outfit' and hi > 1.48 and len(vs) > 100:
            if name == 'Merchant':
                key = 'collar' if lo > 1.4 else 'outer' if lo > 1.25 else 'shirt'
            else:
                key = 'outer' if lo < 1. else 'shirt'
        elif tag == 'Outfit' and name == 'Merchant' and lo > 1.4:
            key = 'collar'
        elif tag == 'Gear' and name == 'Peasant' and 1.30 < lo < 1.48:
            key = 'collar' if hi > 1.5 else 'long' if sum(v.co.x for v in vs) > 0 else 'short'
        else:
            continue
        assert key not in result, (obj.name, key)
        result[key] = vs
    return result


def smooth_armholes(edges, original, outer):
    # The last reduction leaves short zigzags on the armholes.
    # Fair the edge before turning it under, avoiding folded triangles.
    neighbors = {}
    for edge in edges:
        for v in edge.verts:
            neighbors.setdefault(v, []).append(edge.other_vert(v))
    for _ in range(2):
        targets = {v: (a.co+b.co)*.5 for v, (a, b) in neighbors.items()}
        for v, center in targets.items():
            v.co = v.co.lerp(center, .32)
    # Ease the triangles below the armhole into the side seam.
    side = [original[i] for i in outer if abs(original[i].co.x) > .155 and 1.30 < original[i].co.z < 1.36]
    for _ in range(2):
        centers = {v: sum((e.other_vert(v).co for e in v.link_edges), Vector()) / len(v.link_edges) for v in side}
        for v in side:
            v.co = v.co.lerp(centers[v], .29)


def bind_fold(vert, inner, sleeve, hit, deform):
    # Carry the fold on the same bones as the sleeve beneath it.
    # Interpolate at the actual contact, including on reduced meshes.
    bary = barycentric_transform(hit, *(vtx.co for vtx in sleeve),
                                 Vector((1, 0, 0)), Vector((0, 1, 0)), Vector((0, 0, 1)))
    weights = {}
    for vtx, fraction in zip(sleeve, bary):
        for joint, weight in vtx[deform].items():
            weights[joint] = weights.get(joint, 0.)+weight*fraction
    joints = sorted(weights, key=weights.get, reverse=True)[:4]
    total = sum(weights[j] for j in joints if weights[j] > .0001)
    vert[deform].clear()
    for joint in joints:
        if weights[joint] > .0001:
            vert[deform][joint] = weights[joint]/total
    inner[deform] = vert[deform]


def close_rim(bm, uv, loop, turns, fur):
    u, v = loop.vert, loop.link_loop_next.vert
    # Sample the edge padding of this island, staying within two
    # texels of the existing fur or leather on a 1K map.
    a = loop[uv].uv.copy()
    b = loop.link_loop_next[uv].uv.copy()
    side = Vector((b.y-a.y, a.x-b.x)).normalized()
    if (loop.link_loop_prev[uv].uv-a).dot(side) > 0:
        side.negate()
    span = side*(.0018 if fur else .0008)
    for vs, coords in (((v, u, turns[u]), (b, a, a+span)),
                       ((v, turns[u], turns[v]), (b, a+span, b+span))):
        face = bm.faces.new(vs)
        face.material_index = loop.face.material_index
        face.smooth = True
        for corner, point in zip(face.loops, coords):
            corner[uv].uv = point


def fold_edges(obj, groups, name, lod):
    """Fold the exposed rim into the shirt, including the underside of the fur."""
    mesh = obj.data
    ids = {tag: {v.index for v in vs} for tag, vs in groups.items()}
    old_n = len(mesh.vertices)
    old_loops = len(mesh.loops)
    old_normals = [n.vector.copy() for n in mesh.corner_normals]
    shirt = [p.vertices[:] for p in mesh.loop_triangles if p.vertices[0] in ids['shirt']]
    tree = BVHTree.FromPolygons([v.co for v in mesh.vertices], shirt, all_triangles=True)
    bm = bmesh.new()
    bm.from_mesh(mesh)
    original = list(bm.verts)
    uv = bm.loops.layers.uv.active
    deform = bm.verts.layers.deform.active
    fur = name == 'Merchant'
    if not fur:
        # The closed sweep in townsfolk_pack winds around the ring in
        # the opposite direction to the two pendant strips.
        for f in bm.faces:
            if f.verts[0].index in ids['collar']:
                f.normal_flip()
    edges = []
    for e in bm.edges:
        if not e.is_boundary or e.verts[0].index not in ids['outer']:
            continue
        mid = (e.verts[0].co+e.verts[1].co)/2
        if (fur and mid.z < 1.51) or (not fur and abs(mid.x) > .153 and mid.z > 1.25):
            edges.append(e)
    assert len(edges) >= 42, (name, len(edges))
    if not fur and lod == 3:
        smooth_armholes(edges, original, ids['outer'])
    turns = {}
    changed = set()
    for e in edges:
        loop, = e.link_loops
        u, v = loop.vert, loop.link_loop_next.vert
        for vert in (u, v):
            if vert in turns:
                continue
            hit, normal, tri, _ = tree.find_nearest(vert.co)
            # Follow the shirt instead of a fixed shrink around the arm.
            # Leave the crown proud and turn the lining inside the sleeve.
            if fur:
                vert.co = hit + normal*.010
                inner = bm.verts.new(hit-normal*.004)
            else:
                radial = Vector((0, vert.co.y-.025, vert.co.z-1.405)).normalized()
                vert.co += radial*.001
                inner = bm.verts.new(vert.co-radial*.006)
            bind_fold(vert, inner, [original[i] for i in shirt[tri]], hit, deform)
            turns[vert] = inner
            changed.add(vert.index)
        close_rim(bm, uv, loop, turns, fur)
    bm.normal_update()
    bm.to_mesh(mesh)
    bm.free()
    mesh.update()
    assert len(mesh.vertices) == old_n+len(changed)
    # Preserve the authored split normals outside the fitted parts, in
    # particular the scalp, hair cards, face and the eyes. Recompute the
    # roll and fold normals from their new geometry.
    both = ids['outer'] | ids['shirt']
    normals = []
    refit = changed | ids['collar'] | ids.get('long', set()) | ids.get('short', set())
    for i, loop in enumerate(mesh.loops):
        vert = mesh.vertices[loop.vertex_index]
        x, z = abs(vert.co.x), vert.co.z
        neckline = x < .17 and z > 1.34
        armhole = not fur and x > .155 and 1.30 < z < 1.36
        if i >= old_loops or vert.index in refit or (vert.index in both and (neckline or armhole)):
            normals.append(vert.normal.copy())
        else:
            normals.append(old_normals[i])
    mesh.normals_split_custom_set(normals)
    print('[PR]', obj.name, len(edges), 'folded edges')


def under_hat(obj, rects):
    """Hair stood out through the crown of the straw hat (28 Dec 2026): on the line from the middle of the head every hair vertex is brought
    under the straw. The hat's faces are those of the gear whose UVs lie in the rectangles its straw is painted in."""
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree
    mesh = obj.data; uv = mesh.uv_layers.active.data; slot = {i: m.name for i, m in enumerate(mesh.materials)}; hat = []
    for p in mesh.polygons:
        if 'Gear' not in slot[p.material_index]: continue
        q = [uv[i].uv for i in p.loop_indices]; u = sum(c.x for c in q) / len(q); v = sum(c.y for c in q) / len(q)
        if any(a <= u <= c and b <= v <= d for a, b, c, d in rects): hat.append(tuple(p.vertices))
    hair = {i for p in mesh.polygons if 'Hair' in slot[p.material_index] for i in p.vertices}; assert hat and hair, (len(hat), len(hair))
    tree = BVHTree.FromPolygons([v.co[:] for v in mesh.vertices], hat); zs = [mesh.vertices[i].co.z for f in hat for i in f]; pts = [mesh.vertices[i].co for f in hat for i in f]; top = max(zs)
    mid = Vector((sum(p.x for p in pts) / len(pts), sum(p.y for p in pts) / len(pts), top - .150)); n = 0
    for i in hair:
        d = mesh.vertices[i].co - mid; ln = d.length
        if d.z < .02 or ln < 1e-4: continue
        hit = tree.ray_cast(mid, d / ln)
        if hit[0] is not None and ln > hit[3] - .007: mesh.vertices[i].co = mid + d / ln * max(.02, hit[3] - .007); n += 1
    print('[PR]', obj.name, 'hair under the hat', n, 'of', len(hair), 'hat faces', len(hat))


def fit(name):
    patterns = {}
    for lod in range(4):
        obj = bpy.data.objects[f'SK_{name}_Photoreal_LOD{lod}']
        mesh = obj.data
        if mesh.get('dink_townsfolk_fitted'):
            raise RuntimeError('Rebuild the body before repeating the fit')
        assert not mesh.shape_keys
        groups = sections(obj, name)
        {'Merchant': merchant, 'Peasant': peasant}[name](obj, lod, groups, patterns)
        if name == 'Peasant':
            from townsfolk import TOWNSFOLK
            under_hat(obj, [TOWNSFOLK[name]['props']['hat']['rect']])
        mesh.update()
        fold_edges(obj, groups, name, lod)
        assert all(0 < len(v.groups) <= 4 and abs(sum(g.weight for g in v.groups)-1) < .001
                   for v in mesh.vertices)
        mesh['dink_townsfolk_fitted'] = True


if __name__ == '__main__':
    fit(sys.argv[sys.argv.index('--')+1])
    bpy.context.preferences.filepaths.save_version = 0
    bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath, compress=True)
