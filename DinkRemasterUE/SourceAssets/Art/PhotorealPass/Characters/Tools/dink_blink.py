"""Dink's blink on the final triangulated head, including the lash cards on each LOD.
Called after physique keys. To refresh only this key run Blender on the assembled
SK_Dink_Photoreal.blend with -P dink_blink.py before the regular character export.
"""
import json
from pathlib import Path

import bpy
import numpy as np


def smooth(a, b, x):
    t = np.clip((x - a) / (b - a), 0., 1.)
    return t * t * (3. - 2. * t)


def build_blink(folder):
    # Landmarks from dink_04_head. The same rest-space field across LODs avoids
    # depending on triangulation or vertex numbers after reduction.
    eyes = json.loads((folder / 'Work/dink_head.blend.json').read_text())['eyes']
    for lod in range(4):
        ob = bpy.data.objects[f'SK_Dink_Photoreal_LOD{lod}']
        mesh = ob.data
        if not mesh.shape_keys:
            raise RuntimeError('Build the physique keys before adding facial expressions')
        existing = mesh.shape_keys.key_blocks.get('Face_Blink')
        if existing:
            ob.shape_key_remove(existing)
        blink = ob.shape_key_add(name='Face_Blink', from_mix=False)
        xyz = np.array([v.co[:] for v in mesh.vertices])
        result = xyz.copy()
        # Layer 4 contains the brows and lashes. Leave the fringe and scalp alone.
        layer = np.array([v.value for v in mesh.attributes['hl'].data])
        for index, slot in enumerate(ob.material_slots):
            part = slot.material.name.rsplit('_', 1)[-1]
            if part not in ('Skin', 'Hair', 'Eyes'):
                continue
            ids = np.unique([i for face in mesh.polygons if face.material_index == index for i in face.vertices])
            if part == 'Hair':
                ids = ids[layer[ids] == 4]
            for side in (1, -1):
                centre, radius = eyes[str(side)]
                # Millimetres, x positive towards the temple, -y forward.
                x, y, z = ((xyz[ids] - centre) * [side * 1000, 1000, 1000]).T
                if part == 'Eyes':
                    # Give the corneal bulge clearance under the closed eyelid.
                    result[ids[x > -radius * 1000], 1] += .0029
                    continue
                # The medial corner is lower than the outer canthus. The upper lid
                # covers most of the opening, the lower meets it over the iris.
                u = (x - 2.) / 14.
                corner = 1. - smooth(.72, 1.04, np.abs(u))
                band = smooth(-3., -12., y) * smooth(-34., -22., y)
                rim = -4.03 + 1.85 * u * u + .47 * u
                upper = z > -2.45 + .3 * u
                weight = corner * band * np.where(upper, 1. - smooth(2., 12., z), smooth(-15., -6., z))
                dz = np.where(upper, -5.65, 2.1) * weight
                # Bring the two edges into contact along a curved seam, preserving
                # thickness and preventing the eyelid from cutting through the globe.
                if part == 'Skin':
                    dz = np.where(upper, np.clip(rim - .25 - z, -6.7, 0.) * weight,
                                  np.clip(rim + .25 - z, 0., 2.75) * weight)
                result[ids, 2] += .001 * dz
                result[ids, 1] -= .001 * weight * np.where(upper, .85, .48)
        blink.data.foreach_set('co', result.astype(np.float32).ravel())
        blink.value = 0.
        mesh.update()
        moved = np.linalg.norm(result - xyz, axis=1)
        if not np.all(np.isfinite(result)) or moved.max() > .008 or not np.any(moved > .001):
            raise RuntimeError(f'Invalid eyelid deformation on {ob.name}')
        print('Face_Blink', ob.name, int((moved > .0001).sum()), 'vertices')


if __name__ == '__main__':
    import sys
    sys.path.insert(0, str(Path(__file__).parent))
    from prlib import save_blend
    build_blink(Path(bpy.data.filepath).parent)
    save_blend()
