"""Check all the finished pieces, their UVs and their support after reopening."""
from collections import Counter
from pathlib import Path
import bpy
import bmesh
from mathutils.bvhtree import BVHTree

obj = bpy.data.objects['SM_Barrel_Smashed_PR']
mesh = obj.data
assert Counter(g.name.split('.')[0] for g in obj.vertex_groups)==dict(
    Hoop=4,Stave=13,Head=3,Chip=6,Rivet=3)
assert [uv.name for uv in mesh.uv_layers]==['UVMap','UVMask']
assert len(mesh.polygons)<=6000
bm = bmesh.new()
bm.from_mesh(mesh)
assert all(e.is_manifold and e.is_contiguous for e in bm.edges)
bm.free()
points = [v.co[:] for v in mesh.vertices]
groups = [[] for _ in obj.vertex_groups]
uv = mesh.uv_layers[0].data
for material in mesh.materials:
    images = [n.image for n in material.node_tree.nodes if n.type=='TEX_IMAGE']
    assert len(images)==3
    for image in images:
        assert image.filepath.startswith('//') and Path(bpy.path.abspath(image.filepath)).is_file()
for face in mesh.polygons:
    assert len(face.vertices)==3 and face.area>1e-10
    ids = {mesh.vertices[k].groups[0].group for k in face.vertices}
    group, = ids
    groups[group].append(tuple(face.vertices))
    a,b,c = (uv[j].uv for j in face.loop_indices)
    assert all(0<t<1 for pair in (a,b,c) for t in pair)
    assert abs((b-a).cross(c-a))>1e-10
def touches(triangles, distance):
    shifted = [(x,y,z-distance) for x,y,z in points]
    probe = BVHTree.FromPolygons(shifted,triangles,all_triangles=True)
    return any(probe.overlap(other) for other in surfaces)


surfaces = []
for i,triangles in enumerate(groups):
    index = BVHTree.FromPolygons(points, triangles, all_triangles=True)
    for a,b in index.overlap(index):
        if a<b and set(triangles[a]).isdisjoint(triangles[b]):
            raise ValueError(f'Part {i} intersects itself at {a} and {b}')
    for j,other in enumerate(surfaces):
        if index.overlap(other):
            raise ValueError(f'Parts {i} and {j} intersect')
    # Each piece must touch the ground or another earlier supported piece
    # within a quarter millimetre. A BVH epsilon expands the broad phase
    # only, so test a small downward translation against the real triangles.
    bottom = min(points[k][2] for face in triangles for k in face)
    if bottom>.00025 and not touches(triangles,.00025):
        raise ValueError(f'Unsupported part {i}, bottom {bottom}')
    surfaces.append(index)
print('COOPER CHECK OK',len(surfaces),'solid, supported pieces')
