"""Run with Blender on the editable bed, including when reopened after export."""
from pathlib import Path

import bpy
from mathutils.bvhtree import BVHTree


def check_contacts(mesh):
    """Only the undersides of the pillow and blanket may enter the mattress."""
    points = [v.co.copy() for v in mesh.vertices]
    parents = list(range(len(points)))

    def root(i):
        while i != parents[i]:
            parents[i] = parents[parents[i]]
            i = parents[i]
        return i

    for edge in mesh.edges:
        a, b = edge.vertices
        parents[root(a)] = root(b)
    components = {}
    for face in mesh.polygons:
        key = 'frame' if face.material_index == 0 else root(face.vertices[0])
        components.setdefault(key, []).append(tuple(face.vertices))
    parts = {'frame': components.pop('frame')}
    for faces in components.values():
        pts = [points[v] for face in faces for v in face]
        # The mattress rests on the slats at 38 cm. The pillow alone is above 78 cm.
        if min(p.z for p in pts) < .40:
            name = 'mattress'
        elif max(p.z for p in pts) > .78:
            name = 'pillow'
        else:
            name = 'cover'
        assert name not in parts, f'Detached {name} part'
        parts[name] = faces

    trees = {name: BVHTree.FromPolygons(points, faces, all_triangles=True)
             for name, faces in parts.items()}
    assert trees['mattress'].overlap(trees['frame']), 'Floating mattress'
    assert not trees['cover'].overlap(trees['pillow']), 'Cover cuts into pillow'
    for name in ('cover', 'pillow'):
        assert not trees[name].overlap(trees['frame']), f'{name} clips the bedstead'
        contact = trees[name].overlap(trees['mattress'])
        assert contact, f'Floating {name}'
        for i, _ in contact:
            a, b, c = (points[v] for v in parts[name][i])
            assert (b-a).cross(c-a).z <= 0, f'Mattress pokes through the {name}'


if __name__ == '__main__':
    obj = bpy.data.objects['SM_Bed_Oak_01']
    check_contacts(obj.data)
    for material in obj.data.materials:
        tiles = {n.label: n.image for n in material.node_tree.nodes if n.type == 'TEX_IMAGE'}
        assert set(tiles) == {'BC', 'N', 'ORM'}
        edge = 1024 if material.name == 'MI_Stonebrook_Linen' else 2048
        for image in tiles.values():
            assert image.filepath.startswith('//')
            assert Path(bpy.path.abspath(image.filepath)).is_file()
            assert tuple(image.size) == (edge, edge)
    print('BEDDING OK')
