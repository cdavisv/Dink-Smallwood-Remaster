"""The girl (NPC/Girl, 1997 pictures 331-339, people/girl): a child made from the maiden.

    blender -b -t 4 <Characters>/NPC/Maiden/SK_Maiden_Photoreal.blend --python girl_build.py      -> NPC/Girl/SK_Girl_Photoreal.blend
    blender -b -t 4 <Characters>/NPC/Girl/SK_Girl_Photoreal.blend --python export_char.py -- <abs>/NPC/Girl/Export <abs>/NPC/Girl/export_report.json character_humanoid
    python3 -I girl_build.py                                                                       her dress map and NPC/Girl/manifest.json
    (run_girl.sh does these and girl_props.py between the first two)

The first pass carried the Unclaimed child onto the adult rig: adult limbs, an adult face made small. A child is not a
small adult: her head is nearly a grown woman's while her body is two thirds of one, her face is short below the eyes,
her shoulders are narrow and her limbs thin. On the shared skeleton the height is the placement's (0.66); this stage
gives the maiden's assembled figure, on every LOD:

  1. a child's face: everything below the eye line is drawn up towards it (a short nose, mouth and chin), running out down
     the neck; the cheeks a little wider. One smooth field over skin, eyes, teeth, brows and hair, so nothing parts.
  2. a larger head: skin, eyes and hair grow about the base of the neck by the weight each vertex has on the head and
     neck bones (as seth_build.py and townsfolk_grow.py; her long hair grows where it hangs from the head and stays on
     the back where the back carries it).
  3. a slight build (girthlib.py): narrower trunk and shoulders, thinner limbs, small hands; a flat chest; the grown head set
     lower on a short neck.

Her skin, hair and eye texture sets are the maiden's, referenced where they are; only the dress colour map is her own
(the Mother's map in the dark rose of the pictures). Her flowers and basket: girl_props.py."""
import json, sys, os
from pathlib import Path
CHARS = Path(__file__).resolve().parent.parent; HERE = CHARS / 'NPC/Girl'
FACE = dict(eye_z=1.672, chin_z=1.565, neck_z=1.490, k=0.86, cheek=(1.615, 0.045, 0.045))      # on the rig, before the head grows
HEAD = 1.28; SINK = 0.034
CHEST = (1.325, 0.10, -0.085, 0.35)      # centre z, half height, the y the front goes back to, how much of the bust stays
GIRTH = dict(trunk={'pelvis': (0.93, 0.93), 'spine_01': (0.90, 0.92), 'spine_02': (0.90, 0.90), 'spine_03': (0.89, 0.88), 'spine_04': (0.88, 0.88), 'spine_05': (0.90, 0.92),
                    'clavicle_l': (0.90, 0.95), 'clavicle_r': (0.90, 0.95)},
             limbs={'thigh': 0.90, 'calf': 0.90, 'upperarm': 0.88, 'lowerarm': 0.88}, hands=0.92)
PLACEMENT = 0.66
try:
    import bpy
except ImportError:
    bpy = None

if bpy is not None:
    import numpy as np
    sys.path.insert(0, os.path.dirname(__file__))
    from girthlib import stout
    from garment_fit import bind
    from mathutils import Vector
    from mathutils.bvhtree import BVHTree

    def tuck_skin(o, slot, depth=.007, reach=.022):
        """The skin of the shoulders lies under the cloth (28 Dec 2026: at the ends of the collar bones it came out through the dress in pale
        chips). Skin of the trunk next to the inside of the dress goes `depth` below it and moves with the cloth that covers it; the skin
        inside the neckline has no cloth over it and stays."""
        me = o.data; sk = {i for p in me.polygons if slot[p.material_index] == 'Skin' for i in p.vertices}; cloth = [tuple(p.vertices) for p in me.polygons if slot[p.material_index] == 'Outfit']
        use = {}
        for f in cloth:
            for a, b in zip(f, f[1:] + f[:1]): use[tuple(sorted((a, b)))] = use.get(tuple(sorted((a, b))), 0) + 1
        rim = [me.vertices[i].co.copy() for e, k in use.items() if k == 1 for i in e]
        tree = BVHTree.FromPolygons([v.co[:] for v in me.vertices], cloth); names = [g.name for g in o.vertex_groups]; moved = 0
        for i in sk:
            v = me.vertices[i]
            if not 1.20 < v.co.z < 1.54 or abs(v.co.x) > .20: continue
            hit, nrm, k, dist = tree.find_nearest(v.co)
            if hit is None or dist > reach: continue
            f = cloth[k]; c = sum((me.vertices[j].co for j in f), Vector()) / len(f); out = c - Vector((0, .0, c.z)); out.z = .12
            if nrm.dot(out) < 0: nrm = -nrm
            off = v.co - hit; side = off - nrm * off.dot(nrm)
            if side.length > .004: continue      # beyond the edge of the cloth: the bare neck
            edge = min(((hit - r).length for r in rim), default=1.0); d = depth * min(1.0, .35 + edge / .02)
            if off.dot(nrm) > -d: v.co = hit - nrm * d
            w = {}
            for j in f:
                for g in me.vertices[j].groups: w[names[g.group]] = w.get(names[g.group], 0.0) + g.weight / len(f)
            bind(o, v, w, .9); moved += 1
        me.update(); print('[PR] girl_build', o.name, 'shoulder skin tucked under the dress', moved)

    arm = next(o for o in bpy.data.objects if o.type == 'ARMATURE')
    assert not arm.get('head_scale'), 'girl_build: start from the maiden\'s assembled file'
    pivot = np.array(arm.matrix_world @ arm.data.bones['neck_01'].head_local, np.float64)
    SHARE = {'head': 1.0, 'neck_02': 0.62, 'neck_01': 0.22}
    lods = sorted((o for o in bpy.data.objects if o.type == 'MESH' and '_LOD' in o.name), key=lambda o: o.name)
    assert len(lods) == 4, [o.name for o in lods]
    ez, cz, nz, k = FACE['eye_z'], FACE['chin_z'], FACE['neck_z'], FACE['k']; cz0, cw, ca = FACE['cheek']
    for o in lods:
        me = o.data; n = len(me.vertices); assert not me.shape_keys
        slot = [m.material.name.rsplit('_', 1)[-1] if m.material else '' for m in o.material_slots]
        co = np.empty(n * 3, np.float64); me.vertices.foreach_get('co', co); co = co.reshape(-1, 3)
        body = np.zeros(n, bool)      # skin, eyes, hair: what the face field and the head growth move
        for p in me.polygons:
            if slot[p.material_index] in ('Skin', 'Eyes', 'Hair'): body[list(p.vertices)] = True
        # 1. the face field (a function of the place only)
        z = co[:, 2]; up = np.zeros(n)
        lower = (z < ez) & (z >= cz); up[lower] = (ez - z[lower]) * (1 - k)
        neck = (z < cz) & (z > nz); up[neck] = (ez - cz) * (1 - k) * (z[neck] - nz) / (cz - nz)
        head = body & (np.abs(co[:, 0]) < 0.30)
        co[:, 2] = np.where(head, z + up, z)
        wide = 1.0 + ca * np.exp(-((z - cz0) / cw) ** 2) * np.clip((0.02 - co[:, 1]) / 0.06, 0, 1)      # the cheeks (the face is at y < 0), not the back of the head
        co[:, 0] = np.where(head, co[:, 0] * wide, co[:, 0])
        # 2. the head grows
        index = {g.index: SHARE[g.name] for g in o.vertex_groups if g.name in SHARE}
        w = np.zeros(n, np.float64)
        for v in me.vertices:
            total = sum(g.weight for g in v.groups)
            if total > 0: w[v.index] = sum(g.weight * index.get(g.group, 0.0) for g in v.groups) / total
        w = np.clip(w, 0.0, 1.0) ** 0.85; w[~body] = 0.0
        # 3. the slight build, by the weights (hair on the back goes in with the back)
        co = stout(o, arm, co, GIRTH)
        # a flat chest: the front of the bodice (and the skin under it) between waist and collar bone goes back towards the ribs
        zc, zh, y0, kc = CHEST; win = np.clip(1 - ((co[:, 2] - zc) / zh) ** 2, 0, 1) ** 2 * (np.abs(co[:, 0]) < 0.20)
        front = np.minimum(co[:, 1] - y0, 0.0); co[:, 1] -= front * (1 - kc) * win
        co = pivot + (co - pivot) * (1.0 + (HEAD - 1.0) * w)[:, None]
        co[:, 2] -= SINK * w      # a child's short neck: the grown head sits lower
        me.vertices.foreach_set('co', co.reshape(-1)); me.update()
        tuck_skin(o, slot)
        o.name = o.name.replace('Maiden', 'Girl'); me.name = me.name.replace('Maiden', 'Girl')
        print('[PR] girl_build', o.name, 'vertices', n, 'head vertices', int((w > 0.01).sum()), 'top z', round(float(co[:, 2].max()), 3), 'width', round(float(np.ptp(co[:, 0])), 3))
    for m in bpy.data.materials: m.name = m.name.replace('Maiden', 'Girl')
    arm['head_scale'] = HEAD
    dress = HERE / 'Textures/T_Girl_PR_Outfit_BC.png'
    if dress.is_file():
        for m in bpy.data.materials:
            if m.name.endswith('_PR_Outfit') and m.use_nodes:
                for nd in m.node_tree.nodes:
                    if nd.type == 'TEX_IMAGE' and nd.image and nd.image.filepath.endswith('_Outfit_BC.png'): nd.image = bpy.data.images.load(str(dress))
    HERE.mkdir(parents=True, exist_ok=True)
    bpy.ops.wm.save_as_mainfile(filepath=str(HERE / 'SK_Girl_Photoreal.blend'), compress=True, relative_remap=True)
    bpy.ops.file.make_paths_relative(); bpy.ops.wm.save_mainfile(compress=True)
    print('[PR] girl_build saved', HERE / 'SK_Girl_Photoreal.blend'); sys.exit(0)

import numpy as np
from PIL import Image
Image.MAX_IMAGE_PIXELS = None
LUMA = np.array([0.2126, 0.7152, 0.0722], np.float32)
if 'dress' in sys.argv[1:] or len(sys.argv) == 1:
    # the Mother's dress map in the dark rose of pictures 331-339 (as npc_variants.py recolour(): red cloth keeps its light and dark)
    a = np.asarray(Image.open(CHARS / 'Mother/Textures/T_Mother_PR_Outfit_BC.png').convert('RGB').resize((2048, 2048), Image.LANCZOS), np.float32) / 255.0
    m = np.clip((a[..., 0] - np.maximum(a[..., 1], a[..., 2]) - 0.06) * 8.0, 0, 1)[..., None]; lum = (a @ LUMA)[..., None]
    out = a * (1 - m) + m * (a * 0.12 + 0.88 * np.clip(lum * 3.4, 0, 1.2) * np.array([0.46, 0.055, 0.21], np.float32))
    (HERE / 'Textures').mkdir(parents=True, exist_ok=True)
    Image.fromarray((np.clip(out, 0, 1) * 255 + 0.5).astype(np.uint8)).save(HERE / 'Textures/T_Girl_PR_Outfit_BC.png', optimize=True); print('girl dress map written')
if 'gear' in sys.argv[1:] or len(sys.argv) == 1:
    # her own gear set: the Mother's gear atlas in the left half; girl_posy.py `tex` paints willow, linen, petals and leaves into the right half
    for role in ('BC', 'N', 'ORM'):
        out = Image.new('RGB', (2048, 2048))
        out.paste(Image.open(CHARS / f'Mother/Textures/T_Mother_PR_Gear_{role}.png').convert('RGB').resize((1024, 2048), Image.LANCZOS), (0, 0))
        out.save(HERE / f'Textures/T_Girl_PR_Gear_{role}.png', optimize=True)
    print('girl gear set written')
if 'manifest' in sys.argv[1:] or len(sys.argv) == 1:
    rep = json.loads((HERE / 'export_report.json').read_text()); maiden = json.loads((CHARS / 'NPC/Maiden/manifest.json').read_text())
    materials = {}
    for slot, row in maiden['materials'].items():
        row = json.loads(json.dumps(row)); part = slot.rsplit('_', 1)[1]
        row['textures'] = {role: (rel if rel.startswith('../../') else '../Maiden/' + rel) for role, rel in row['textures'].items()}
        if part == 'Outfit': row['textures']['BC'] = 'Textures/T_Girl_PR_Outfit_BC.png'
        if part == 'Gear': row['textures'] = {r: f'Textures/T_Girl_PR_Gear_{r}.png' for r in ('BC', 'N', 'ORM')}      # her shoes and belt, her flowers and basket (girl_props.py)
        assert all((HERE / rel).is_file() for rel in row['textures'].values()), slot
        materials[slot.replace('MI_Maiden_PR_', 'MI_Girl_PR_')] = row
    assert list(materials) == rep['materials'], (list(materials), rep['materials'])
    manifest = {
        'schema': 'dink-photoreal-character/1', 'asset': rep['asset'], 'class': 'character_humanoid',
        'source_blend': 'NPC/Girl/SK_Girl_Photoreal.blend', 'build': 'Characters/Tools/run_girl.sh (girl_build.py on the maiden\'s assembled file)',
        'fbx': [f'Export/{rep["asset"]}_LOD{i}.fbx' for i in range(4)],
        'dimensions_m': rep['dimensions_m'], 'bone_count': rep['bone_count'], 'root_bone': 'root',
        'skeleton': maiden['skeleton'], 'lods': rep['lods'], 'lod0_triangles': rep['lods'][0]['triangles'],
        'material_slots': rep['materials'], 'materials': materials,
        # sets the Mother and the maiden already imported are used where they are (the maiden must be imported before the girl on empty content)
        'shared_textures': {'../../Mother/Textures': '/Game/Dink/Photoreal/Characters/Mother/Textures', '../Maiden/Textures': '/Game/Dink/Photoreal/Characters/NPC/Maiden/Textures'},
        'placement_scale': PLACEMENT, 'animation_set': 'NpcF', 'families': ['npc_girl'],
        'what': 'the girl of the 1997 pictures 331-339 (people/girl): a child in a dark rose dress with long yellow hair',
        'validation': rep['validation'], 'validator_findings': rep['findings'],
        'known_weaknesses': [
            'A child made from the maiden on the shared skeleton (girl_build.py): a larger head, a face short below the eyes, a slight build. Her legs and arms keep a woman\'s length to her trunk; the placement makes her small.',
            'Her face is the maiden\'s moved by one smooth field, her skin, hair and eyes are the maiden\'s texture sets: a child of no particular likeness, and the skin\'s fine detail is a grown woman\'s.',
            'Her flowers and basket (girl_props.py) are modelled in girl_posy.py (ox-eye daisies, a willow basket with a linen cloth), rigid on the hand bones; her four fingers are curled round them in the mesh and ride the hand bone (no clip opens or moves them, the thumbs stay open), and the basket does not swing. The dress of LOD0 gives up the triangles the two pieces add.',
            'The long hair is cards skinned to the head, the neck and the back: it does not swing.',
            'The dress is the Mother\'s with its laced bodice in another colour; the 1997 dress has puffed sleeves.',
        ],
    }
    (HERE / 'manifest.json').write_text(json.dumps(manifest, indent=1) + '\n'); print('manifest', HERE / 'manifest.json', 'LOD0 triangles', manifest['lod0_triangles'])
