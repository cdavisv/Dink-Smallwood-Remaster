"""In Blender, check every reed, stitch, binding and strand on the finished meshes."""
from pathlib import Path

import bpy
from mathutils.bvhtree import BVHTree


def components(mesh):
    parents = list(range(len(mesh.vertices)))

    def root(i):
        while i != parents[i]:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    for e in mesh.edges:
        a, b = e.vertices
        parents[root(a)] = root(b)
    groups = {}
    for f in mesh.polygons:
        groups.setdefault(root(f.vertices[0]), []).append(tuple(f.vertices))
    return list(groups.values())


def verify(mesh):
    points = [v.co.copy() for v in mesh.vertices]
    parts = components(mesh)
    surfaces = []
    neighbours = [set() for _ in parts]
    for i, faces in enumerate(parts):
        tree = BVHTree.FromPolygons(points, faces, all_triangles=True)
        for a,b in tree.overlap(tree):
            if a < b and set(faces[a]).isdisjoint(faces[b]):
                raise ValueError(f'{mesh.name} part {i} intersects itself at triangles {a} and {b}')
        for j, previous in enumerate(surfaces):
            if tree.overlap(previous):
                neighbours[i].add(j)
                neighbours[j].add(i)
        surfaces.append(tree)
    pending = set(range(1, len(parts)))
    stack = [0]
    while stack:
        linked = neighbours[stack.pop()] & pending
        stack.extend(linked)
        pending -= linked
    if pending:
        raise ValueError(f'Loose parts on {mesh.name} {sorted(pending)}')
    print(mesh.name, len(parts), 'connected pieces')


if __name__ == '__main__':
    for name in ('SM_FeedSack_Jute_01','SM_Basket_Wicker_01'):
        mesh = bpy.data.objects[name].data
        verify(mesh)
        for mat in mesh.materials:
            maps = {n.label:n.image for n in mat.node_tree.nodes if n.type=='TEX_IMAGE'}
            assert set(maps)=={'BC','N','ORM'}
            for image in maps.values():
                assert image.filepath.startswith('//')
                assert Path(bpy.path.abspath(image.filepath)).is_file()
                assert tuple(image.size)==(2048,2048)
    print('WEAVE CHECK OK')
