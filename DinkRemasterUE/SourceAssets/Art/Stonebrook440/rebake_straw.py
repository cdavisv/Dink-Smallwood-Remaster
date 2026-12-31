"""Rebake an archived single-slot bale. The live kit uses finish_straw.py."""
from pathlib import Path
import json
import sys
import time

import bpy

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import mat440


def bake(folder):
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'KIT_Stonebrook440.blend'))
    obj = bpy.data.objects['SM_HayBale_01_LOD0']
    mesh = obj.data
    if len(mesh.loop_triangles) != 12912 or len(mesh.uv_layers) != 1:
        raise ValueError('This is not the archived baked mesh. Use finish_straw.py for the shared straw.')
    # The packaged mesh is one slot. Find the two closed twine loops
    # separately from the main straw volume and loose stalks.
    links = [set() for _ in mesh.vertices]
    for edge in mesh.edges:
        a,b = edge.vertices
        links[a].add(b)
        links[b].add(a)
    remaining = set(range(len(links)))
    bands = set()
    while remaining:
        todo = [remaining.pop()]
        group = []
        while todo:
            current = todo.pop()
            group.append(current)
            for neighbour in links[current]:
                if neighbour in remaining:
                    todo.append(neighbour)
                    remaining.remove(neighbour)
        if len(group) == 150:
            bands.update(group)
    if len(bands) != 300:
        raise ValueError('Expected two loops of twine')
    mesh.materials.clear()
    mesh.materials.append(mat440.compressed_straw('Bale'))
    mesh.materials.append(mat440.straw_material('Bindings',base=(.30,.22,.11),dark=(.08,.055,.03),rough=.85))
    for face in mesh.polygons:
        face.material_index = int(face.vertices[0] in bands)
    for other in bpy.data.objects:
        other.hide_render = other != obj
    obj.hide_set(False)
    folder.mkdir(parents=True,exist_ok=True)
    start = time.monotonic()
    _, stats = mat440.bake_asset(obj,'HayBale_01',2048,folder)
    stats['bake_s'] = round(time.monotonic()-start,1)
    print('Bale bake', json.dumps(stats))


if __name__ == '__main__':
    bake(Path(sys.argv[sys.argv.index('--')+1]).resolve() if '--' in sys.argv else ROOT/'Textures')
