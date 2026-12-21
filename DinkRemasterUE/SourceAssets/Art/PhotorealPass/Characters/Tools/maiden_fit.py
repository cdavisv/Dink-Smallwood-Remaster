"""Fit the finished dress, belt and draped locks after char_07_build.

Run on the assembled four-level mannequin before export_char.py. The
groom's roots stay on the head. The long lengths follow the neck and
back rather than swinging through the sleeves when the head turns.
"""
from pathlib import Path
import sys

import bpy
from mathutils import Vector
from mathutils.bvhtree import BVHTree

sys.path.insert(0, str(Path(__file__).resolve().parent))
from garment_fit import bind, pieces, smooth


def locks(obj, v):
    x, y, z = v.co
    # Shorten the undercap at the nape. Its former tail reached
    # the shoulder blades and bent through the collar on a turn.
    if 1.40 < z < 1.50 and y < .085 and abs(x) < .05:
        v.co.z = 1.564 + .2*(z-1.48)
        return False
    if z >= 1.635 or y < -.01:
        return False
    # Hair passing behind the ears must be free to bend at the nape.
    # Spread the transition over several rows of the long ribbons.
    head = smooth(1.49, 1.635, z)
    neck = smooth(1.421, 1.558, z)
    upper = smooth(1.215, 1.44, z)
    middle = smooth(1.085, 1.226, z)
    bind(obj, v, {'head':head, 'neck_01':(1-head)*neck,
                  'spine_05':(1-head)*(1-neck)*upper,
                  'spine_04':(1-upper)*middle, 'spine_03':1-middle})
    # The sleeve crown and cap seam sit outside the torso. Lift the
    # curtain over both, with extra allowance near the outer locks.
    over = smooth(1.13, 1.36, z)*(1-smooth(1.47,1.625,z))
    v.co.y += over*(.006+.015*smooth(.06,.14,abs(x)))
    return True


def waist(obj, slot, vertices, belt):
    # Follow the actual *inside* face of the belt, which climbs 22 mm
    # from the buckle to the small of the back. Match weights at the
    # seam. Otherwise the skirt follows the pelvis, the bodice twists
    # with the chest and the belt cuts through both on a turn.
    strap = slot == 'Gear'
    skirt = not strap and min(v.co.z for v in vertices) < .1
    for v in vertices:
        x, y, z = v.co
        if not .92 < z < 1.16:
            continue
        back = smooth(-.19,.092,y)
        lower = 1.022+.021*back
        upper = lower+.039
        seam = smooth(.971, lower-.009, z)*(1-smooth(upper,1.14,z))
        if skirt:
            # The last two hoops span 63 mm. Keep the top edge just
            # inside the bottom stitch so the long triangles cannot
            # cross the strap, and taper the next hoop into the pleats.
            seam = smooth(.931, 1.032, z)
        if not strap and seam > 0:
            if skirt:
                v.co.z += (lower+.008-z)*smooth(1.003,1.039,z)
            else:
                # The raw edge zigzags from 19 mm below the strap to
                # 37 mm above its lower edge. Gather it under the
                # strap, clear of the exposed pleats and stitching.
                hem = lower+.004+.27*(z-lower+.019)
                v.co.z += (hem-z)*(1-smooth(lower+.01,upper,z))
            ray = Vector((x,y+.048,0)).normalized()
            start = Vector((0,-.048,lower+.019))
            hit, _, _, _ = belt.ray_cast(start, ray, .35)
            assert hit is not None, (obj.name,x,y,z)
            # Leave 3 mm at the upper edge and tuck the skirt under the
            # lining. This also gives clearance for the chords
            # across the pleats in the low levels.
            inset = .006 if skirt else .003+.006*(1-smooth(lower,upper,z))+.005*(1-back)**3
            if not obj.name.endswith('LOD0'):
                inset += .0035
            target = hit-ray*inset
            v.co.xy = v.co.xy.lerp(target.xy,seam)
        if strap or seam > 0:
            bind(obj,v,{'pelvis':.72, 'spine_01':.28}, 1. if strap else seam)


def seam_uv(mesh, ids):
    # The first 2% of the shared atlas contains the old belt's baked
    # occlusion and an unpainted patch. Start the pleats on clean cloth.
    # Leave the trim and both stripes near the foot of the skirt fixed.
    uv = mesh.uv_layers.active.data
    for i, loop in enumerate(mesh.loops):
        if loop.vertex_index not in ids:
            continue
        v = uv[i].uv.y
        uv[i].uv.y += .023*(1-smooth(.0,.13,v))


def fit(obj):
    mesh = obj.data
    if mesh.get('dink_maiden_fitted'):
        raise RuntimeError('Rebuild body before repeating the fit')
    assert not mesh.shape_keys
    # Save the piece list before editing the vertex-group arrays.
    sections = list(pieces(mesh))
    strap, = [vs for tag,vs in sections if tag == 'Gear' and
              min(v.co.z for v in vs) > .95 and max(v.co.x for v in vs) > .15]
    indices = {v.index for v in strap}
    faces = [p.vertices[:] for p in mesh.polygons if p.vertices[0] in indices]
    belt = BVHTree.FromPolygons([v.co for v in mesh.vertices],faces)
    skirt, = [vs for tag,vs in sections if tag == 'Outfit' and min(v.co.z for v in vs) < .1]
    seam_uv(mesh, {v.index for v in skirt})
    hair = 0
    for slot, vertices in sections:
        if slot == 'Hair':
            hair += sum(locks(obj,v) for v in vertices)
        if slot in ('Gear','Outfit'):
            waist(obj,slot,vertices,belt)
    mesh.update()
    assert hair > 500
    assert all(0 < len(v.groups) <= 4 and abs(sum(g.weight for g in v.groups)-1) < .001
               for v in mesh.vertices)
    mesh['dink_maiden_fitted'] = True
    print('[PR] fit',obj.name,hair,'draped vertices')


bpy.context.preferences.filepaths.save_version = 0
for lod in range(4):
    fit(bpy.data.objects['SK_Maiden_Photoreal_LOD%d'%lod])
bpy.ops.wm.save_as_mainfile(filepath=bpy.data.filepath,compress=True)
