"""Fit the original firewood in the rack, retaining its UVs, depth, bearer poles and stakes."""

import json
import math
from pathlib import Path
import subprocess
import sys

import bmesh
import bpy

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
from finish_tools import common, publish, read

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


def source(mesh):
    # Store the unstacked coordinates on each Blender mesh so that rerunning
    # the pass cannot enlarge the billets a second time.
    rest = mesh.attributes.get('rack_rest')
    if rest is None:
        rest = mesh.attributes.new('rack_rest', 'FLOAT_VECTOR', 'POINT')
        for v in mesh.vertices:
            rest.data[v.index].vector = v.co
    return [tuple(p.vector) for p in rest.data]


def assemble():
    manifest = read('art_manifest.json')
    blend = ROOT / manifest['source']
    bpy.ops.wm.open_mainfile(filepath=str(blend))
    bpy.context.preferences.filepaths.save_version = 0
    asset, = [a for a in common.find_assets() if a.name == NAME]
    row = manifest['assets'][NAME]
    if len(asset.renders) != 3 or row['pieces'] != 102:
        raise ValueError('Unexpected firewood kit')
    for level, obj in enumerate(asset.renders):
        mesh = obj.data
        groups = list(components(mesh))
        rest = source(mesh)
        if len(groups) != row['pieces'] + 4 or obj.name != f'{NAME}_LOD{level}':
            raise ValueError(obj.name)
        logs = groups[4:]
        if level == 0:
            profiles = []
            for group in logs:
                face = [rest[i] for i in group[:len(group)//2]]
                if max(v[1] for v in face) - min(v[1] for v in face) > 1e-5:
                    raise ValueError('The cut ends must be perpendicular to Y')
                profiles.append([(round(x, 7), round(z, 7)) for x, y, z in face])
            result = subprocess.run(
                ['uv', 'run', '--script', str(ROOT / 'settle_firewood.py')],
                input=json.dumps(profiles), capture_output=True, text=True,
            )
            if result.returncode:
                raise RuntimeError(result.stderr)
            solution = json.loads(result.stdout)
            print('WOODPILE COVERAGE', solution['coverage'], flush=True)
        for group, (cx, cz, tx, tz, angle) in zip(logs, solution['poses'], strict=True):
            a, b = math.cos(angle) * solution['scale'], math.sin(angle) * solution['scale']
            for i in group:
                x, y, z = rest[i]
                dx, dz = x - cx / 100, z - cz / 100
                if math.hypot(dx, dz) > .18:
                    raise ValueError(f'Check billet correspondence on {obj.name}')
                mesh.vertices[i].co = (tx / 100 + a*dx - b*dz, y, tz / 100 + b*dx + a*dz)
        mesh.update()
        if common.tri_count(obj) != row['triangles_per_lod'][obj.name]:
            raise ValueError('Changed the topology of ' + obj.name)
    bpy.context.view_layer.update()
    if any(abs(x-y) > 1e-5 for x,y in zip(row['dimensions_m'], asset.renders[0].dimensions)):
        raise ValueError('Rack dimensions changed')
    bm = bmesh.new()
    bm.from_mesh(asset.renders[0].data)
    hull = bmesh.ops.convex_hull(bm, input=bm.verts[:])
    row['hull_points_m'] = sorted(
        {tuple(round(c, 4) for c in v.co) for v in hull['geom'] if isinstance(v, bmesh.types.BMVert)}
    )
    bm.free()
    row['description'] = '102 split and round billets settled on two bearers between stakes'
    for node in asset.renders[0].data.materials[0].node_tree.nodes:
        if node.type == 'TEX_IMAGE':
            node.image.name = Path(node.image.filepath).stem
            node.image.reload()
    publish(manifest, [asset], blend)


if __name__ == '__main__':
    assemble()
