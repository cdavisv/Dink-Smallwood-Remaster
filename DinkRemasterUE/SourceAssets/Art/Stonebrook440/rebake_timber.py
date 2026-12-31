"""Rebake timber props still using individual sets on the installed UVs."""
import json
import sys
import time
from collections import Counter
from pathlib import Path

import bpy

ROOT = Path(__file__).resolve().parent
sys.path.insert(0, str(ROOT))
import mat440


def part_slots(mesh, name):
    # The blade and shaft have distinct tessellation. Both bevelled boxes
    # have the same vertex count, but only the poll spans more than 5 cm.
    links = [set() for _ in mesh.vertices]
    for edge in mesh.edges:
        a, b = edge.vertices
        links[a].add(b)
        links[b].add(a)
    remaining = set(range(len(links)))
    slots = {}
    parts = Counter()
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
        size = len(group)
        if name == 'SM_WaterTrough_Oak_01':
            # Water volume, studs and the thin bands around the boards.
            spans = [max(mesh.vertices[i].co[k] for i in group) -
                     min(mesh.vertices[i].co[k] for i in group) for k in range(3)]
            if size == 8:
                key = 'water'
            elif size == 18 or min(spans) < .01:
                key = 'iron'
            else:
                key = 'oak'
        elif name == 'SM_Wheelbarrow_Oak_01':
            # Tyre, axle, two collars, thin tray straps and corner braces.
            xs = [mesh.vertices[i].co.x for i in group]
            key = 'iron' if size in (384, 20, 22) or (size == 56 and max(xs) - min(xs) < .02) else 'oak'
        elif size == 56:
            xs = [mesh.vertices[i].co.x for i in group]
            key = 'iron' if max(xs) - min(xs) > .05 else 'oak'
        else:
            key = {60: 'elm', 264: 'ash', 256: 'iron'}[size]
        parts[key] += 1
        slots.update(dict.fromkeys(group, key))
    return slots, parts


def bake(folder):
    bpy.ops.wm.open_mainfile(filepath=str(ROOT/'KIT_Stonebrook440.blend'))
    yard = mat440.yard_materials()
    records = json.loads((ROOT/'art_manifest.json').read_text())['assets']
    folder.mkdir(parents=True, exist_ok=True)
    for name in ('SM_ChoppingBlock_Axe_01', 'SM_Woodpile_Split_01') + mat440.PLANK_PROPS:
        # Only the original individual bakes are targets. Rebuilt props
        # reference library materials owned by the tool, house and field kits.
        if records[name]['materials'] != ['MI_S440_' + name[3:]]:
            continue
        materials = mat440.plank_materials(name == 'SM_WaterTrough_Oak_01') if name in mat440.PLANK_PROPS else yard
        obj = bpy.data.objects[name + '_LOD0']
        mesh = obj.data
        if len(mesh.uv_layers) != 1 or len(mesh.materials) != 1:
            raise ValueError('Check published UVs and materials on ' + name)
        mesh.materials.clear()
        if name == 'SM_Woodpile_Split_01':
            mesh.materials.append(materials['firewood'])
        else:
            slots, parts = part_slots(mesh, name)
            expected = Counter(iron=2, oak=1, ash=1)
            if name == 'SM_ChoppingBlock_Axe_01':
                expected['elm'] = 1
            elif name == 'SM_WaterTrough_Oak_01':
                expected = Counter(iron=14, oak=17, water=1)
            elif name == 'SM_Wheelbarrow_Oak_01':
                expected = Counter(iron=10, oak=26)
            if parts != expected:
                raise ValueError(f'Check parts on {name} before baking')
            indices = {}
            for key in parts:
                indices[key] = len(mesh.materials)
                mesh.materials.append(materials[key])
            for face in mesh.polygons:
                face.material_index = indices[slots[face.vertices[0]]]
        for other in bpy.data.objects:
            other.hide_render = other != obj
        obj.hide_set(False)
        start = time.monotonic()
        _, stats = mat440.bake_asset(obj, name[3:], records[name]['tex_px'], folder)
        stats['bake_s'] = round(time.monotonic() - start, 1)
        print('Timber bake', name, json.dumps(stats), flush=True)


if __name__ == '__main__':
    bake(Path(sys.argv[sys.argv.index('--') + 1]).resolve() if '--' in sys.argv else ROOT/'Textures')
